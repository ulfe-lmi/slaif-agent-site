"""Native PostgreSQL integration coverage for 083-17-a: the retained
collection projection input facts in the immutable review.

The real review worker's locked freeze transaction retains the exact
083_001 collection-view field input records of the reviewed operation
set, and the authorized human Control read serves them back with exact
read-back validation.  The 083/16 pair fixture proves the retained
field state differs across workspaces at equal definition counters.
All fixtures are disposable; no credential value is printed, logged
or asserted on.
"""

from __future__ import annotations

import hashlib
import importlib
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID, uuid4

import asyncpg
import httpx
import pytest
from conftest import AgentSiteDatabase
from cv_field_input_fixture import (
    MODEL_SCOPES,
    _freeze_ready_workspace_capability,
    seed_field_input_pair,
)
from pre085_field_effect_arrangement import (
    FieldEffectExpectation,
    arrange_pre085_field_effect_shape,
)
from pre086_retention_arrangement import arrange_pre086_retention_shape
from slaif_agent_site.agent_api.app import create_app as create_agent_app
from slaif_agent_site.bootstrap.service import (
    BootstrapStateError,
    downgrade,
)
from slaif_agent_site.config import ServiceSettings
from slaif_agent_site.db.connections import owner_connection
from slaif_agent_site.db.migrations import run_migration
from slaif_agent_site.db.roles import OWNER_ROLE, ROLE_NAMES
from slaif_agent_site.review_worker.accept_job import MediaBoundary, run_accept_job
from slaif_agent_site.review_worker.discard_job import run_discard_job
from slaif_agent_site.review_worker.freeze_job import run_freeze_job
from sqlalchemy.exc import DBAPIError
from test_agent_mutations import _agent_settings
from test_freeze_review_snapshot import (
    _WORKER_KINDS_0834,
    _control_http,
    _dsn,
    _freeze_claim_run,
    _session_cookie,
    _worker_call,
    _worker_pool,
    _worker_settings,
)
from test_real_human_accept import _AGGON2, _claim_accept, _media_settings
from test_real_human_discard import _claim_discard
from test_same_workspace_re_review import (
    _revision,
    _snapshots,
    _workspace_state,
)

_RETENTION_TABLE = "control.collection_projection_review_retention"
_FACTS_TABLE = "audit.collection_view_field_input"
_SCHEMA_VERSION = "retained-collection-projection-inputs/v1"
_READ_ROUTE = (
    "/api/control/v1/sites/{site_id}/workspaces/{workspace_id}"
    "/review/collection-projection-inputs/"
)
_NOT_FOUND_BODY = {
    "code": "RESOURCE_NOT_FOUND",
    "message": "The resource is not available.",
}

# Bound to the real 084_001 migration source: the shared record
# projection text is the single source of truth for the owner
# re-measurement (the test must never re-type the projection).
_M084 = importlib.import_module(
    "slaif_agent_site.db.alembic.versions.084_001_retained_collection_projection_inputs"
)


def _assert_uniform_404(response: httpx.Response) -> None:
    """The exact stable uniform denial envelope.

    The API wraps denials in the shared error envelope and carries a
    volatile request id, so the proof compares the stable code and
    message fields exactly.
    """
    assert response.status_code == 404, response.text
    error = response.json()["error"]
    assert error["code"] == _NOT_FOUND_BODY["code"]
    assert error["message"] == _NOT_FOUND_BODY["message"]


def _json(value: Any) -> Any:
    """Decode a jsonb value whether asyncpg returned it as text or a dict."""
    if isinstance(value, (str, bytes)):
        return json.loads(value)
    return value


@asynccontextmanager
async def _owner(
    database: AgentSiteDatabase,
) -> AsyncIterator[asyncpg.Connection]:
    """A disposable owner connection (bootstrap/setup authority only)."""
    async with owner_connection(
        database.settings.resolved_owner_dsn(),
        expected_database=database.name,
    ) as connection:
        yield connection


async def _retention_row(
    database: AgentSiteDatabase, snapshot_id: UUID
) -> dict[str, Any] | None:
    async with _owner(database) as owner:
        row = await owner.fetchrow(
            f"SELECT * FROM {_RETENTION_TABLE} WHERE snapshot_id = $1",
            snapshot_id,
        )
    return dict(row) if row is not None else None


async def _snapshot_row(
    database: AgentSiteDatabase, snapshot_id: UUID
) -> dict[str, Any]:
    async with _owner(database) as owner:
        row = await owner.fetchrow(
            "SELECT * FROM control.review_snapshot WHERE id = $1",
            snapshot_id,
        )
    assert row is not None, "the resolved snapshot row is missing"
    return dict(row)


async def _manifest_row(
    database: AgentSiteDatabase, snapshot_id: UUID
) -> dict[str, Any]:
    async with _owner(database) as owner:
        row = await owner.fetchrow(
            "SELECT * FROM control.review_operation_manifest WHERE snapshot_id = $1",
            snapshot_id,
        )
    assert row is not None, "the companion manifest row is missing"
    return dict(row)


async def _snapshot_digest_ok(database: AgentSiteDatabase, snapshot_id: UUID) -> bool:
    async with _owner(database) as owner:
        return bool(
            await owner.fetchval(
                "SELECT digest = encode(sha256(convert_to("
                " control.slaif_canonical_jsonb_text(payload),'UTF8')),'hex')"
                " FROM control.review_snapshot WHERE id = $1",
                snapshot_id,
            )
        )


async def _facts_digest_ok(database: AgentSiteDatabase, snapshot_id: UUID) -> bool:
    """The stored facts digest and bytes match the canonical text once."""
    async with _owner(database) as owner:
        return bool(
            await owner.fetchval(
                "SELECT facts_digest = encode(sha256(convert_to("
                " control.slaif_canonical_jsonb_text(facts),'UTF8')),'hex')"
                " AND facts_bytes = length(convert_to("
                " control.slaif_canonical_jsonb_text(facts),'UTF8'))"
                f" FROM {_RETENTION_TABLE} WHERE snapshot_id = $1",
                snapshot_id,
            )
        )


async def _inputs_http(
    database: AgentSiteDatabase,
    site_id: UUID,
    workspace_id: UUID,
    user_id: UUID,
    *,
    site_override: UUID | None = None,
    snapshot_id: UUID | None = None,
) -> httpx.Response:
    """The retained read through the real public Control route
    (a fresh service connection per call)."""

    adapter, client = await _control_http(database)
    try:
        cookie, csrf = await _session_cookie(adapter, user_id)
        path_site = site_override if site_override is not None else site_id
        path = _READ_ROUTE.format(site_id=path_site, workspace_id=workspace_id)
        if snapshot_id is not None:
            path = f"{path}?snapshot_id={snapshot_id}"
        return await client.get(
            path,
            headers={
                "cookie": f"{cookie}; slaif_csrf={csrf}",
                "x-csrf-token": csrf,
            },
        )
    finally:
        await client.aclose()
        await adapter.stop()


async def _control_post(
    database: AgentSiteDatabase,
    workspace_id: UUID,
    action: str,
    user_id: UUID,
    site_id: UUID,
    body: dict[str, Any] | None = None,
) -> httpx.Response:
    """One state-changing human Control call on the real public route
    (session + CSRF, a fresh service connection per call)."""

    adapter, client = await _control_http(database)
    try:
        cookie, csrf = await _session_cookie(adapter, user_id)
        return await client.post(
            f"/api/control/v1/sites/{site_id}/workspaces/{workspace_id}/{action}",
            json=body,
            headers={
                "cookie": f"{cookie}; slaif_csrf={csrf}",
                "x-csrf-token": csrf,
            },
        )
    finally:
        await client.aclose()
        await adapter.stop()


