"""083-16-a: the field inputs used by Agent collection projection validation.

Native PostgreSQL integration coverage for the 083_001 capture:

1. the exact bounded fact record the deciding projection validation used,
   bound to the exact server operation and created view, for two genuine
   workspaces whose version counters are equal but whose effective rows
   differ (the localized decision);
2. a real late rollback leaving no committed view, fact or completion;
3. terminal accept/discard cleanup preserving the covered operation's facts
   and publishing the view canonically;
4. the safe conditional downgrade (empty table rolls back the exact legacy
   body) and the recorded-facts ratchet (refusal at both the operator and the
   direct Alembic level).
"""

from __future__ import annotations

import importlib
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import quote
from uuid import UUID, uuid4

import asyncpg
import httpx
import pytest
from conftest import AgentSiteDatabase
from cv_field_input_fixture import (
    COUNTER_FIELD_KEY,
    MODEL_SCOPES,
    PROJECTION_FIELDS,
    STABLE_FIELD_KEY,
    seed_field_input_pair,
)
from pre085_field_effect_arrangement import (
    FieldEffectExpectation,
    arrange_pre085_field_effect_shape,
)
from slaif_agent_site.agent_api.app import create_app as create_agent_app
from slaif_agent_site.bootstrap.service import (
    BootstrapStateError,
    downgrade,
)
from slaif_agent_site.config import ServiceSettings
from slaif_agent_site.db.connections import owner_connection
from slaif_agent_site.db.migrations import run_migration
from slaif_agent_site.review_worker.accept_job import MediaBoundary, run_accept_job
from sqlalchemy.exc import DBAPIError
from test_agent_mutations import (
    _agent_settings,
    _reconcile_historical,
    _workspace_capability,
)
from test_freeze_review_snapshot import (
    _claim_accept_job,
    _freeze_claim_run,
    _worker_pool,
    _worker_settings,
)
from test_real_human_accept import _enqueue_bound_accept, _media_settings

_FACTS_TABLE = "audit.collection_view_field_input"

# Bound to the real 085_001 migration source: the row-effect
# surface names are the single source of truth for the
# restore proof (the test never re-types them).
_M085 = importlib.import_module(
    "slaif_agent_site.db.alembic.versions.085_001_field_definition_patch_row_effect"
)
_SCHEMA_VERSION = "collection-view-field-input/v1"
_CREATE_SIGNATURE = (
    "content.slaif_agent_collection_view_create(uuid,uuid,text,jsonb,jsonb,jsonb,"
    "jsonb,integer)"
)
_VALIDATOR_SIGNATURE = (
    "content.slaif_agent_collection_view_query_validate_facts"
    "(uuid,jsonb,jsonb,jsonb,jsonb)"
)
_CHECK_SIGNATURE = "control.slaif_collection_view_field_input_completion_check()"

# The exact runtime roles the 083_001 grant surface denies (no facts access).
_DENY_ROLES: tuple[str, ...] = (
    "slaif_control",
    "slaif_editor_runtime",
    "slaif_agent_runtime",
    "slaif_reviewer",
    "slaif_review_worker",
    "slaif_public_reader",
    "slaif_preview_reader",
    "slaif_scheduler",
    "slaif_media",
    "slaif_gc",
)

# Test-only late-rollback barrier (fixture objects only, removed in finally).
_LATE_FAULT_TABLE_SQL = (
    "CREATE TABLE control.cv_field_input_late_fault (workspace_id uuid PRIMARY KEY)"
)
_LATE_FAULT_FUNC_SQL = """
CREATE FUNCTION control.slaif_cv_field_input_late_fault()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog AS $fn$
BEGIN
    IF EXISTS (
        SELECT 1 FROM control.cv_field_input_late_fault
        WHERE workspace_id = NEW.workspace_id
    ) THEN
        RAISE EXCEPTION 'CV_FIELD_INPUT_LATE_ROLLBACK'
            USING ERRCODE = 'P0001';
    END IF;
    RETURN NEW;
END;
$fn$
"""
_LATE_FAULT_TRIGGER_SQL = (
    "CREATE TRIGGER cv_field_input_late_fault_trg"
    " AFTER INSERT ON audit.mutation_completion"
    " FOR EACH ROW EXECUTE FUNCTION control.slaif_cv_field_input_late_fault()"
)
_LATE_FAULT_DROP_TRIGGER_SQL = (
    "DROP TRIGGER cv_field_input_late_fault_trg ON audit.mutation_completion"
)
_LATE_FAULT_DROP_FUNC_SQL = "DROP FUNCTION control.slaif_cv_field_input_late_fault()"
_LATE_FAULT_DROP_TABLE_SQL = "DROP TABLE control.cv_field_input_late_fault"


