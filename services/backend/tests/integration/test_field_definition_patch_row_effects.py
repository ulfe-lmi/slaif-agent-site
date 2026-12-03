# ruff: noqa: E501
"""083-18-a: record Agent field-definition PATCH row effects.

Native PostgreSQL integration coverage for the 085_001 capture:

1. the exact bounded fact the decisive field write captured in its own
   statement (the preceding effective row's localized boolean and
   definition counter, and the actual resulting values the write
   returned), bound to the exact server operation, capability, site,
   workspace, type and field - for two genuine workspaces whose
   counters start equal and end equal with opposite localized values,
   plus the label-only update that preserves the pair;
2. the exact idempotent replay (stored body, no duplicate fact, no
   version bump) and the stale/rejected write that leaves no fact;
3. a real late fault on the 078 journal insert through the real
   mutation path: no durable field or parent write, no fact, no
   completion, no retained reservation - and the same-key retry
   records exactly once on a fresh reservation;
4. the runtime direct-entry/storage refusal matrix (10 roles), the
   commit-time completed-binding refusal for an unbound fact, the
   definer's live-reservation gate, and the safe conditional downgrade
   (empty table restores the exact prior writer with the exact grant
   surface; recorded facts ratchet at both the operator and the direct
   Alembic level).
"""

from __future__ import annotations

import importlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, cast
from uuid import UUID, uuid4

import asyncpg
import httpx
import pytest
from conftest import AgentSiteDatabase
from cv_field_input_fixture import seed_field_input_pair
from slaif_agent_site.agent_api.app import create_app as create_agent_app
from slaif_agent_site.bootstrap.service import (
    BootstrapStateError,
    _assert_field_definition_patch_row_effects_downgrade,
    downgrade,
    reconcile,
    upgrade,
)
from slaif_agent_site.config import ServiceSettings
from slaif_agent_site.db.connections import owner_connection
from slaif_agent_site.db.migrations import run_migration
from sqlalchemy.exc import DBAPIError
from test_agent_mutations import (
    _TEST_CAPABILITY_BY_WORKSPACE,
    _agent_settings,
    _seed,
    _workspace_capability,
)

# Bound to the real 085_001 migration source: its names are the surface
# under test (the same pattern the 078/079 modules use).
_M085 = importlib.import_module(
    "slaif_agent_site.db.alembic.versions.085_001_field_definition_patch_row_effect"
)
assert _M085 is not None  # the 085 module import is the surface binding

_FACTS_TABLE = _M085._FACTS_TABLE
_SCHEMA_VERSION = "field-definition-patch-row-effect/v1"
_UPDATE_QUALIFIED = _M085._UPDATE_QUALIFIED
_UPDATE_SIGNATURE = _M085._UPDATE_SIGNATURE
_CHECK_QUALIFIED = _M085._CHECK
_LEGACY_UPDATE_STMT = _M085._UPDATE_ANCHOR
_ROLES_WITHOUT_FACTS_ACCESS: tuple[str, ...] = tuple(_M085._ROLES_WITHOUT_FACTS_ACCESS)

# Test-only late-fault barrier (fixture objects only, removed in finally):
# the fault lands on the 078 journal insert, AFTER both row writes and
# the staged fact, so a genuine rollback of the whole semantic
# transaction is proven.
_LATE_FAULT_TABLE_SQL = (
    "CREATE TABLE control.field_def_patch_late_fault (workspace_id uuid PRIMARY KEY)"
)
_LATE_FAULT_FUNC_SQL = """
CREATE FUNCTION control.slaif_field_def_patch_late_fault()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog AS $fn$
BEGIN
    IF EXISTS (
        SELECT 1 FROM control.field_def_patch_late_fault
        WHERE workspace_id = NEW.workspace_id
    ) THEN
        RAISE EXCEPTION 'FIELD_DEF_PATCH_LATE_ROLLBACK'
            USING ERRCODE = 'P0001';
    END IF;
    RETURN NEW;
END;
$fn$
"""
_LATE_FAULT_TRIGGER_SQL = (
    "CREATE TRIGGER field_def_patch_late_fault_trg"
    " AFTER INSERT ON audit.mutation_completion"
    " FOR EACH ROW EXECUTE FUNCTION control.slaif_field_def_patch_late_fault()"
)
_LATE_FAULT_DROP_TRIGGER_SQL = (
    "DROP TRIGGER field_def_patch_late_fault_trg ON audit.mutation_completion"
)
_LATE_FAULT_DROP_FUNC_SQL = "DROP FUNCTION control.slaif_field_def_patch_late_fault()"
_LATE_FAULT_DROP_TABLE_SQL = "DROP TABLE control.field_def_patch_late_fault"