async def _claim_worker_job(
    database: AgentSiteDatabase, claimant: str, kinds: list[str]
) -> dict[str, Any]:
    """Claim the one durable job the human enqueue just staged."""

    claimed = await _worker_call(
        database,
        "SELECT * FROM control.slaif_review_job_claim($1, $2)",
        claimant,
        kinds,
    )
    assert len(claimed) == 1, claimed
    return dict(claimed[0])


def _expected_record(
    *,
    operation_id: UUID,
    principal_id: UUID,
    type_id: UUID,
    view_id: UUID,
    projection_fields: list[dict[str, Any]],
) -> dict[str, Any]:
    """The exact retained record for one covered operation.

    ``projection_fields`` is the stored fact row's array itself, so the
    comparison is the exact array (order included), not a re-derivation.
    """

    return {
        "operation_id": str(operation_id),
        "family": "agent",
        "principal_type": "capability",
        "principal_id": str(principal_id),
        "type_id": str(type_id),
        "view_id": str(view_id),
        "projection_fields": projection_fields,
    }


# ----------------------------------------------------------------------
# 1. The real lifecycle: capture, accept, discard, reopen.
# ----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_real_lifecycle_retains_exact_collection_projection_inputs(
    agent_site_database: AgentSiteDatabase, tmp_path: Any
) -> None:
    """The full real lifecycle retains and serves the exact retained
    collection projection inputs, and every terminal state preserves
    the earlier review bytes and digests."""

    database = agent_site_database
    media_root = tmp_path / "media"
    facts = await seed_field_input_pair(database)
    r0 = await _revision(database, facts.site_id)
    pool = await _worker_pool(database)
    boundary = MediaBoundary(settings=_media_settings(database, media_root))
    try:
        # --- A freezes first, at the base revision: the real human
        # Control HTTP route stages the durable job, the real worker
        # run executes it.
        response = await _control_post(
            database,
            facts.workspace_a_id,
            "freeze/",
            facts.delegator_id,
            facts.site_id,
        )
        assert response.status_code == 202, response.text
        job_a0 = await _claim_worker_job(database, "cvp-freeze-a", _WORKER_KINDS_0834)
        assert job_a0["job_kind"] == "FREEZE"
        result_a = await run_freeze_job(pool, _worker_settings(database), job_a0)
        assert result_a.status == "SUCCEEDED", result_a.error
        status_a, pointer_a = await _workspace_state(database, facts.workspace_a_id)
        assert status_a == "REVIEW"
        assert pointer_a is not None
        snapshot_a1 = await _snapshot_row(database, pointer_a)
        assert await _snapshot_digest_ok(database, pointer_a)
        payload_a1 = _json(snapshot_a1["payload"])
        assert payload_a1["base_site_revision"] == r0
        snapshots_a = await _snapshots(database, facts.workspace_a_id)
        assert [row["id"] for row in snapshots_a] == [snapshot_a1["id"]]

        # The 083/16 premise: exactly one fact row for the covered
        # view operation of workspace A.
        async with _owner(database) as owner:
            fact_a = await owner.fetchrow(
                f"SELECT * FROM {_FACTS_TABLE} WHERE operation_id = $1",
                facts.view_a_operation_id,
            )
        assert fact_a is not None
        assert fact_a["view_id"] == facts.view_a_id

        retention_a1 = await _retention_row(database, snapshot_a1["id"])
        assert retention_a1 is not None, "the real freeze retained no row"
        manifest_a1 = await _manifest_row(database, snapshot_a1["id"])
        assert retention_a1["site_id"] == facts.site_id
        assert retention_a1["workspace_id"] == facts.workspace_a_id
        assert retention_a1["schema_version"] == _SCHEMA_VERSION
        assert retention_a1["snapshot_digest"] == snapshot_a1["digest"]
        manifest_digest_a1 = manifest_a1["manifest_digest"]
        assert retention_a1["operation_manifest_digest"] == manifest_digest_a1
        assert int(retention_a1["fact_count"]) == 1
        assert await _facts_digest_ok(database, snapshot_a1["id"])
        expected_a = _expected_record(
            operation_id=facts.view_a_operation_id,
            principal_id=facts.capability_a_id,
            type_id=facts.type_id,
            view_id=facts.view_a_id,
            projection_fields=_json(fact_a["projection_fields"]),
        )
        assert _json(retention_a1["facts"]) == [expected_a]

        # The authorized human read (current pointer) serves the exact
        # captured document.
        response = await _inputs_http(
            database, facts.site_id, facts.workspace_a_id, facts.delegator_id
        )
        assert response.status_code == 200, response.text
        doc = response.json()
        assert doc["status"] == "captured"
        assert doc["schema_version"] == _SCHEMA_VERSION
        assert doc["snapshot_id"] == str(snapshot_a1["id"])
        assert doc["snapshot_digest"] == snapshot_a1["digest"]
        assert doc["operation_manifest_digest"] == manifest_a1["manifest_digest"]
        assert int(doc["fact_count"]) == 1
        assert int(doc["facts_bytes"]) == int(retention_a1["facts_bytes"])
        assert doc["facts_digest"] == retention_a1["facts_digest"]
        assert _json(doc["facts"]) == [expected_a]

        # --- B freezes second; the retained field state differs across
        # workspaces at equal definition counters.
        response = await _control_post(
            database,
            facts.workspace_b_id,
            "freeze/",
            facts.delegator_id,
            facts.site_id,
        )
        assert response.status_code == 202, response.text
        job_b0 = await _claim_worker_job(database, "cvp-freeze-b", _WORKER_KINDS_0834)
        assert job_b0["job_kind"] == "FREEZE"
        result_b = await run_freeze_job(pool, _worker_settings(database), job_b0)
        assert result_b.status == "SUCCEEDED", result_b.error
        status_b, pointer_b = await _workspace_state(database, facts.workspace_b_id)
        assert status_b == "REVIEW"
        assert pointer_b is not None
        snapshot_b1 = await _snapshot_row(database, pointer_b)
        retention_b1 = await _retention_row(database, snapshot_b1["id"])
        assert retention_b1 is not None
        manifest_b1 = await _manifest_row(database, snapshot_b1["id"])
        manifest_digest_b1 = manifest_b1["manifest_digest"]
        assert retention_b1["operation_manifest_digest"] == manifest_digest_b1
        assert await _facts_digest_ok(database, snapshot_b1["id"])

        async with _owner(database) as owner:
            fact_b = await owner.fetchrow(
                f"SELECT * FROM {_FACTS_TABLE} WHERE operation_id = $1",
                facts.view_b_operation_id,
            )
        assert fact_b is not None
        expected_b = _expected_record(
            operation_id=facts.view_b_operation_id,
            principal_id=facts.capability_b_id,
            type_id=facts.type_id,
            view_id=facts.view_b_id,
            projection_fields=_json(fact_b["projection_fields"]),
        )
        assert _json(retention_b1["facts"]) == [expected_b]

        fields_a = {
            f["field_key"]: f
            for f in _json(retention_a1["facts"])[0]["projection_fields"]
        }
        fields_b = {
            f["field_key"]: f
            for f in _json(retention_b1["facts"])[0]["projection_fields"]
        }
        # Equal definition counters, opposite localized values on the
        # counter field; the stable field is byte-identical.
        assert (
            fields_a["note_body"]["definition_version"]
            == (facts.patch_a_definition_version_observed)
            == (facts.patch_b_definition_version_observed)
            == fields_b["note_body"]["definition_version"]
        )
        assert fields_a["note_body"]["localized"] is True
        assert fields_b["note_body"]["localized"] is False
        assert fields_a["note_tag"] == fields_b["note_tag"]

        # --- B's real human accept publishes; the retained bytes are
        # untouched by the promotion.
        retention_b1_before = retention_b1
        response = await _control_post(
            database,
            facts.workspace_b_id,
            "accept/",
            facts.delegator_id,
            facts.site_id,
            body={
                "snapshot_id": str(snapshot_b1["id"]),
                "digest": snapshot_b1["digest"],
                "manifest_digest": manifest_b1["manifest_digest"],
                "acknowledge_summary": True,
            },
        )
        assert response.status_code == 202, response.text
        job_b = await _claim_accept(database, "cvp-accept-b")
        result_b2 = await run_accept_job(
            pool, _worker_settings(database), job_b, media=boundary
        )
        assert result_b2.status == "SUCCEEDED", result_b2.error
        status_b, pointer_b = await _workspace_state(database, facts.workspace_b_id)
        assert status_b == "ACCEPTED"
        r1 = await _revision(database, facts.site_id)
        assert r1 == r0 + 1
        assert await _retention_row(database, snapshot_b1["id"]) == retention_b1_before

        # --- A's stale accept (base revision behind B's publication) is
        # a durable refusal; A stays in review on A1, payload unchanged.
        snapshot_a1_before = snapshot_a1
        response = await _control_post(
            database,
            facts.workspace_a_id,
            "accept/",
            facts.delegator_id,
            facts.site_id,
            body={
                "snapshot_id": str(snapshot_a1["id"]),
                "digest": snapshot_a1["digest"],
                "manifest_digest": manifest_a1["manifest_digest"],
                "acknowledge_summary": True,
            },
        )
        assert response.status_code == 202, response.text
        job_a = await _claim_accept(database, "cvp-accept-a")
        result_a2 = await run_accept_job(
            pool, _worker_settings(database), job_a, media=boundary
        )
        assert result_a2.status == "FAILED", result_a2.error
        assert "SITE_REVISION_CHANGED" in str(result_a2.error)
        status_a, pointer_a = await _workspace_state(database, facts.workspace_a_id)
        assert status_a == "REVIEW"
        assert pointer_a == snapshot_a1["id"]
        async with _owner(database) as owner:
            snapshot_a1_now = await owner.fetchrow(
                "SELECT * FROM control.review_snapshot WHERE id = $1",
                snapshot_a1["id"],
            )
        assert dict(snapshot_a1_now) == snapshot_a1_before

        # --- Re-review of A: naming B's snapshot is a typed stale
        # refusal; the real re-review of A1 re-freezes on the new base.
        response = await _control_post(
            database,
            facts.workspace_a_id,
            "re-review/",
            facts.delegator_id,
            facts.site_id,
            body={"snapshot_id": str(snapshot_b1["id"])},
        )
        assert response.status_code == 409, response.text

        retention_a1_before_re = retention_a1
        response = await _control_post(
            database,
            facts.workspace_a_id,
            "re-review/",
            facts.delegator_id,
            facts.site_id,
            body={"snapshot_id": str(snapshot_a1["id"])},
        )
        assert response.status_code == 202, response.text
        job_a3 = await _claim_worker_job(database, "cvp-rereview-a", _WORKER_KINDS_0834)
        assert job_a3["job_kind"] == "FREEZE"
        result_a3 = await run_freeze_job(pool, _worker_settings(database), job_a3)
        assert result_a3.status == "SUCCEEDED", result_a3.error
        status_a, pointer_a2 = await _workspace_state(database, facts.workspace_a_id)
        assert status_a == "REVIEW"
        assert pointer_a2 is not None and pointer_a2 != snapshot_a1["id"]
        snapshots_a = await _snapshots(database, facts.workspace_a_id)
        assert [row["id"] for row in snapshots_a] == [
            snapshot_a1["id"],
            pointer_a2,
        ]
        snapshot_a2 = await _snapshot_row(database, pointer_a2)
        assert await _snapshot_digest_ok(database, pointer_a2)
        assert _json(snapshot_a2["payload"])["base_site_revision"] == r1
        # A1's stored bytes are exactly as frozen.
        async with _owner(database) as owner:
            snapshot_a1_after = await owner.fetchrow(
                "SELECT * FROM control.review_snapshot WHERE id = $1",
                snapshot_a1["id"],
            )
        assert dict(snapshot_a1_after) == snapshot_a1_before

        retention_a1_after = await _retention_row(database, snapshot_a1["id"])
        assert retention_a1_after == retention_a1_before_re
        retention_a2 = await _retention_row(database, snapshot_a2["id"])
        assert retention_a2 is not None
        assert _json(retention_a2["facts"]) == _json(retention_a1_after["facts"])
        assert retention_a2["facts_digest"] == retention_a1_after["facts_digest"]
        assert snapshot_a1["digest"] != snapshot_a2["digest"]
        assert retention_a2["snapshot_digest"] != retention_a1_after["snapshot_digest"]
        assert await _facts_digest_ok(database, snapshot_a2["id"])

        # The pointer read serves A2; the named A1 read serves the
        # original bytes and digest; cross-workspace and unknown named
        # snapshots take the uniform unavailable behavior.
        response = await _inputs_http(
            database, facts.site_id, facts.workspace_a_id, facts.delegator_id
        )
        assert response.status_code == 200, response.text
        doc = response.json()
        assert doc["snapshot_id"] == str(snapshot_a2["id"])
        assert _json(doc["facts"]) == _json(retention_a2["facts"])
        response = await _inputs_http(
            database,
            facts.site_id,
            facts.workspace_a_id,
            facts.delegator_id,
            snapshot_id=snapshot_a1["id"],
        )
        assert response.status_code == 200, response.text
        doc_named = response.json()
        assert doc_named["snapshot_id"] == str(snapshot_a1["id"])
        assert doc_named["operation_manifest_digest"] == manifest_a1["manifest_digest"]
        assert _json(doc_named["facts"]) == _json(retention_a1_after["facts"])
        assert doc_named["facts_digest"] == retention_a1_after["facts_digest"]
        for cross in (
            (facts.workspace_a_id, snapshot_b1["id"]),
            (facts.workspace_b_id, snapshot_a2["id"]),
            (facts.workspace_a_id, uuid4()),
        ):
            response = await _inputs_http(
                database,
                facts.site_id,
                cross[0],
                facts.delegator_id,
                snapshot_id=cross[1],
            )
            _assert_uniform_404(response)

        # --- A's real human discard: the retained history of both A
        # reviews survives the terminal cleanup.
        response = await _control_post(
            database,
            facts.workspace_a_id,
            "discard/",
            facts.delegator_id,
            facts.site_id,
            body={"acknowledge_discard": True},
        )
        assert response.status_code == 202, response.text
        job_d = await _claim_discard(database, "cvp-discard-a")
        result_d = await run_discard_job(pool, _worker_settings(database), job_d)
        assert result_d.status == "SUCCEEDED", result_d.error
        status_a, pointer_a2 = await _workspace_state(database, facts.workspace_a_id)
        assert status_a == "DISCARDED"
        assert pointer_a2 == snapshot_a2["id"]
        assert await _retention_row(database, snapshot_a1["id"]) == retention_a1_after
        assert await _retention_row(database, snapshot_a2["id"]) == retention_a2
        async with _owner(database) as owner:
            canonical_views = await owner.fetchval(
                "SELECT count(*) FROM content.collection_view_base"
            )
        assert int(canonical_views) == 1, "only B's view is canonical"
        assert (await _revision(database, facts.site_id)) == r1

        # The retained read is not gated on the workspace status: the
        # named A1 read and the A2 pointer read still serve the exact
        # captured bytes after the discard.
        response = await _inputs_http(
            database,
            facts.site_id,
            facts.workspace_a_id,
            facts.delegator_id,
            snapshot_id=snapshot_a1["id"],
        )
        assert response.status_code == 200, response.text
        doc = response.json()
        assert doc["snapshot_id"] == str(snapshot_a1["id"])
        assert _json(doc["facts"]) == _json(retention_a1_after["facts"])
        response = await _inputs_http(
            database, facts.site_id, facts.workspace_a_id, facts.delegator_id
        )
        assert response.status_code == 200, response.text
        assert response.json()["snapshot_id"] == str(snapshot_a2["id"])

        # --- The denial matrix: invisible sites/workspaces/callers take
        # the uniform unavailable behavior; a malformed named snapshot is
        # a 422.
        async with _owner(database) as owner:
            stranger_id = await owner.fetchval(
                "INSERT INTO control.user_account (id, identity_kind,"
                " local_username, local_username_normalized, password_hash,"
                " display_name, status) VALUES (gen_random_uuid(),'LOCAL',"
                " 'RetainedCvp.Stranger','retainedcvp.stranger',$1,'Stranger',"
                " 'ACTIVE') RETURNING id",
                _AGGON2,
            )
            other_site = await owner.fetchval(
                "INSERT INTO control.site (site_key, display_name,"
                " default_locale, component_catalog_version) VALUES"
                " ('retainedcvp-other', 'Other', 'en-US', 'catalog-v1')"
                " RETURNING id"
            )
        response = await _inputs_http(
            database, facts.site_id, uuid4(), facts.delegator_id
        )
        _assert_uniform_404(response)
        response = await _inputs_http(
            database, facts.site_id, facts.workspace_a_id, UUID(str(stranger_id))
        )
        _assert_uniform_404(response)
        response = await _inputs_http(
            database,
            facts.site_id,
            facts.workspace_a_id,
            facts.delegator_id,
            site_override=UUID(str(other_site)),
        )
        _assert_uniform_404(response)

        # A fresh ACTIVE workspace with no review: uniform unavailable.
        _token_c, ws_c = await _freeze_ready_workspace_capability(
            database,
            {"site_id": facts.site_id, "delegator_id": facts.delegator_id},
            MODEL_SCOPES,
            "083-17-a No-Review Workspace",
        )
        response = await _inputs_http(database, facts.site_id, ws_c, facts.delegator_id)
        _assert_uniform_404(response)

        # Malformed named snapshot: the established 422 validation
        # contract.
        adapter, client = await _control_http(database)
        try:
            cookie, csrf = await _session_cookie(adapter, facts.delegator_id)
            path = _READ_ROUTE.format(
                site_id=facts.site_id, workspace_id=facts.workspace_a_id
            )
            response = await client.get(
                f"{path}?snapshot_id=not-a-uuid",
                headers={
                    "cookie": f"{cookie}; slaif_csrf={csrf}",
                    "x-csrf-token": csrf,
                },
            )
            assert response.status_code == 422
        finally:
            await client.aclose()
            await adapter.stop()

        # The read is side-effect free: the surface fingerprint is exact
        # before and after the full method loop (POST/PATCH/DELETE 405).
        async with _owner(database) as owner:
            fingerprint = await owner.fetchrow(
                "SELECT (SELECT count(*) FROM"
                " control.collection_projection_review_retention) AS retention,"
                " (SELECT count(*) FROM control.review_snapshot)"
                " AS snapshots,"
                " (SELECT count(*) FROM control.review_operation_manifest)"
                " AS manifests"
            )
        adapter, client = await _control_http(database)
        try:
            cookie, csrf = await _session_cookie(adapter, facts.delegator_id)
            for method in ("POST", "PATCH", "DELETE"):
                response = await client.request(
                    method,
                    _READ_ROUTE.format(
                        site_id=facts.site_id, workspace_id=facts.workspace_a_id
                    ),
                    headers={
                        "cookie": f"{cookie}; slaif_csrf={csrf}",
                        "x-csrf-token": csrf,
                    },
                )
                assert response.status_code == 405, (method, response.text)
        finally:
            await client.aclose()
            await adapter.stop()
        async with _owner(database) as owner:
            fingerprint_after = await owner.fetchrow(
                "SELECT (SELECT count(*) FROM"
                " control.collection_projection_review_retention) AS retention,"
                " (SELECT count(*) FROM control.review_snapshot)"
                " AS snapshots,"
                " (SELECT count(*) FROM control.review_operation_manifest)"
                " AS manifests"
            )
        assert fingerprint_after == fingerprint
    finally:
        await boundary.stop()
        await pool.close()