def _owner(database: AgentSiteDatabase) -> Any:
    return owner_connection(
        database.settings.resolved_owner_dsn(), expected_database=database.name
    )


def _json(value: Any) -> Any:
    """Decode a jsonb value whether asyncpg returned it as text or a dict."""
    if isinstance(value, (str, bytes)):
        return json.loads(value)
    return value


@asynccontextmanager
async def _agent_client(
    database: AgentSiteDatabase,
) -> AsyncIterator[httpx.AsyncClient]:
    app = create_agent_app(
        settings=ServiceSettings.for_test(),
        database_settings=_agent_settings(database),
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://agent.test"
        ) as client:
            yield client


def _view_body(
    type_id: UUID, key: str, projection_spec: dict[str, Any]
) -> dict[str, Any]:
    return {
        "type_id": str(type_id),
        "key": key,
        "filter_spec": {},
        "sort_spec": {},
        "projection_spec": projection_spec,
        "pagination_spec": {"limit": 10, "offset": 0},
    }


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _list_view_keys(
    client: httpx.AsyncClient, token: str, type_id: UUID
) -> list[str]:
    """The authorized in-workspace collection-view list (real COW read)."""
    response = await client.get(
        f"/api/agent/v1/collection-views/types/{type_id}",
        headers=_headers(token),
    )
    assert response.status_code == 200, response.text
    return [record["key"] for record in response.json()]


def _fact_row_snapshot(record: dict[str, Any]) -> dict[str, Any]:
    """A canonical, order-insensitive snapshot of one facts record."""
    fields = _json(record["projection_fields"])
    return {
        "operation_id": record["operation_id"],
        "schema_version": record["schema_version"],
        "site_id": record["site_id"],
        "workspace_id": record["workspace_id"],
        "type_id": record["type_id"],
        "view_id": record["view_id"],
        "fields": sorted(
            (
                {
                    "field_id": f["field_id"],
                    "field_key": f["field_key"],
                    "definition_version": f["definition_version"],
                    "localized": f["localized"],
                }
                for f in fields
            ),
            key=lambda item: item["field_key"],
        ),
    }


