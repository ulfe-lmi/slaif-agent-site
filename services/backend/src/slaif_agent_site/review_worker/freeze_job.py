"""Durable FREEZE job processing: drain, materialize, complete (R2/R5).

One locked database transaction performs the exclusive product lock, the
freeze policy for outstanding browser runs, snapshot materialization, and
the atomic REVIEW transition; the job's terminal SUCCEEDED state commits
in the same transaction. Semantic failure paths mark the job FAILED with
a stable structured code after the transaction rolls back (the workspace
remains FREEZING, no snapshot row exists, no REVIEW state is reachable).
A job that dies mid-transaction without a terminal row stays CLAIMED and
is recovered by the claim function's stale-claim recovery under the
attempt budget.

Lock ordering (083/4): advisory xact lock (key 280, this workspace) ->
workspace row ``FOR UPDATE`` -> canonical site row ``FOR UPDATE`` (taken
inside the trusted materializer, only after the browser-run drain, so no
site lock is held while waiting on unrelated browser evidence). The
acceptance verification path uses the same workspace-then-site order, so
same-site freeze/accept pairs serialize on the site row instead of
deadlocking; foundation COW session locks are always acquired after all
three. Every row-lock wait is bounded by the transaction
``lock_timeout``; rollback releases every lock of the transaction.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import asyncpg

from ..agent_state.foundation import (
    get_operation_dependencies,
    get_session_operations,
)
from ..db.executor import AsyncpgExecutor
from . import operation_manifest, snapshot
from .config import ReviewWorkerSettings

LOGGER = logging.getLogger(__name__)

_PHASE_ERROR_CODES = {
    "drain": "SNAPSHOT_MATERIALIZE_FAILED",
    "recheck": "STATE_DRIFT",
    "evidence": "SNAPSHOT_MATERIALIZE_FAILED",
    "materialize": "SNAPSHOT_MATERIALIZE_FAILED",
    "operations": "SNAPSHOT_COMPLETE_FAILED",
    "provenance": "SNAPSHOT_COMPLETE_FAILED",
    "complete": "SNAPSHOT_COMPLETE_FAILED",
    "retention": "HEADING_RETENTION_FAILED",
    "collection_retention": "COLLECTION_PROJECTION_RETENTION_FAILED",
    "field_retention": "FIELD_DEFINITION_RETENTION_FAILED",
}
_DOMAIN_ERROR_CODES = {
    "REVIEW_WORKSPACE_NOT_FOUND": "STATE_DRIFT",
    "REVIEW_SITE_NOT_ACTIVE": "STATE_DRIFT",
    # 083/12-b whole-workspace provenance refusals (trusted definer
    # check, typed SQLSTATE P0001/P0003 messages): a stable terminal
    # refusal - retry can never heal corrupted provenance.
    "PROVENANCE_INPUT_INVALID": "PROVENANCE_VERIFICATION_FAILED",
    "PROVENANCE_MISSING": "PROVENANCE_VERIFICATION_FAILED",
    "PROVENANCE_RESERVATION_MISMATCH": "PROVENANCE_VERIFICATION_FAILED",
    "PROVENANCE_EVENT_MISMATCH": "PROVENANCE_VERIFICATION_FAILED",
    "PROVENANCE_CONFLICT": "PROVENANCE_VERIFICATION_FAILED",
    # Materializer (v2) semantic failures: the frozen capture itself is
    # invalid/unsupported/over budget.
    "REVIEW_SNAPSHOT_OVER_BUDGET": "SNAPSHOT_OVER_BUDGET",
    "SNAPSHOT_VALIDATION_FAILED": "SNAPSHOT_VALIDATION_FAILED",
    "REVIEW_WORKSPACE_VERSION_UNKNOWN": "SNAPSHOT_VALIDATION_FAILED",
    "REVIEW_MEDIA_REF_UNRESOLVED": "SNAPSHOT_VALIDATION_FAILED",
    "PAGE_SITE_NOT_FOUND": "SNAPSHOT_VALIDATION_FAILED",
    "LOCALE_INVALID": "SNAPSHOT_VALIDATION_FAILED",
    "PAGE_PARENT_INVALID": "SNAPSHOT_VALIDATION_FAILED",
    "PAGE_DYNAMIC_PARENT": "SNAPSHOT_VALIDATION_FAILED",
    "PAGE_HIERARCHY_CYCLE": "SNAPSHOT_VALIDATION_FAILED",
    # Completion (v2) contract failures, incl. the trusted context
    # binding.
    "SNAPSHOT_ROW_INVALID": "SNAPSHOT_COMPLETE_FAILED",
    "SNAPSHOT_DIGEST_MISMATCH": "SNAPSHOT_COMPLETE_FAILED",
    "WORKSPACE_NOT_FREEZING": "SNAPSHOT_COMPLETE_FAILED",
    "REVIEW_TERMINAL_INVALID": "SNAPSHOT_COMPLETE_FAILED",
    "REVIEW_JOB_NOT_CLAIMED": "SNAPSHOT_COMPLETE_FAILED",
    "SNAPSHOT_STATE_PAYLOAD_DIVERGED": "SNAPSHOT_COMPLETE_FAILED",
    "SNAPSHOT_PAYLOAD_INVALID": "SNAPSHOT_COMPLETE_FAILED",
    "SNAPSHOT_WORKSPACE_VERSIONS_MISMATCH": "SNAPSHOT_COMPLETE_FAILED",
    "SNAPSHOT_WORKSPACE_VERSIONS_UNSUPPORTED": "SNAPSHOT_COMPLETE_FAILED",
    "SNAPSHOT_MEDIA_REFERENCES_MISMATCH": "SNAPSHOT_COMPLETE_FAILED",
    "SNAPSHOT_BROWSER_EVIDENCE_UNRESOLVED": "SNAPSHOT_COMPLETE_FAILED",
    "SNAPSHOT_SITE_MISMATCH": "SNAPSHOT_COMPLETE_FAILED",
    # 083/12 companion-manifest contract failures (trusted completion
    # function, typed SQLSTATE P0001/P0002 refusals).
    "MANIFEST_INPUT_INVALID": "SNAPSHOT_COMPLETE_FAILED",
    "MANIFEST_OVER_BUDGET": "SNAPSHOT_COMPLETE_FAILED",
    "MANIFEST_OPERATION_INVALID": "SNAPSHOT_COMPLETE_FAILED",
    "MANIFEST_DUPLICATE_OPERATION": "SNAPSHOT_COMPLETE_FAILED",
    "MANIFEST_DEPENDENCY_INVALID": "SNAPSHOT_COMPLETE_FAILED",
    "MANIFEST_DEPENDENCY_ENDPOINT": "SNAPSHOT_COMPLETE_FAILED",
    "MANIFEST_IDENTITY_INVALID": "SNAPSHOT_COMPLETE_FAILED",
    "MANIFEST_IDENTITY_COUNT": "SNAPSHOT_COMPLETE_FAILED",
    "MANIFEST_IDENTITY_MISMATCH": "SNAPSHOT_COMPLETE_FAILED",
    "MANIFEST_JOURNAL_MISSING": "SNAPSHOT_COMPLETE_FAILED",
    "MANIFEST_BINDING_MISMATCH": "SNAPSHOT_COMPLETE_FAILED",
    # 083/14 retained heading-facts capture (trusted definer): a known
    # inconsistent binding or budget violation refuses the whole
    # locked freeze transaction - one stable terminal code.
    "HEADING_RETENTION_INPUT": "HEADING_RETENTION_FAILED",
    "HEADING_RETENTION_NOT_READY": "HEADING_RETENTION_FAILED",
    "HEADING_RETENTION_BINDING": "HEADING_RETENTION_FAILED",
    "HEADING_RETENTION_BINDING_MISMATCH": "HEADING_RETENTION_FAILED",
    "HEADING_RETENTION_OVER_BUDGET": "HEADING_RETENTION_FAILED",
    # 083/17 retained collection-projection-inputs capture (trusted
    # definer): a known inconsistent binding or budget violation
    # refuses the whole locked freeze transaction - one stable
    # terminal code.
    "COLLECTION_PROJECTION_RETENTION_INPUT": ("COLLECTION_PROJECTION_RETENTION_FAILED"),
    "COLLECTION_PROJECTION_RETENTION_NOT_READY": (
        "COLLECTION_PROJECTION_RETENTION_FAILED"
    ),
    "COLLECTION_PROJECTION_RETENTION_BINDING": (
        "COLLECTION_PROJECTION_RETENTION_FAILED"
    ),
    "COLLECTION_PROJECTION_RETENTION_BINDING_MISMATCH": (
        "COLLECTION_PROJECTION_RETENTION_FAILED"
    ),
    "COLLECTION_PROJECTION_RETENTION_OVER_BUDGET": (
        "COLLECTION_PROJECTION_RETENTION_FAILED"
    ),
}


@dataclass(frozen=True, slots=True)
class JobResult:
    """The terminal outcome of one claimed job.

    ``status`` is ``SUCCEEDED`` or ``FAILED`` when a terminal row was
    written, ``ROLLED_BACK`` when the job stays CLAIMED for
    stale-claim recovery (database failure before a reliable terminal,
    or a bounded transient requeue), or ``DEFERRED`` when the native
    commit state is genuinely uncertain and durable reconciliation
    could not prove either outcome.  ``DEFERRED`` is a nonterminal
    result status only: it maps to NO public job state and makes NO
    durable write - the job simply stays CLAIMED for stale-claim
    recovery - so the structured finish log (which emits ``status``
    and ``error`` verbatim) never labels an unproven transaction
    outcome as a rollback.  ``ROLLED_BACK`` is likewise never proof
    of a proven rollback by itself.  ``error`` carries the diagnostic
    (``None`` for the transient requeue/crash paths;
    ``"UNCERTAIN_OUTCOME"`` with ``DEFERRED`` when the commit state
    is genuinely uncertain).
    """

    status: str
    error: str | None = None


def _lock_timeout_literal(seconds: float) -> str:
    return f"{seconds:g}s"


async def _drain_browser_runs(
    connection: Any,
    workspace_id: UUID,
    settings: ReviewWorkerSettings,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Wait for outstanding durable browser runs; bounded cancel on timeout.

    Returns ``(completed_evidence, cancelled_runs)``. Completed runs
    contribute evidence; cancelled runs are reported as
    ``cancelled_by_freeze`` and contribute no evidence.
    """

    loop = asyncio.get_running_loop()
    deadline = loop.time() + settings.evidence_deadline_seconds
    cancelled: list[dict[str, Any]] = []
    while True:
        outstanding = await connection.fetchval(
            "SELECT count(*) FROM control.browser_run "
            "WHERE workspace_id = $1 AND state IN ('QUEUED','RUNNING')",
            workspace_id,
        )
        if outstanding == 0:
            break
        if loop.time() >= deadline:
            report = await connection.fetchval(
                "SELECT control.slaif_review_browser_runs_cancel($1)",
                workspace_id,
            )
            if isinstance(report, str):
                report = json.loads(report)
            cancelled = list((report or {}).get("cancelled", []))
            break
        await asyncio.sleep(settings.evidence_poll_seconds)
    runs = await connection.fetch(
        "SELECT id FROM control.browser_run "
        "WHERE workspace_id = $1 AND state = 'COMPLETED' ORDER BY id",
        workspace_id,
    )
    return ([{"id": str(row["id"])} for row in runs], cancelled)