# ----------------------------------------------------------------------
# 2. Pre-feature unavailable, captured empty, explicit empty.
# ----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_pre_feature_unavailable_captured_empty_and_explicit_empty(
    agent_site_database: AgentSiteDatabase, tmp_path: Any
) -> None:
    """The three read states are distinct: a pre-feature snapshot is
    ``unavailable``; a review with no covered operations is ``captured``
    with an empty facts array; a covered operation whose explicit
    projection was empty is a served record with the exact empty
    ``projection_fields`` array."""

    database = agent_site_database
    media_root = tmp_path / "media"
    facts = await seed_field_input_pair(database)
    pool = await _worker_pool(database)
    boundary = MediaBoundary(settings=_media_settings(database, media_root))
    try:
        # A no-op workspace: a real freeze of a workspace with no
        # covered collection-view operations captures an empty set.
        _token_c, ws_c = await _freeze_ready_workspace_capability(
            database,
            {"site_id": facts.site_id, "delegator_id": facts.delegator_id},
            MODEL_SCOPES,
            "083-17-a Empty-Capture Workspace",
        )
        result_c, _ = await _freeze_claim_run(
            database,
            workspace_id=ws_c,
            site_id=facts.site_id,
            delegator_id=facts.delegator_id,
            pool=pool,
            claimant="cvp-freeze-empty",
        )
        assert result_c.status == "SUCCEEDED", result_c.error
        status_c, pointer_c = await _workspace_state(database, ws_c)
        assert status_c == "REVIEW"
        assert pointer_c is not None
        snapshot_c = await _snapshot_row(database, pointer_c)
        retention_c = await _retention_row(database, snapshot_c["id"])
        assert retention_c is not None
        assert int(retention_c["fact_count"]) == 0
        assert int(retention_c["facts_bytes"]) == 2
        assert retention_c["facts_digest"] == hashlib.sha256(b"[]").hexdigest()
        assert _json(retention_c["facts"]) == []
        assert await _facts_digest_ok(database, snapshot_c["id"])

        response = await _inputs_http(database, facts.site_id, ws_c, facts.delegator_id)
        assert response.status_code == 200, response.text
        doc = response.json()
        assert doc["status"] == "captured"
        assert doc["schema_version"] == _SCHEMA_VERSION
        assert doc["snapshot_id"] == str(snapshot_c["id"])
        assert int(doc["fact_count"]) == 0
        assert doc["facts"] == []
        assert doc["facts_digest"] == retention_c["facts_digest"]
        assert int(doc["facts_bytes"]) == 2

        # The pre-feature shape: the same snapshot with no retention
        # row is unavailable, and the review document is preserved.
        async with _owner(database) as owner:
            await owner.execute(
                f"DELETE FROM {_RETENTION_TABLE} WHERE snapshot_id = $1",
                snapshot_c["id"],
            )
        response = await _inputs_http(database, facts.site_id, ws_c, facts.delegator_id)
        assert response.status_code == 200, response.text
        doc = response.json()
        assert doc["status"] == "unavailable"
        assert doc["reason"] == "pre_feature_snapshot"
        assert doc["schema_version"] == _SCHEMA_VERSION
        assert doc["snapshot_id"] == str(snapshot_c["id"])
        assert doc["snapshot_digest"] == snapshot_c["digest"]
        assert "facts" not in doc

        adapter, client = await _control_http(database)
        try:
            cookie, csrf = await _session_cookie(adapter, facts.delegator_id)
            review = await client.get(
                f"/api/control/v1/sites/{facts.site_id}/workspaces/{ws_c}/review/",
                headers={
                    "cookie": f"{cookie}; slaif_csrf={csrf}",
                    "x-csrf-token": csrf,
                },
            )
            assert review.status_code == 200, review.text
            assert review.json()["snapshot"]["id"] == str(snapshot_c["id"])
        finally:
            await client.aclose()
            await adapter.stop()

        # --- The explicit empty projection: a real Agent view create
        # whose declared projection is the exact empty array.
        async with _agent_client(database) as client:
            view = await client.post(
                f"/api/agent/v1/collection-views/types/{facts.type_id}",
                json={
                    "type_id": str(facts.type_id),
                    "key": "empty-projection",
                    "filter_spec": {},
                    "sort_spec": {},
                    "projection_spec": {"fields": []},
                    "pagination_spec": {"limit": 10, "offset": 0},
                },
                headers={
                    **_agent_headers(facts.token_a),
                    "Idempotency-Key": "08317-a-view-empty-projection",
                },
            )
            assert view.status_code == 201, view.text
            view_body = view.json()
            empty_view_id = UUID(str(view_body["record"]["id"]))
            empty_view_op = UUID(str(view_body["operation_id"]))
            assert view_body["record"]["projection_spec"]["fields"] == []

        async with _owner(database) as owner:
            empty_fact = await owner.fetchrow(
                f"SELECT * FROM {_FACTS_TABLE} WHERE operation_id = $1",
                empty_view_op,
            )
            fact_a = await owner.fetchrow(
                f"SELECT * FROM {_FACTS_TABLE} WHERE operation_id = $1",
                facts.view_a_operation_id,
            )
        assert empty_fact is not None
        assert _json(empty_fact["projection_fields"]) == []
        assert fact_a is not None

        result_a, _ = await _freeze_claim_run(
            database,
            workspace_id=facts.workspace_a_id,
            site_id=facts.site_id,
            delegator_id=facts.delegator_id,
            pool=pool,
            claimant="cvp-freeze-a",
        )
        assert result_a.status == "SUCCEEDED", result_a.error
        _status_a, pointer_a = await _workspace_state(database, facts.workspace_a_id)
        assert _status_a == "REVIEW"
        assert pointer_a is not None
        snapshot_a = await _snapshot_row(database, pointer_a)
        retention_a = await _retention_row(database, snapshot_a["id"])
        assert retention_a is not None
        assert int(retention_a["fact_count"]) == 2
        assert await _facts_digest_ok(database, snapshot_a["id"])
        records = _json(retention_a["facts"])
        by_op = {record["operation_id"]: record for record in records}
        assert set(by_op) == {
            str(facts.view_a_operation_id),
            str(empty_view_op),
        }
        assert by_op[str(facts.view_a_operation_id)] == _expected_record(
            operation_id=facts.view_a_operation_id,
            principal_id=facts.capability_a_id,
            type_id=facts.type_id,
            view_id=facts.view_a_id,
            projection_fields=_json(fact_a["projection_fields"]),
        )
        # The explicit empty projection is a served record with the
        # exact empty array - distinct from "no record".
        assert by_op[str(empty_view_op)] == _expected_record(
            operation_id=empty_view_op,
            principal_id=facts.capability_a_id,
            type_id=facts.type_id,
            view_id=empty_view_id,
            projection_fields=[],
        )

        response = await _inputs_http(
            database, facts.site_id, facts.workspace_a_id, facts.delegator_id
        )
        assert response.status_code == 200, response.text
        doc = response.json()
        assert doc["status"] == "captured"
        assert int(doc["fact_count"]) == 2
        assert _json(doc["facts"]) == records
    finally:
        await boundary.stop()
        await pool.close()