@pytest.mark.asyncio
async def test_083_16a_captures_exact_projection_field_inputs(
    agent_site_database: AgentSiteDatabase,
) -> None:
    """The deciding projection read records the exact bounded field facts."""

    database = agent_site_database
    facts = await seed_field_input_pair(database)

    async with _owner(database) as owner:
        rows = await owner.fetch(f"SELECT * FROM {_FACTS_TABLE} ORDER BY operation_id")
    by_op = {row["operation_id"]: row for row in rows}
    # Exactly one record per covered view operation; the field PATCHes and
    # any non-explicit projection leave no record.
    assert set(by_op) == {facts.view_a_operation_id, facts.view_b_operation_id}

    for row in rows:
        assert row["site_id"] == facts.site_id
        assert row["type_id"] == facts.type_id
        assert row["schema_version"] == _SCHEMA_VERSION
        assert row["occurred_at"] is not None

    a = by_op[facts.view_a_operation_id]
    b = by_op[facts.view_b_operation_id]
    assert a["workspace_id"] == facts.workspace_a_id
    assert b["workspace_id"] == facts.workspace_b_id
    assert a["view_id"] == facts.view_a_id
    assert b["view_id"] == facts.view_b_id

    def field_map(record: dict[str, Any]) -> dict[str, dict[str, Any]]:
        return {f["field_key"]: f for f in _json(record["projection_fields"])}

    fa, fb = field_map(a), field_map(b)
    # Only the fields actually validated produce facts; the unreferenced
    # type field never appears.
    assert set(fa) == set(PROJECTION_FIELDS)
    assert set(fb) == set(PROJECTION_FIELDS)

    # Workspace A observed note_body localized=true; B observed false, at
    # equal definition_version counters (the point of the scenario).
    assert fa[COUNTER_FIELD_KEY]["field_id"] == str(facts.counter_field_id)
    assert fa[COUNTER_FIELD_KEY]["definition_version"] == (
        facts.patch_a_definition_version_observed
    )
    assert fa[COUNTER_FIELD_KEY]["localized"] is True
    assert fa[STABLE_FIELD_KEY]["field_id"] == str(facts.stable_field_id)
    assert fa[STABLE_FIELD_KEY]["definition_version"] == 1
    assert fa[STABLE_FIELD_KEY]["localized"] is False

    assert fb[COUNTER_FIELD_KEY]["definition_version"] == (
        facts.patch_b_definition_version_observed
    )
    assert fb[COUNTER_FIELD_KEY]["localized"] is False
    assert fb[STABLE_FIELD_KEY]["localized"] is False

    # Equal counters, differing effective localized fact: the fixture's
    # public GET re-reads prove the divergence from independent observation.
    assert (
        fa[COUNTER_FIELD_KEY]["definition_version"]
        == (fb[COUNTER_FIELD_KEY]["definition_version"])
    )
    assert fa[COUNTER_FIELD_KEY] != fb[COUNTER_FIELD_KEY]
    assert fa[STABLE_FIELD_KEY] == fb[STABLE_FIELD_KEY]

    snapshot_a = _fact_row_snapshot(a)

    # --- Idempotent replay: same key + body returns the stored 201 (the
    #     original view and operation) and no duplicate fact record.
    replay_body = _view_body(
        facts.type_id, "08316-a-view", {"fields": list(PROJECTION_FIELDS)}
    )
    async with _agent_client(database) as client:
        replay = await client.post(
            f"/api/agent/v1/collection-views/types/{facts.type_id}",
            json=replay_body,
            headers={**_headers(facts.token_a), "Idempotency-Key": "08316-a-view-a"},
        )
        # A successful POST replay returns the stored 201 body: the SAME
        # view and operation as the original create, not a new write.
        assert replay.status_code == 201, replay.text
        replay_doc = replay.json()
        assert replay_doc["operation_id"] == str(facts.view_a_operation_id)
        assert replay_doc["record"]["id"] == str(facts.view_a_id)
    async with _owner(database) as owner:
        replay_count = await owner.fetchval(f"SELECT count(*) FROM {_FACTS_TABLE}")
        replay_row = await owner.fetchrow(
            f"SELECT * FROM {_FACTS_TABLE} WHERE operation_id = $1",
            facts.view_a_operation_id,
        )
    assert int(replay_count) == 2
    assert _fact_row_snapshot(replay_row) == snapshot_a

    # --- A view UPDATE goes through the update (not create) definer: the
    #     covered record set is unchanged.
    async with _agent_client(database) as client:
        updated = await client.patch(
            f"/api/agent/v1/collection-views/{facts.view_a_id}",
            json={
                "expected_row_version": facts.view_a_row_version,
                "pagination_spec": {"limit": 20, "offset": 0},
            },
            headers={**_headers(facts.token_a), "Idempotency-Key": "08316-a-view-upd"},
        )
        assert updated.status_code == 200, updated.text
    async with _owner(database) as owner:
        after_update = await owner.fetch(
            f"SELECT operation_id FROM {_FACTS_TABLE} ORDER BY operation_id"
        )
    assert {row["operation_id"] for row in after_update} == {
        facts.view_a_operation_id,
        facts.view_b_operation_id,
    }

    # --- A subsequent legal field edit leaves the covered operation's
    #     captured facts byte-for-byte unchanged.
    async with _agent_client(database) as client:
        edited = await client.patch(
            f"/api/agent/v1/content-model/types/{facts.type_id}"
            f"/fields/{facts.counter_field_id}",
            json={
                "localized": True,
                "expected_definition_version": (
                    facts.patch_a_definition_version_observed
                ),
            },
            headers={**_headers(facts.token_a), "Idempotency-Key": "08316-a-edit"},
        )
        assert edited.status_code == 200, edited.text
    async with _owner(database) as owner:
        after_edit = await owner.fetchrow(
            f"SELECT * FROM {_FACTS_TABLE} WHERE operation_id = $1",
            facts.view_a_operation_id,
        )
    assert after_edit is not None
    assert _fact_row_snapshot(after_edit) == snapshot_a

    # --- Authority: ordinary runtime principals cannot read/create the
    #     facts, and the capture functions are owner-only.
    for role in _DENY_ROLES:
        conn = await _real_login(database, role)
        try:
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await conn.fetchval(f"SELECT count(*) FROM {_FACTS_TABLE}")
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await conn.execute(
                    f"INSERT INTO {_FACTS_TABLE}"
                    " (operation_id, site_id, workspace_id, type_id,"
                    " view_id, projection_fields)"
                    " VALUES (gen_random_uuid(), $1, $2, $3, $4, '[]'::jsonb)",
                    facts.site_id,
                    facts.workspace_a_id,
                    facts.type_id,
                    facts.view_a_id,
                )
        finally:
            await conn.close()

    async with _owner(database) as owner:
        for role in _DENY_ROLES:
            assert (
                await owner.fetchval(
                    "SELECT has_function_privilege($1, $2, 'EXECUTE')",
                    role,
                    _VALIDATOR_SIGNATURE,
                )
                is False
            )
            assert (
                await owner.fetchval(
                    "SELECT has_function_privilege($1, $2, 'EXECUTE')",
                    role,
                    _CHECK_SIGNATURE,
                )
                is False
            )
        assert (
            await owner.fetchval(
                "SELECT has_table_privilege('slaif_owner', $1, 'SELECT')",
                _FACTS_TABLE,
            )
            is True
        )

    # --- Explicit empty projection, bare projection and a rejected
    #     projection in one fresh full-scope workspace: only the explicit
    #     empty array records; the bare and the rejected create nothing.
    seeded = await _seeded(database)
    token_full, workspace_full = await _workspace_capability(
        database, seeded, MODEL_SCOPES, "083-16-a projection edge cases"
    )
    async with _agent_client(database) as client:
        empty = await client.post(
            f"/api/agent/v1/collection-views/types/{facts.type_id}",
            json=_view_body(facts.type_id, "08316-a-empty", {"fields": []}),
            headers={**_headers(token_full), "Idempotency-Key": "08316-a-empty"},
        )
        assert empty.status_code == 201, empty.text
        empty_id = UUID(empty.json()["record"]["id"])

        bare = await client.post(
            f"/api/agent/v1/collection-views/types/{facts.type_id}",
            json=_view_body(facts.type_id, "08316-a-bare", {}),
            headers={**_headers(token_full), "Idempotency-Key": "08316-a-bare"},
        )
        assert bare.status_code == 201, bare.text
        bare_id = UUID(bare.json()["record"]["id"])

        bogus = await client.post(
            f"/api/agent/v1/collection-views/types/{facts.type_id}",
            json=_view_body(facts.type_id, "08316-a-bogus", {"fields": ["nope"]}),
            headers={**_headers(token_full), "Idempotency-Key": "08316-a-bogus"},
        )
        # The unknown field is refused by the domain projection validation
        # before the definer, so no view, record or completion is committed.
        assert bogus.status_code == 422, bogus.text

        keys = await _list_view_keys(client, token_full, facts.type_id)
    assert keys == sorted(["08316-a-empty", "08316-a-bare"])

    async with _owner(database) as owner:
        empty_record = await owner.fetchrow(
            f"SELECT * FROM {_FACTS_TABLE} WHERE view_id = $1", empty_id
        )
        bare_record = await owner.fetchval(
            f"SELECT count(*) FROM {_FACTS_TABLE} WHERE view_id = $1", bare_id
        )
        ws_facts = await owner.fetchval(
            f"SELECT count(*) FROM {_FACTS_TABLE} WHERE workspace_id = $1",
            workspace_full,
        )
        ws_completions = await owner.fetchval(
            "SELECT count(*) FROM audit.mutation_completion WHERE workspace_id = $1",
            workspace_full,
        )
    assert empty_record is not None
    assert _json(empty_record["projection_fields"]) == []
    assert int(bare_record) == 0
    assert int(ws_facts) == 1
    # Two successful creates (empty, bare) committed; the rejected create
    # committed no completion.
    assert int(ws_completions) == 2

    # --- A capability lacking collection-view:create is refused before any
    #     effect (no view, no record, no completion).
    read_only = [scope for scope in MODEL_SCOPES if scope != "collection-view:create"]
    token_ro, workspace_ro = await _workspace_capability(
        database, seeded, read_only, "083-16-a no create scope"
    )
    async with _agent_client(database) as client:
        denied = await client.post(
            f"/api/agent/v1/collection-views/types/{facts.type_id}",
            json=_view_body(
                facts.type_id, "08316-a-denied", {"fields": list(PROJECTION_FIELDS)}
            ),
            headers={**_headers(token_ro), "Idempotency-Key": "08316-a-denied"},
        )
        assert denied.status_code == 403, denied.text
        denied_keys = await _list_view_keys(client, token_ro, facts.type_id)
    assert "08316-a-denied" not in denied_keys
    async with _owner(database) as owner:
        ro_facts = await owner.fetchval(
            f"SELECT count(*) FROM {_FACTS_TABLE} WHERE workspace_id = $1",
            workspace_ro,
        )
        ro_completions = await owner.fetchval(
            "SELECT count(*) FROM audit.mutation_completion WHERE workspace_id = $1",
            workspace_ro,
        )
    assert int(ro_facts) == 0
    assert int(ro_completions) == 0