def _owner(database: AgentSiteDatabase) -> Any:
    return owner_connection(
        database.settings.resolved_owner_dsn(), expected_database=database.name
    )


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


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _writer_execute_surface(owner: Any) -> dict[str, bool]:
    """The effective EXECUTE surface of the exact writer definer.

    ``to_regprocedure`` binds the exact signature (a missing writer
    yields NULL and fails the assertion);
    ``has_function_privilege`` reports the effective privilege
    including the owner's implicit privilege, and names PUBLIC so a
    grant to it cannot hide.
    """
    surface: dict[str, bool] = {}
    for role in (*_ROLES_WITHOUT_FACTS_ACCESS, "public"):
        value = await owner.fetchval(
            "SELECT has_function_privilege($1, $2, 'EXECUTE')",
            role,
            _UPDATE_QUALIFIED,
        )
        surface[role] = value is True
    value = await owner.fetchval(
        "SELECT has_function_privilege($1, $2, 'EXECUTE')",
        "slaif_owner",
        _UPDATE_QUALIFIED,
    )
    surface["slaif_owner"] = value is True
    return surface


def _assert_exact_writer_grant_surface(surface: dict[str, bool]) -> None:
    """EXECUTE for the runtime role only, plus the implicit owner.

    Every other product role and PUBLIC are denied.
    """
    assert surface["slaif_agent_runtime"] is True
    assert surface["slaif_owner"] is True
    assert surface["public"] is False
    assert all(
        surface[role] is False
        for role in _ROLES_WITHOUT_FACTS_ACCESS
        if role != "slaif_agent_runtime"
    )


def _patch_path(facts: Any) -> str:
    return (
        f"/api/agent/v1/content-model/types/{facts.type_id}"
        f"/fields/{facts.counter_field_id}"
    )


async def _read_field(
    client: httpx.AsyncClient, facts: Any, token: str
) -> dict[str, Any]:
    response = await client.get(_patch_path(facts), headers=_headers(token))
    assert response.status_code == 200, response.text
    return cast("dict[str, Any]", response.json())


async def _read_type(client: httpx.AsyncClient, facts: Any, token: str) -> int:
    response = await client.get(
        f"/api/agent/v1/content-model/types/{facts.type_id}",
        headers=_headers(token),
    )
    assert response.status_code == 200, response.text
    return int(response.json()["definition_version"])


async def _facts_for(
    database: AgentSiteDatabase, workspace_id: UUID | None = None
) -> list[asyncpg.Record]:
    if workspace_id is None:
        async with _owner(database) as owner:
            return cast(
                "list[asyncpg.Record]",
                await owner.fetch(
                    f"SELECT * FROM {_FACTS_TABLE} ORDER BY operation_id"
                ),
            )
    async with _owner(database) as owner:
        return cast(
            "list[asyncpg.Record]",
            await owner.fetch(
                f"SELECT * FROM {_FACTS_TABLE} WHERE workspace_id = $1"
                " ORDER BY operation_id",
                workspace_id,
            ),
        )


async def _canonical_unchanged(database: AgentSiteDatabase, facts: Any) -> None:
    """The canonical base rows never move: every write is PENDING."""
    async with _owner(database) as owner:
        field = await owner.fetchrow(
            "SELECT definition_version, localized"
            " FROM content.field_definition_base WHERE id = $1",
            facts.counter_field_id,
        )
        type_version = await owner.fetchval(
            "SELECT definition_version FROM content.content_type_base WHERE id = $1",
            facts.type_id,
        )
    assert field is not None
    assert int(field["definition_version"]) == (facts.counter_base_definition_version)
    assert bool(field["localized"]) is facts.counter_base_localized
    assert int(type_version) == facts.type_definition_version_base