# ----------------------------------------------------------------------
# 3. Binding refusals leave no partial state.
# ----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_binding_refusals_leave_no_partial_state(
    agent_site_database: AgentSiteDatabase, tmp_path: Any
) -> None:
    """A known inconsistent candidate for a reviewed operation
    refuses the trusted capture before any write (the exact
    completion-identity principal, and the fact row's workspace
    binding), leaves the existing retention row untouched, makes the
    authorized human read uniformly unavailable through the read-time
    identity recheck, and serves the unchanged captured set again
    once the exact stored bytes are restored."""

    database = agent_site_database
    media_root = tmp_path / "media"
    facts = await seed_field_input_pair(database)
    pool = await _worker_pool(database)
    boundary = MediaBoundary(settings=_media_settings(database, media_root))
    try:
        # --- (a) A frozen review with one coherent record; corrupting
        # the manifest identity refuses the capture and the read, and
        # restoring the exact bytes restores the served set.
        result_a, _ = await _freeze_claim_run(
            database,
            workspace_id=facts.workspace_a_id,
            site_id=facts.site_id,
            delegator_id=facts.delegator_id,
            pool=pool,
            claimant="cvp-freeze-a",
        )
        assert result_a.status == "SUCCEEDED", result_a.error
        _status_a, pointer_a = await _workspace_state(database, facts.workspace_a_id)
        assert _status_a == "REVIEW"
        assert pointer_a is not None
        snapshot_a = await _snapshot_row(database, pointer_a)
        retention_a = await _retention_row(database, snapshot_a["id"])
        assert retention_a is not None

        response = await _inputs_http(
            database, facts.site_id, facts.workspace_a_id, facts.delegator_id
        )
        assert response.status_code == 200, response.text
        doc_before = response.json()

        manifest_a = await _manifest_row(database, snapshot_a["id"])
        identities = _json(manifest_a["completion_identities"])
        # Corrupt the principal of the identity of the exact covered
        # operation (a different identity's corruption would not touch
        # the selected record's binding).
        covered_op = str(facts.view_a_operation_id)
        corrupted = []
        for identity in identities:
            identity = dict(identity)
            if identity["operation_id"] == covered_op:
                identity["principal_id"] = str(uuid4())
            corrupted.append(identity)
        assert any(
            record["operation_id"] == covered_op
            for record in _json(retention_a["facts"])
        )
        async with _owner(database) as owner:
            await owner.execute(
                "UPDATE control.review_operation_manifest"
                " SET completion_identities = $1::jsonb WHERE snapshot_id = $2",
                json.dumps(corrupted),
                snapshot_a["id"],
            )
        with pytest.raises(asyncpg.PostgresError) as mismatch_exc:
            await _worker_call(
                database,
                "SELECT control.slaif_review_retain_collection_projection_inputs"
                "($1, $2)",
                facts.workspace_a_id,
                facts.site_id,
            )
        assert "COLLECTION_PROJECTION_RETENTION_BINDING_MISMATCH" in str(
            mismatch_exc.value
        )
        assert mismatch_exc.value.sqlstate == "P0001"
        assert await _retention_row(database, snapshot_a["id"]) == retention_a
        response = await _inputs_http(
            database,
            facts.site_id,
            facts.workspace_a_id,
            facts.delegator_id,
            snapshot_id=snapshot_a["id"],
        )
        _assert_uniform_404(response)
        async with _owner(database) as owner:
            await owner.execute(
                "UPDATE control.review_operation_manifest"
                " SET completion_identities = $1::jsonb WHERE snapshot_id = $2",
                json.dumps(identities),
                snapshot_a["id"],
            )
        response = await _inputs_http(
            database,
            facts.site_id,
            facts.workspace_a_id,
            facts.delegator_id,
            snapshot_id=snapshot_a["id"],
        )
        assert response.status_code == 200, response.text
        assert response.json() == doc_before

        # --- (b) A fact row moved to the sibling workspace is a known
        # divergence: the capture refuses (never silently omits the
        # selected row), and restoring the exact bytes restores the
        # served set.
        async with _owner(database) as owner:
            await owner.execute(
                f"UPDATE {_FACTS_TABLE} SET workspace_id = $1 WHERE operation_id = $2",
                facts.workspace_b_id,
                facts.view_a_operation_id,
            )
        with pytest.raises(asyncpg.PostgresError) as moved_exc:
            await _worker_call(
                database,
                "SELECT control.slaif_review_retain_collection_projection_inputs"
                "($1, $2)",
                facts.workspace_a_id,
                facts.site_id,
            )
        assert "COLLECTION_PROJECTION_RETENTION_BINDING_MISMATCH" in str(
            moved_exc.value
        )
        assert moved_exc.value.sqlstate == "P0001"
        assert await _retention_row(database, snapshot_a["id"]) == retention_a
        async with _owner(database) as owner:
            await owner.execute(
                f"UPDATE {_FACTS_TABLE} SET workspace_id = $1 WHERE operation_id = $2",
                facts.workspace_a_id,
                facts.view_a_operation_id,
            )
        response = await _inputs_http(
            database, facts.site_id, facts.workspace_a_id, facts.delegator_id
        )
        assert response.status_code == 200, response.text
        assert response.json() == doc_before
    finally:
        await boundary.stop()
        await pool.close()