def _terminal_code_for(error: asyncpg.PostgresError, phase: str) -> str:
    """Map a semantic SQL failure to the stable job error code."""

    domain = _DOMAIN_ERROR_CODES.get(error.message or "")
    if domain is not None:
        return domain
    return _PHASE_ERROR_CODES.get(phase, "SNAPSHOT_MATERIALIZE_FAILED")


async def _mark_terminal(
    pool: Any, job_id: UUID, status: str, error: str | None
) -> bool:
    """Best-effort terminal record outside the rolled-back transaction."""

    try:
        async with pool.acquire() as connection:
            await connection.fetchval(
                "SELECT control.slaif_review_job_terminal($1, $2, $3)",
                job_id,
                status,
                error,
            )
        return True
    except (asyncpg.PostgresError, TimeoutError, OSError):
        LOGGER.warning(
            "review job terminal record deferred to stale-claim recovery",
            extra={"event_fields": {"job_id": str(job_id), "status": status}},
        )
        return False


async def run_freeze_job(
    pool: Any, settings: ReviewWorkerSettings, job: dict[str, Any]
) -> JobResult:
    """Process one claimed FREEZE job to a terminal outcome."""

    job_id = UUID(str(job["id"]))
    workspace_id = UUID(str(job["workspace_id"]))
    claimant = str(job["claimed_by"])
    max_attempts = int(job["max_attempts"])
    attempt_count = int(job["attempt_count"])
    drain_attempts = max(1, max_attempts - attempt_count + 1)

    # Step 1: re-read the workspace in its own transaction. A failed
    # re-read leaves the job CLAIMED for stale-claim recovery: the state
    # is unknown, so no terminal code may be fabricated.
    try:
        async with pool.acquire() as connection:
            row = await connection.fetchrow(
                "SELECT w.status AS workspace_status, s.status AS site_status, "
                "s.id AS site_id "
                "FROM control.workspace AS w "
                "JOIN control.site AS s ON s.id = w.site_id "
                "WHERE w.id = $1",
                workspace_id,
            )
    except (asyncpg.PostgresError, TimeoutError, OSError):
        return JobResult("ROLLED_BACK")
    if (
        row is None
        or row["workspace_status"] != "FREEZING"
        or row["site_status"] != "ACTIVE"
    ):
        await _mark_terminal(pool, job_id, "FAILED", "STATE_DRIFT")
        return JobResult("FAILED", "STATE_DRIFT")
    site_id = UUID(str(row["site_id"]))

    for _drain_attempt in range(drain_attempts):
        phase = "drain"
        try:
            async with pool.acquire() as connection:
                async with connection.transaction():
                    # Step 2: the exclusive product lock (bounded drain).
                    await connection.execute(
                        "SET LOCAL lock_timeout = '"
                        + _lock_timeout_literal(settings.drain_lock_timeout_seconds)
                        + "'"
                    )
                    await connection.execute(
                        "SELECT pg_advisory_xact_lock(hashtextextended($1, 280))",
                        str(workspace_id),
                    )
                    # Step 3: re-check FREEZING in the locked transaction.
                    status = await connection.fetchval(
                        "SELECT status FROM control.workspace WHERE id = $1",
                        workspace_id,
                    )
                    if status != "FREEZING":
                        raise snapshot.SnapshotBuildError(
                            "STATE_DRIFT", reason="not_freezing"
                        )
                    # Step 4: freeze policy for outstanding browser runs.
                    phase = "evidence"
                    evidence, cancelled = await _drain_browser_runs(
                        connection, workspace_id, settings
                    )
                    # Step 5: materialize through the trusted SQL surface.
                    phase = "materialize"
                    doc = await connection.fetchval(
                        "SELECT control.slaif_review_workspace_state($1)",
                        workspace_id,
                    )
                    row_doc = snapshot.build_snapshot_document(
                        doc,
                        created_by=claimant,
                        browser_evidence=evidence,
                        cancelled_runs=cancelled,
                    )
                    # Step 5b: capture the actual public foundation
                    # session state in the SAME locked transaction -
                    # the full operation universe U, the actual
                    # foundation dependency pairs, and the bounded
                    # trusted 078 completion identities of exactly U
                    # (narrow owner projection) - and build the
                    # reviewed-operations/v1 companion envelope.  The
                    # trusted completion function re-validates every
                    # invariant independently and recomputes the
                    # manifest digest over the stored canonical
                    # content; this capture is the honest input, not
                    # the security boundary.
                    phase = "operations"
                    executor = AsyncpgExecutor(connection)
                    operations = await get_session_operations(
                        executor, workspace_id, schema="content"
                    )
                    # Finite U budget immediately after the public
                    # U read (the companion envelope's exact
                    # operation limit, mirrored from the 079 DDL
                    # literals): an over-limit universe fails
                    # closed as a stable terminal refusal BEFORE
                    # any provenance/identity projection or build.
                    if len(operations) > operation_manifest.MAX_MANIFEST_OPERATIONS:
                        raise operation_manifest.SnapshotManifestError(
                            "MANIFEST_OVER_BUDGET", reason="operations"
                        )
                    dependencies = await get_operation_dependencies(
                        executor, workspace_id, schema="content"
                    )
                    # The exact pair limit, immediately after the
                    # public dependency result and still BEFORE
                    # identity projection/build (the SDK API is
                    # unchanged; this only bounds the worker's own
                    # work).
                    if (
                        len(dependencies)
                        > operation_manifest.MAX_MANIFEST_DEPENDENCY_PAIRS
                    ):
                        raise operation_manifest.SnapshotManifestError(
                            "MANIFEST_OVER_BUDGET", reason="dependencies"
                        )
                    # 083/12-b: the COMPLETE whole-workspace provenance
                    # check in this SAME locked freeze transaction,
                    # under the lock, BEFORE any U identity is used
                    # (independent of the U filtering): every journal /
                    # reservation / event / producer fact of the
                    # workspace must be coherent, or the freeze is a
                    # stable terminal refusal with no partial state.
                    # The trusted completion definer re-enforces the
                    # same check independently.
                    phase = "provenance"
                    await connection.fetchval(
                        "SELECT control.slaif_review_operation_provenance($1, $2, $3)",
                        workspace_id,
                        site_id,
                        list(operations),
                    )
                    identities_doc = await connection.fetchval(
                        "SELECT control.slaif_review_operation_identities($1, $2, $3)",
                        workspace_id,
                        site_id,
                        operations,
                    )
                    if isinstance(identities_doc, (bytes, bytearray)):
                        identities_doc = identities_doc.decode("utf-8")
                    if isinstance(identities_doc, str):
                        identities_doc = json.loads(identities_doc)
                    if not isinstance(identities_doc, list):
                        raise operation_manifest.SnapshotManifestError(
                            "MANIFEST_IDENTITY_INVALID", reason="projection"
                        )
                    manifest = operation_manifest.build_operation_manifest(
                        workspace_id=workspace_id,
                        site_id=site_id,
                        operations=list(operations),
                        dependencies=list(dependencies),
                        completion_identities=identities_doc,
                    )
                    # Step 6: atomic snapshot + companion insert and
                    # REVIEW transition.  The row is serialized in the
                    # PG-canonical form so Decimal values (exact raw
                    # numeric retention) bind losslessly and the
                    # stored jsonb canonical text reproduces the digest
                    # byte-for-byte.
                    phase = "complete"
                    await connection.fetchval(
                        "SELECT control.slaif_review_snapshot_complete_with_manifest("
                        "$1, $2, $3)",
                        workspace_id,
                        snapshot.canonical_json(row_doc),
                        manifest,
                    )
                    # Step 6b: bind the genuine 080 heading row
                    # effects of this workspace to the immutable
                    # review just completed, in this SAME locked
                    # transaction (atomic with the snapshot row, the
                    # companion row, the pointer and the job state):
                    # a known inconsistent binding or budget
                    # violation refuses the whole freeze with no
                    # partial state.
                    phase = "retention"
                    await connection.fetchval(
                        "SELECT control.slaif_review_retain_heading_facts($1, $2)",
                        workspace_id,
                        site_id,
                    )
                    # Step 6c: bind the genuine 083_001 collection
                    # projection inputs of this workspace to the
                    # same immutable review, in this SAME locked
                    # transaction (atomic with the snapshot row,
                    # the companion row, the pointer and the job
                    # state): a known inconsistent binding or
                    # budget violation refuses the whole freeze
                    # with no partial state.
                    phase = "collection_retention"
                    await connection.fetchval(
                        "SELECT"
                        " control.slaif_review_retain_collection_projection_inputs("
                        "$1, $2)",
                        workspace_id,
                        site_id,
                    )
                    # Step 6d: bind the genuine 085_001 field-
                    # definition PATCH row effects of this
                    # workspace to the same immutable review, in
                    # this SAME locked transaction (atomic with the
                    # snapshot row, the companion row, the pointer
                    # and the job state): a known inconsistent
                    # binding or budget violation refuses the whole
                    # freeze with no partial state.
                    phase = "field_retention"
                    await connection.fetchval(
                        "SELECT"
                        " control.slaif_review_retain_field_definition_patch_effects("
                        "$1, $2)",
                        workspace_id,
                        site_id,
                    )
                    # Step 7: job SUCCEEDED, same transaction.
                    await connection.fetchval(
                        "SELECT control.slaif_review_job_terminal("
                        "$1, 'SUCCEEDED', NULL)",
                        job_id,
                    )
        except operation_manifest.SnapshotManifestError as error:
            code = error.code
            LOGGER.exception(
                "freeze job failed: job=%s workspace=%s code=%s",
                job_id,
                workspace_id,
                code,
            )
            await _mark_terminal(pool, job_id, "FAILED", code)
            return JobResult("FAILED", code)
        except snapshot.SnapshotBuildError as error:
            code = error.code
            LOGGER.exception(
                "freeze job failed: job=%s workspace=%s code=%s",
                job_id,
                workspace_id,
                code,
            )
            await _mark_terminal(pool, job_id, "FAILED", code)
            return JobResult("FAILED", code)
        except asyncpg.PostgresError as error:
            if error.sqlstate == "55P03" and phase == "drain":
                if _drain_attempt < drain_attempts - 1:
                    await asyncio.sleep(1.0)
                    continue
                await _mark_terminal(pool, job_id, "FAILED", "DRAIN_TIMEOUT")
                return JobResult("FAILED", "DRAIN_TIMEOUT")
            code = _terminal_code_for(error, phase)
            LOGGER.exception(
                "freeze job database failure: job=%s workspace=%s phase=%s code=%s",
                job_id,
                workspace_id,
                phase,
                code,
            )
            await _mark_terminal(pool, job_id, "FAILED", code)
            return JobResult("FAILED", code)
        except (TimeoutError, OSError):
            return JobResult("ROLLED_BACK")
        else:
            return JobResult("SUCCEEDED")
    await _mark_terminal(pool, job_id, "FAILED", "DRAIN_TIMEOUT")
    return JobResult("FAILED", "DRAIN_TIMEOUT")


async def run_job(
    pool: Any, settings: ReviewWorkerSettings, job: dict[str, Any]
) -> JobResult:
    """Dispatch one claimed job by kind (FREEZE + ACCEPT + DISCARD)."""

    kind = str(job.get("job_kind"))
    if kind == "FREEZE":
        return await run_freeze_job(pool, settings, job)
    if kind == "ACCEPT":
        from .accept_job import run_accept_job, shared_media_boundary

        return await run_accept_job(pool, settings, job, shared_media_boundary())
    if kind == "DISCARD":
        from .discard_job import run_discard_job

        return await run_discard_job(pool, settings, job)
    job_id = UUID(str(job["id"]))
    code = "JOB_KIND_UNSUPPORTED"
    await _mark_terminal(pool, job_id, "FAILED", code)
    return JobResult("FAILED", code)


__all__ = ["JobResult", "run_freeze_job", "run_job"]