@pytest.mark.asyncio
async def test_083_18a_captures_exact_field_definition_row_effects(
    agent_site_database: AgentSiteDatabase,
) -> None:
    """The decisive field write records the exact same-statement pair."""

    database = agent_site_database
    facts = await seed_field_input_pair(database)

    # Exactly one record per decisive field PATCH operation; the view
    # creates leave no record.
    rows = await _facts_for(database)
    by_op = {row["operation_id"]: row for row in rows}
    assert set(by_op) == {facts.patch_a_operation_id, facts.patch_b_operation_id}

    for row in rows:
        assert row["site_id"] == facts.site_id
        assert row["type_id"] == facts.type_id
        assert row["field_id"] == facts.counter_field_id
        assert row["schema_version"] == _SCHEMA_VERSION
        assert row["occurred_at"] is not None

    # The expected pairs come from the fixture history: the canonical
    # base row (owner-read before any mutation) plus each workspace's
    # declared localized input and the decisive write's exact +1
    # counter.  They are independent of the HTTP responses.
    a = by_op[facts.patch_a_operation_id]
    b = by_op[facts.patch_b_operation_id]
    assert a["workspace_id"] == facts.workspace_a_id
    assert a["capability_id"] == facts.capability_a_id
    assert b["workspace_id"] == facts.workspace_b_id
    assert b["capability_id"] == facts.capability_b_id

    for row, localized_after in ((a, True), (b, False)):
        assert row["localized_before"] is facts.counter_base_localized
        assert row["definition_version_before"] == (
            facts.counter_base_definition_version
        )
        assert row["localized_after"] is localized_after
        assert row["definition_version_after"] == (
            facts.counter_base_definition_version + 1
        )
    # Cross-check only: the declared observations agree with history.
    assert a["localized_after"] is facts.patch_a_localized_observed
    assert b["localized_after"] is facts.patch_b_localized_observed

    async with _agent_client(database) as client:
        # --- label-only update in A: the pair is preserved exactly ---
        label_only = await client.patch(
            _patch_path(facts),
            json={
                "label": "Note body 083-18",
                "expected_definition_version": (
                    facts.counter_base_definition_version + 1
                ),
            },
            headers={
                **_headers(facts.token_a),
                "Idempotency-Key": "08318-a-label-only",
            },
        )
        assert label_only.status_code == 200, label_only.text
        label_body = label_only.json()
        assert label_body["record"]["label"] == "Note body 083-18"
        assert label_body["record"]["localized"] is True
        assert int(label_body["record"]["definition_version"]) == (
            facts.counter_base_definition_version + 2
        )
        label_op = UUID(str(label_body["operation_id"]))

        # --- exact idempotent replay of A's first PATCH: the stored
        #     body comes back, no duplicate fact, no version bump ---
        first = await client.patch(
            _patch_path(facts),
            json={
                "localized": True,
                "expected_definition_version": (facts.counter_base_definition_version),
            },
            headers={
                **_headers(facts.token_a),
                "Idempotency-Key": "08316-a-field-patch-a",
            },
        )
        assert first.status_code == 200, first.text
        first_body = first.json()
        assert first_body["operation_id"] == str(facts.patch_a_operation_id)
        assert int(first_body["record"]["definition_version"]) == (
            facts.counter_base_definition_version + 1
        )

        # --- stale write: rejected, no fact, no version bump ---
        stale = await client.patch(
            _patch_path(facts),
            json={
                "localized": False,
                "expected_definition_version": 99,
            },
            headers={
                **_headers(facts.token_a),
                "Idempotency-Key": "08318-a-stale",
            },
        )
        assert stale.status_code == 422, stale.text

        # --- sibling and overlay invariants through the public reads ---
        a_field = await _read_field(client, facts, facts.token_a)
        b_field = await _read_field(client, facts, facts.token_b)
        a_type = await _read_type(client, facts, facts.token_a)
        b_type = await _read_type(client, facts, facts.token_b)

    # The label-only update recorded exactly one more fact, with the
    # pair preserved (unchanged localized, the exact +1 counter), bound
    # to its own server operation.
    rows = await _facts_for(database)
    assert len(rows) == 3
    by_op = {row["operation_id"]: row for row in rows}
    label_row = by_op.get(label_op)
    assert label_row is not None, "the label-only write left no fact"
    assert label_row["workspace_id"] == facts.workspace_a_id
    assert label_row["capability_id"] == facts.capability_a_id
    assert label_row["localized_before"] is True
    assert label_row["definition_version_before"] == (
        facts.counter_base_definition_version + 1
    )
    assert label_row["localized_after"] is True
    assert label_row["definition_version_after"] == (
        facts.counter_base_definition_version + 2
    )
    # Replay and stale write left no facts and no dangling reservation.
    assert set({row["operation_id"] for row in rows}) == {
        facts.patch_a_operation_id,
        facts.patch_b_operation_id,
        label_op,
    }
    async with _owner(database) as owner:
        open_reservations = await owner.fetchval(
            "SELECT count(*) FROM control.agent_idempotency"
            " WHERE workspace_id = $1 AND status_code IS NULL",
            facts.workspace_a_id,
        )
    assert int(open_reservations) == 0

    # A's overlay: the field is at the label-only image, its parent
    # counter bumped by exactly the two A writes; B's overlay is
    # untouched by A's later writes (its own single patch only).
    assert a_field["label"] == "Note body 083-18"
    assert a_field["localized"] is True
    assert int(a_field["definition_version"]) == (
        facts.counter_base_definition_version + 2
    )
    assert b_field["localized"] is False
    assert int(b_field["definition_version"]) == (
        facts.counter_base_definition_version + 1
    )
    assert a_type == facts.type_definition_version_base + 2
    assert b_type == facts.type_definition_version_base + 1
    await _canonical_unchanged(database, facts)