# ----------------------------------------------------------------------
# 4. The exact canonical byte measurement over real reviewed
#    operations.
# ----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_canonical_byte_measurement_matches_retained_facts(
    agent_site_database: AgentSiteDatabase, tmp_path: Any
) -> None:
    """The stored envelope byte count equals the exact pre-assembly
    total re-measured by the owner over the migration's OWN shared
    record projection (the same text the definer measures, so the
    shapes cannot drift), for a real set of reviewed collection-view
    creations: the canonical bytes of every retained record, the two
    array brackets, and one comma per adjacent pair, in the
    deterministic operation order."""

    database = agent_site_database
    media_root = tmp_path / "media"
    facts = await seed_field_input_pair(database)
    pool = await _worker_pool(database)
    boundary = MediaBoundary(settings=_media_settings(database, media_root))
    try:
        # Two further REAL Agent collection-view creates in the same
        # workspace: three genuine reviewed operations in total, each
        # with its own 083/16 fact row.
        extra_ops: list[UUID] = []
        async with _agent_client(database) as client:
            for key in ("cvp-extra-one", "cvp-extra-two"):
                view = await client.post(
                    f"/api/agent/v1/collection-views/types/{facts.type_id}",
                    json={
                        "type_id": str(facts.type_id),
                        "key": key,
                        "filter_spec": {},
                        "sort_spec": {},
                        "projection_spec": {"fields": ["note_tag"]},
                        "pagination_spec": {"limit": 10, "offset": 0},
                    },
                    headers={
                        **_agent_headers(facts.token_a),
                        "Idempotency-Key": f"08317-a-{key}",
                    },
                )
                assert view.status_code == 201, view.text
                body = view.json()
                extra_ops.append(UUID(str(body["operation_id"])))
        result, _ = await _freeze_claim_run(
            database,
            workspace_id=facts.workspace_a_id,
            site_id=facts.site_id,
            delegator_id=facts.delegator_id,
            pool=pool,
            claimant="cvp-freeze-canonical",
        )
        assert result.status == "SUCCEEDED", result.error
        _status, pointer = await _workspace_state(database, facts.workspace_a_id)
        assert _status == "REVIEW"
        assert pointer is not None
        snapshot = await _snapshot_row(database, pointer)
        retention = await _retention_row(database, snapshot["id"])
        assert retention is not None
        assert int(retention["fact_count"]) == 3
        assert await _facts_digest_ok(database, snapshot["id"])

        # The owner re-measures the exact pre-assembly total over the
        # migration's OWN shared record projection (imported from the
        # 084_001 module, never re-typed here): the production
        # pre-aggregation formula - the canonical bytes of every
        # record plus the two brackets and one comma per adjacent
        # pair, measured in its own statement before any
        # aggregation.
        measure_sql = (
            "SELECT n, total FROM ("
            "SELECT count(*) AS n,"
            " coalesce(sum(octet_length(convert_to("
            " control.slaif_canonical_jsonb_text(rows.rec), 'UTF8'))), 0)"
            " + 2 + GREATEST(coalesce(count(*), 0) - 1, 0) AS total"
            " FROM (SELECT operation_ids AS man_ops,"
            " completion_identities AS man_identities"
            " FROM control.review_operation_manifest"
            " WHERE snapshot_id = $1) AS man"
            f" CROSS JOIN LATERAL ({_M084._RECORD_PROJECTION_SQL})"
            " AS rows(rec, operation_id)"
            ") AS t"
        )
        async with _owner(database) as owner:
            row = await owner.fetchrow(measure_sql, snapshot["id"])
        assert int(row["n"]) == 3
        # The stored byte count IS the exact pre-assembly total: the
        # post-assembly equality invariant the definer enforces,
        # re-measured independently.
        assert int(retention["facts_bytes"]) == int(row["total"])
        # This real set sits far inside both production ceilings; the
        # boundary gates themselves are the reviewed migration
        # statements (this case proves the measurement, not a
        # boundary crossing).
        assert int(row["n"]) <= _M084._MAX_RETAINED_RECORDS
        assert int(row["total"]) < _M084._MAX_RETAINED_FACTS_BYTES

        # Deterministic order: the served array is the native UUID
        # order of the reviewed operations, and the served count,
        # bytes and digest are the stored (verified) values.
        response = await _inputs_http(
            database, facts.site_id, facts.workspace_a_id, facts.delegator_id
        )
        assert response.status_code == 200, response.text
        doc = response.json()
        ops = [UUID(f["operation_id"]) for f in doc["facts"]]
        assert ops == sorted(ops)
        assert set(ops) == {facts.view_a_operation_id, *extra_ops}
        assert int(doc["fact_count"]) == 3
        assert int(doc["facts_bytes"]) == int(retention["facts_bytes"])
        assert doc["facts_digest"] == retention["facts_digest"]
    finally:
        await boundary.stop()
        await pool.close()