@pytest.mark.asyncio
async def test_083_16a_late_rollback_leaves_no_state(
    agent_site_database: AgentSiteDatabase,
) -> None:
    """A genuine late failure after the journal stages rolls back view + fact."""

    database = agent_site_database
    facts = await seed_field_input_pair(database)

    async with _owner(database) as owner:
        facts_before = await owner.fetch(
            f"SELECT * FROM {_FACTS_TABLE} WHERE workspace_id = $1"
            " ORDER BY operation_id",
            facts.workspace_a_id,
        )
        completion_before = await owner.fetchval(
            "SELECT count(*) FROM audit.mutation_completion WHERE workspace_id = $1",
            facts.workspace_a_id,
        )
        await owner.execute(_LATE_FAULT_TABLE_SQL)
        await owner.execute(_LATE_FAULT_FUNC_SQL)
        await owner.execute(_LATE_FAULT_TRIGGER_SQL)
        await owner.execute(
            "INSERT INTO control.cv_field_input_late_fault (workspace_id) VALUES ($1)",
            facts.workspace_a_id,
        )

    body = _view_body(
        facts.type_id, "08316-a-rollback", {"fields": list(PROJECTION_FIELDS)}
    )
    try:
        async with _agent_client(database) as client:
            failed = await client.post(
                f"/api/agent/v1/collection-views/types/{facts.type_id}",
                json=body,
                headers={**_headers(facts.token_a), "Idempotency-Key": "08316-a-rb"},
            )
            assert failed.status_code == 503, failed.text
            keys = await _list_view_keys(client, facts.token_a, facts.type_id)
    finally:
        async with _owner(database) as owner:
            await owner.execute(_LATE_FAULT_DROP_TRIGGER_SQL)
            await owner.execute(_LATE_FAULT_DROP_FUNC_SQL)
            await owner.execute(_LATE_FAULT_DROP_TABLE_SQL)

    # The failed view is absent from the in-workspace list (the seeded view
    # remains) and the failed operation committed no fact or completion.
    assert "08316-a-view" in keys
    assert "08316-a-rollback" not in keys
    async with _owner(database) as owner:
        facts_after = await owner.fetch(
            f"SELECT * FROM {_FACTS_TABLE} WHERE workspace_id = $1"
            " ORDER BY operation_id",
            facts.workspace_a_id,
        )
        completion_after = await owner.fetchval(
            "SELECT count(*) FROM audit.mutation_completion WHERE workspace_id = $1",
            facts.workspace_a_id,
        )
    assert facts_after == facts_before
    assert int(completion_after) == int(completion_before)

    # Exactly-once retry: the same key now succeeds and records exactly once.
    async with _agent_client(database) as client:
        retried = await client.post(
            f"/api/agent/v1/collection-views/types/{facts.type_id}",
            json=body,
            headers={**_headers(facts.token_a), "Idempotency-Key": "08316-a-rb"},
        )
        assert retried.status_code == 201, retried.text
        retried_id = UUID(retried.json()["record"]["id"])
        retry_keys = await _list_view_keys(client, facts.token_a, facts.type_id)
    assert "08316-a-rollback" in retry_keys
    async with _owner(database) as owner:
        retried_facts = await owner.fetch(
            f"SELECT * FROM {_FACTS_TABLE} WHERE view_id = $1", retried_id
        )
    assert len(retried_facts) == 1
    assert retried_facts[0]["workspace_id"] == facts.workspace_a_id


