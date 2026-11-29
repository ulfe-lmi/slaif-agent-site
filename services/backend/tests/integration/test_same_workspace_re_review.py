"""084/1: the same-workspace overlapping Heading conflict gate.

One whole-session scenario: two same-site workspaces W and X edit the
same Heading differently at canonical revision A through actual Agent
mutation contexts (distinct capability contexts and operation IDs),
both freeze against A, X publishes B, and W's A approval fails with
the durable SITE_REVISION_CHANGED drift.  A real human re-review of W
then re-freezes W against B through the verified stale-revision
transition (both snapshots retained), and W's B approval reaches the
existing whole-session conflict_policy="error" promotion boundary
(BASE_ROW_CHANGED, CONFLICTED) with zero canonical effect.  The
endpoint gate matrix, the legacy-freeze retry guard, the
concurrent-replay single-live-job property and the guarded downgrade
round out the increment.

The scenario edits, freeze, re-review and accept all run through the
product surfaces (real Control definer entry points for the human
authority, the real Agent mutation executor for the COW edits, the
real review worker claim + run for both job kinds); independent
owner reads observe the exact evidence only.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any
from urllib.parse import quote
from uuid import UUID, uuid4

import asyncpg
import httpx
import pytest
from conftest import AgentSiteDatabase
from pydantic import SecretStr
from slaif_agent_site.agent_api.app import create_app as create_agent_app
from slaif_agent_site.agent_api.config import (
    AgentDatabaseMode,
    AgentDatabaseSettings,
)
from slaif_agent_site.bootstrap.service import (
    BootstrapStateError,
    downgrade,
)
from slaif_agent_site.config import ServiceSettings
from slaif_agent_site.db.connections import owner_connection
from slaif_agent_site.db.migrations import run_migration
from slaif_agent_site.render_api.projection import (
    RenderPageRequest,
    RenderProjectionService,
)
from slaif_agent_site.review_worker.accept_job import MediaBoundary, run_accept_job
from slaif_agent_site.review_worker.freeze_job import run_freeze_job
from sqlalchemy.exc import DBAPIError
from test_freeze_review_snapshot import (
    _AGGON2,
    _control_call,
    _control_http,
    _cow_update,
    _create_workspace,
    _digest_is_valid,
    _freeze_claim_run,
    _mutation_headers,
    _public_conflicts,
    _public_operations,
    _session_cookie,
    _snapshot_heading_texts,
    _worker_call,
    _worker_pool,
    _worker_settings,
)
from test_real_human_accept import (
    _claim_accept,
    _media_settings,
    _seed_site,
)
from test_render_projection_integration import _RenderAdapter


def _values(rows: list[Any]) -> list[tuple[Any, ...]]:
    return [tuple(row) for row in rows]


async def _snapshots(database: AgentSiteDatabase, workspace_id: UUID) -> list[Any]:
    async with owner_connection(
        database.settings.resolved_owner_dsn(), expected_database=database.name
    ) as owner:
        return list(
            await owner.fetch(
                "SELECT * FROM control.review_snapshot"
                " WHERE workspace_id = $1 ORDER BY created_at, id",
                workspace_id,
            )
        )


async def _workspace_state(
    database: AgentSiteDatabase, workspace_id: UUID
) -> tuple[str, UUID | None]:
    async with owner_connection(
        database.settings.resolved_owner_dsn(), expected_database=database.name
    ) as owner:
        row = await owner.fetchrow(
            "SELECT status, review_snapshot_id FROM control.workspace WHERE id = $1",
            workspace_id,
        )
    assert row is not None
    return str(row["status"]), row["review_snapshot_id"]


async def _retention_rows(database: AgentSiteDatabase, snapshot_id: UUID) -> list[Any]:
    async with owner_connection(
        database.settings.resolved_owner_dsn(), expected_database=database.name
    ) as owner:
        return list(
            await owner.fetch(
                "SELECT * FROM control.heading_review_retention WHERE snapshot_id = $1",
                snapshot_id,
            )
        )


async def _heading_row_effects(
    database: AgentSiteDatabase,
    site_id: UUID,
    workspace_id: UUID,
    component_id: UUID,
) -> list[tuple[Any, ...]]:
    async with owner_connection(
        database.settings.resolved_owner_dsn(), expected_database=database.name
    ) as owner:
        rows = await owner.fetch(
            "SELECT * FROM audit.heading_row_effect"
            " WHERE site_id = $1 AND workspace_id = $2"
            " AND component_id = $3 ORDER BY operation_id",
            site_id,
            workspace_id,
            component_id,
        )
    return _values(rows)


def _props_obj(value: Any) -> dict[str, Any]:
    """Canonical props arrive as jsonb or its JSON text form."""
    if isinstance(value, str):
        parsed: dict[str, Any] = json.loads(value)
        return parsed
    return dict(value)


def _facts_list(value: Any) -> list[dict[str, Any]]:
    """Retained Heading facts arrive as jsonb or its JSON text form."""
    if isinstance(value, str):
        parsed: list[dict[str, Any]] = json.loads(value)
        return [dict(fact) for fact in parsed]
    return [dict(fact) for fact in value]


async def _capability_internal_id(database: AgentSiteDatabase, public_id: str) -> UUID:
    """The internal capability row id behind a public capability id."""

    async with owner_connection(
        database.settings.resolved_owner_dsn(), expected_database=database.name
    ) as owner:
        row = await owner.fetchrow(
            "SELECT id FROM control.capability WHERE public_id = $1",
            public_id,
        )
    assert row is not None
    return UUID(str(row["id"]))


async def _revision(database: AgentSiteDatabase, site_id: UUID) -> int:
    async with owner_connection(
        database.settings.resolved_owner_dsn(), expected_database=database.name
    ) as owner:
        return int(
            await owner.fetchval(
                "SELECT canonical_revision FROM control.site WHERE id = $1",
                site_id,
            )
        )


async def _composition_fingerprint(database: AgentSiteDatabase) -> str:
    async with owner_connection(
        database.settings.resolved_owner_dsn(), expected_database=database.name
    ) as owner:
        return str(
            await owner.fetchval(
                "SELECT encode(sha256(convert_to(string_agg("
                " component_type || '|' || props::text || '|'"
                " || row_version::text, '' ORDER BY id),'UTF8')),"
                " 'hex') FROM content.page_composition_base"
            )
        )


async def _publication_counters(database: AgentSiteDatabase) -> tuple[int, int]:
    async with owner_connection(
        database.settings.resolved_owner_dsn(), expected_database=database.name
    ) as owner:
        audit = int(await owner.fetchval("SELECT count(*) FROM audit.promotion"))
        outbox = int(await owner.fetchval("SELECT count(*) FROM control.cache_outbox"))
    return audit, outbox


async def _manifest_digest(database: AgentSiteDatabase, snapshot_id: UUID) -> str:
    rows = await _control_call(
        database,
        "SELECT control.slaif_review_operation_manifest_read($1)",
        snapshot_id,
    )
    document = rows[0][0]
    if isinstance(document, (str, bytes)):
        document = json.loads(
            document.decode() if isinstance(document, bytes) else document
        )
    return str(document["manifest_digest"])


async def _freeze_run(
    database: AgentSiteDatabase,
    *,
    workspace_id: UUID,
    site_id: UUID,
    delegator_id: UUID,
    pool: Any,
    claimant: str,
) -> UUID:
    result, job_id = await _freeze_claim_run(
        database,
        workspace_id=workspace_id,
        site_id=site_id,
        delegator_id=delegator_id,
        pool=pool,
        claimant=claimant,
    )
    assert result.status == "SUCCEEDED", result.error
    return job_id


async def _human_accept_enqueue(
    database: AgentSiteDatabase,
    *,
    workspace_id: UUID,
    site_id: UUID,
    actor: UUID,
    snapshot_id: UUID,
    snapshot_digest: str,
    manifest_digest: str,
) -> list[Any]:
    """The real human Control accept entry (slaif_control login)."""

    return await _control_call(
        database,
        "SELECT * FROM control.slaif_human_agent_workspace_accept($1,$2,$3,$4,$5,$6)",
        workspace_id,
        site_id,
        snapshot_id,
        snapshot_digest,
        manifest_digest,
        actor,
    )


async def _human_re_review(
    database: AgentSiteDatabase,
    *,
    workspace_id: UUID,
    site_id: UUID,
    actor: UUID,
    snapshot_id: UUID,
) -> list[Any]:
    """The real human Control re-review entry (slaif_control login)."""

    return await _control_call(
        database,
        "SELECT * FROM control.slaif_human_agent_workspace_re_review($1,$2,$3,$4)",
        workspace_id,
        site_id,
        snapshot_id,
        actor,
    )


@pytest.mark.asyncio
async def test_same_workspace_overlap_re_review_conflict_lifecycle(
    agent_site_database: AgentSiteDatabase, tmp_path: Path
) -> None:
    """The whole-session overlapping Heading scenario (criteria 1-4)."""

    database = agent_site_database
    media_root = tmp_path / "media"
    ids = await _seed_site(database, media_root=media_root, with_ops=False)
    pool = await _worker_pool(database)
    boundary = MediaBoundary(settings=_media_settings(database, media_root))
    owner_dsn = database.settings.resolved_owner_dsn()
    try:
        site_id: UUID = ids["site_id"]
        delegator_id: UUID = ids["delegator_id"]
        w_ws: UUID = ids["workspace_id"]
        w_cap: UUID = ids["capability_id"]
        heading_id: UUID = ids["heading_id"]

        A = await _revision(database, site_id)
        assert A == 0

        # ---------------- criterion 1: W and X edit the SAME heading
        # differently at A through actual Agent mutation contexts
        # (distinct capabilities -> distinct operation IDs).
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            x_ws, x_cap = await _create_workspace(
                owner, site_id, delegator_id, "084/1 X"
            )
        await _cow_update(
            database,
            workspace_id=w_ws,
            capability_id=w_cap,
            site_id=site_id,
            component_id=heading_id,
            props={"level": 2, "text": "084/1 W edit"},
        )
        await _cow_update(
            database,
            workspace_id=x_ws,
            capability_id=x_cap,
            site_id=site_id,
            component_id=heading_id,
            props={"level": 1, "text": "084/1 X edit"},
        )
        w_ops = await _public_operations(database, w_ws)
        x_ops = await _public_operations(database, x_ws)
        assert len(w_ops) == 1
        assert len(x_ops) == 1
        assert w_ops[0] != x_ops[0]

        # Human freezes both against A (real human definer + worker).
        await _freeze_run(
            database,
            workspace_id=w_ws,
            site_id=site_id,
            delegator_id=delegator_id,
            pool=pool,
            claimant="084-1-freeze-w",
        )
        await _freeze_run(
            database,
            workspace_id=x_ws,
            site_id=site_id,
            delegator_id=delegator_id,
            pool=pool,
            claimant="084-1-freeze-x",
        )
        w_state, w_pointer = await _workspace_state(database, w_ws)
        x_state, x_pointer = await _workspace_state(database, x_ws)
        assert w_state == "REVIEW" and x_state == "REVIEW"
        assert w_pointer is not None and x_pointer is not None
        snap_w = await _snapshots(database, w_ws)
        snap_x = await _snapshots(database, x_ws)
        assert len(snap_w) == 1 and len(snap_x) == 1
        snap_w_id: UUID = UUID(str(snap_w[0]["id"]))
        snap_x_id: UUID = UUID(str(snap_x[0]["id"]))
        assert w_pointer == snap_w_id and x_pointer == snap_x_id
        w_digest = str(snap_w[0]["digest"])
        x_digest = str(snap_x[0]["digest"])
        assert json.loads(snap_w[0]["payload"])["base_site_revision"] == A
        assert json.loads(snap_x[0]["payload"])["base_site_revision"] == A
        assert await _digest_is_valid(database, snap_w_id)
        assert await _digest_is_valid(database, snap_x_id)
        w_texts = await _snapshot_heading_texts(database, snap_w_id)
        x_texts = await _snapshot_heading_texts(database, snap_x_id)
        assert "084/1 W edit" in w_texts
        assert "084/1 X edit" in x_texts
        w_retention = await _retention_rows(database, snap_w_id)
        x_retention = await _retention_rows(database, snap_x_id)
        assert len(w_retention) == 1 and len(x_retention) == 1
        w_retention_facts_digest = str(w_retention[0]["facts_digest"])
        w_payload_before = str(snap_w[0]["payload"])
        w_effects_before = await _heading_row_effects(
            database, site_id, w_ws, heading_id
        )
        assert len(w_effects_before) == 1

        # And the no-matching-failure negative: a fresh workspace that
        # froze but never had a failed accept cannot be re-reviewed
        # (pointer alone proves eligibility, never staleness).
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            fresh_ws, fresh_cap = await _create_workspace(
                owner, site_id, delegator_id, "084/1 fresh"
            )
        await _cow_update(
            database,
            workspace_id=fresh_ws,
            capability_id=fresh_cap,
            site_id=site_id,
            component_id=heading_id,
            props={"level": 3, "text": "084/1 fresh edit"},
        )
        await _freeze_run(
            database,
            workspace_id=fresh_ws,
            site_id=site_id,
            delegator_id=delegator_id,
            pool=pool,
            claimant="084-1-freeze-fresh",
        )
        fresh_pointer = (await _workspace_state(database, fresh_ws))[1]
        assert fresh_pointer is not None
        with pytest.raises(asyncpg.PostgresError) as unverified_exc:
            async with owner_connection(
                owner_dsn, expected_database=database.name
            ) as owner:
                await owner.fetch(
                    "SELECT * FROM control.slaif_workspace_re_review($1,$2)",
                    fresh_ws,
                    fresh_pointer,
                )
        assert "RE_REVIEW_STALE_REVISION_UNVERIFIED" in str(unverified_exc.value)
        assert unverified_exc.value.sqlstate == "P0003"
        with pytest.raises(asyncpg.PostgresError) as unverified_human_exc:
            await _human_re_review(
                database,
                workspace_id=fresh_ws,
                site_id=site_id,
                actor=delegator_id,
                snapshot_id=fresh_pointer,
            )
        assert "RE_REVIEW_STALE_REVISION_UNVERIFIED" in str(unverified_human_exc.value)
        assert unverified_human_exc.value.sqlstate == "P0003"
        assert (await _workspace_state(database, fresh_ws))[0] == "REVIEW"

        # ---------------- criterion 2: approve X (real human entry +
        # real worker); the canonical B reflects ONLY X's edit.
        x_approval_rows = await _human_accept_enqueue(
            database,
            workspace_id=x_ws,
            site_id=site_id,
            actor=delegator_id,
            snapshot_id=snap_x_id,
            snapshot_digest=x_digest,
            manifest_digest=await _manifest_digest(database, snap_x_id),
        )
        assert len(x_approval_rows) == 1
        x_job_id = UUID(str(x_approval_rows[0]["job_id"]))
        x_job = await _claim_accept(database, "084-1-accept-x")
        assert UUID(str(x_job["id"])) == x_job_id
        x_result = await run_accept_job(
            pool, _worker_settings(database), x_job, media=boundary
        )
        assert x_result.status == "SUCCEEDED", x_result.error
        B = await _revision(database, site_id)
        assert B == A + 1
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            canonical = await owner.fetchrow(
                "SELECT props, row_version FROM content.page_composition_base"
                " WHERE id = $1",
                heading_id,
            )
        assert canonical is not None
        assert _props_obj(canonical["props"]) == {"level": 1, "text": "084/1 X edit"}
        assert int(canonical["row_version"]) == 2
        x_state2, _ = await _workspace_state(database, x_ws)
        assert x_state2 == "ACCEPTED"

        # W's pending op now conflicts on the first-touched row.
        w_conflicts = await _public_conflicts(database, w_ws)
        assert len(w_conflicts) == 1
        assert w_conflicts[0]["conflict_kind"] == "BASE_ROW_CHANGED"
        assert w_conflicts[0]["table_name"] == "page_composition"
        assert w_conflicts[0]["primary_key"]["id"] == str(heading_id)

        # Attempt the same real approval path for W's A snapshot: the
        # durable outcome is SITE_REVISION_CHANGED, W is back in
        # read-only review, its edit and original snapshot are intact,
        # and nothing was published from W.
        audit_before_w, outbox_before_w = await _publication_counters(database)
        w_approval_rows = await _human_accept_enqueue(
            database,
            workspace_id=w_ws,
            site_id=site_id,
            actor=delegator_id,
            snapshot_id=snap_w_id,
            snapshot_digest=w_digest,
            manifest_digest=await _manifest_digest(database, snap_w_id),
        )
        assert len(w_approval_rows) == 1
        w_job_id = UUID(str(w_approval_rows[0]["job_id"]))
        w_job = await _claim_accept(database, "084-1-accept-w-stale")
        assert UUID(str(w_job["id"])) == w_job_id
        w_stale_result = await run_accept_job(
            pool, _worker_settings(database), w_job, media=boundary
        )
        assert w_stale_result.status == "FAILED", w_stale_result.error
        assert w_stale_result.error == "SITE_REVISION_CHANGED"
        w_state, w_pointer2 = await _workspace_state(database, w_ws)
        assert w_state == "REVIEW"
        assert w_pointer2 == snap_w_id
        assert await _revision(database, site_id) == B
        audit_after_w, outbox_after_w = await _publication_counters(database)
        assert (audit_after_w, outbox_after_w) == (
            audit_before_w,
            outbox_before_w,
        )
        assert await _public_operations(database, w_ws) == w_ops
        w_snap_still = await _snapshots(database, w_ws)
        assert len(w_snap_still) == 1
        assert str(w_snap_still[0]["payload"]) == w_payload_before
        assert await _digest_is_valid(database, snap_w_id)
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            w_job_row = await owner.fetchrow(
                "SELECT status, error FROM control.review_job WHERE id = $1",
                w_job_id,
            )
        assert w_job_row is not None
        assert str(w_job_row["status"]) == "FAILED"
        assert str(w_job_row["error"]) == "SITE_REVISION_CHANGED"

        # ---------------- criterion 3: the human re-review of W.
        # Negative first: naming a snapshot that is not the trusted
        # current pointer is a typed stale refusal (X's snapshot),
        # propagated typed at the human surface and whitebox-verifiable
        # as the owner on the owner-internal helper.
        with pytest.raises(asyncpg.PostgresError) as stale_exc:
            await _human_re_review(
                database,
                workspace_id=w_ws,
                site_id=site_id,
                actor=delegator_id,
                snapshot_id=snap_x_id,
            )
        assert "REVIEW_REVIEW_SNAPSHOT_STALE" in str(stale_exc.value)
        assert stale_exc.value.sqlstate == "P0003"
        with pytest.raises(asyncpg.PostgresError) as stale_inner_exc:
            async with owner_connection(
                owner_dsn, expected_database=database.name
            ) as owner:
                await owner.fetch(
                    "SELECT * FROM control.slaif_workspace_re_review($1,$2)",
                    w_ws,
                    snap_x_id,
                )
        assert "REVIEW_REVIEW_SNAPSHOT_STALE" in str(stale_inner_exc.value)
        assert stale_inner_exc.value.sqlstate == "P0003"

        # The real re-review of W (verified stale: the durable
        # SITE_REVISION_CHANGED job for the exact snapshot + digests).
        re_review_rows = await _human_re_review(
            database,
            workspace_id=w_ws,
            site_id=site_id,
            actor=delegator_id,
            snapshot_id=snap_w_id,
        )
        assert len(re_review_rows) == 1
        assert str(re_review_rows[0]["status"]) == "FREEZING"
        rr_job_id = UUID(str(re_review_rows[0]["job_id"]))
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            rr_payload = await owner.fetchval(
                "SELECT payload FROM control.review_job WHERE id = $1",
                rr_job_id,
            )
        rr_payload_doc = json.loads(rr_payload)
        assert rr_payload_doc["re_review"] is True
        assert rr_payload_doc["previous_snapshot_id"] == str(snap_w_id)

        # Concurrent repeat while FREEZING: the SAME live job is
        # returned; no second live job is created.  A different
        # snapshot name in this state is still stale.
        repeat_rows = await _human_re_review(
            database,
            workspace_id=w_ws,
            site_id=site_id,
            actor=delegator_id,
            snapshot_id=snap_w_id,
        )
        assert len(repeat_rows) == 1
        assert UUID(str(repeat_rows[0]["job_id"])) == rr_job_id
        with pytest.raises(asyncpg.PostgresError) as stale_rr_exc:
            await _human_re_review(
                database,
                workspace_id=w_ws,
                site_id=site_id,
                actor=delegator_id,
                snapshot_id=snap_x_id,
            )
        assert "REVIEW_REVIEW_SNAPSHOT_STALE" in str(stale_rr_exc.value)
        assert stale_rr_exc.value.sqlstate == "P0003"

        # The legacy freeze retry cannot queue a replacement unbound
        # FREEZE for the re-review in flight (pointer set).
        with pytest.raises(asyncpg.PostgresError) as legacy_human_exc:
            await _control_call(
                database,
                "SELECT * FROM control.slaif_human_agent_workspace_freeze($1,$2,$3)",
                w_ws,
                site_id,
                delegator_id,
            )
        assert "WORKSPACE_NOT_ACTIVE" in str(legacy_human_exc.value)
        assert legacy_human_exc.value.sqlstate == "P0002"
        with pytest.raises(asyncpg.PostgresError) as legacy_exc:
            await _control_call(
                database,
                "SELECT * FROM control.slaif_workspace_freeze($1)",
                w_ws,
            )
        assert "WORKSPACE_NOT_ACTIVE" in str(legacy_exc.value)
        assert legacy_exc.value.sqlstate == "P0002"

        # Roll the finalization back for real: a broken base node
        # refuses the whole locked freeze (labeled fixture
        # corruption, removed before the retry).
        evil_node = uuid4()
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            await owner.execute(
                "INSERT INTO content.page_composition_base (id, site_id,"
                " page_id, component_type, schema_version, parent_id,"
                " slot_key, order_key, props) VALUES ($1,$2,$3,"
                " 'EvilComponent','1',NULL,'default',5,'{}'::jsonb)",
                evil_node,
                site_id,
                ids["page_id"],
            )
        rr_freeze_rows = await _worker_call(
            database,
            "SELECT * FROM control.slaif_review_job_claim($1, $2)",
            "084-1-rr-worker",
            ["FREEZE", "ACCEPT"],
        )
        assert len(rr_freeze_rows) == 1
        assert UUID(str(rr_freeze_rows[0]["id"])) == rr_job_id
        rr_failed = await run_freeze_job(
            pool, _worker_settings(database), dict(rr_freeze_rows[0])
        )
        assert rr_failed.status == "FAILED", rr_failed.error
        assert rr_failed.error == "SNAPSHOT_VALIDATION_FAILED"
        # Atomic rollback: no new snapshot, pointer unchanged, no
        # REVIEW state; the job is terminal FAILED.
        w_state, w_pointer3 = await _workspace_state(database, w_ws)
        assert w_state == "FREEZING"
        assert w_pointer3 == snap_w_id
        assert len(await _snapshots(database, w_ws)) == 1
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            await owner.execute(
                "DELETE FROM content.page_composition_base WHERE id = $1",
                evil_node,
            )

        # Operational retry: the same re-review request (same
        # snapshot) accepts exactly one new job after the rollback.
        retry_rows = await _human_re_review(
            database,
            workspace_id=w_ws,
            site_id=site_id,
            actor=delegator_id,
            snapshot_id=snap_w_id,
        )
        assert len(retry_rows) == 1
        retry_job_id = UUID(str(retry_rows[0]["job_id"]))
        assert retry_job_id != rr_job_id
        rr_retry_rows = await _worker_call(
            database,
            "SELECT * FROM control.slaif_review_job_claim($1, $2)",
            "084-1-rr-worker-retry",
            ["FREEZE", "ACCEPT"],
        )
        assert len(rr_retry_rows) == 1
        assert UUID(str(rr_retry_rows[0]["id"])) == retry_job_id
        rr_retry_result = await run_freeze_job(
            pool, _worker_settings(database), dict(rr_retry_rows[0])
        )
        assert rr_retry_result.status == "SUCCEEDED", rr_retry_result.error

        # The new snapshot: pointer advanced atomically, coherent
        # base B, W's edit retained; the A snapshot, payload, digest
        # and per-snapshot companion evidence are byte-for-byte
        # retained.
        w_state, w_pointer4 = await _workspace_state(database, w_ws)
        assert w_state == "REVIEW"
        assert w_pointer4 is not None
        snap_w_rows = await _snapshots(database, w_ws)
        assert len(snap_w_rows) == 2
        snap_w2_id: UUID = w_pointer4
        assert snap_w2_id != snap_w_id
        snap_w2 = next(s for s in snap_w_rows if s["id"] == snap_w2_id)
        snap_w0 = next(s for s in snap_w_rows if s["id"] == snap_w_id)
        assert str(snap_w0["payload"]) == w_payload_before
        assert str(snap_w0["digest"]) == w_digest
        assert await _digest_is_valid(database, snap_w2_id)
        assert json.loads(snap_w2["payload"])["base_site_revision"] == B
        w2_texts = await _snapshot_heading_texts(database, snap_w2_id)
        assert "084/1 W edit" in w2_texts
        # The freeze reads the composition under the workspace
        # session: W's overlay row replaces the canonical B row for
        # that component (X's published edit stays canonical but is
        # covered here).  The new snapshot shows exactly W's pending
        # props for the shared Heading.
        w2_compositions = json.loads(snap_w2["payload"])["page_compositions"]
        w2_heading_rows = [
            row for row in w2_compositions if row["id"] == str(heading_id)
        ]
        assert len(w2_heading_rows) == 1
        assert _props_obj(w2_heading_rows[0]["props"]) == {
            "level": 2,
            "text": "084/1 W edit",
        }
        w2_retention = await _retention_rows(database, snap_w2_id)
        assert len(w2_retention) == 1
        w0_retention_after = await _retention_rows(database, snap_w_id)
        assert len(w0_retention_after) == 1
        assert str(w0_retention_after[0]["facts_digest"]) == (w_retention_facts_digest)
        # The first-touch row effects persist for W's operation.
        w_effects_now = await _heading_row_effects(database, site_id, w_ws, heading_id)
        assert w_effects_now == w_effects_before
        # Capabilities stay revoked; the workspace stays closed.
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            live_caps = await owner.fetchval(
                "SELECT count(*) FROM control.capability"
                " WHERE workspace_id = $1 AND revoked_at IS NULL",
                w_ws,
            )
        assert live_caps == 0

        # The regular human review read follows the trusted current
        # pointer (the 082 read-model revision).
        review_rows = await _control_call(
            database,
            "SELECT * FROM control.slaif_review_read_model($1,$2,$3)",
            w_ws,
            site_id,
            delegator_id,
        )
        review_doc = json.loads(review_rows[0][0])
        assert review_doc["snapshot"]["id"] == str(snap_w2_id)
        assert int(review_doc["snapshot"]["base_site_revision"]) == B
        assert review_doc["drift"]["equal"] is True
        # The unqualified heading-effects read follows the pointer;
        # the exact prior snapshot still renders with its ORIGINAL
        # retention evidence (081 exact-snapshot read, unchanged).
        effects_now = json.loads(
            (
                await _control_call(
                    database,
                    "SELECT * FROM control.slaif_review_heading_effects_read"
                    "($1,$2,$3,$4)",
                    w_ws,
                    site_id,
                    None,
                    delegator_id,
                )
            )[0][0]
        )
        assert effects_now["status"] == "captured"
        assert effects_now["snapshot_id"] == str(snap_w2_id)
        effects_old = json.loads(
            (
                await _control_call(
                    database,
                    "SELECT * FROM control.slaif_review_heading_effects_read"
                    "($1,$2,$3,$4)",
                    w_ws,
                    site_id,
                    snap_w_id,
                    delegator_id,
                )
            )[0][0]
        )
        assert effects_old["status"] == "captured"
        assert effects_old["snapshot_id"] == str(snap_w_id)
        # Both snapshots reviewed the SAME operation, so both retain
        # the same recorded facts (per-snapshot rows, same evidence).
        assert effects_old["facts"] == effects_now["facts"]
        # A missing pointer fails closed (uniform gate): a workspace
        # with no snapshot never renders a review document.
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            bare_ws = await owner.fetchval(
                "INSERT INTO control.workspace (site_id, created_by,"
                " delegator_id, title, delegation_preset,"
                " effective_scopes, version_facts, status, expires_at)"
                " VALUES ($1,$2,$2,'084/1 bare','L4','[\"page:read\"]'::jsonb,"
                ' \'{"catalog":"catalog-v1",'
                ' "composition_schema":"site-composition/v1",'
                ' "content_model":"content-model/v1",'
                ' "design_system":"design-system/v1",'
                ' "puck":"0.20.2","renderer":"renderer-v1"}\'::jsonb,'
                " 'REVIEW', now()+interval '1 hour') RETURNING id",
                site_id,
                delegator_id,
            )
        with pytest.raises(asyncpg.PostgresError) as closed_exc:
            await _control_call(
                database,
                "SELECT * FROM control.slaif_review_read_model($1,$2,$3)",
                bare_ws,
                site_id,
                delegator_id,
            )
        assert "REVIEW_READ_UNAVAILABLE" in str(closed_exc.value)

        # ---------------- criterion 4: old identity refused WITHOUT a
        # new approval job; the B snapshot approval reaches the
        # existing conflict_policy="error" boundary.
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            job_count_before = int(
                await owner.fetchval(
                    "SELECT count(*) FROM control.review_job"
                    " WHERE workspace_id = $1 AND job_kind = 'ACCEPT'",
                    w_ws,
                )
            )
        old_rows = await _human_accept_enqueue(
            database,
            workspace_id=w_ws,
            site_id=site_id,
            actor=delegator_id,
            snapshot_id=snap_w_id,
            snapshot_digest=w_digest,
            manifest_digest=await _manifest_digest(database, snap_w_id),
        )
        assert old_rows == []  # uniform silent refusal (HTTP 404)
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            job_count_after_old = int(
                await owner.fetchval(
                    "SELECT count(*) FROM control.review_job"
                    " WHERE workspace_id = $1 AND job_kind = 'ACCEPT'",
                    w_ws,
                )
            )
        assert job_count_after_old == job_count_before

        audit_before_c, outbox_before_c = await _publication_counters(database)
        fingerprint_b = await _composition_fingerprint(database)
        w2_rows = await _human_accept_enqueue(
            database,
            workspace_id=w_ws,
            site_id=site_id,
            actor=delegator_id,
            snapshot_id=snap_w2_id,
            snapshot_digest=str(snap_w2["digest"]),
            manifest_digest=await _manifest_digest(database, snap_w2_id),
        )
        assert len(w2_rows) == 1
        w2_job_id = UUID(str(w2_rows[0]["job_id"]))
        w2_job = await _claim_accept(database, "084-1-accept-w-b")
        assert UUID(str(w2_job["id"])) == w2_job_id
        w2_result = await run_accept_job(
            pool, _worker_settings(database), w2_job, media=boundary
        )
        assert w2_result.status == "FAILED", w2_result.error
        assert w2_result.error == "BASE_ROW_CHANGED"
        w_state, w_pointer5 = await _workspace_state(database, w_ws)
        assert w_state == "CONFLICTED"
        assert w_pointer5 == snap_w2_id
        # Zero canonical mutation from W; the B row is exact.
        assert await _composition_fingerprint(database) == fingerprint_b
        assert await _revision(database, site_id) == B
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            canonical2 = await owner.fetchrow(
                "SELECT props, row_version FROM content.page_composition_base"
                " WHERE id = $1",
                heading_id,
            )
        assert canonical2 is not None
        assert _props_obj(canonical2["props"]) == {"level": 1, "text": "084/1 X edit"}
        assert int(canonical2["row_version"]) == 2
        audit_after_c, outbox_after_c = await _publication_counters(database)
        assert (audit_after_c, outbox_after_c) == (
            audit_before_c,
            outbox_before_c,
        )
        # Pending operations + first-touch evidence survive exactly.
        assert await _public_operations(database, w_ws) == w_ops
        w_conflicts_end = await _public_conflicts(database, w_ws)
        assert w_conflicts_end == w_conflicts
        # Both snapshot records + retained facts persist for W.
        assert len(await _snapshots(database, w_ws)) == 2
        assert await _digest_is_valid(database, snap_w_id)
        assert await _digest_is_valid(database, snap_w2_id)
        assert len(await _retention_rows(database, snap_w_id)) == 1
        assert len(await _retention_rows(database, snap_w2_id)) == 1
    finally:
        await boundary.stop()
        await pool.close()


@pytest.mark.asyncio
async def test_re_review_endpoint_http_gates_and_stale_matrix(
    agent_site_database: AgentSiteDatabase,
) -> None:
    """Criterion 5 gates: auth, CSRF, body, roles, site, states."""

    database = agent_site_database
    seeded = await _seed_site(database, media_root=None, with_ops=False)
    adapter, client = await _control_http(database)
    pool = await _worker_pool(database)
    try:
        site_id = seeded["site_id"]
        workspace_id = seeded["workspace_id"]
        delegator_id = seeded["delegator_id"]
        cookie, csrf = await _session_cookie(adapter, delegator_id)
        base = f"/api/control/v1/sites/{site_id}/workspaces/{workspace_id}/re-review/"
        happy = _mutation_headers(cookie, csrf)
        body = {"snapshot_id": str(uuid4())}

        # Unauthenticated and invalid-session attempts are uniform 401.
        for headers in ({}, {"cookie": "slaif_session=invalid"}):
            response = await client.post(base, headers=headers, json=body)
            assert response.status_code == 401

        # State-changing route without/with wrong CSRF: 403.
        response = await client.post(base, headers={"cookie": cookie}, json=body)
        assert response.status_code == 403
        response = await client.post(
            base,
            headers={"cookie": f"{cookie}; slaif_csrf=wrong", "x-csrf-token": "wrong"},
            json=body,
        )
        assert response.status_code == 403

        # Strict body: the exact one field, nothing else (422 shapes).
        response = await client.post(
            base, headers=happy, json={"snapshot_id": "not-a-uuid"}
        )
        assert response.status_code == 422
        response = await client.post(base, headers=happy, json={"snapshot_id": None})
        assert response.status_code == 422
        response = await client.post(base, headers=happy, json={**body, "extra": 1})
        assert response.status_code == 422

        # Unknown (well-formed) ids are 404; malformed path ids are 422.
        response = await client.post(
            f"/api/control/v1/sites/{site_id}/workspaces/{uuid4()}/re-review/",
            headers=happy,
            json=body,
        )
        assert response.status_code == 404
        response = await client.post(
            f"/api/control/v1/sites/{site_id}/workspaces/not-a-uuid/re-review/",
            headers=happy,
            json=body,
        )
        assert response.status_code == 422

        # A member without workspace:freeze and a non-member are denied
        # with the same uniform 404 shape (no oracle).
        async with owner_connection(
            database.settings.resolved_owner_dsn(),
            expected_database=database.name,
        ) as owner:
            editor_id = await owner.fetchval(
                "INSERT INTO control.user_account (id, identity_kind, "
                "local_username, local_username_normalized, password_hash, "
                "display_name, status) VALUES (gen_random_uuid(), 'LOCAL', "
                "'ReReview.Integration.Editor', 'rereview.integration.editor', "
                "$1, 'ReReview Editor', 'ACTIVE') RETURNING id",
                _AGGON2,
            )
            nonmember_id = await owner.fetchval(
                "INSERT INTO control.user_account (id, identity_kind, "
                "local_username, local_username_normalized, password_hash, "
                "display_name, status) VALUES (gen_random_uuid(), 'LOCAL', "
                "'ReReview.Integration.Nonmember', "
                "'rereview.integration.nonmember', $1, 'ReReview Nonmember', "
                "'ACTIVE') RETURNING id",
                _AGGON2,
            )
            await owner.execute(
                "INSERT INTO control.site_membership (site_id,user_account_id,"
                " role_key,delegation_ceiling) VALUES ($1,$2,'SITE_EDITOR',2)",
                site_id,
                editor_id,
            )
            other_site_id = await owner.fetchval(
                "INSERT INTO control.site (site_key, display_name, "
                "default_locale, component_catalog_version) VALUES "
                "('rereview-other', 'ReReview Other', 'en-US', 'catalog-v1') "
                "RETURNING id"
            )
            await owner.execute(
                "INSERT INTO control.site_membership (site_id,user_account_id,"
                " role_key,delegation_ceiling) VALUES ($1,$2,'SITE_OWNER',4)",
                other_site_id,
                delegator_id,
            )
        editor_cookie, editor_csrf = await _session_cookie(adapter, editor_id)
        editor_denial = await client.post(
            base, headers=_mutation_headers(editor_cookie, editor_csrf), json=body
        )
        assert editor_denial.status_code == 404
        nonmember_cookie, nonmember_csrf = await _session_cookie(adapter, nonmember_id)
        nonmember_denial = await client.post(
            base,
            headers=_mutation_headers(nonmember_cookie, nonmember_csrf),
            json=body,
        )
        assert nonmember_denial.status_code == 404
        editor_shape = editor_denial.json()
        nonmember_shape = nonmember_denial.json()
        editor_shape["error"].pop("request_id")
        nonmember_shape["error"].pop("request_id")
        assert editor_shape == nonmember_shape

        # Exact site binding: the workspace under another path site is
        # 404 even for its owner (fail-closed, no cross-site
        # substitution).
        response = await client.post(
            f"/api/control/v1/sites/{other_site_id}/workspaces/"
            f"{workspace_id}/re-review/",
            headers=happy,
            json=body,
        )
        assert response.status_code == 404

        # An ACTIVE (never-frozen) workspace has no current trusted
        # snapshot: any named snapshot is stale (typed 409).
        response = await client.post(base, headers=happy, json=body)
        assert response.status_code == 409
        with pytest.raises(asyncpg.PostgresError) as active_exc:
            async with owner_connection(
                database.settings.resolved_owner_dsn(),
                expected_database=database.name,
            ) as owner:
                await owner.fetch(
                    "SELECT * FROM control.slaif_workspace_re_review($1,$2)",
                    workspace_id,
                    body["snapshot_id"],
                )
        assert "REVIEW_REVIEW_SNAPSHOT_STALE" in str(active_exc.value)

        # NULL snapshot input is a typed refusal before any state read
        # or row lock: a legacy null-pointer (pre-snapshot) FREEZING
        # workspace must never be selectable for re-review.
        with pytest.raises(asyncpg.PostgresError) as null_exc:
            async with owner_connection(
                database.settings.resolved_owner_dsn(),
                expected_database=database.name,
            ) as owner:
                await owner.fetch(
                    "SELECT * FROM control.slaif_workspace_re_review($1, NULL)",
                    workspace_id,
                )
        assert null_exc.value.sqlstate == "P0002"
        assert "RE_REVIEW_SNAPSHOT_NULL" in str(null_exc.value)

        # A frozen-but-never-stale workspace (no failed SITE_
        # REVISION_CHANGED accept) refuses the unverified transition.
        result, _job_id = await _freeze_claim_run(
            database,
            workspace_id=workspace_id,
            site_id=site_id,
            delegator_id=delegator_id,
            pool=pool,
            claimant="084-1-gates-freeze",
        )
        assert result.status == "SUCCEEDED", result.error
        state, pointer = await _workspace_state(database, workspace_id)
        assert state == "REVIEW"
        assert pointer is not None
        response = await client.post(
            base, headers=happy, json={"snapshot_id": str(pointer)}
        )
        assert response.status_code == 409
        with pytest.raises(asyncpg.PostgresError) as unverified_exc:
            async with owner_connection(
                database.settings.resolved_owner_dsn(),
                expected_database=database.name,
            ) as owner:
                await owner.fetch(
                    "SELECT * FROM control.slaif_workspace_re_review($1,$2)",
                    workspace_id,
                    str(pointer),
                )
        assert "RE_REVIEW_STALE_REVISION_UNVERIFIED" in str(unverified_exc.value)
        assert unverified_exc.value.sqlstate == "P0003"
        # Nothing transitioned.
        assert (await _workspace_state(database, workspace_id)) == (
            "REVIEW",
            pointer,
        )
        # A different named snapshot is stale, not unverified.
        with pytest.raises(asyncpg.PostgresError) as other_exc:
            async with owner_connection(
                database.settings.resolved_owner_dsn(),
                expected_database=database.name,
            ) as owner:
                await owner.fetch(
                    "SELECT * FROM control.slaif_workspace_re_review($1,$2)",
                    workspace_id,
                    str(uuid4()),
                )
        assert "REVIEW_REVIEW_SNAPSHOT_STALE" in str(other_exc.value)
    finally:
        await pool.close()
        await client.aclose()
        await adapter.stop()


async def _reach_retained_two_snapshots(
    database: AgentSiteDatabase,
    *,
    media_root: Path,
    pool: Any,
    boundary: MediaBoundary,
) -> dict[str, Any]:
    """W and X edit one heading at A; X publishes B; W's A approval
    fails SITE_REVISION_CHANGED; W re-reviews to B.  Returns the W
    identity with two retained snapshots.  Raises with the workspace
    left FREEZING (re-review in flight) when ``leave_freezing`` is
    True (the worker run is the caller's)."""

    ids = await _seed_site(database, media_root=media_root, with_ops=False)
    owner_dsn = database.settings.resolved_owner_dsn()
    site_id = ids["site_id"]
    delegator_id = ids["delegator_id"]
    w_ws = ids["workspace_id"]
    heading_id = ids["heading_id"]
    async with owner_connection(owner_dsn, expected_database=database.name) as owner:
        x_ws, x_cap = await _create_workspace(
            owner, site_id, delegator_id, "084/1 X-dg"
        )
    await _cow_update(
        database,
        workspace_id=w_ws,
        capability_id=ids["capability_id"],
        site_id=site_id,
        component_id=heading_id,
        props={"level": 2, "text": "084/1-dg W edit"},
    )
    await _cow_update(
        database,
        workspace_id=x_ws,
        capability_id=x_cap,
        site_id=site_id,
        component_id=heading_id,
        props={"level": 1, "text": "084/1-dg X edit"},
    )
    await _freeze_run(
        database,
        workspace_id=w_ws,
        site_id=site_id,
        delegator_id=delegator_id,
        pool=pool,
        claimant="084-1-dg-freeze-w",
    )
    await _freeze_run(
        database,
        workspace_id=x_ws,
        site_id=site_id,
        delegator_id=delegator_id,
        pool=pool,
        claimant="084-1-dg-freeze-x",
    )
    w_pointer = (await _workspace_state(database, w_ws))[1]
    x_pointer = (await _workspace_state(database, x_ws))[1]
    assert w_pointer is not None and x_pointer is not None
    async with owner_connection(owner_dsn, expected_database=database.name) as owner:
        w_digest = str(
            await owner.fetchval(
                "SELECT digest FROM control.review_snapshot WHERE id = $1",
                w_pointer,
            )
        )
        x_digest = str(
            await owner.fetchval(
                "SELECT digest FROM control.review_snapshot WHERE id = $1",
                x_pointer,
            )
        )
    x_rows = await _human_accept_enqueue(
        database,
        workspace_id=x_ws,
        site_id=site_id,
        actor=delegator_id,
        snapshot_id=x_pointer,
        snapshot_digest=x_digest,
        manifest_digest=await _manifest_digest(database, x_pointer),
    )
    assert len(x_rows) == 1
    x_job = await _claim_accept(database, "084-1-dg-accept-x")
    x_result = await run_accept_job(
        pool, _worker_settings(database), x_job, media=boundary
    )
    assert x_result.status == "SUCCEEDED", x_result.error
    w_rows = await _human_accept_enqueue(
        database,
        workspace_id=w_ws,
        site_id=site_id,
        actor=delegator_id,
        snapshot_id=w_pointer,
        snapshot_digest=w_digest,
        manifest_digest=await _manifest_digest(database, w_pointer),
    )
    assert len(w_rows) == 1
    w_job = await _claim_accept(database, "084-1-dg-accept-w")
    w_result = await run_accept_job(
        pool, _worker_settings(database), w_job, media=boundary
    )
    assert w_result.status == "FAILED", w_result.error
    assert w_result.error == "SITE_REVISION_CHANGED"
    rr_rows = await _human_re_review(
        database,
        workspace_id=w_ws,
        site_id=site_id,
        actor=delegator_id,
        snapshot_id=w_pointer,
    )
    assert len(rr_rows) == 1
    rr_job_id = UUID(str(rr_rows[0]["job_id"]))
    return {
        "ids": ids,
        "x_ws": x_ws,
        "w_ws": w_ws,
        "snap_w_id": w_pointer,
        "rr_job_id": rr_job_id,
    }


async def _run_claimed_freeze(
    database: AgentSiteDatabase,
    *,
    pool: Any,
    claimant: str,
    expected_job_id: UUID,
) -> Any:
    rows = await _worker_call(
        database,
        "SELECT * FROM control.slaif_review_job_claim($1, $2)",
        claimant,
        ["FREEZE", "ACCEPT"],
    )
    assert len(rows) == 1
    assert UUID(str(rows[0]["id"])) == expected_job_id
    return await run_freeze_job(pool, _worker_settings(database), dict(rows[0]))


@pytest.mark.asyncio
async def test_re_review_downgrade_refuses_multi_snapshot_atomic(
    agent_site_database: AgentSiteDatabase, tmp_path: Path
) -> None:
    """The guarded downgrade: atomic refusal, state left exactly as
    found, for both the in-flight and the retained-multi-snapshot
    shapes (direct Alembic; the operator path refuses no later).
    Test-only setup: the real freezes' provably-empty 084 companion
    rows are asserted and removed before each attempt so the
    historical 082 -> 081 path is the one exercised; the real review
    snapshots and operation manifests are preserved."""

    database = agent_site_database
    media_root = tmp_path / "media"
    pool = await _worker_pool(database)
    boundary = MediaBoundary(settings=_media_settings(database, media_root))
    owner_dsn = database.settings.resolved_owner_dsn()
    try:
        facts = await _reach_retained_two_snapshots(
            database,
            media_root=media_root,
            pool=pool,
            boundary=boundary,
        )
        w_ws = facts["w_ws"]
        assert (await _workspace_state(database, w_ws))[0] == "FREEZING"

        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            before = await owner.fetchrow(
                "SELECT version_num FROM control.alembic_version"
            )
            assert str(before["version_num"]) == "084_001"
            snapshot_bytes = await owner.fetch(
                "SELECT id, digest, payload FROM control.review_snapshot"
                " WHERE workspace_id = $1 ORDER BY id",
                w_ws,
            )
        assert len(snapshot_bytes) == 1  # in-flight: only the A snapshot

        # Test-only arrangement of the historical fixture shape: the
        # 082 downgrade under test predates 084_001's retention
        # capture, and that downgrade guard refuses on ANY retained
        # row.  The real freezes above captured exactly the two
        # companion rows for these snapshots with no covered
        # collection projection operation, so assert their exact
        # captured-empty shape, then remove ONLY those provably
        # empty companion rows.  The real review snapshots and
        # operation manifests are preserved untouched, and the
        # production retention guard is unchanged.
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            companions = await owner.fetch(
                "SELECT r.snapshot_id, r.site_id, r.workspace_id,"
                " r.schema_version, r.fact_count, r.facts"
                " FROM control.collection_projection_review_retention"
                " AS r JOIN control.review_snapshot AS s"
                " ON s.id = r.snapshot_id"
                " WHERE s.workspace_id = ANY($1::uuid[])"
                " ORDER BY r.snapshot_id",
                [w_ws, facts["x_ws"]],
            )
        assert len(companions) == 2
        for companion in companions:
            assert companion["schema_version"] == (
                "retained-collection-projection-inputs/v1"
            )
            assert companion["site_id"] == facts["ids"]["site_id"]
            assert companion["fact_count"] == 0
            assert _facts_list(companion["facts"]) == []
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            deleted = await owner.execute(
                "DELETE FROM control.collection_projection_review_retention"
                " WHERE snapshot_id = ANY($1::uuid[])"
                "   AND fact_count = 0 AND facts = '[]'::jsonb",
                [companion["snapshot_id"] for companion in companions],
            )
        assert deleted == "DELETE 2"

        # In-flight re-review (FREEZING with a current pointer):
        # refused before any effect.
        with pytest.raises(DBAPIError) as in_flight_exc:
            await run_migration(
                database.settings.resolved_owner_dsn(),
                expected_database=database.name,
                operation="downgrade",
                revision="081_001",
            )
        assert "RE_REVIEW_DOWNGRADE_IN_FLIGHT" in str(in_flight_exc.value.orig)
        assert getattr(in_flight_exc.value.orig, "sqlstate", None) == "P0002"

        # Complete the re-review (two retained snapshots for W).
        result = await _run_claimed_freeze(
            database,
            pool=pool,
            claimant="084-1-dg-rr-worker",
            expected_job_id=facts["rr_job_id"],
        )
        assert result.status == "SUCCEEDED", result.error
        assert (await _workspace_state(database, w_ws))[0] == "REVIEW"
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            retained_bytes = await owner.fetch(
                "SELECT id, digest, payload FROM control.review_snapshot"
                " WHERE workspace_id = $1 ORDER BY id",
                w_ws,
            )
        assert len(retained_bytes) == 2

        # The completed re-review freeze captured one more
        # provably-empty companion row for the new W snapshot;
        # arrange the historical shape again before the next attempt
        # (same test-only setup; real snapshot and manifest kept).
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            late_companions = await owner.fetch(
                "SELECT r.snapshot_id, r.schema_version, r.fact_count,"
                " r.facts FROM control.collection_projection_review_retention"
                " AS r JOIN control.review_snapshot AS s"
                " ON s.id = r.snapshot_id"
                " WHERE s.workspace_id = $1 ORDER BY r.snapshot_id",
                w_ws,
            )
        assert len(late_companions) == 1
        assert late_companions[0]["schema_version"] == (
            "retained-collection-projection-inputs/v1"
        )
        assert late_companions[0]["fact_count"] == 0
        assert _facts_list(late_companions[0]["facts"]) == []
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            deleted = await owner.execute(
                "DELETE FROM control.collection_projection_review_retention"
                " WHERE snapshot_id = $1"
                "   AND fact_count = 0 AND facts = '[]'::jsonb",
                late_companions[0]["snapshot_id"],
            )
        assert deleted == "DELETE 1"

        # Retained multi-snapshot: refused before any effect, at the
        # same step, with the state left exactly as found.
        with pytest.raises(DBAPIError) as multi_exc:
            await run_migration(
                database.settings.resolved_owner_dsn(),
                expected_database=database.name,
                operation="downgrade",
                revision="081_001",
            )
        underlying = multi_exc.value.orig
        assert "RE_REVIEW_DOWNGRADE_RETAINED_MULTI_SNAPSHOT" in str(underlying)
        assert getattr(underlying, "sqlstate", None) == "P0002"

        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            after = await owner.fetchrow(
                "SELECT version_num FROM control.alembic_version"
            )
            assert str(after["version_num"]) == "084_001"
            snapshot_bytes_after = await owner.fetch(
                "SELECT id, digest, payload FROM control.review_snapshot"
                " WHERE workspace_id = $1 ORDER BY id",
                w_ws,
            )
            assert snapshot_bytes_after == retained_bytes
            assert await owner.fetchval(
                "SELECT to_regprocedure('control.slaif_workspace_re_review"
                "(uuid,uuid)') IS NOT NULL"
            )
            assert await owner.fetchval(
                "SELECT to_regprocedure("
                "'control.slaif_human_agent_workspace_re_review"
                "(uuid,uuid,uuid,uuid)') IS NOT NULL"
            )
            read_model_src = await owner.fetchval(
                "SELECT pg_get_functiondef(p.oid) FROM pg_proc AS p"
                " JOIN pg_namespace AS n ON n.oid = p.pronamespace"
                " WHERE n.nspname = 'control' AND p.proname ="
                " 'slaif_review_read_model'"
            )
        assert "id = ws.review_snapshot_id" in str(read_model_src)

        # The operator path refuses no later than the direct path
        # (its preflight or the wrapped migration refusal), and the
        # state is left exactly as found either way.
        with pytest.raises(BootstrapStateError):
            await downgrade(database.settings)
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            after_op = await owner.fetchrow(
                "SELECT version_num FROM control.alembic_version"
            )
            assert str(after_op["version_num"]) == "084_001"
    finally:
        await boundary.stop()
        await pool.close()


@pytest.mark.asyncio
async def test_re_review_downgrade_safe_rollback_single_snapshot(
    agent_site_database: AgentSiteDatabase,
) -> None:
    """The compatible rollback: single-snapshot state restores the
    exact 071/070 bodies (function-only), and the 081 ratchet remains
    the next line of defense.  Test-only setup: the real freeze's
    provably-empty 084 companion row is asserted and removed first
    so the historical 082 -> 081 path is the one exercised; the real
    review snapshot and operation manifest are preserved."""

    database = agent_site_database
    ids = await _seed_site(database, media_root=None, with_ops=False)
    pool = await _worker_pool(database)
    owner_dsn = database.settings.resolved_owner_dsn()
    try:
        site_id = ids["site_id"]
        workspace_id = ids["workspace_id"]
        await _cow_update(
            database,
            workspace_id=workspace_id,
            capability_id=ids["capability_id"],
            site_id=site_id,
            component_id=ids["heading_id"],
            props={"level": 2, "text": "084/1-dg safe"},
        )
        await _freeze_run(
            database,
            workspace_id=workspace_id,
            site_id=site_id,
            delegator_id=ids["delegator_id"],
            pool=pool,
            claimant="084-1-dg-safe-freeze",
        )
        pointer = (await _workspace_state(database, workspace_id))[1]
        assert pointer is not None
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            snapshot_bytes = await owner.fetch(
                "SELECT id, digest, payload FROM control.review_snapshot"
                " WHERE workspace_id = $1 ORDER BY id",
                workspace_id,
            )
            assert len(snapshot_bytes) == 1

        # Test-only arrangement of the historical fixture shape: the
        # 082 downgrade under test predates 084_001's retention
        # capture, and that downgrade guard refuses on ANY retained
        # row.  The real freeze above captured exactly the one
        # companion row for this snapshot with no covered collection
        # projection operation, so assert its exact captured-empty
        # shape, then remove ONLY that provably-empty companion row.
        # The real review snapshot and operation manifest are
        # preserved untouched, and the production retention guard is
        # unchanged.
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            companions = await owner.fetch(
                "SELECT r.snapshot_id, r.site_id, r.workspace_id,"
                " r.schema_version, r.fact_count, r.facts"
                " FROM control.collection_projection_review_retention"
                " AS r JOIN control.review_snapshot AS s"
                " ON s.id = r.snapshot_id"
                " WHERE s.workspace_id = $1 ORDER BY r.snapshot_id",
                workspace_id,
            )
        assert len(companions) == 1
        companion = companions[0]
        assert companion["schema_version"] == (
            "retained-collection-projection-inputs/v1"
        )
        assert companion["site_id"] == site_id
        assert companion["workspace_id"] == workspace_id
        assert companion["snapshot_id"] == pointer
        assert companion["fact_count"] == 0
        assert _facts_list(companion["facts"]) == []
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            deleted = await owner.execute(
                "DELETE FROM control.collection_projection_review_retention"
                " WHERE snapshot_id = $1"
                "   AND fact_count = 0 AND facts = '[]'::jsonb",
                companion["snapshot_id"],
            )
        assert deleted == "DELETE 1"

        # The compatible downgrade runs 084/083 over their empty
        # artifacts and 082 -> 081 restores the 071/070 bodies
        # (function-only).
        await run_migration(
            database.settings.resolved_owner_dsn(),
            expected_database=database.name,
            operation="downgrade",
            revision="081_001",
        )
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            after = await owner.fetchrow(
                "SELECT version_num FROM control.alembic_version"
            )
            assert str(after["version_num"]) == "081_001"
            snapshot_bytes_after = await owner.fetch(
                "SELECT id, digest, payload FROM control.review_snapshot"
                " WHERE workspace_id = $1 ORDER BY id",
                workspace_id,
            )
            assert snapshot_bytes_after == snapshot_bytes
            assert not await owner.fetchval(
                "SELECT to_regprocedure('control.slaif_workspace_re_review"
                "(uuid,uuid)') IS NOT NULL"
            )
            assert not await owner.fetchval(
                "SELECT to_regprocedure("
                "'control.slaif_human_agent_workspace_re_review"
                "(uuid,uuid,uuid,uuid)') IS NOT NULL"
            )
            read_model_src = str(
                await owner.fetchval(
                    "SELECT pg_get_functiondef(p.oid) FROM pg_proc AS p"
                    " JOIN pg_namespace AS n ON n.oid = p.pronamespace"
                    " WHERE n.nspname = 'control' AND p.proname ="
                    " 'slaif_review_read_model'"
                )
            )
            freeze_src = str(
                await owner.fetchval(
                    "SELECT pg_get_functiondef(p.oid) FROM pg_proc AS p"
                    " JOIN pg_namespace AS n ON n.oid = p.pronamespace"
                    " WHERE n.nspname = 'control' AND p.proname ="
                    " 'slaif_workspace_freeze'"
                )
            )
        # The restored 071 selection and 070 body (no 082 bytes).
        assert "id = ws.review_snapshot_id" not in read_model_src
        assert (
            "WHERE workspace_id = p_workspace_id AND status = 'COMPLETE';"
            in read_model_src
        )
        assert "082 guard" not in freeze_src
        assert "FOR UPDATE" not in freeze_src
        assert "SELECT status INTO ws_status" in freeze_src

        # The 081 ratchet remains the next line of defense.
        with pytest.raises(DBAPIError) as ratchet_exc:
            await run_migration(
                database.settings.resolved_owner_dsn(),
                expected_database=database.name,
                operation="downgrade",
                revision="080_001",
            )
        assert "HEADING_RETENTION_DOWNGRADE_UNSUPPORTED" in str(ratchet_exc.value.orig)
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            after = await owner.fetchrow(
                "SELECT version_num FROM control.alembic_version"
            )
            assert str(after["version_num"]) == "081_001"
    finally:
        await pool.close()


# ---------------------------------------------------------------------
# 084/2 A: two same-site workspaces edit DISTINCT Headings; the
# positive path after a prior immutable review went stale.
#
# W and X edit different seeded Headings at canonical revision A
# through real Agent HTTP PATCH (distinct capabilities, distinct
# operations), both freeze against A, X publishes B, and W's A
# approval fails durably with SITE_REVISION_CHANGED.  A real human
# re-review of W re-freezes W against B (both snapshots retained),
# and W's B approval - with no overlapping first-touched row -
# reaches the existing whole-session conflict_policy="error"
# promotion boundary as a SUCCESS: canonical C, both approved
# values public, W's row advanced exactly once, X's row untouched,
# W's operation consumed, one W publication audit + cache event for
# the B-to-C transition, and both immutable W snapshots with their
# retained facts byte-for-byte.
# ---------------------------------------------------------------------


def _agent_settings_0842(
    database: AgentSiteDatabase, media_root: Path
) -> AgentDatabaseSettings:
    login, password = database.credentials["slaif_agent_runtime"]
    host = quote(str(database.connection_parameters["host"]), safe="[]:.")
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    return AgentDatabaseSettings(
        mode=AgentDatabaseMode.TEST,
        dsn=SecretStr(
            f"postgresql://{quote(login, safe='')}:{quote(password, safe='')}@"
            f"{host}:{database.connection_parameters['port']}/{database.name}"
        ),
        dsn_file=None,
        media_root=media_root,
        expected_database=database.name,
        expected_login=login,
        pool_min_size=1,
        pool_max_size=2,
        application_name="agent-0842-http",
    )


async def _canonical_heading_texts(
    database: AgentSiteDatabase, site_key: str
) -> list[str]:
    """The shared public projection engine on the canonical rows."""

    public_pool = await database.role_pool("slaif_public_reader")
    try:
        service = RenderProjectionService(_RenderAdapter(public_pool))
        projection = await service.canonical(
            RenderPageRequest(authority="localhost", path=f"/s/{site_key}/")
        )
    finally:
        await public_pool.close()

    assert projection.route_kind == "page"

    def walk(nodes: Any) -> list[str]:
        texts: list[str] = []
        for node in nodes:
            if node.component_type == "Heading" and isinstance(
                node.props.get("text"), str
            ):
                texts.append(str(node.props["text"]))
            if node.children:
                texts.extend(walk(node.children))
        return texts

    return walk(projection.composition.nodes)


async def _stored_payload_hash(database: AgentSiteDatabase, snapshot_id: UUID) -> str:
    async with owner_connection(
        database.settings.resolved_owner_dsn(), expected_database=database.name
    ) as owner:
        text = await owner.fetchval(
            "SELECT control.slaif_canonical_jsonb_text(payload) "
            "FROM control.review_snapshot WHERE id = $1",
            snapshot_id,
        )
    return hashlib.sha256(str(text).encode()).hexdigest()


@pytest.mark.asyncio
async def test_distinct_heading_re_review_positive_publication(
    agent_site_database: AgentSiteDatabase, tmp_path: Path
) -> None:
    """084/2 criteria 1-4: the positive path after a stale review."""

    database = agent_site_database
    media_root = tmp_path / "media"
    ids = await _seed_site(database, media_root=media_root, with_ops=False)
    pool = await _worker_pool(database)
    boundary = MediaBoundary(settings=_media_settings(database, media_root))
    adapter, client = await _control_http(database)
    agent_app = create_agent_app(
        settings=ServiceSettings.for_test(),
        database_settings=_agent_settings_0842(database, media_root),
    )
    owner_dsn = database.settings.resolved_owner_dsn()
    try:
        site_id: UUID = ids["site_id"]
        delegator_id: UUID = ids["delegator_id"]
        site_key = "accept-int"
        W_TEXT = "084/2 W edit"
        X_TEXT = "084/2 X edit"
        heading1_id: UUID = ids["heading_id"]

        # One same-site page with two existing Heading rows and
        # identifiable initial values at canonical revision A.
        async with owner_connection(
            owner_dsn, expected_database=database.name
        ) as owner:
            heading2_id = await owner.fetchval(
                "INSERT INTO content.page_composition_base "
                "(id, site_id, page_id, component_type, schema_version, "
                " parent_id, slot_key, order_key, props) "
                "VALUES (gen_random_uuid(), $1, $2, 'Heading', '1', $3, "
                '\'default\', 2, \'{"level":1,"text":"084/2 Baseline Two"}\''
                "::jsonb) RETURNING id",
                site_id,
                ids["page_id"],
                ids["section_id"],
            )
            heading2_id = UUID(str(heading2_id))
            versions = await owner.fetch(
                "SELECT id, row_version FROM content.page_composition_base "
                "WHERE id IN ($1,$2) ORDER BY id",
                heading1_id,
                heading2_id,
            )
        assert len(versions) == 2
        assert {int(row["row_version"]) for row in versions} == {1}
        A = await _revision(database, site_id)
        assert A == 0

        async with agent_app.router.lifespan_context(agent_app):
            agent_client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=agent_app),
                base_url="http://agent.test",
            )
            try:
                # Two same-site Agent workspaces W and X with
                # bounded capabilities issued through human
                # Control (real HTTP).
                cookie, csrf = await _session_cookie(adapter, delegator_id)
                headers = _mutation_headers(cookie, csrf)
                bounded_scopes = [
                    "site:read",
                    "page:read",
                    "component-content-props:write",
                ]

                async def human_workspace(
                    title: str,
                ) -> tuple[UUID, str, str]:
                    response = await client.post(
                        f"/api/control/v1/sites/{site_id}/workspaces/",
                        headers={**headers, "Idempotency-Key": str(uuid4())},
                        json={
                            "title": title,
                            "delegation_preset": "L2_SITE_EDITOR",
                            "requested_scopes": bounded_scopes,
                        },
                    )
                    assert response.status_code == 201, response.status_code
                    body = response.json()
                    assert body["status"] == "ACTIVE"
                    workspace_id = UUID(body["workspace_id"])
                    cap = await client.post(
                        f"/api/control/v1/sites/{site_id}"
                        f"/workspaces/{workspace_id}/capabilities/",
                        headers={**headers, "Idempotency-Key": str(uuid4())},
                    )
                    # The body carries the one-time secret: assert on
                    # the status and a fixed label only, never the
                    # response text.
                    assert cap.status_code == 201, "capability issuance"
                    cap_body = cap.json()
                    assert cap_body["capability_id"]
                    assert cap_body["token"].startswith("sas2_")
                    return (
                        workspace_id,
                        str(cap_body["capability_id"]),
                        str(cap_body["token"]),
                    )

                w_ws, w_cap_public, w_token = await human_workspace("084/2 W")
                x_ws, x_cap_public, x_token = await human_workspace("084/2 X")
                w_cap = await _capability_internal_id(database, w_cap_public)
                x_cap = await _capability_internal_id(database, x_cap_public)

                # Real Agent PATCH surface: one distinct Heading per
                # workspace, each through its own bounded capability.
                async def agent_patch(
                    component_id: UUID, token: str, text: str, level: int
                ) -> UUID:
                    response = await agent_client.patch(
                        f"/api/agent/v1/components/{component_id}",
                        headers={
                            "Authorization": f"Bearer {token}",
                            "Idempotency-Key": str(uuid4()),
                        },
                        json={
                            "props": {"level": level, "text": text},
                            "expected_row_version": 1,
                        },
                    )
                    assert response.status_code == 200, response.status_code
                    return UUID(response.json()["operation_id"])

                w_op = await agent_patch(heading1_id, w_token, W_TEXT, 2)
                x_op = await agent_patch(heading2_id, x_token, X_TEXT, 1)
                w_ops = await _public_operations(database, w_ws)
                x_ops = await _public_operations(database, x_ws)
                assert w_ops == [w_op]
                assert x_ops == [x_op]

                # Human Control freezes both at A; the real worker
                # claim + run materializes each immutable A
                # snapshot.
                async def human_freeze(workspace_id: UUID, claimant: str) -> UUID:
                    response = await client.post(
                        f"/api/control/v1/sites/{site_id}"
                        f"/workspaces/{workspace_id}/freeze/",
                        headers=headers,
                    )
                    assert response.status_code == 202, response.text
                    job_id = UUID(response.json()["job_id"])
                    claimed = await _worker_call(
                        database,
                        "SELECT * FROM control.slaif_review_job_claim($1, $2)",
                        claimant,
                        ["FREEZE", "ACCEPT"],
                    )
                    assert len(claimed) == 1
                    assert str(claimed[0]["id"]) == str(job_id)
                    result = await run_freeze_job(
                        pool, _worker_settings(database), dict(claimed[0])
                    )
                    assert result.status == "SUCCEEDED", result.error
                    return job_id

                await human_freeze(w_ws, "084-2-freeze-w")
                await human_freeze(x_ws, "084-2-freeze-x")
                w_state, w_pointer = await _workspace_state(database, w_ws)
                x_state, x_pointer = await _workspace_state(database, x_ws)
                assert w_state == "REVIEW" and x_state == "REVIEW"
                assert w_pointer is not None and x_pointer is not None
                snap_w = await _snapshots(database, w_ws)
                snap_x = await _snapshots(database, x_ws)
                assert len(snap_w) == 1 and len(snap_x) == 1
                snap_w_id: UUID = UUID(str(snap_w[0]["id"]))
                snap_x_id: UUID = UUID(str(snap_x[0]["id"]))
                assert w_pointer == snap_w_id and x_pointer == snap_x_id
                w_digest = str(snap_w[0]["digest"])
                x_digest = str(snap_x[0]["digest"])
                assert json.loads(snap_w[0]["payload"])["base_site_revision"] == A
                assert json.loads(snap_x[0]["payload"])["base_site_revision"] == A
                assert await _digest_is_valid(database, snap_w_id)
                assert await _digest_is_valid(database, snap_x_id)
                w_payload_hash_before = await _stored_payload_hash(database, snap_w_id)

                # The A snapshots are distinct and show only their
                # own proposed edits.
                w_texts = await _snapshot_heading_texts(database, snap_w_id)
                x_texts = await _snapshot_heading_texts(database, snap_x_id)
                assert W_TEXT in w_texts and X_TEXT not in w_texts
                assert "084/2 Baseline Two" in w_texts
                assert "Accept" not in w_texts
                assert X_TEXT in x_texts and W_TEXT not in x_texts
                assert "Accept" in x_texts
                assert "084/2 Baseline Two" not in x_texts

                # Each approval is bound to its own immutable
                # identity and BOTH digests (trusted pointer read).
                async def review_read(workspace_id: UUID) -> dict[str, Any]:
                    response = await client.get(
                        f"/api/control/v1/sites/{site_id}"
                        f"/workspaces/{workspace_id}/review/",
                        headers=headers,
                    )
                    assert response.status_code == 200, response.text
                    body: dict[str, Any] = response.json()
                    return body

                w_review = await review_read(w_ws)
                x_review = await review_read(x_ws)
                assert w_review["snapshot"]["id"] == str(snap_w_id)
                assert w_review["snapshot"]["digest"] == w_digest
                assert int(w_review["snapshot"]["base_site_revision"]) == A
                assert w_review["drift"]["equal"] is True
                assert x_review["snapshot"]["id"] == str(snap_x_id)
                assert x_review["snapshot"]["digest"] == x_digest
                assert int(x_review["snapshot"]["base_site_revision"]) == A
                assert x_review["drift"]["equal"] is True
                w_manifest = w_review["manifest"]["manifest_digest"]
                x_manifest = x_review["manifest"]["manifest_digest"]

                # The corresponding retained Heading facts per
                # snapshot, decoded from the stored JSONB and
                # compared field by field.
                w_retention = await _retention_rows(database, snap_w_id)
                x_retention = await _retention_rows(database, snap_x_id)
                assert len(w_retention) == 1 and len(x_retention) == 1
                w_facts = _facts_list(w_retention[0]["facts"])
                x_facts = _facts_list(x_retention[0]["facts"])
                assert w_facts == [
                    {
                        "operation_id": str(w_op),
                        "family": "agent",
                        "component_id": str(heading1_id),
                        "row_version_before": 1,
                        "row_version_after": 2,
                        "props_before": {"level": 1, "text": "Accept"},
                        "props_after": {"level": 2, "text": W_TEXT},
                        "principal_type": "capability",
                        "principal_id": str(w_cap),
                    }
                ]
                assert x_facts == [
                    {
                        "operation_id": str(x_op),
                        "family": "agent",
                        "component_id": str(heading2_id),
                        "row_version_before": 1,
                        "row_version_after": 2,
                        "props_before": {"level": 1, "text": "084/2 Baseline Two"},
                        "props_after": {"level": 1, "text": X_TEXT},
                        "principal_type": "capability",
                        "principal_id": str(x_cap),
                    }
                ]
                w_facts_digest = str(w_retention[0]["facts_digest"])
                x_facts_digest = str(x_retention[0]["facts_digest"])
                w_effects_before = await _heading_row_effects(
                    database, site_id, w_ws, heading1_id
                )
                assert len(w_effects_before) == 1

                # ---------------- criterion 2: approve X;
                # canonical B reflects ONLY X's edit; W's row and
                # public output stay at the expected baseline.
                async def human_accept_enqueue(
                    workspace_id: UUID, snapshot: dict[str, Any]
                ) -> tuple[int, UUID | None]:
                    response = await client.post(
                        f"/api/control/v1/sites/{site_id}"
                        f"/workspaces/{workspace_id}/accept/",
                        headers={**headers, "Idempotency-Key": str(uuid4())},
                        json={
                            "snapshot_id": snapshot["id"],
                            "digest": snapshot["digest"],
                            "manifest_digest": snapshot["manifest_digest"],
                            "acknowledge_summary": True,
                        },
                    )
                    if response.status_code != 202:
                        return response.status_code, None
                    return 202, UUID(response.json()["job_id"])

                status_x, x_job_id = await human_accept_enqueue(
                    x_ws,
                    {
                        "id": str(snap_x_id),
                        "digest": x_digest,
                        "manifest_digest": x_manifest,
                    },
                )
                assert status_x == 202
                assert x_job_id is not None
                x_job = await _claim_accept(database, "084-2-accept-x")
                assert UUID(str(x_job["id"])) == x_job_id
                x_result = await run_accept_job(
                    pool, _worker_settings(database), x_job, media=boundary
                )
                assert x_result.status == "SUCCEEDED", x_result.error
                B = await _revision(database, site_id)
                assert B == A + 1
                async with owner_connection(
                    owner_dsn, expected_database=database.name
                ) as owner:
                    x_row = await owner.fetchrow(
                        "SELECT props, row_version FROM"
                        " content.page_composition_base WHERE id = $1",
                        heading2_id,
                    )
                    w_row = await owner.fetchrow(
                        "SELECT props, row_version FROM"
                        " content.page_composition_base WHERE id = $1",
                        heading1_id,
                    )
                assert _props_obj(x_row["props"]) == {
                    "level": 1,
                    "text": X_TEXT,
                }
                assert int(x_row["row_version"]) == 2
                assert _props_obj(w_row["props"]) == {
                    "level": 1,
                    "text": "Accept",
                }
                assert int(w_row["row_version"]) == 1
                x_state2, _ = await _workspace_state(database, x_ws)
                assert x_state2 == "ACCEPTED"
                # Public output: X's edit is published; W's row is
                # still the A baseline.
                public_b = sorted(await _canonical_heading_texts(database, site_key))
                assert public_b == sorted(["Accept", X_TEXT])

                # W's A-snapshot approval: durable
                # SITE_REVISION_CHANGED with no second publication,
                # outbox event, or canonical mutation.
                audit_before, outbox_before = await _publication_counters(database)
                fingerprint_b = await _composition_fingerprint(database)
                status_w, w_stale_job_id = await human_accept_enqueue(
                    w_ws,
                    {
                        "id": str(snap_w_id),
                        "digest": w_digest,
                        "manifest_digest": w_manifest,
                    },
                )
                assert status_w == 202
                assert w_stale_job_id is not None
                w_stale_job = await _claim_accept(database, "084-2-accept-w-stale")
                assert UUID(str(w_stale_job["id"])) == w_stale_job_id
                w_stale_result = await run_accept_job(
                    pool, _worker_settings(database), w_stale_job, media=boundary
                )
                assert w_stale_result.status == "FAILED", w_stale_result.error
                assert w_stale_result.error == "SITE_REVISION_CHANGED"
                w_state, w_pointer2 = await _workspace_state(database, w_ws)
                assert w_state == "REVIEW"
                assert w_pointer2 == snap_w_id
                assert await _revision(database, site_id) == B
                assert await _composition_fingerprint(database) == fingerprint_b
                assert await _publication_counters(database) == (
                    audit_before,
                    outbox_before,
                )
                assert await _public_operations(database, w_ws) == w_ops
                assert len(await _snapshots(database, w_ws)) == 1
                # The original reviewed snapshot survives byte-for-byte.
                assert (
                    await _stored_payload_hash(database, snap_w_id)
                    == w_payload_hash_before
                )
                assert await _digest_is_valid(database, snap_w_id)
                async with owner_connection(
                    owner_dsn, expected_database=database.name
                ) as owner:
                    w_job_row = await owner.fetchrow(
                        "SELECT status, error FROM control.review_job WHERE id = $1",
                        w_stale_job_id,
                    )
                assert str(w_job_row["status"]) == "FAILED"
                assert str(w_job_row["error"]) == "SITE_REVISION_CHANGED"

                # ---------------- criterion 3: the authorized
                # human re-review of W using its current A snapshot.
                re_review = await client.post(
                    f"/api/control/v1/sites/{site_id}/workspaces/{w_ws}/re-review/",
                    headers={**headers, "Idempotency-Key": str(uuid4())},
                    json={"snapshot_id": str(snap_w_id)},
                )
                assert re_review.status_code == 202, re_review.text
                rr_job_id = UUID(re_review.json()["job_id"])
                assert re_review.json()["status"] == "FREEZING"
                rr_claimed = await _worker_call(
                    database,
                    "SELECT * FROM control.slaif_review_job_claim($1, $2)",
                    "084-2-rr-worker",
                    ["FREEZE", "ACCEPT"],
                )
                assert len(rr_claimed) == 1
                assert str(rr_claimed[0]["id"]) == str(rr_job_id)
                rr_result = await run_freeze_job(
                    pool, _worker_settings(database), dict(rr_claimed[0])
                )
                assert rr_result.status == "SUCCEEDED", rr_result.error

                # W stays closed to editing and its capability stays
                # revoked.
                async with owner_connection(
                    owner_dsn, expected_database=database.name
                ) as owner:
                    live_caps = await owner.fetchval(
                        "SELECT count(*) FROM control.capability"
                        " WHERE workspace_id = $1 AND revoked_at IS NULL",
                        w_ws,
                    )
                assert int(live_caps) == 0
                denied = await agent_client.patch(
                    f"/api/agent/v1/components/{heading1_id}",
                    headers={
                        "Authorization": f"Bearer {w_token}",
                        "Idempotency-Key": str(uuid4()),
                    },
                    json={
                        "props": {"level": 3, "text": "084/2 late edit"},
                        "expected_row_version": 1,
                    },
                )
                assert denied.status_code == 401

                # The pending operation identity and first-touch
                # evidence survive the re-review exactly.
                assert await _public_operations(database, w_ws) == w_ops
                assert (
                    await _heading_row_effects(database, site_id, w_ws, heading1_id)
                    == w_effects_before
                )

                # The W snapshot at B, read through the trusted
                # current pointer: X's already published Heading
                # and W's pending Heading.
                w_state, w_pointer3 = await _workspace_state(database, w_ws)
                assert w_state == "REVIEW"
                assert w_pointer3 is not None
                snap_w_rows = await _snapshots(database, w_ws)
                assert len(snap_w_rows) == 2
                snap_w2_id: UUID = w_pointer3
                assert snap_w2_id != snap_w_id
                snap_w2 = next(s for s in snap_w_rows if s["id"] == snap_w2_id)
                snap_w0 = next(s for s in snap_w_rows if s["id"] == snap_w_id)
                assert await _digest_is_valid(database, snap_w2_id)
                assert json.loads(snap_w2["payload"])["base_site_revision"] == B
                w2_texts = await _snapshot_heading_texts(database, snap_w2_id)
                assert W_TEXT in w2_texts
                assert X_TEXT in w2_texts
                assert "Accept" not in w2_texts
                assert "084/2 Baseline Two" not in w2_texts
                # Retained facts bound to the new snapshot: the same
                # single W operation, so the identical fact record.
                w2_retention = await _retention_rows(database, snap_w2_id)
                assert len(w2_retention) == 1
                assert _facts_list(w2_retention[0]["facts"]) == w_facts
                # The prior W snapshot, its immutable data and both
                # digests, and its retained facts remain unchanged.
                w0_retention_after = await _retention_rows(database, snap_w_id)
                assert len(w0_retention_after) == 1
                assert str(w0_retention_after[0]["facts_digest"]) == w_facts_digest
                assert await _digest_is_valid(database, snap_w_id)
                assert (
                    await _stored_payload_hash(database, snap_w_id)
                    == w_payload_hash_before
                )
                assert str(snap_w0["digest"]) == w_digest
                w_review2 = await review_read(w_ws)
                assert w_review2["snapshot"]["id"] == str(snap_w2_id)
                assert int(w_review2["snapshot"]["base_site_revision"]) == B
                assert w_review2["drift"]["equal"] is True
                w2_manifest = w_review2["manifest"]["manifest_digest"]
                # The regular read follows the pointer; the exact
                # prior snapshot still renders with its ORIGINAL
                # evidence.
                effects_url = (
                    f"/api/control/v1/sites/{site_id}"
                    f"/workspaces/{w_ws}/review/heading-effects/"
                )
                effects_now = await client.get(effects_url, headers=headers)
                assert effects_now.status_code == 200
                effects_now_body = effects_now.json()
                assert effects_now_body["status"] == "captured"
                assert effects_now_body["snapshot_id"] == str(snap_w2_id)
                effects_old = await client.get(
                    f"{effects_url}?snapshot_id={snap_w_id}", headers=headers
                )
                assert effects_old.status_code == 200
                effects_old_body = effects_old.json()
                assert effects_old_body["status"] == "captured"
                assert effects_old_body["snapshot_id"] == str(snap_w_id)
                assert effects_old_body["facts"] == effects_now_body["facts"]

                # The old approval is refused after the pointer
                # advances and creates no new approval job.
                async def accept_job_count() -> int:
                    async with owner_connection(
                        owner_dsn, expected_database=database.name
                    ) as owner:
                        return int(
                            await owner.fetchval(
                                "SELECT count(*) FROM control.review_job"
                                " WHERE workspace_id = $1"
                                " AND job_kind = 'ACCEPT'",
                                w_ws,
                            )
                        )

                jobs_before_old = await accept_job_count()
                status_old, _ = await human_accept_enqueue(
                    w_ws,
                    {
                        "id": str(snap_w_id),
                        "digest": w_digest,
                        "manifest_digest": w_manifest,
                    },
                )
                assert status_old == 404
                assert await accept_job_count() == jobs_before_old

                # ---------------- criterion 4: approve W's B
                # snapshot with its exact current identity and both
                # digests; the real worker's successful terminal
                # result under the existing whole-session conflict
                # policy.
                audit_before_c, outbox_before_c = await _publication_counters(database)
                status_w2, w2_job_id = await human_accept_enqueue(
                    w_ws,
                    {
                        "id": str(snap_w2_id),
                        "digest": str(snap_w2["digest"]),
                        "manifest_digest": w2_manifest,
                    },
                )
                assert status_w2 == 202
                assert w2_job_id is not None
                w2_job = await _claim_accept(database, "084-2-accept-w-b")
                assert UUID(str(w2_job["id"])) == w2_job_id
                w2_result = await run_accept_job(
                    pool, _worker_settings(database), w2_job, media=boundary
                )
                assert w2_result.status == "SUCCEEDED", w2_result.error

                # The site revision advances once from B to C; the
                # real public render shows both approved values.
                C = await _revision(database, site_id)
                assert C == B + 1
                public_c = sorted(await _canonical_heading_texts(database, site_key))
                assert public_c == sorted([W_TEXT, X_TEXT])
                async with owner_connection(
                    owner_dsn, expected_database=database.name
                ) as owner:
                    w_row_c = await owner.fetchrow(
                        "SELECT props, row_version FROM"
                        " content.page_composition_base WHERE id = $1",
                        heading1_id,
                    )
                    x_row_c = await owner.fetchrow(
                        "SELECT props, row_version FROM"
                        " content.page_composition_base WHERE id = $1",
                        heading2_id,
                    )
                # W's row version changes once (1 -> 2); X's
                # canonical row and version remain exactly as at B.
                assert _props_obj(w_row_c["props"]) == {
                    "level": 2,
                    "text": W_TEXT,
                }
                assert int(w_row_c["row_version"]) == 2
                assert _props_obj(x_row_c["props"]) == {
                    "level": 1,
                    "text": X_TEXT,
                }
                assert int(x_row_c["row_version"]) == 2

                # W's pending operation was consumed; terminal
                # workspace and job state are correct.
                assert await _public_operations(database, w_ws) == []
                w_state, _ = await _workspace_state(database, w_ws)
                assert w_state == "ACCEPTED"
                async with owner_connection(
                    owner_dsn, expected_database=database.name
                ) as owner:
                    w2_job_row = await owner.fetchrow(
                        "SELECT status, error FROM control.review_job WHERE id = $1",
                        w2_job_id,
                    )
                assert str(w2_job_row["status"]) == "SUCCEEDED"
                assert w2_job_row["error"] is None

                # One W publication audit and its cache event
                # correspond to the approved operation and the
                # B-to-C transition.
                async with owner_connection(
                    owner_dsn, expected_database=database.name
                ) as owner:
                    w_audit = await owner.fetch(
                        "SELECT * FROM audit.promotion"
                        " WHERE workspace_id = $1 ORDER BY created_at, id",
                        w_ws,
                    )
                    x_audit = await owner.fetch(
                        "SELECT * FROM audit.promotion WHERE workspace_id = $1",
                        x_ws,
                    )
                    w_outbox = await owner.fetch(
                        "SELECT * FROM control.cache_outbox"
                        " WHERE workspace_id = $1 ORDER BY id",
                        w_ws,
                    )
                    x_outbox = await owner.fetch(
                        "SELECT * FROM control.cache_outbox WHERE workspace_id = $1",
                        x_ws,
                    )
                assert len(w_audit) == 1
                w_pub = w_audit[0]
                assert UUID(str(w_pub["snapshot_id"])) == snap_w2_id
                assert UUID(str(w_pub["job_id"])) == w2_job_id
                assert int(w_pub["base_site_revision"]) == B
                assert int(w_pub["new_canonical_revision"]) == C
                assert int(w_pub["committed_operations"]) == 1
                applied = w_pub["applied_operation_ids"]
                if isinstance(applied, str):
                    applied = json.loads(applied)
                assert [str(value) for value in applied] == [str(w_op)]
                assert len(x_audit) == 1
                x_pub = x_audit[0]
                assert UUID(str(x_pub["snapshot_id"])) == snap_x_id
                assert int(x_pub["base_site_revision"]) == A
                assert int(x_pub["new_canonical_revision"]) == B
                assert len(w_outbox) == 1
                w_event = w_outbox[0]
                assert str(w_event["event_kind"]) == "WORKSPACE_ACCEPTED"
                w_event_payload = (
                    w_event["payload"]
                    if isinstance(w_event["payload"], dict)
                    else json.loads(w_event["payload"])
                )
                assert w_event_payload["snapshot_id"] == str(snap_w2_id)
                assert w_event_payload["digest"] == str(snap_w2["digest"])
                assert int(w_event_payload["base_site_revision"]) == B
                assert int(w_event_payload["new_canonical_revision"]) == C
                assert len(x_outbox) == 1
                # The counters advanced by exactly W's one
                # publication.
                audit_after_c, outbox_after_c = await _publication_counters(database)
                assert audit_after_c - audit_before_c == 1
                assert outbox_after_c - outbox_before_c == 1

                # Both immutable W snapshots and their facts remain
                # unchanged after acceptance.
                snap_w_rows_end = await _snapshots(database, w_ws)
                assert len(snap_w_rows_end) == 2
                for row in snap_w_rows_end:
                    if row["id"] == snap_w_id:
                        assert str(row["digest"]) == w_digest
                    else:
                        assert str(row["digest"]) == str(snap_w2["digest"])
                assert await _digest_is_valid(database, snap_w_id)
                assert await _digest_is_valid(database, snap_w2_id)
                w0_retention_end = await _retention_rows(database, snap_w_id)
                w2_retention_end = await _retention_rows(database, snap_w2_id)
                assert len(w0_retention_end) == 1
                assert len(w2_retention_end) == 1
                assert str(w0_retention_end[0]["facts_digest"]) == w_facts_digest
                assert str(w2_retention_end[0]["facts_digest"]) == str(
                    w2_retention[0]["facts_digest"]
                )
                assert w_facts_digest
                assert x_facts_digest
            finally:
                await agent_client.aclose()
    finally:
        await client.aclose()
        await adapter.stop()
        await boundary.stop()
        await pool.close()