# ----------------------------------------------------------------------
# 5. A late retention fault rolls the whole freeze back.
# ----------------------------------------------------------------------

_FAULT_TABLE_SQL = (
    "CREATE TABLE control.fixture_cv_retention_fault (armed boolean NOT NULL)"
)
_FAULT_FUNC_SQL = """
CREATE FUNCTION control.slaif_cv_retention_fault()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog AS $fn$
BEGIN
    IF (SELECT bool_or(armed)
        FROM control.fixture_cv_retention_fault) THEN
        RAISE EXCEPTION 'FIXTURE_CV_RETENTION_FAULT'
            USING ERRCODE = 'P0001';
    END IF;
    RETURN NEW;
END;
$fn$
"""
_FAULT_TRIGGER_SQL = (
    "CREATE TRIGGER cvp_retention_fault_trg"
    " AFTER INSERT ON control.collection_projection_review_retention"
    " FOR EACH ROW EXECUTE FUNCTION control.slaif_cv_retention_fault()"
)
_FAULT_DROP_TRIGGER_SQL = (
    "DROP TRIGGER cvp_retention_fault_trg"
    " ON control.collection_projection_review_retention"
)
_FAULT_DROP_FUNC_SQL = "DROP FUNCTION control.slaif_cv_retention_fault()"
_FAULT_DROP_TABLE_SQL = "DROP TABLE control.fixture_cv_retention_fault"