@pytest.mark.asyncio
async def test_083_16a_terminal_cleanup_preserves_facts(
    agent_site_database: AgentSiteDatabase,
    tmp_path: Any,
) -> None:
    """The covered operation's facts survive real freeze + accept + cleanup."""

    database = agent_site_database
    media_root = tmp_path / "media"
    facts = await seed_field_input_pair(database)

    async with _owner(database) as owner:
        before = await owner.fetchrow(
            f"SELECT * FROM {_FACTS_TABLE} WHERE operation_id = $1",
            facts.view_a_operation_id,
        )
    assert before is not None
    before_snapshot = _fact_row_snapshot(before)

    pool = await _worker_pool(database)
    boundary = MediaBoundary(settings=_media_settings(database, media_root))
    try:
        result, _job = await _freeze_claim_run(
            database,
            workspace_id=facts.workspace_a_id,
            site_id=facts.site_id,
            delegator_id=facts.delegator_id,
            pool=pool,
            claimant="cv-field-input-freeze",
        )
        assert result.status == "SUCCEEDED", result.error

        enqueued = await _enqueue_bound_accept(
            database, facts.workspace_a_id, facts.delegator_id
        )
        accept_job = await _claim_accept_job(
            database,
            claimant="cv-field-input-accept",
            expected_job_id=UUID(str(enqueued[0]["job_id"])),
        )
        result = await run_accept_job(
            pool, _worker_settings(database), accept_job, media=boundary
        )
        assert result.status == "SUCCEEDED", result.error
    finally:
        await boundary.stop()
        await pool.close()

    async with _owner(database) as owner:
        status = await owner.fetchval(
            "SELECT status FROM control.workspace WHERE id = $1",
            facts.workspace_a_id,
        )
        canonical = await owner.fetchrow(
            "SELECT id FROM content.collection_view_base WHERE id = $1",
            facts.view_a_id,
        )
        after = await owner.fetchrow(
            f"SELECT * FROM {_FACTS_TABLE} WHERE operation_id = $1",
            facts.view_a_operation_id,
        )
    assert status == "ACCEPTED"
    assert canonical is not None, "the covered view was not published canonically"
    assert after is not None, "the covered operation's facts were lost by cleanup"
    assert _fact_row_snapshot(after) == before_snapshot