@pytest.mark.asyncio
async def test_083_18a_late_fault_rolls_back_all_and_retry_distinct(
    agent_site_database: AgentSiteDatabase,
) -> None:
    """A fault on the 078 journal insert rolls back the whole transaction."""

    database = agent_site_database
    facts = await seed_field_input_pair(database)

    expected_version = facts.counter_base_definition_version + 1
    body = {
        "localized": False,
        "expected_definition_version": expected_version,
    }
    key = "08318-a-late"
    async with _owner(database) as owner:
        facts_before = await _facts_rows_count(owner)
        completions_before = await owner.fetchval(
            "SELECT count(*) FROM audit.mutation_completion WHERE workspace_id = $1",
            facts.workspace_a_id,
        )
        open_before = await owner.fetchval(
            "SELECT count(*) FROM control.agent_idempotency"
            " WHERE workspace_id = $1 AND status_code IS NULL",
            facts.workspace_a_id,
        )
        await owner.execute(_LATE_FAULT_TABLE_SQL)
        await owner.execute(_LATE_FAULT_FUNC_SQL)
        await owner.execute(_LATE_FAULT_TRIGGER_SQL)
        await owner.execute(
            "INSERT INTO control.field_def_patch_late_fault (workspace_id) VALUES ($1)",
            facts.workspace_a_id,
        )
    assert int(open_before) == 0

    try:
        async with _agent_client(database) as client:
            failed = await client.patch(
                _patch_path(facts),
                json=body,
                headers={**_headers(facts.token_a), "Idempotency-Key": key},
            )
            assert failed.status_code == 503, failed.text

            # Nothing durable: field and parent at their pre-attempt
            # overlay images, no fact, no completion, no reservation.
            field = await _read_field(client, facts, facts.token_a)
            type_version = await _read_type(client, facts, facts.token_a)
        assert field["localized"] is True
        assert int(field["definition_version"]) == expected_version
        assert type_version == (facts.type_definition_version_base + 1)
        async with _owner(database) as owner:
            facts_after = await _facts_rows_count(owner)
            completions_after = await owner.fetchval(
                "SELECT count(*) FROM audit.mutation_completion"
                " WHERE workspace_id = $1",
                facts.workspace_a_id,
            )
            open_after = await owner.fetchval(
                "SELECT count(*) FROM control.agent_idempotency"
                " WHERE workspace_id = $1 AND status_code IS NULL",
                facts.workspace_a_id,
            )
            late_reservations = await owner.fetchval(
                "SELECT count(*) FROM control.agent_idempotency"
                " WHERE workspace_id = $1 AND idempotency_key = $2",
                facts.workspace_a_id,
                key,
            )
        assert facts_after == facts_before
        assert int(completions_after) == int(completions_before)
        assert int(open_after) == 0
        assert int(late_reservations) == 0
    finally:
        async with _owner(database) as owner:
            await owner.execute(_LATE_FAULT_DROP_TRIGGER_SQL)
            await owner.execute(_LATE_FAULT_DROP_FUNC_SQL)
            await owner.execute(_LATE_FAULT_DROP_TABLE_SQL)

    # Exactly-once retry with the SAME original request key and payload:
    # the failed reservation is gone (clean restart, not a retained
    # reservation), and the retry records exactly once.
    async with _agent_client(database) as client:
        retried = await client.patch(
            _patch_path(facts),
            json=body,
            headers={**_headers(facts.token_a), "Idempotency-Key": key},
        )
        assert retried.status_code == 200, retried.text
        retried_body = retried.json()
        retried_op = UUID(str(retried_body["operation_id"]))
        assert int(retried_body["record"]["definition_version"]) == expected_version + 1
        assert retried_body["record"]["localized"] is False
    assert retried_op != facts.patch_a_operation_id
    rows = await _facts_for(database, facts.workspace_a_id)
    assert len(rows) == 2  # the seeded patch + exactly one retried fact
    retried_row = next(row for row in rows if row["operation_id"] == retried_op)
    assert retried_row["capability_id"] == facts.capability_a_id
    assert retried_row["field_id"] == facts.counter_field_id
    assert retried_row["localized_before"] is True
    assert retried_row["definition_version_before"] == expected_version
    assert retried_row["localized_after"] is False
    assert retried_row["definition_version_after"] == expected_version + 1
    async with _owner(database) as owner:
        completion = await owner.fetchrow(
            "SELECT * FROM audit.mutation_completion WHERE operation_id = $1",
            retried_op,
        )
        reservation = await owner.fetchrow(
            "SELECT * FROM control.agent_idempotency"
            " WHERE workspace_id = $1 AND idempotency_key = $2",
            facts.workspace_a_id,
            key,
        )
        open_after_retry = await owner.fetchval(
            "SELECT count(*) FROM control.agent_idempotency"
            " WHERE workspace_id = $1 AND status_code IS NULL",
            facts.workspace_a_id,
        )
    assert completion is not None
    assert completion["family"] == "agent"
    assert completion["site_id"] == facts.site_id
    assert completion["workspace_id"] == facts.workspace_a_id
    assert completion["capability_id"] == facts.capability_a_id
    assert completion["resource_type"] == "field_definition"
    assert completion["resource_id"] == facts.counter_field_id
    assert completion["disposition"] == "completed"
    assert reservation is not None
    assert reservation["operation_id"] == retried_op
    assert int(reservation["status_code"]) == 200
    assert int(open_after_retry) == 0
    await _canonical_unchanged(database, facts)