@pytest.mark.asyncio
async def test_freeze_fault_after_manifest_staging_rolls_back_atomically(
    agent_site_database: AgentSiteDatabase, tmp_path: Any
) -> None:
    """A fault landing in the retention INSERT after the manifest
    staging rolls the whole locked freeze transaction back: no
    snapshot, no manifest, no retention, the workspace stays
    FREEZING with the pointer unset and the facts intact; the retry
    captures exactly one correctly bound record."""

    database = agent_site_database
    media_root = tmp_path / "media"
    facts = await seed_field_input_pair(database)
    pool = await _worker_pool(database)
    boundary = MediaBoundary(settings=_media_settings(database, media_root))
    try:
        async with _owner(database) as owner:
            fact_before = await owner.fetchrow(
                f"SELECT * FROM {_FACTS_TABLE} WHERE operation_id = $1",
                facts.view_a_operation_id,
            )
            await owner.execute(_FAULT_TABLE_SQL)
            await owner.execute(_FAULT_FUNC_SQL)
            await owner.execute(_FAULT_TRIGGER_SQL)
            await owner.execute(
                "INSERT INTO control.fixture_cv_retention_fault (armed) VALUES (true)"
            )
        try:
            result, _ = await _freeze_claim_run(
                database,
                workspace_id=facts.workspace_a_id,
                site_id=facts.site_id,
                delegator_id=facts.delegator_id,
                pool=pool,
                claimant="cvp-freeze-fault",
            )
        finally:
            async with _owner(database) as owner:
                await owner.execute(
                    "UPDATE control.fixture_cv_retention_fault SET armed = false"
                )
        assert result.status == "FAILED", result.error
        assert "COLLECTION_PROJECTION_RETENTION_FAILED" in str(result.error)
        status_a, pointer_a = await _workspace_state(database, facts.workspace_a_id)
        assert status_a == "FREEZING"
        assert pointer_a is None
        assert await _snapshots(database, facts.workspace_a_id) == []
        async with _owner(database) as owner:
            manifests = await owner.fetchval(
                "SELECT count(*) FROM control.review_operation_manifest"
                " WHERE workspace_id = $1",
                facts.workspace_a_id,
            )
            retention = await owner.fetchval(
                f"SELECT count(*) FROM {_RETENTION_TABLE} WHERE workspace_id = $1",
                facts.workspace_a_id,
            )
            fact_after = await owner.fetchrow(
                f"SELECT * FROM {_FACTS_TABLE} WHERE operation_id = $1",
                facts.view_a_operation_id,
            )
        assert int(manifests) == 0
        assert int(retention) == 0
        assert fact_after == fact_before

        # The retry captures exactly one correctly bound record.
        result_retry, _ = await _freeze_claim_run(
            database,
            workspace_id=facts.workspace_a_id,
            site_id=facts.site_id,
            delegator_id=facts.delegator_id,
            pool=pool,
            claimant="cvp-freeze-retry",
        )
        assert result_retry.status == "SUCCEEDED", result_retry.error
        status_a, pointer_a = await _workspace_state(database, facts.workspace_a_id)
        assert status_a == "REVIEW"
        assert pointer_a is not None
        snapshot = await _snapshot_row(database, pointer_a)
        retention = await _retention_row(database, snapshot["id"])
        assert retention is not None
        manifest = await _manifest_row(database, snapshot["id"])
        assert retention["snapshot_digest"] == snapshot["digest"]
        assert retention["operation_manifest_digest"] == manifest["manifest_digest"]
        assert int(retention["fact_count"]) == 1
        assert await _facts_digest_ok(database, snapshot["id"])
        assert _json(retention["facts"]) == [
            _expected_record(
                operation_id=facts.view_a_operation_id,
                principal_id=facts.capability_a_id,
                type_id=facts.type_id,
                view_id=facts.view_a_id,
                projection_fields=_json(fact_after["projection_fields"]),
            )
        ]
    finally:
        async with _owner(database) as owner:
            await owner.execute(_FAULT_DROP_TRIGGER_SQL)
            await owner.execute(_FAULT_DROP_FUNC_SQL)
            await owner.execute(_FAULT_DROP_TABLE_SQL)
        await boundary.stop()
        await pool.close()