@pytest.mark.asyncio
async def test_083_16a_downgrade_safe_conditional_and_restore(
    agent_site_database: AgentSiteDatabase,
) -> None:
    """Empty tables roll back the exact legacy bodies step by step.

    From the released 086_001 head the empty 086_001, 085_001 and
    084_001
    steps drop only their own artifacts, the 083_001 step restores
    the exact legacy body, which still serves a real create, and
    the re-upgrade restores every surface to the released 086_001
    head.
    The recorded-facts ratchet is proven in its own fresh-head
    test so this fixture's real legacy pending view work never
    meets the operator upgrade gate.
    """

    database = agent_site_database
    # Real migrations to the released 086_001 head (fresh fixture is
    # unmigrated): the 087_001 direct-downgrade ratchet makes every
    # head at or above 087_001 a dead end for the raw chain under
    # test, so this historical 082-085 subject is staged at its own
    # released head.
    await run_migration(
        database.settings.resolved_owner_dsn(),
        expected_database=database.name,
        operation="upgrade",
        revision="086_001",
    )
    await _reconcile_historical(database, "086_001")

    # The released head sits three revisions above the targeted
    # 083_001 contract.  With EMPTY 086/084 retention tables and an
    # EMPTY field-definition facts table the 086_001, 085_001 and
    # 084_001 downgrade steps are safe: each drops only its own
    # artifacts and leaves the 083_001 field-input surface exactly
    # in place for the targeted step below.
    async with _owner(database) as owner:
        head = await owner.fetchval(
            "SELECT version_num::text FROM control.alembic_version"
        )
        empty = await owner.fetchval(f"SELECT count(*) FROM {_FACTS_TABLE}")
    assert head == "086_001"
    assert int(empty) == 0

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
        retention_gone = await owner.fetchval(
            "SELECT to_regclass("
            "'control.collection_projection_review_retention') IS NULL"
        )
        facts_intact = await owner.fetchval(
            f"SELECT to_regclass('{_FACTS_TABLE}') IS NOT NULL"
        )
    assert head == "083_001"
    assert retention_gone is True
    assert facts_intact is True

    # Safe conditional: the database is now at the 083_001 head with
    # an EMPTY facts table, so the direct one-step downgrade runs.
    async with _owner(database) as owner:
        head = await owner.fetchval(
            "SELECT version_num::text FROM control.alembic_version"
        )
        empty = await owner.fetchval(f"SELECT count(*) FROM {_FACTS_TABLE}")
    assert head == "083_001"
    assert int(empty) == 0

    await run_migration(
        database.settings.resolved_owner_dsn(),
        expected_database=database.name,
        operation="downgrade",
        revision="082_001",
    )
    async with _owner(database) as owner:
        head = await owner.fetchval(
            "SELECT version_num::text FROM control.alembic_version"
        )
        table_gone = await owner.fetchval(
            f"SELECT to_regclass('{_FACTS_TABLE}') IS NULL"
        )
        validator_gone = await owner.fetchval(
            "SELECT to_regprocedure($1) IS NULL", _VALIDATOR_SIGNATURE
        )
        create_src = await owner.fetchval(
            "SELECT pg_get_functiondef($1::regprocedure)", _CREATE_SIGNATURE
        )
    assert head == "082_001"
    assert table_gone is True
    assert validator_gone is True
    assert "collection_view_field_input" not in str(create_src)
    assert "slaif_agent_collection_view_query_validate_facts" not in str(create_src)

    # The exact legacy body still serves a real create, with no facts
    # table.  The 082 world is otherwise pristine (no site yet), so seed
    # a minimal dedicated site first.
    legacy_seeded = await _seed_legacy_site(database)
    async with _agent_client(database) as client:
        legacy_view_id = await _legacy_create_view(database, client, legacy_seeded)
    async with _owner(database) as owner:
        table_still_gone = await owner.fetchval(
            f"SELECT to_regclass('{_FACTS_TABLE}') IS NULL"
        )
    assert legacy_view_id is not None
    assert table_still_gone is True

    # Re-upgrade one step to 084_001 restores the 084 capture
    # surface on top of the untouched 082 world.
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
        validator_back = await owner.fetchval(
            "SELECT to_regprocedure($1) IS NOT NULL", _VALIDATOR_SIGNATURE
        )
        retention_back = await owner.fetchval(
            "SELECT to_regclass("
            "'control.collection_projection_review_retention') IS NOT NULL"
        )
    assert head == "084_001"
    assert validator_back is True
    assert retention_back is True

    # Re-upgrade the next step to 085_001 and restore the row-effect
    # capture surface.  The direct step migrations do not consult
    # the operator pending-work gate, so the legacy pending view
    # work above does not affect this proof.
    await run_migration(
        database.settings.resolved_owner_dsn(),
        expected_database=database.name,
        operation="upgrade",
        revision="085_001",
    )
    async with _owner(database) as owner:
        head = await owner.fetchval(
            "SELECT version_num::text FROM control.alembic_version"
        )
        effects_back = await owner.fetchval(
            "SELECT to_regclass($1) IS NOT NULL"
            " AND to_regprocedure($2) IS NOT NULL"
            " AND EXISTS (SELECT 1 FROM pg_catalog.pg_trigger"
            " WHERE tgname = $3 AND NOT tgisinternal)",
            _M085._FACTS_TABLE,
            f"{_M085._CHECK}()",
            _M085._TRIGGER,
        )
        definer = await owner.fetchval(
            "SELECT pg_get_functiondef($1::regprocedure)",
            _M085._UPDATE_QUALIFIED,
        )
    assert head == "085_001"
    assert effects_back is True
    assert "WITH prior AS" in str(definer)

    # Re-upgrade the final step to the released 086_001 head and
    # restore the retained field definition patch effect surface.
    await run_migration(
        database.settings.resolved_owner_dsn(),
        expected_database=database.name,
        operation="upgrade",
        revision="086_001",
    )
    async with _owner(database) as owner:
        head = await owner.fetchval(
            "SELECT version_num::text FROM control.alembic_version"
        )
        retention_back = await owner.fetchval(
            "SELECT to_regclass("
            " 'control.field_definition_review_retention') IS NOT NULL"
            " AND to_regprocedure("
            " 'control.slaif_review_retain_field_definition_patch_effects"
            "(uuid, uuid)') IS NOT NULL"
            " AND to_regprocedure("
            " 'control.slaif_review_field_definition_patch_effects_read"
            "(uuid, uuid, uuid, uuid)') IS NOT NULL"
        )
    assert head == "086_001"
    assert retention_back is True