async def _facts_rows_count(owner: Any) -> int:
    return int(await owner.fetchval(f"SELECT count(*) FROM {_FACTS_TABLE}"))


@pytest.mark.asyncio
async def test_083_18a_direct_entry_denied_and_unbound_refusal(
    agent_site_database: AgentSiteDatabase,
) -> None:
    """Runtime storage refusal; the commit-time binding and the live
    reservation gate refuse unbound facts."""

    database = agent_site_database
    await upgrade(database.settings)
    await reconcile(database.settings)

    # --- the 10 runtime roles: no storage access of any kind ---
    roles = _ROLES_WITHOUT_FACTS_ACCESS
    assert len(roles) == 10
    probes = (
        ("SELECT", f"SELECT count(*) FROM {_FACTS_TABLE}"),
        (
            "INSERT",
            f"INSERT INTO {_FACTS_TABLE} (operation_id, site_id, workspace_id,"
            " capability_id, type_id, field_id, localized_before,"
            " definition_version_before, localized_after,"
            " definition_version_after) VALUES (gen_random_uuid(),"
            " gen_random_uuid(), gen_random_uuid(), gen_random_uuid(),"
            " gen_random_uuid(), gen_random_uuid(), false, 1, true, 2)",
        ),
        (
            "UPDATE",
            f"UPDATE {_FACTS_TABLE} SET localized_after = true"
            " WHERE operation_id = gen_random_uuid()",
        ),
        (
            "DELETE",
            f"DELETE FROM {_FACTS_TABLE} WHERE operation_id = gen_random_uuid()",
        ),
        ("TRUNCATE", f"TRUNCATE {_FACTS_TABLE}"),
        (
            "EXECUTE_CHECK",
            f"SELECT {_CHECK_QUALIFIED}()",
        ),
    )
    for role in roles:
        pool = await database.role_pool(role)
        try:
            async with pool.acquire() as connection:
                assert await connection.fetchval("SELECT current_user::text") == role
                for verb, sql in probes:
                    with pytest.raises(asyncpg.InsufficientPrivilegeError) as err:
                        await connection.execute(sql)
                    assert err.value.sqlstate == "42501", (role, verb)
        finally:
            await pool.close()
    async with _owner(database) as owner:
        assert await owner.fetchval(f"SELECT count(*) FROM {_FACTS_TABLE}") == 0

    # --- a real seed gives the definer gate a genuine surface ---
    facts = await seed_field_input_pair(database)
    seeded = await _facts_for(database)
    assert len(seeded) == 2

    # --- unbound fact: the deferred completed-binding check refuses the
    #     whole commit (no 078 completed operation for this id) ---
    async with _owner(database) as owner:
        with pytest.raises(asyncpg.PostgresError) as excinfo:
            async with owner.transaction():
                await owner.execute(
                    f"INSERT INTO {_FACTS_TABLE} (operation_id, site_id,"
                    " workspace_id, capability_id, type_id, field_id,"
                    " localized_before, definition_version_before,"
                    " localized_after, definition_version_after) VALUES"
                    " ($1, $2, $3, $4, $5, $6, false, 1, true, 2)",
                    uuid4(),
                    facts.site_id,
                    facts.workspace_a_id,
                    facts.capability_a_id,
                    facts.type_id,
                    facts.counter_field_id,
                )
    assert excinfo.value.sqlstate == "P0001"
    assert "FIELD_DEFINITION_PATCH_ROW_EFFECT_COMPLETION_UNBOUND" in str(excinfo.value)
    assert len(await _facts_for(database)) == 2

    # --- the definer's live-reservation gate: a server operation with
    #     no live Agent reservation cannot stage a fact; the whole
    #     transaction (field write, parent bump) rolls back ---
    async with _owner(database) as owner:
        with pytest.raises(asyncpg.PostgresError) as excinfo:
            async with owner.transaction():
                # Transaction-scoped GUCs (rolled back with the probe):
                # the definer statement must see the real Agent context
                # with a server operation that holds NO reservation.
                await owner.execute(
                    "SELECT set_config('app.session_id', $1, true)",
                    str(facts.workspace_a_id),
                )
                await owner.execute(
                    "SELECT set_config('app.capability_id', $1, true)",
                    str(facts.capability_a_id),
                )
                await owner.execute(
                    "SELECT set_config('app.operation_id', $1, true)", str(uuid4())
                )
                await owner.fetchrow(
                    "SELECT * FROM"
                    " content.slaif_agent_field_definition_update("
                    "$1,$2,$3,NULL,NULL,NULL,NULL,NULL,NULL,NULL,$4)",
                    facts.site_id,
                    facts.type_id,
                    facts.counter_field_id,
                    facts.counter_base_definition_version + 1,
                )
    assert excinfo.value.sqlstate == "P0001"
    assert "FIELD_DEFINITION_PATCH_ROW_EFFECT_RESERVATION_UNBOUND" in str(excinfo.value)
    # The probe's field write and parent bump did not survive.
    async with _agent_client(database) as client:
        field = await _read_field(client, facts, facts.token_a)
        type_version = await _read_type(client, facts, facts.token_a)
    assert field["localized"] is True
    assert int(field["definition_version"]) == (
        facts.counter_base_definition_version + 1
    )
    assert type_version == facts.type_definition_version_base + 1
    assert len(await _facts_for(database)) == 2