# ----------------------------------------------------------------------
# 6. Authority boundaries and the safe conditional downgrade.
# ----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_retention_authority_boundaries_and_downgrade(
    agent_site_database: AgentSiteDatabase, tmp_path: Any
) -> None:
    """The retention surface is owner-restricted with the exact
    worker/control EXECUTE grants; the operator downgrade stays behind
    the 081 ratchet; the direct 084_001 downgrade refuses with rows
    and rolls back safely when empty, and the re-upgrade restores the
    surface and grants."""

    database = agent_site_database
    media_root = tmp_path / "media"
    # The 087_001 direct-downgrade ratchet makes every head at or
    # above 087_001 a dead end for the raw chain under test, so this
    # historical 084 subject is staged at its own released head.
    facts = await seed_field_input_pair(database, historical_head="086_001")
    pool = await _worker_pool(database)
    boundary = MediaBoundary(settings=_media_settings(database, media_root))
    capture_sig = "control.slaif_review_retain_collection_projection_inputs(uuid, uuid)"
    read_sig = (
        "control.slaif_review_collection_projection_inputs_read(uuid, uuid, uuid, uuid)"
    )
    try:
        result, _ = await _freeze_claim_run(
            database,
            workspace_id=facts.workspace_a_id,
            site_id=facts.site_id,
            delegator_id=facts.delegator_id,
            pool=pool,
            claimant="cvp-freeze-authority",
        )
        assert result.status == "SUCCEEDED", result.error
        async with _owner(database) as owner:
            head = await owner.fetchval(
                "SELECT version_num::text FROM control.alembic_version"
            )
        assert head == "086_001"
        _status_a, pointer_a = await _workspace_state(database, facts.workspace_a_id)
        assert _status_a == "REVIEW"
        assert pointer_a is not None
        retention = await _retention_row(database, pointer_a)
        assert retention is not None

        # Table: owner-only (no runtime role may read or write).
        async with _owner(database) as owner:
            for role in ROLE_NAMES:
                if role == OWNER_ROLE:
                    continue
                for privilege in ("SELECT", "INSERT", "UPDATE"):
                    granted = await owner.fetchval(
                        f"SELECT has_table_privilege($1, '{_RETENTION_TABLE}', $2)",
                        role,
                        privilege,
                    )
                    assert not granted, (role, privilege)
            for privilege in ("SELECT", "INSERT", "UPDATE"):
                owner_granted = await owner.fetchval(
                    "SELECT has_table_privilege(current_user,"
                    f" '{_RETENTION_TABLE}', $1)",
                    privilege,
                )
                assert owner_granted, privilege

        # Definers: the exact EXECUTE grants, nothing else.  The owner
        # role is the implicit function owner and is not a runtime
        # grant; every other role must be denied.
        async with _owner(database) as owner:
            for role in ROLE_NAMES:
                if role == OWNER_ROLE:
                    continue
                capture_ok = await owner.fetchval(
                    "SELECT has_function_privilege($1, $2, 'EXECUTE')",
                    role,
                    capture_sig,
                )
                read_ok = await owner.fetchval(
                    "SELECT has_function_privilege($1, $2, 'EXECUTE')",
                    role,
                    read_sig,
                )
                assert bool(capture_ok) is (role == "slaif_review_worker")
                assert bool(read_ok) is (role == "slaif_control")

        # The role logins themselves prove the denial at the server.
        control_login, control_password = database.credentials["slaif_control"]
        connection = await asyncpg.connect(
            dsn=_dsn(database, control_login, control_password)
        )
        try:
            with pytest.raises(asyncpg.PostgresError):
                await connection.fetchval(
                    "SELECT control.slaif_review_retain_collection_projection_inputs"
                    "($1, $2)",
                    facts.workspace_a_id,
                    facts.site_id,
                )
        finally:
            await connection.close()
        worker_login, worker_password = database.credentials["slaif_review_worker"]
        connection = await asyncpg.connect(
            dsn=_dsn(database, worker_login, worker_password)
        )
        try:
            with pytest.raises(asyncpg.PostgresError):
                await connection.fetchval(
                    "SELECT control.slaif_review_collection_projection_inputs_read"
                    "($1, $2, $3, $4)",
                    facts.workspace_a_id,
                    facts.site_id,
                    uuid4(),
                    facts.delegator_id,
                )
        finally:
            await connection.close()

        # The operator path: the 081 retained-heading-facts ratchet
        # still refuses first on a hardened deployment.
        with pytest.raises(BootstrapStateError, match="retained heading review facts"):
            await downgrade(database.settings)
        async with _owner(database) as owner:
            head = await owner.fetchval(
                "SELECT version_num::text FROM control.alembic_version"
            )
        assert head == "086_001"

        # Test-only arrangement of the historical fixture shape: the
        # 083_001 ratchet under test predates the 086/085 retention and
        # capture surfaces, and their downgrade guards each refuse on
        # ANY retained/recorded row.  The real freeze above retained
        # exactly the genuine 085 fact of workspace A's reviewed field
        # PATCH (workspace B's sibling fact is never selected), and
        # the real field PATCHes recorded exactly the two decisive
        # facts, so each helper asserts the exact recorded shape and
        # removes only those provably-recorded rows; the 086 and 085
        # steps then pass through the chain to the 084 step under
        # test.  The 083_001 facts and the 084 retention row are
        # preserved untouched.
        await arrange_pre086_retention_shape(
            database.settings.resolved_owner_dsn(),
            expected_database=database.name,
            snapshot_ids=[pointer_a],
            expected_facts={
                pointer_a: [
                    {
                        "operation_id": str(facts.patch_a_operation_id),
                        "family": "agent",
                        "principal_type": "capability",
                        "principal_id": str(facts.capability_a_id),
                        "type_id": str(facts.type_id),
                        "field_id": str(facts.counter_field_id),
                        "localized_before": facts.counter_base_localized,
                        "definition_version_before": (
                            facts.counter_base_definition_version
                        ),
                        "localized_after": facts.patch_a_localized_observed,
                        "definition_version_after": (
                            facts.patch_a_definition_version_observed
                        ),
                    }
                ],
            },
        )
        await arrange_pre085_field_effect_shape(
            database.settings.resolved_owner_dsn(),
            expected_database=database.name,
            site_id=facts.site_id,
            type_id=facts.type_id,
            field_id=facts.counter_field_id,
            expected=[
                FieldEffectExpectation(
                    operation_id=facts.patch_a_operation_id,
                    workspace_id=facts.workspace_a_id,
                    capability_id=facts.capability_a_id,
                    localized_before=facts.counter_base_localized,
                    definition_version_before=facts.counter_base_definition_version,
                    localized_after=facts.patch_a_localized_observed,
                    definition_version_after=(
                        facts.patch_a_definition_version_observed
                    ),
                ),
                FieldEffectExpectation(
                    operation_id=facts.patch_b_operation_id,
                    workspace_id=facts.workspace_b_id,
                    capability_id=facts.capability_b_id,
                    localized_before=facts.counter_base_localized,
                    definition_version_before=facts.counter_base_definition_version,
                    localized_after=facts.patch_b_localized_observed,
                    definition_version_after=(
                        facts.patch_b_definition_version_observed
                    ),
                ),
            ],
        )

        # Direct downgrade with rows: refused under the retention lock,
        # head and every row exactly as found.
        retention_before = retention
        with pytest.raises(DBAPIError) as exc_info:
            await run_migration(
                database.settings.resolved_owner_dsn(),
                expected_database=database.name,
                operation="downgrade",
                revision="083_001",
            )
        underlying = exc_info.value.orig
        assert "COLLECTION_PROJECTION_RETENTION_DOWNGRADE_UNSUPPORTED" in str(
            underlying
        )
        assert getattr(underlying, "sqlstate", None) == "P0001"
        async with _owner(database) as owner:
            head = await owner.fetchval(
                "SELECT version_num::text FROM control.alembic_version"
            )
            intact = await owner.fetchval(f"SELECT count(*) FROM {_RETENTION_TABLE}")
            surface = await owner.fetchval(
                f"SELECT to_regclass('{_RETENTION_TABLE}') IS NOT NULL"
                " AND to_regprocedure($1) IS NOT NULL"
                " AND to_regprocedure($2) IS NOT NULL",
                capture_sig,
                read_sig,
            )
        assert head == "086_001"
        assert int(intact) == 1
        assert surface is True
        assert (
            await _retention_row(database, retention_before["snapshot_id"])
            == retention_before
        )

        # Empty table: the safe conditional rollback drops exactly the
        # new artifacts and leaves the 083 surface intact.
        async with _owner(database) as owner:
            await owner.execute(f"DELETE FROM {_RETENTION_TABLE}")
        await run_migration(
            database.settings.resolved_owner_dsn(),
            expected_database=database.name,
            operation="downgrade",
            revision="083_001",
        )
        async with _owner(database) as owner:
            head = await owner.fetchval(
                "SELECT version_num::text FROM control.alembic_version"
            )
            gone = await owner.fetchval(
                f"SELECT to_regclass('{_RETENTION_TABLE}') IS NULL"
                " AND to_regprocedure($1) IS NULL"
                " AND to_regprocedure($2) IS NULL",
                capture_sig,
                read_sig,
            )
            legacy = await owner.fetchval(
                "SELECT to_regclass('audit.collection_view_field_input')"
                " IS NOT NULL"
                " AND to_regprocedure("
                " 'content.slaif_agent_collection_view_query_validate_facts"
                "(uuid,jsonb,jsonb,jsonb,jsonb)') IS NOT NULL"
            )
        assert head == "083_001"
        assert gone is True
        assert legacy is True

        # The re-upgrade restores the surface and the exact grants.
        await run_migration(
            database.settings.resolved_owner_dsn(),
            expected_database=database.name,
            operation="upgrade",
            revision="084_001",
        )
        async with _owner(database) as owner:
            head = await owner.fetchval(
                "SELECT version_num::text FROM control.alembic_version"
            )
            surface = await owner.fetchval(
                f"SELECT to_regclass('{_RETENTION_TABLE}') IS NOT NULL"
                " AND to_regprocedure($1) IS NOT NULL"
                " AND to_regprocedure($2) IS NOT NULL",
                capture_sig,
                read_sig,
            )
            worker_grant = await owner.fetchval(
                "SELECT has_function_privilege('slaif_review_worker', $1, 'EXECUTE')",
                capture_sig,
            )
            control_grant = await owner.fetchval(
                "SELECT has_function_privilege('slaif_control', $1, 'EXECUTE')",
                read_sig,
            )
            other_grant = await owner.fetchval(
                "SELECT has_function_privilege('slaif_agent_runtime', $1,"
                " 'EXECUTE') OR has_function_privilege("
                " 'slaif_agent_runtime', $2, 'EXECUTE')",
                capture_sig,
                read_sig,
            )
        assert head == "084_001"
        assert surface is True
        assert worker_grant is True
        assert control_grant is True
        assert not other_grant
    finally:
        await boundary.stop()
        await pool.close()


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------


def _agent_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@asynccontextmanager
async def _agent_client(
    database: AgentSiteDatabase,
) -> AsyncIterator[httpx.AsyncClient]:
    """A fresh in-process Agent API client (one per call)."""

    app = create_agent_app(
        settings=ServiceSettings.for_test(),
        database_settings=_agent_settings(database),
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://agent.test"
        ) as client:
            yield client