@pytest.mark.asyncio
async def test_083_16a_downgrade_recorded_facts_ratchet(
    agent_site_database: AgentSiteDatabase,
) -> None:
    """Recorded 083_001 facts ratchet the direct downgrade chain.

    The fresh fixture starts at the released 086_001 head: the real
    seed's
    field PATCHes record exactly the two decisive 085 facts and the
    real collection-view writes record the two 083_001 facts.  The
    operator path refuses first (081 guard); the direct downgrade to
    082_001 then passes the empty 086_001, the arranged-empty 085_001
    and the empty 084_001 steps and stops at the 083_001 ratchet,
    leaving the head, the arranged 085 shape and every 083_001 fact
    exactly as found."""

    database = agent_site_database
    # Real migrations to the released 086_001 head (fresh fixture is
    # unmigrated): the 087_001 direct-downgrade ratchet makes every
    # head at or above 087_001 a dead end for the raw chain under
    # test, so the subject is staged at its own released head.
    facts = await seed_field_input_pair(database, historical_head="086_001")
    async with _owner(database) as owner:
        before_head = await owner.fetchval(
            "SELECT version_num::text FROM control.alembic_version"
        )
        before_rows = await owner.fetch(
            f"SELECT * FROM {_FACTS_TABLE} ORDER BY operation_id"
        )
    assert before_head == "086_001"
    assert len(before_rows) == 2

    with pytest.raises(BootstrapStateError, match="retained heading review facts"):
        await downgrade(database.settings)

    # Test-only arrangement of the historical fixture shape: the
    # 083_001 ratchet under test predates 085_001's capture, and that
    # downgrade guard refuses on ANY recorded fact.  The real field
    # PATCHes above recorded exactly the two decisive facts, so the
    # helper asserts their exact recorded shape and removes only those
    # provably-recorded rows; the 085 step then passes through the
    # chain.  The 083_001 facts are preserved untouched.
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
                definition_version_after=facts.patch_a_definition_version_observed,
            ),
            FieldEffectExpectation(
                operation_id=facts.patch_b_operation_id,
                workspace_id=facts.workspace_b_id,
                capability_id=facts.capability_b_id,
                localized_before=facts.counter_base_localized,
                definition_version_before=facts.counter_base_definition_version,
                localized_after=facts.patch_b_localized_observed,
                definition_version_after=facts.patch_b_definition_version_observed,
            ),
        ],
    )

    with pytest.raises(DBAPIError) as exc_info:
        await run_migration(
            database.settings.resolved_owner_dsn(),
            expected_database=database.name,
            operation="downgrade",
            revision="082_001",
        )
    underlying = exc_info.value.orig
    assert "COLLECTION_VIEW_FIELD_INPUT_DOWNGRADE_UNSUPPORTED" in str(underlying)
    assert getattr(underlying, "sqlstate", None) == "P0001"

    async with _owner(database) as owner:
        after_head = await owner.fetchval(
            "SELECT version_num::text FROM control.alembic_version"
        )
        after_rows = await owner.fetch(
            f"SELECT * FROM {_FACTS_TABLE} ORDER BY operation_id"
        )
        effects_left = await owner.fetchval(
            f"SELECT count(*) FROM {_M085._FACTS_TABLE}"
        )
    assert after_head == "086_001"
    assert after_rows == before_rows
    assert int(effects_left) == 0


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------