@pytest.mark.asyncio
async def test_083_18a_downgrade_empty_restores_exact_legacy_writer(
    agent_site_database: AgentSiteDatabase,
) -> None:
    """An EMPTY facts table rolls back the exact prior writer and grants."""

    database = agent_site_database
    # Real migrations to the released 086_001 head (fresh fixture is
    # unmigrated): the 087_001 direct-downgrade ratchet makes every
    # head at or above 087_001 a dead end for the raw chain under
    # test, so this historical 085/086 subject is staged at its own
    # released head.
    _seed_token, seeded = await _seed(database, historical_head="086_001")
    async with _owner(database) as owner:
        head = await owner.fetchval(
            "SELECT version_num::text FROM control.alembic_version"
        )
        facts_count = await owner.fetchval(f"SELECT count(*) FROM {_FACTS_TABLE}")
    assert head == "086_001"
    assert int(facts_count) == 0

    # Real product state arranged at the released head BEFORE the
    # downgrade: one authorized workspace/capability and one
    # canonical type/field.  Data only - no Agent field write - so
    # the facts table stays empty, no retention row is ever captured,
    # and the 086_001 and 085_001 downgrades are legally allowed.
    _legacy_token, legacy_workspace_id = await _workspace_capability(
        database,
        seeded,
        ["site:read", "field-definition:write"],
        "083-18-a Legacy Writer Proof",
    )
    legacy_capability_id = _TEST_CAPABILITY_BY_WORKSPACE[legacy_workspace_id]
    legacy_type_id = uuid4()
    legacy_field_id = uuid4()
    async with _owner(database) as owner:
        await owner.execute(
            """
            INSERT INTO content.content_type_base (
                id, site_id, "key", labels, slug_pattern, status,
                definition_version, settings
            ) VALUES ($1, $2, 'legacy-proof', '{"en":"Legacy proof"}'::jsonb,
                      '/legacy-proof/{slug}', 'ACTIVE', 1, '{}'::jsonb)
            """,
            legacy_type_id,
            seeded["site_id"],
        )
        await owner.execute(
            """
            INSERT INTO content.field_definition_base (
                id, site_id, type_id, "key", label, field_type, required,
                localized, cardinality, "position", validation, ui_options,
                definition_version
            ) VALUES ($1, $2, $3, 'legacy_body', 'Legacy body',
                      'short_text', false, false, 1, 0, '{}'::jsonb,
                      '{}'::jsonb, 1)
            """,
            legacy_field_id,
            seeded["site_id"],
            legacy_type_id,
        )

    # The direct downgrade runs: the EMPTY 086_001 step passes, then
    # the 085_001 step drops only its own artifacts.
    await run_migration(
        database.settings.resolved_owner_dsn(),
        expected_database=database.name,
        operation="downgrade",
        revision="084_001",
    )
    async with _owner(database) as owner:
        head = await owner.fetchval(
            "SELECT version_num::text FROM control.alembic_version"
        )
        table_gone = await owner.fetchval(
            f"SELECT to_regclass('{_FACTS_TABLE}') IS NULL"
        )
        check_gone = await owner.fetchval(
            f"SELECT to_regprocedure('{_CHECK_QUALIFIED}()') IS NULL"
        )
        writer_def = await owner.fetchval(
            "SELECT pg_get_functiondef($1::regprocedure)", _UPDATE_QUALIFIED
        )
        surface = await _writer_execute_surface(owner)
    assert head == "084_001"
    assert table_gone is True
    assert check_gone is True
    writer_def = str(writer_def)
    # The exact prior (047) writer: the byte-identical original
    # statement, the legacy re-read/return, and none of the capture.
    assert _LEGACY_UPDATE_STMT in writer_def
    assert (
        "SELECT f.* INTO updated FROM content.field_definition f WHERE f.id=locked.id;"
    ) in writer_def
    assert "field_definition_patch_row_effect" not in writer_def
    assert "res_operation_id" not in writer_def
    assert "WITH prior AS (" not in writer_def
    # The exact existing grant surface: EXECUTE for the runtime role
    # only, plus the owner's implicit privilege; every other role and
    # PUBLIC denied.
    _assert_exact_writer_grant_surface(surface)

    # The restored legacy writer performs a real field write with no
    # facts table at all: one direct definer call in a single owner
    # transaction with the trusted GUC context (the app's positive
    # HTTP path is exercised at the current head by the main test).
    legacy_operation_id = uuid4()
    legacy_label = "083-18-a legacy label"
    async with _owner(database) as owner:
        async with owner.transaction():
            await owner.execute(
                "SELECT set_config('app.session_id', $1, true)",
                str(legacy_workspace_id),
            )
            await owner.execute(
                "SELECT set_config('app.capability_id', $1, true)",
                str(legacy_capability_id),
            )
            await owner.execute(
                "SELECT set_config('app.operation_id', $1, true)",
                str(legacy_operation_id),
            )
            row = await owner.fetchrow(
                "SELECT * FROM content.slaif_agent_field_definition_update("
                "$1, $2, $3, $4, NULL, NULL, NULL, NULL, NULL, NULL, $5)",
                seeded["site_id"],
                legacy_type_id,
                legacy_field_id,
                legacy_label,
                1,
            )
    assert row is not None
    assert row["id"] == legacy_field_id
    assert row["label"] == legacy_label
    assert int(row["definition_version"]) == 2
    assert row["localized"] is False
    # Effective (workspace overlay) state, canonical invariance, the
    # absent facts table and the unchanged head in one pass.
    async with _owner(database) as owner:
        async with owner.transaction():
            await owner.execute(
                "SELECT set_config('app.session_id', $1, true)",
                str(legacy_workspace_id),
            )
            effective_field = await owner.fetchval(
                "SELECT definition_version FROM content.field_definition WHERE id=$1",
                legacy_field_id,
            )
            effective_type = await owner.fetchval(
                "SELECT definition_version FROM content.content_type WHERE id=$1",
                legacy_type_id,
            )
        table_still_gone = await owner.fetchval(
            f"SELECT to_regclass('{_FACTS_TABLE}') IS NULL"
        )
        facts_head = await owner.fetchval(
            "SELECT version_num::text FROM control.alembic_version"
        )
        base_field = await owner.fetchrow(
            "SELECT definition_version, label"
            " FROM content.field_definition_base WHERE id=$1",
            legacy_field_id,
        )
        base_type = await owner.fetchval(
            "SELECT definition_version FROM content.content_type_base WHERE id=$1",
            legacy_type_id,
        )
    assert int(effective_field) == 2
    assert int(effective_type) == 2
    assert table_still_gone is True
    assert facts_head == "084_001"
    assert base_field is not None
    assert int(base_field["definition_version"]) == 1
    assert base_field["label"] == "Legacy body"
    assert int(base_type) == 1

    # Re-upgrade the next step to 085_001 restores the capture
    # surface.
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
        writer_def = await owner.fetchval(
            "SELECT pg_get_functiondef($1::regprocedure)", _UPDATE_QUALIFIED
        )
        surface = await _writer_execute_surface(owner)
    assert head == "085_001"
    writer_def = str(writer_def)
    assert "WITH prior AS (" in writer_def
    assert "field_definition_patch_row_effect" in writer_def
    _assert_exact_writer_grant_surface(surface)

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
async def test_083_18a_downgrade_recorded_facts_ratchet(
    agent_site_database: AgentSiteDatabase,
) -> None:
    """Recorded facts refuse the downgrade before any effect (two levels)."""

    database = agent_site_database

    # One real seed in this disposable fixture at the released
    # 086_001 head: two decisive field PATCH facts.  The 087_001
    # direct-downgrade ratchet makes every head at or above 087_001 a
    # dead end for the raw chain under test, so the subject is staged
    # at its own released head.
    await seed_field_input_pair(database, historical_head="086_001")
    async with _owner(database) as owner:
        before_head = await owner.fetchval(
            "SELECT version_num::text FROM control.alembic_version"
        )
        before_rows = await owner.fetch(
            f"SELECT * FROM {_FACTS_TABLE} ORDER BY operation_id"
        )
    assert before_head == "086_001"
    assert len(before_rows) == 2

    # The operator preflight chain refuses first at the established
    # 081 retained-heading-facts guard (the refusal ordering is
    # preserved), and the 085 preflight itself refuses the non-empty
    # table.
    with pytest.raises(BootstrapStateError, match="retained heading review facts"):
        await downgrade(database.settings)
    async with _owner(database) as owner:
        with pytest.raises(
            BootstrapStateError, match="field-definition patch row effect facts"
        ):
            await _assert_field_definition_patch_row_effects_downgrade(owner)

    # The direct Alembic ratchet: the chain passes the EMPTY 086_001
    # step and the 085_001 downgrade body refuses before any effect,
    # head and every fact exactly as found.
    with pytest.raises(DBAPIError) as exc_info:
        await run_migration(
            database.settings.resolved_owner_dsn(),
            expected_database=database.name,
            operation="downgrade",
            revision="084_001",
        )
    underlying = exc_info.value.orig
    assert "FIELD_DEFINITION_PATCH_ROW_EFFECT_DOWNGRADE_UNSUPPORTED" in str(underlying)
    assert getattr(underlying, "sqlstate", None) == "P0001"

    async with _owner(database) as owner:
        after_head = await owner.fetchval(
            "SELECT version_num::text FROM control.alembic_version"
        )
        after_rows = await owner.fetch(
            f"SELECT * FROM {_FACTS_TABLE} ORDER BY operation_id"
        )
    assert after_head == "086_001"
    assert after_rows == before_rows

    # The empty-table preflight passes once the disposable fixture
    # facts are removed (test-only state arrangement; the table is
    # untouched by the direct call).
    async with _owner(database) as owner:
        await owner.execute(f"DELETE FROM {_FACTS_TABLE}")
        await _assert_field_definition_patch_row_effects_downgrade(owner)