async def _seeded(database: AgentSiteDatabase) -> dict[str, UUID]:
    """The seeded site + delegator (seed_field_input_pair seeded one)."""
    async with _owner(database) as owner:
        site_id = await owner.fetchval(
            "SELECT id FROM control.site ORDER BY created_at LIMIT 1"
        )
        delegator_id = await owner.fetchval(
            "SELECT user_account_id FROM control.site_membership"
            " WHERE site_id = $1 LIMIT 1",
            site_id,
        )
    assert site_id is not None
    assert delegator_id is not None
    return {"site_id": site_id, "delegator_id": delegator_id}


async def _seed_legacy_site(database: AgentSiteDatabase) -> dict[str, UUID]:
    """A minimal site for the legacy re-emit check (082 world only).

    A distinct site_key/user keeps it disjoint from the
    ``seed_field_input_pair`` seed used after the re-upgrade.
    """
    async with _owner(database) as owner:
        delegator_id = await owner.fetchval(
            """
            INSERT INTO control.user_account (
                id, identity_kind, local_username, local_username_normalized,
                password_hash, display_name, status
            ) VALUES (
                gen_random_uuid(), 'LOCAL', 'Legacy.08316.Delegator',
                'legacy.08316.delegator',
                '$argon2id$v=19$m=65536,t=3,p=4$'
                'AAAAAAAAAAAAAAAAAAAAAA$'
                'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA',
                '08316 Legacy Delegator', 'ACTIVE'
            ) RETURNING id
            """
        )
        site_id = await owner.fetchval(
            """
            INSERT INTO control.site (
                site_key, display_name, default_locale, component_catalog_version
            ) VALUES ('08316-legacy-note', '08316 Legacy Note', 'en-US',
                      'catalog-v1') RETURNING id
            """
        )
        await owner.execute(
            "INSERT INTO control.site_membership("
            "site_id,user_account_id,role_key,delegation_ceiling) "
            "VALUES ($1,$2,'SITE_OWNER',4)",
            site_id,
            delegator_id,
        )
        await owner.execute(
            "INSERT INTO content.site_locale_base "
            "(site_id,tag,enabled,is_default,position) VALUES "
            "($1,'en-US',true,true,0),($1,'en',true,false,1)",
            site_id,
        )
    return {"site_id": site_id, "delegator_id": delegator_id}


async def _real_login(database: AgentSiteDatabase, role: str) -> asyncpg.Connection:
    """One connection on the real provisioned login for the role."""
    login, password = database.credentials[role]
    host = quote(str(database.connection_parameters["host"]), safe="[]:.")
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    dsn = (
        f"postgresql://{quote(login, safe='')}:{quote(password, safe='')}@"
        f"{host}:{database.connection_parameters['port']}/{database.name}"
    )
    return await asyncpg.connect(dsn=dsn)


async def _legacy_create_view(
    database: AgentSiteDatabase,
    client: httpx.AsyncClient,
    seeded: dict[str, UUID],
) -> UUID:
    """Create one view through the restored legacy body; returns its id."""

    site_id = seeded["site_id"]
    async with _owner(database) as owner:
        type_id = uuid4()
        field_id = uuid4()
        await owner.execute(
            "INSERT INTO content.content_type_base (id, site_id, key, labels,"
            " slug_pattern, status, definition_version, settings) VALUES"
            " ($1, $2, 'legacy-note', '{\"en\":\"Legacy\"}'::jsonb,"
            " '/legacy/{slug}', 'ACTIVE', 1, '{}'::jsonb)",
            type_id,
            site_id,
        )
        await owner.execute(
            "INSERT INTO content.field_definition_base (id, site_id, type_id,"
            " key, label, field_type, required, localized, cardinality,"
            " position, validation, ui_options, definition_version) VALUES"
            " ($1, $2, $3, 'body', 'Body', 'short_text', false, false, 1, 0,"
            " '{}'::jsonb, '{}'::jsonb, 1)",
            field_id,
            site_id,
            type_id,
        )
    token, _workspace_id = await _workspace_capability(
        database, seeded, MODEL_SCOPES, "083-16-a legacy view"
    )
    response = await client.post(
        f"/api/agent/v1/collection-views/types/{type_id}",
        json=_view_body(type_id, "08316-legacy-view", {"fields": ["body"]}),
        headers={**_headers(token), "Idempotency-Key": "08316-legacy-view"},
    )
    assert response.status_code == 201, response.text
    return UUID(response.json()["record"]["id"])
