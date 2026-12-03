# ruff: noqa: E501
"""083-20-a: stamp the Agent field PATCH producer on the effective
field revision.

Native PostgreSQL integration coverage for the 087_001 producer
surface:

1. the documented quiesced operator transition on a populated released
   086_001 schema: the real freeze/accept/discard lifecycle drains the
   pair, the operator upgrade and reconcile install the revision, and
   the prior canonical rows, retained snapshot and retention bytes,
   085 facts, role surface and readiness survive byte-identical with
   historical stamps NULL and subsequent real Agent mutation stamping
   the trusted operation identity;
2. the pending-work refusal: a prepared 086_001 workspace with pending
   COW operations refuses the operator upgrade before any effect;
3. the equal-counter sibling proof: two independent genuine PATCHes on
   one initial field end at the same counter and the same localized
   value yet carry different exact trusted operation UUIDs on their
   actual effective overlay rows, uncovered fields stay NULL, and one
   real publication is the only path by which a stamp reaches the
   canonical row;
4. the human Editor clear: both the ordinary Human and the
   Human-on-Agent HTTP request contexts reach the one 040 writer and a
   successful write clears any previous Agent attribution on the
   effective COW row with the exact 15-key wire shape preserved; the
   frozen foundation 0.2.1 overlay view projects a NULL change-row
   column as the base value until the cleared state is published, so
   the real freeze + accept of the Human-on-Agent workspace is the
   asserted only path by which the cleared row reaches canonical;
5. the existing stale refusal, exact idempotent replay, and the real
   late 078-journal fault: the failed write leaves no stamp, no fact,
   no completion and no retained reservation, and the same-key retry
   records exactly once with a fresh stamp;
6. the serializer shapes: the Agent and Editor field responses, the
   076 frozen field documents, and the deployed 082 read model's added,
   modified and deleted field shapes (including a mutation over a
   stamped prior value) never expose the internal key;
7. the unconditional downgrade ratchet at both the direct Alembic and
   the operator levels, the untouched historical guards, and the
   unchanged runtime privilege limits.
"""

from __future__ import annotations

import importlib
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, cast
from uuid import UUID, uuid4

import httpx
import pytest
from conftest import AgentSiteDatabase
from cv_field_input_fixture import (
    MODEL_SCOPES,
    _freeze_ready_workspace_capability,
    seed_field_input_pair,
)
from slaif_agent_site.agent_api.app import create_app as create_agent_app
from slaif_agent_site.agent_state.capability import generate_capability_token
from slaif_agent_site.agent_state.foundation import (
    get_cow_status,
    get_session_operations,
)
from slaif_agent_site.bootstrap.service import (
    BootstrapStateError,
    downgrade,
    reconcile,
    upgrade,
    validate,
)
from slaif_agent_site.config import EnvironmentMode, ServiceSettings
from slaif_agent_site.control_api.database import ControlDatabase
from slaif_agent_site.db.connections import owner_connection
from slaif_agent_site.db.executor import AsyncpgExecutor
from slaif_agent_site.db.migrations import run_migration
from slaif_agent_site.db.readiness import ReadinessState
from slaif_agent_site.editor_api.app import create_app as create_editor_app
from slaif_agent_site.editor_api.database import EditorDatabase
from slaif_agent_site.review_worker.accept_job import MediaBoundary, run_accept_job
from slaif_agent_site.review_worker.discard_job import run_discard_job
from sqlalchemy.exc import DBAPIError
from test_agent_mutations import _agent_settings
from test_field_definition_patch_row_effects import (
    _LATE_FAULT_DROP_FUNC_SQL,
    _LATE_FAULT_DROP_TABLE_SQL,
    _LATE_FAULT_DROP_TRIGGER_SQL,
    _LATE_FAULT_FUNC_SQL,
    _LATE_FAULT_TABLE_SQL,
    _LATE_FAULT_TRIGGER_SQL,
)
from test_freeze_review_snapshot import (
    _freeze_claim_run,
    _worker_pool,
    _worker_settings,
)
from test_heading_row_effects import _control_settings, _editor_db_settings
from test_real_human_accept import _claim_accept, _media_settings
from test_real_human_discard import _claim_discard
from test_retained_field_definition_patch_effects import (
    _control_post,
    _json,
    _manifest_row,
    _retention_row,
    _snapshot_row,
)
from test_review_surface_read_model import _read_model
from test_same_workspace_re_review import _revision, _workspace_state

# Bound to the real 087_001 and 085_001 migration sources: their names
# are the surface under test (the same pattern the 078/079/085/086
# modules use).
_M087 = importlib.import_module(
    "slaif_agent_site.db.alembic.versions.087_001_field_revision_producer"
)
assert _M087 is not None  # the 087 module import is the surface binding
_M085 = importlib.import_module(
    "slaif_agent_site.db.alembic.versions.085_001_field_definition_patch_row_effect"
)
assert _M085 is not None  # the 085 module import is the surface binding

_COLUMN = _M087._COLUMN
_AGENT_WRITE = _M087._AGENT_QUALIFIED
_HUMAN_WRITE = _M087._HUMAN_QUALIFIED
_FACTS_TABLE = _M085._FACTS_TABLE
_ROLES_WITHOUT_WRITER_ACCESS = tuple(_M085._ROLES_WITHOUT_FACTS_ACCESS)

# The exact public field wire shape (the 076 frozen field documents,
# the Agent and Editor field responses): 15 explicit keys, never the
# internal producer identity.
_PUBLIC_FIELD_KEYS = frozenset(
    {
        "id",
        "site_id",
        "type_id",
        "key",
        "label",
        "field_type",
        "required",
        "localized",
        "cardinality",
        "position",
        "validation",
        "ui_options",
        "definition_version",
        "created_at",
        "updated_at",
    }
)
_RETENTION_TABLE = "control.field_definition_review_retention"
_HEAD_SQL = "SELECT version_num::text FROM control.alembic_version"


@asynccontextmanager
async def _owner(database: AgentSiteDatabase) -> AsyncIterator[Any]:
    async with owner_connection(
        database.settings.resolved_owner_dsn(),
        expected_database=database.name,
    ) as connection:
        yield connection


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
            transport=httpx.ASGITransport(app=app),
            base_url="http://agent.test",
        ) as client:
            yield client


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _patch_path(facts: Any) -> str:
    return (
        f"/api/agent/v1/content-model/types/{facts.type_id}"
        f"/fields/{facts.counter_field_id}"
    )


async def _cow_enabled(database: AgentSiteDatabase) -> bool:
    async with _owner(database) as owner:
        return bool(
            (await get_cow_status(AsyncpgExecutor(owner), schema="content"))["enabled"]
        )


async def _effective_field(
    database: AgentSiteDatabase,
    workspace_id: UUID,
    field_id: UUID,
) -> dict[str, Any] | None:
    """The COW-effective row for the named workspace (the established
    narrow owner-side inspection: the product view read under the
    transaction session identity)."""

    async with _owner(database) as owner:
        async with owner.transaction():
            await owner.execute(
                "SELECT set_config('app.session_id', $1, true)",
                str(workspace_id),
            )
            row = await owner.fetchrow(
                "SELECT * FROM content.field_definition WHERE id = $1",
                field_id,
            )
    return dict(row) if row is not None else None


async def _latest_cow_row(
    database: AgentSiteDatabase,
    workspace_id: UUID,
    field_id: UUID,
) -> dict[str, Any] | None:
    """The latest COW change row that actually received the write.

    The frozen foundation 0.2.1 overlay view projects a NULL
    change-row column as the base (canonical) value, so a human clear
    of the producer attribution is asserted on the effective row
    itself; the cleared state reaches canonical only through the
    unconditional promotion of an authorized publication.
    """

    async with _owner(database) as owner:
        row = await owner.fetchrow(
            "SELECT label, definition_version, producer_operation_id"
            " FROM content.field_definition_changes"
            " WHERE id = $1 AND session_id = $2"
            " ORDER BY _cow_order DESC LIMIT 1",
            field_id,
            workspace_id,
        )
    return dict(row) if row is not None else None


async def _writer_executes(
    database: AgentSiteDatabase,
) -> dict[str, dict[str, bool]]:
    """The effective EXECUTE surface of both bounded field writers."""

    surface: dict[str, dict[str, bool]] = {"agent": {}, "human": {}}
    async with _owner(database) as owner:
        for qualified in (_AGENT_WRITE, _HUMAN_WRITE):
            which = "agent" if qualified == _AGENT_WRITE else "human"
            for role in (*_ROLES_WITHOUT_WRITER_ACCESS, "public"):
                surface[which][role] = (
                    await owner.fetchval(
                        "SELECT has_function_privilege($1, $2, 'EXECUTE')",
                        role,
                        qualified,
                    )
                    is True
                )
            surface[which]["slaif_owner"] = (
                await owner.fetchval(
                    "SELECT has_function_privilege('slaif_owner', $1, 'EXECUTE')",
                    qualified,
                )
                is True
            )
    return surface


async def _facts_rows(
    database: AgentSiteDatabase, workspace_id: UUID | None = None
) -> list[Any]:
    if workspace_id is None:
        async with _owner(database) as owner:
            return list(
                await owner.fetch(f"SELECT * FROM {_FACTS_TABLE} ORDER BY operation_id")
            )
    async with _owner(database) as owner:
        return list(
            await owner.fetch(
                f"SELECT * FROM {_FACTS_TABLE} WHERE workspace_id=$1"
                " ORDER BY operation_id",
                workspace_id,
            )
        )


@pytest.mark.asyncio
async def test_083_20a_quiesced_upgrade_preserves_release_surface(
    agent_site_database: AgentSiteDatabase,
    tmp_path: Path,
) -> None:
    """The documented quiesced 086 -> 087 operator transition is safe."""

    database = agent_site_database
    facts = await seed_field_input_pair(database, historical_head="086_001")
    async with _owner(database) as owner:
        assert await owner.fetchval(_HEAD_SQL) == "086_001"
    pool = await _worker_pool(database)
    boundary = MediaBoundary(settings=_media_settings(database, tmp_path / "media"))
    try:
        # --- A: real human freeze + real human accept (publish A's
        #     image to the canonical row at the released head).
        response = await _control_post(
            database,
            facts.workspace_a_id,
            "freeze/",
            facts.delegator_id,
            facts.site_id,
        )
        assert response.status_code == 202, response.text
        result_a0, _ = await _freeze_claim_run(
            database,
            workspace_id=facts.workspace_a_id,
            site_id=facts.site_id,
            delegator_id=facts.delegator_id,
            pool=pool,
            claimant="frp-freeze-a",
        )
        assert result_a0.status == "SUCCEEDED", result_a0.error
        status_a, pointer_a = await _workspace_state(database, facts.workspace_a_id)
        assert status_a == "REVIEW"
        assert pointer_a is not None
        snapshot_a = await _snapshot_row(database, pointer_a)
        manifest_a = await _manifest_row(database, pointer_a)
        assert await _retention_row(database, snapshot_a["id"]) is not None

        # --- B: real freeze, then real human discard (terminal
        #     cleanup of the sibling's pending work).
        response = await _control_post(
            database,
            facts.workspace_b_id,
            "freeze/",
            facts.delegator_id,
            facts.site_id,
        )
        assert response.status_code == 202, response.text
        result_b0, _ = await _freeze_claim_run(
            database,
            workspace_id=facts.workspace_b_id,
            site_id=facts.site_id,
            delegator_id=facts.delegator_id,
            pool=pool,
            claimant="frp-freeze-b",
        )
        assert result_b0.status == "SUCCEEDED", result_b0.error
        status_b, pointer_b = await _workspace_state(database, facts.workspace_b_id)
        assert status_b == "REVIEW"
        assert pointer_b is not None
        snapshot_b = await _snapshot_row(database, pointer_b)
        assert await _retention_row(database, snapshot_b["id"]) is not None

        response = await _control_post(
            database,
            facts.workspace_a_id,
            "accept/",
            facts.delegator_id,
            facts.site_id,
            body={
                "snapshot_id": str(snapshot_a["id"]),
                "digest": snapshot_a["digest"],
                "manifest_digest": manifest_a["manifest_digest"],
                "acknowledge_summary": True,
            },
        )
        assert response.status_code == 202, response.text
        job_a = await _claim_accept(database, "frp-accept-a")
        result_a = await run_accept_job(
            pool, _worker_settings(database), job_a, media=boundary
        )
        assert result_a.status == "SUCCEEDED", result_a.error
        status_a, _ = await _workspace_state(database, facts.workspace_a_id)
        assert status_a == "ACCEPTED"

        response = await _control_post(
            database,
            facts.workspace_b_id,
            "discard/",
            facts.delegator_id,
            facts.site_id,
            body={"acknowledge_discard": True},
        )
        assert response.status_code == 202, response.text
        job_b = await _claim_discard(database, "frp-discard-b")
        result_b = await run_discard_job(pool, _worker_settings(database), job_b)
        assert result_b.status == "SUCCEEDED", result_b.error
        status_b, _ = await _workspace_state(database, facts.workspace_b_id)
        assert status_b == "DISCARDED"

        # --- Quiescence by the operator gate's own public check: no
        #     pending operation in any non-terminal workspace.
        async with _owner(database) as owner:
            non_terminal = await owner.fetch(
                "SELECT id FROM control.workspace"
                " WHERE status NOT IN ('ACCEPTED','DISCARDED')"
            )
            executor = AsyncpgExecutor(owner)
            pending_by_workspace = {
                row["id"]: await get_session_operations(
                    executor, row["id"], schema="content"
                )
                for row in non_terminal
            }
            pending_a = await get_session_operations(
                executor, facts.workspace_a_id, schema="content"
            )
            pending_b = await get_session_operations(
                executor, facts.workspace_b_id, schema="content"
            )
        assert all(pending == [] for pending in pending_by_workspace.values())
        assert pending_a == []
        assert pending_b == []

        # --- Capture the released surface before the upgrade.
        async with _owner(database) as owner:
            canon_fields_before = await owner.fetch(
                "SELECT * FROM content.field_definition_base"
                " WHERE site_id = $1 ORDER BY id",
                facts.site_id,
            )
            canon_types_before = await owner.fetch(
                "SELECT * FROM content.content_type_base"
                " WHERE site_id = $1 ORDER BY id",
                facts.site_id,
            )
            retention_before = await owner.fetch(
                f"SELECT * FROM {_RETENTION_TABLE} ORDER BY snapshot_id"
            )
            snapshots_before = await owner.fetch(
                "SELECT * FROM control.review_snapshot ORDER BY id"
            )
            facts_before = await owner.fetch(
                f"SELECT * FROM {_FACTS_TABLE} ORDER BY operation_id"
            )
            revision_before = r0 = await _revision(database, facts.site_id)

        # --- The operator transition: upgrade + reconcile.
        await upgrade(database.settings)
        await reconcile(database.settings)

        async with _owner(database) as owner:
            head_after = await owner.fetchval(_HEAD_SQL)
            column_meta = await owner.fetchrow(
                "SELECT is_nullable, column_default"
                " FROM information_schema.columns"
                " WHERE table_schema = 'content'"
                " AND table_name = 'field_definition_base'"
                " AND column_name = $1",
                _COLUMN,
            )
            base_kind = await owner.fetchval(
                "SELECT c.relkind::text FROM pg_class c"
                " JOIN pg_namespace n ON n.oid = c.relnamespace"
                " WHERE n.nspname = 'content'"
                " AND c.relname = 'field_definition_base'"
            )
            view_kind = await owner.fetchval(
                "SELECT c.relkind::text FROM pg_class c"
                " JOIN pg_namespace n ON n.oid = c.relnamespace"
                " WHERE n.nspname = 'content'"
                " AND c.relname = 'field_definition'"
            )
            view_column = await owner.fetchval(
                "SELECT count(*) FROM information_schema.columns"
                " WHERE table_schema = 'content'"
                " AND table_name = 'field_definition'"
                " AND column_name = $1",
                _COLUMN,
            )
            canon_fields_after = await owner.fetch(
                "SELECT * FROM content.field_definition_base"
                " WHERE site_id = $1 ORDER BY id",
                facts.site_id,
            )
            canon_types_after = await owner.fetch(
                "SELECT * FROM content.content_type_base"
                " WHERE site_id = $1 ORDER BY id",
                facts.site_id,
            )
            retention_after = await owner.fetch(
                f"SELECT * FROM {_RETENTION_TABLE} ORDER BY snapshot_id"
            )
            snapshots_after = await owner.fetch(
                "SELECT * FROM control.review_snapshot ORDER BY id"
            )
            facts_after = await owner.fetch(
                f"SELECT * FROM {_FACTS_TABLE} ORDER BY operation_id"
            )

        assert head_after == "087_001"
        assert column_meta is not None
        assert column_meta["is_nullable"] == "YES"
        assert column_meta["column_default"] is None
        assert base_kind == "r"
        assert view_kind == "v"
        assert int(view_column) == 1
        assert await _cow_enabled(database) is True
        # Prior canonical values preserved byte-identical; the new
        # column starts NULL (unknown origin) on every historical row.
        assert [dict(row) for row in canon_fields_after] == [
            {**dict(before), _COLUMN: None} for before in canon_fields_before
        ]
        assert [dict(row) for row in canon_types_after] == [
            dict(before) for before in canon_types_before
        ]
        # Retained snapshot bytes, retention bytes, 085 facts and the
        # site revision survive the transition exactly.
        assert [dict(row) for row in retention_after] == [
            dict(row) for row in retention_before
        ]
        assert [dict(row) for row in snapshots_after] == [
            dict(row) for row in snapshots_before
        ]
        assert [dict(row) for row in facts_after] == [dict(row) for row in facts_before]
        assert await _revision(database, facts.site_id) == revision_before

        marker, validation = await validate(database.settings)
        assert marker.state is ReadinessState.HARDENED
        assert validation.safe, validation.violations

        # The exact bounded writer grant surface is unchanged.
        surface = await _writer_executes(database)
        assert surface["agent"]["slaif_agent_runtime"] is True
        assert surface["agent"]["slaif_owner"] is True
        assert all(
            value is False
            for role, value in surface["agent"].items()
            if role not in ("slaif_agent_runtime", "slaif_owner")
        )
        assert surface["human"]["slaif_editor_runtime"] is True
        assert surface["human"]["slaif_control"] is True
        assert surface["human"]["slaif_owner"] is True
        assert all(
            value is False
            for role, value in surface["human"].items()
            if role not in ("slaif_editor_runtime", "slaif_control", "slaif_owner")
        )

        # --- Subsequent real mutation behavior: one fresh workspace,
        #     one genuine label-only Agent PATCH over the published
        #     prior value: the trusted stamp lands on the overlay row.
        token_c, workspace_c_id = await _freeze_ready_workspace_capability(
            database,
            {"site_id": facts.site_id, "delegator_id": facts.delegator_id},
            ["site:read", "content-model:read", "field-definition:write"],
            "083-20-a Post Upgrade",
        )
        async with _agent_client(database) as client:
            post = await client.patch(
                _patch_path(facts),
                json={
                    "label": "Note body 083-20",
                    "expected_definition_version": (
                        facts.counter_base_definition_version + 1
                    ),
                },
                headers={
                    **_headers(token_c),
                    "Idempotency-Key": "08320-a-post-upgrade",
                },
            )
            assert post.status_code == 200, post.text
            post_body = cast("dict[str, Any]", post.json())
            post_op = UUID(str(post_body["operation_id"]))
            record = cast("dict[str, Any]", post_body["record"])
            assert set(record) == _PUBLIC_FIELD_KEYS
            # The label-only write preserves the published image (A's
            # published localized value), independent of C's input.
            assert record["localized"] is facts.patch_a_localized_observed
            assert int(record["definition_version"]) == (
                facts.counter_base_definition_version + 2
            )
            read = await client.get(_patch_path(facts), headers=_headers(token_c))
            assert read.status_code == 200, read.text
            assert set(read.json()) == _PUBLIC_FIELD_KEYS

        effective = await _effective_field(
            database, workspace_c_id, facts.counter_field_id
        )
        assert effective is not None
        assert effective["producer_operation_id"] == post_op
        assert int(effective["definition_version"]) == (
            facts.counter_base_definition_version + 2
        )
        async with _owner(database) as owner:
            base = await owner.fetchrow(
                "SELECT definition_version, localized, producer_operation_id"
                " FROM content.field_definition_base WHERE id = $1",
                facts.counter_field_id,
            )
        assert base is not None
        assert int(base["definition_version"]) == (
            facts.counter_base_definition_version + 1
        )
        assert base["localized"] is facts.patch_a_localized_observed
        assert base["producer_operation_id"] is None
        # The genuine write-time 085 fact recorded the pair exactly.
        rows = await _facts_rows(database, workspace_c_id)
        assert len(rows) == 1
        row = rows[0]
        assert row["operation_id"] == post_op
        assert row["localized_before"] is facts.patch_a_localized_observed
        assert row["definition_version_before"] == (
            facts.counter_base_definition_version + 1
        )
        assert row["localized_after"] is facts.patch_a_localized_observed
        assert row["definition_version_after"] == (
            facts.counter_base_definition_version + 2
        )
        assert r0 is not None
    finally:
        await pool.close()


@pytest.mark.asyncio
async def test_083_20a_pending_cow_refuses_upgrade_without_effects(
    agent_site_database: AgentSiteDatabase,
) -> None:
    """A prepared prior-head workspace with pending COW work refuses."""

    database = agent_site_database
    facts = await seed_field_input_pair(database, historical_head="086_001")

    async with _owner(database) as owner:
        assert await owner.fetchval(_HEAD_SQL) == "086_001"
        executor = AsyncpgExecutor(owner)
        pending_a = await get_session_operations(
            executor, facts.workspace_a_id, schema="content"
        )
        pending_b = await get_session_operations(
            executor, facts.workspace_b_id, schema="content"
        )
        canon_before = await owner.fetch(
            "SELECT * FROM content.field_definition_base"
            " WHERE site_id = $1 ORDER BY id",
            facts.site_id,
        )
    assert pending_a
    assert pending_b

    with pytest.raises(
        BootstrapStateError,
        match="cannot upgrade while a workspace has pending COW operations",
    ):
        await upgrade(database.settings)

    # State exactly as found: head, COW, canonical, facts, statuses.
    async with _owner(database) as owner:
        head_after = await owner.fetchval(_HEAD_SQL)
        cow_enabled = bool(
            (await get_cow_status(AsyncpgExecutor(owner), schema="content"))["enabled"]
        )
        canon_after = await owner.fetch(
            "SELECT * FROM content.field_definition_base"
            " WHERE site_id = $1 ORDER BY id",
            facts.site_id,
        )
        fact_count = await owner.fetchval(f"SELECT count(*) FROM {_FACTS_TABLE}")
        status_a = await owner.fetchval(
            "SELECT status FROM control.workspace WHERE id = $1",
            facts.workspace_a_id,
        )
        status_b = await owner.fetchval(
            "SELECT status FROM control.workspace WHERE id = $1",
            facts.workspace_b_id,
        )
    assert head_after == "086_001"
    assert cow_enabled is True
    assert [dict(row) for row in canon_after] == [dict(row) for row in canon_before]
    assert int(fact_count) == 2
    # Both pair workspaces stay exactly as found (the site's seed
    # workspace is unrelated state and is not asserted here).
    assert status_a == "ACTIVE"
    assert status_b == "ACTIVE"


@pytest.mark.asyncio
async def test_083_20a_equal_counter_siblings_carry_distinct_producers(
    agent_site_database: AgentSiteDatabase,
    tmp_path: Path,
) -> None:
    """Equal counters carry distinct trusted operation stamps."""

    database = agent_site_database
    facts = await seed_field_input_pair(database, same_localized=True)
    pool = await _worker_pool(database)
    boundary = MediaBoundary(settings=_media_settings(database, tmp_path / "media"))
    try:
        r0 = await _revision(database, facts.site_id)

        # --- Sibling stamps BEFORE any publication: the owner-side
        #     effective rows show the same resulting counter and the
        #     same localized value with DIFFERENT exact trusted
        #     operation UUIDs.
        effective_a = await _effective_field(
            database, facts.workspace_a_id, facts.counter_field_id
        )
        effective_b = await _effective_field(
            database, facts.workspace_b_id, facts.counter_field_id
        )
        assert effective_a is not None
        assert effective_b is not None
        assert int(effective_a["definition_version"]) == (
            facts.counter_base_definition_version + 1
        )
        assert int(effective_b["definition_version"]) == (
            facts.counter_base_definition_version + 1
        )
        assert effective_a["localized"] is facts.patch_a_localized_observed
        assert effective_b["localized"] is facts.patch_b_localized_observed
        assert effective_a["localized"] is effective_b["localized"]
        assert effective_a["producer_operation_id"] == (facts.patch_a_operation_id)
        assert effective_b["producer_operation_id"] == (facts.patch_b_operation_id)
        assert (
            effective_a["producer_operation_id"]
            != (effective_b["producer_operation_id"])
        )

        # Uncovered fields stay NULL: no inferred or backfilled origin.
        async with _owner(database) as owner:
            async with owner.transaction():
                await owner.execute(
                    "SELECT set_config('app.session_id', $1, true)",
                    str(facts.workspace_a_id),
                )
                stable = await owner.fetchrow(
                    "SELECT producer_operation_id"
                    " FROM content.field_definition WHERE id = $1",
                    facts.stable_field_id,
                )
                ref = await owner.fetchrow(
                    "SELECT producer_operation_id"
                    " FROM content.field_definition WHERE id = $1",
                    facts.ref_field_id,
                )
        assert stable is not None
        assert stable["producer_operation_id"] is None
        assert ref is not None
        assert ref["producer_operation_id"] is None

        # The canonical row is untouched pre-publication.
        async with _owner(database) as owner:
            base = await owner.fetchrow(
                "SELECT definition_version, localized, producer_operation_id"
                " FROM content.field_definition_base WHERE id = $1",
                facts.counter_field_id,
            )
        assert base is not None
        assert int(base["definition_version"]) == (
            facts.counter_base_definition_version
        )
        assert base["localized"] is facts.counter_base_localized
        assert base["producer_operation_id"] is None

        # Public Agent reads: exactly the 15-key shape, no internal key.
        async with _agent_client(database) as client:
            for token in (facts.token_a, facts.token_b):
                read = await client.get(_patch_path(facts), headers=_headers(token))
                assert read.status_code == 200, read.text
                assert set(read.json()) == _PUBLIC_FIELD_KEYS

        # --- Publish A ONLY through the real freeze + accept worker.
        response = await _control_post(
            database,
            facts.workspace_a_id,
            "freeze/",
            facts.delegator_id,
            facts.site_id,
        )
        assert response.status_code == 202, response.text
        result_a0, _ = await _freeze_claim_run(
            database,
            workspace_id=facts.workspace_a_id,
            site_id=facts.site_id,
            delegator_id=facts.delegator_id,
            pool=pool,
            claimant="frp-sib-freeze-a",
        )
        assert result_a0.status == "SUCCEEDED", result_a0.error
        status_a, pointer_a = await _workspace_state(database, facts.workspace_a_id)
        assert status_a == "REVIEW"
        assert pointer_a is not None
        snapshot_a = await _snapshot_row(database, pointer_a)
        manifest_a = await _manifest_row(database, pointer_a)
        response = await _control_post(
            database,
            facts.workspace_a_id,
            "accept/",
            facts.delegator_id,
            facts.site_id,
            body={
                "snapshot_id": str(snapshot_a["id"]),
                "digest": snapshot_a["digest"],
                "manifest_digest": manifest_a["manifest_digest"],
                "acknowledge_summary": True,
            },
        )
        assert response.status_code == 202, response.text
        job_a = await _claim_accept(database, "frp-sib-accept-a")
        result_a = await run_accept_job(
            pool, _worker_settings(database), job_a, media=boundary
        )
        assert result_a.status == "SUCCEEDED", result_a.error
        status_a, _ = await _workspace_state(database, facts.workspace_a_id)
        assert status_a == "ACCEPTED"
        assert await _revision(database, facts.site_id) == r0 + 1

        # The one real Agent stamp becomes canonical only through the
        # authorized publication.
        async with _owner(database) as owner:
            canon = await owner.fetchrow(
                "SELECT definition_version, localized, producer_operation_id"
                " FROM content.field_definition_base WHERE id = $1",
                facts.counter_field_id,
            )
        assert canon is not None
        assert int(canon["definition_version"]) == (
            facts.counter_base_definition_version + 1
        )
        assert canon["localized"] is facts.patch_a_localized_observed
        assert canon["producer_operation_id"] == facts.patch_a_operation_id

        # Sibling isolation: B's overlay keeps its own stamp and image;
        # B remains in its own lifecycle state.
        effective_b2 = await _effective_field(
            database, facts.workspace_b_id, facts.counter_field_id
        )
        assert effective_b2 is not None
        assert effective_b2["producer_operation_id"] == (facts.patch_b_operation_id)
        assert int(effective_b2["definition_version"]) == (
            facts.counter_base_definition_version + 1
        )
        assert effective_b2["localized"] is facts.patch_b_localized_observed
        status_b, _ = await _workspace_state(database, facts.workspace_b_id)
        assert status_b == "ACTIVE"
    finally:
        await pool.close()


@asynccontextmanager
async def _editor_http(
    database: AgentSiteDatabase,
) -> AsyncIterator[tuple[Any, httpx.AsyncClient]]:
    """The real Editor app over the scratch database (the established
    production-login pattern with this fixture's runtime credentials)."""

    control = ControlDatabase(_control_settings(database))
    editor = EditorDatabase(_editor_db_settings(database))
    app = create_editor_app(
        settings=ServiceSettings(mode=EnvironmentMode.TEST),
        database=control,
        editor_database=editor,
    )
    await control.start()
    await editor.start()
    try:
        async with app.router.lifespan_context(app):
            client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://editor.test",
                timeout=60,
            )
            try:
                yield control, client
            finally:
                await client.aclose()
    finally:
        await editor.stop()
        await control.stop()


async def _agent_workspace_capability(
    database: AgentSiteDatabase, site_id: UUID, delegator_id: UUID
) -> tuple[str, UUID]:
    """One real AGENT workspace (product trusted create) plus a real
    capability with the model scopes.

    The Human-on-Agent editor path requires actor_type = AGENT (the
    069 workspace assert); the fixture pair's workspaces are direct
    owner seeds with the HUMAN actor.  This mirrors the established
    HOA workspace pattern of the heading-effects fixtures."""
    token, public_id, digest = generate_capability_token()
    async with _owner(database) as owner:
        row = await owner.fetchrow(
            "SELECT id FROM control.slaif_human_agent_workspace_create("
            "$1,$2,$3,$4,'L4_SITE_ARCHITECT',$5::text[],'{}'::jsonb,"
            "ARRAY[]::text[],4,2,1,1,1,1)",
            site_id,
            delegator_id,
            "083-20-a human editor agent workspace",
            "Field producer attribution.",
            list(MODEL_SCOPES),
        )
        assert row is not None
        workspace_id = row["id"]
        await owner.execute(
            "INSERT INTO control.capability (workspace_id, public_id,"
            " secret_digest, scopes, expires_at) VALUES ($1,$2,$3,"
            "$4::jsonb, now() + interval '30 minutes')",
            workspace_id,
            public_id,
            digest,
            json.dumps(MODEL_SCOPES),
        )
    return token, workspace_id


async def _seed_editor_human(database: AgentSiteDatabase, site_id: UUID) -> UUID:
    """One OIDC human with the established editor authority:
    platform administrator plus SITE_OWNER on the site."""

    human_id = uuid4()
    async with _owner(database) as owner:
        await owner.execute(
            "INSERT INTO control.user_account"
            " (id, identity_kind, oidc_issuer, oidc_subject, display_name)"
            " VALUES ($1, 'OIDC', 'https://producer-edit.test', $2,"
            " 'Producer Editor Human')",
            human_id,
            str(human_id),
        )
        await owner.execute(
            "INSERT INTO control.platform_administrator (user_account_id) VALUES ($1)",
            human_id,
        )
        await owner.execute(
            "INSERT INTO control.site_membership"
            " (site_id, user_account_id, role_key, delegation_ceiling)"
            " VALUES ($1, $2, 'SITE_OWNER', 4)",
            site_id,
            human_id,
        )
    return human_id


async def _publish_workspace_a(
    database: AgentSiteDatabase,
    facts: Any,
    pool: Any,
    boundary: Any,
    claimants: tuple[str, str],
) -> None:
    """The real freeze + accept of workspace A (the established worker
    lifecycle); the caller asserts the canonical consequences."""

    response = await _control_post(
        database,
        facts.workspace_a_id,
        "freeze/",
        facts.delegator_id,
        facts.site_id,
    )
    assert response.status_code == 202, response.text
    result, _ = await _freeze_claim_run(
        database,
        workspace_id=facts.workspace_a_id,
        site_id=facts.site_id,
        delegator_id=facts.delegator_id,
        pool=pool,
        claimant=claimants[0],
    )
    assert result.status == "SUCCEEDED", result.error
    status, pointer = await _workspace_state(database, facts.workspace_a_id)
    assert status == "REVIEW"
    assert pointer is not None
    snapshot = await _snapshot_row(database, pointer)
    manifest = await _manifest_row(database, pointer)
    response = await _control_post(
        database,
        facts.workspace_a_id,
        "accept/",
        facts.delegator_id,
        facts.site_id,
        body={
            "snapshot_id": str(snapshot["id"]),
            "digest": snapshot["digest"],
            "manifest_digest": manifest["manifest_digest"],
            "acknowledge_summary": True,
        },
    )
    assert response.status_code == 202, response.text
    job = await _claim_accept(database, claimants[1])
    result = await run_accept_job(pool, _worker_settings(database), job, media=boundary)
    assert result.status == "SUCCEEDED", result.error
    status, _ = await _workspace_state(database, facts.workspace_a_id)
    assert status == "ACCEPTED"


async def _canonical_counter_field(
    database: AgentSiteDatabase, field_id: UUID
) -> dict[str, Any]:
    async with _owner(database) as owner:
        row = await owner.fetchrow(
            "SELECT definition_version, localized, producer_operation_id"
            " FROM content.field_definition_base WHERE id = $1",
            field_id,
        )
    assert row is not None
    return dict(row)


@pytest.mark.asyncio
async def test_083_20a_human_editor_writes_clear_attribution(
    agent_site_database: AgentSiteDatabase,
    tmp_path: Path,
) -> None:
    """Both human request contexts clear attribution on the one writer."""

    database = agent_site_database
    facts = await seed_field_input_pair(database)
    pool = await _worker_pool(database)
    boundary = MediaBoundary(settings=_media_settings(database, tmp_path / "media"))
    try:
        # --- Publish A so the canonical row carries a REAL Agent stamp.
        await _publish_workspace_a(
            database,
            facts,
            pool,
            boundary,
            ("frp-hed-freeze-a", "frp-hed-accept-a"),
        )
        canon = await _canonical_counter_field(database, facts.counter_field_id)
        assert canon["producer_operation_id"] == facts.patch_a_operation_id
        assert canon["localized"] is facts.patch_a_localized_observed
        canon_version = int(canon["definition_version"])

        # --- Real AGENT workspace C (the product trusted create; the
        #     Human-on-Agent assert requires actor_type = AGENT) plus a
        #     real capability; one genuine Agent field PATCH stamps C's
        #     overlay with its own trusted operation.
        token_c, workspace_c_id = await _agent_workspace_capability(
            database, facts.site_id, facts.delegator_id
        )
        async with _agent_client(database) as client:
            patch_c = await client.patch(
                _patch_path(facts),
                json={
                    "label": "Agent C 083-20",
                    # C starts AFTER A's real publication: its
                    # effective row is the published canonical
                    # image, not the pre-A base.
                    "expected_definition_version": canon_version,
                },
                headers={
                    **_headers(token_c),
                    "Idempotency-Key": "08320-a-hed-field-c",
                },
            )
            assert patch_c.status_code == 200, patch_c.text
            patch_c_body = cast("dict[str, Any]", patch_c.json())
            op_c = UUID(str(patch_c_body["operation_id"]))
        effective_c0 = await _effective_field(
            database, workspace_c_id, facts.counter_field_id
        )
        assert effective_c0 is not None
        assert effective_c0["producer_operation_id"] == op_c
        assert int(effective_c0["definition_version"]) == (canon_version + 1)

        human_id = await _seed_editor_human(database, facts.site_id)

        async with _editor_http(database) as (control, client):
            issued = await control.human_session_service().create(human_id)
            session = issued.token.get_secret_value()
            csrf = issued.csrf_token.get_secret_value()
            field_path = (
                f"/api/editor/v1/sites/{facts.site_id}"
                f"/content-model/fields/{facts.counter_field_id}"
            )

            # --- Human-on-Agent: the header names C, whose overlay row
            #     carries C's real stamp.
            hoa = await client.patch(
                field_path,
                json={"label": "Human on Agent 083-20"},
                headers={
                    "cookie": f"slaif_session={session}; slaif_csrf={csrf}",
                    "x-csrf-token": csrf,
                    "x-editor-workspace": str(workspace_c_id),
                    "Idempotency-Key": "08320-a-hoa-field",
                },
            )
            assert hoa.status_code == 200, hoa.text
            hoa_body = cast("dict[str, Any]", hoa.json())
            assert set(hoa_body) == _PUBLIC_FIELD_KEYS
            # The label-only human write keeps the effective row's
            # inherited localized value (A's published value, since C
            # starts after the real publication).
            assert hoa_body["localized"] is facts.patch_a_localized_observed
            # Two advances over the published canonical: C's real Agent
            # PATCH, then this human write.
            assert int(hoa_body["definition_version"]) == canon_version + 2

            # C's overlay: the real stamp is cleared by the human
            # write, asserted on the effective COW row (the frozen
            # overlay view coalesces a NULL change-row column back to
            # the base value until the cleared state is published).
            cow_c = await _latest_cow_row(
                database, workspace_c_id, facts.counter_field_id
            )
            assert cow_c is not None
            assert cow_c["producer_operation_id"] is None
            assert int(cow_c["definition_version"]) == canon_version + 2
            assert cow_c["label"] == "Human on Agent 083-20"
            # The write landed: label and version project through the
            # view (non-NULL change-row columns pass the coalesce).
            effective_c = await _effective_field(
                database, workspace_c_id, facts.counter_field_id
            )
            assert effective_c is not None
            assert int(effective_c["definition_version"]) == canon_version + 2
            assert effective_c["label"] == "Human on Agent 083-20"
            # Sibling isolation: B's overlay keeps its own seed stamp.
            effective_b = await _effective_field(
                database, facts.workspace_b_id, facts.counter_field_id
            )
            assert effective_b is not None
            assert effective_b["producer_operation_id"] == (facts.patch_b_operation_id)
            # The canonical row keeps A's published stamp; the human
            # write left no 085 fact.  C's genuine Agent PATCH is the
            # only new fact, bound to its own operation.
            assert (
                await _canonical_counter_field(database, facts.counter_field_id)
                == canon
            )
            assert len(await _facts_rows(database)) == 3
            c_rows = await _facts_rows(database, workspace_c_id)
            assert len(c_rows) == 1
            assert c_rows[0]["operation_id"] == op_c

            # --- Ordinary Human: no header, the resolved human
            #     workspace, whose base image inherits the canonical
            #     stamp.
            async with _owner(database) as owner:
                workspaces_before = await owner.fetch(
                    "SELECT id FROM control.workspace WHERE site_id = $1 ORDER BY id",
                    facts.site_id,
                )
            plain = await client.patch(
                field_path,
                json={"label": "Plain human 083-20"},
                headers={
                    "cookie": f"slaif_session={session}; slaif_csrf={csrf}",
                    "x-csrf-token": csrf,
                    "Idempotency-Key": "08320-a-plain-field",
                },
            )
            assert plain.status_code == 200, plain.text
            plain_body = cast("dict[str, Any]", plain.json())
            assert set(plain_body) == _PUBLIC_FIELD_KEYS
            assert int(plain_body["definition_version"]) == canon_version + 1

            async with _owner(database) as owner:
                workspaces_after = await owner.fetch(
                    "SELECT id FROM control.workspace WHERE site_id = $1 ORDER BY id",
                    facts.site_id,
                )
            before_ids = {row["id"] for row in workspaces_before}
            new_ids = [
                row["id"] for row in workspaces_after if row["id"] not in before_ids
            ]
            assert len(new_ids) == 1, (
                "the ordinary human editor resolved a workspace other"
                " than one newly created for the human"
            )
            human_workspace_id = new_ids[0]

        # The human's own overlay row: the inherited canonical stamp is
        # cleared by the same one writer, asserted on the effective
        # COW row (the overlay view coalesces the NULL back to the
        # base value until publication, as above).
        cow_h = await _latest_cow_row(
            database, human_workspace_id, facts.counter_field_id
        )
        assert cow_h is not None
        assert cow_h["producer_operation_id"] is None
        assert int(cow_h["definition_version"]) == canon_version + 1
        assert cow_h["label"] == "Plain human 083-20"
        # The canonical stamp survives both human writes.
        assert await _canonical_counter_field(database, facts.counter_field_id) == canon
        # No human write recorded a 085 fact.
        assert len(await _facts_rows(database)) == 3

        # --- Authorized publication of C is the ONLY path by which the
        #     cleared state reaches canonical: the real freeze + accept
        #     worker promotes C's effective (cleared) row verbatim.
        response = await _control_post(
            database,
            workspace_c_id,
            "freeze/",
            facts.delegator_id,
            facts.site_id,
        )
        assert response.status_code == 202, response.text
        result_c, _ = await _freeze_claim_run(
            database,
            workspace_id=workspace_c_id,
            site_id=facts.site_id,
            delegator_id=facts.delegator_id,
            pool=pool,
            claimant="frp-hed-freeze-c",
        )
        assert result_c.status == "SUCCEEDED", result_c.error
        status_c, pointer_c = await _workspace_state(database, workspace_c_id)
        assert status_c == "REVIEW"
        assert pointer_c is not None
        snapshot_c = await _snapshot_row(database, pointer_c)
        manifest_c = await _manifest_row(database, pointer_c)
        # The immutable review artifact froze the cleared image under
        # the exact public shape (no internal key).
        payload_c = _json(snapshot_c["payload"])
        counter_doc = next(
            doc
            for doc in payload_c["content"]["fields"]
            if doc["key"] == facts.counter_field_key
        )
        assert set(counter_doc) == _PUBLIC_FIELD_KEYS
        assert counter_doc["label"] == "Human on Agent 083-20"
        assert int(counter_doc["definition_version"]) == canon_version + 2
        response = await _control_post(
            database,
            workspace_c_id,
            "accept/",
            facts.delegator_id,
            facts.site_id,
            body={
                "snapshot_id": str(snapshot_c["id"]),
                "digest": snapshot_c["digest"],
                "manifest_digest": manifest_c["manifest_digest"],
                "acknowledge_summary": True,
            },
        )
        assert response.status_code == 202, response.text
        job_c = await _claim_accept(database, "frp-hed-accept-c")
        result_c = await run_accept_job(
            pool, _worker_settings(database), job_c, media=boundary
        )
        assert result_c.status == "SUCCEEDED", result_c.error
        status_c, _ = await _workspace_state(database, workspace_c_id)
        assert status_c == "ACCEPTED"

        # The cleared state arrived on canonical through publication:
        # label and version advanced, the real Agent stamp is gone,
        # and the human write preserved the effective localized value.
        cleared = await _canonical_counter_field(database, facts.counter_field_id)
        assert cleared["producer_operation_id"] is None
        assert int(cleared["definition_version"]) == canon_version + 2
        assert cleared["localized"] is facts.patch_a_localized_observed
        # Sibling isolation survives publication: B's overlay keeps
        # its own seed stamp.
        effective_b2 = await _effective_field(
            database, facts.workspace_b_id, facts.counter_field_id
        )
        assert effective_b2 is not None
        assert effective_b2["producer_operation_id"] == (facts.patch_b_operation_id)
        # Publication left the facts untouched: C's genuine Agent
        # PATCH remains the only new fact, bound to its own operation.
        assert len(await _facts_rows(database)) == 3
        c_rows = await _facts_rows(database, workspace_c_id)
        assert len(c_rows) == 1
        assert c_rows[0]["operation_id"] == op_c
    finally:
        await pool.close()


@pytest.mark.asyncio
async def test_083_20a_stale_replay_and_late_fault_leave_no_stamp(
    agent_site_database: AgentSiteDatabase,
) -> None:
    """Stale, replay and late-fault paths leave the producer exact."""

    database = agent_site_database
    facts = await seed_field_input_pair(database)

    # --- Stale write: refused; overlay A keeps its stamp and counter.
    async with _agent_client(database) as client:
        stale = await client.patch(
            _patch_path(facts),
            json={"localized": False, "expected_definition_version": 99},
            headers={
                **_headers(facts.token_a),
                "Idempotency-Key": "08320-a-stale",
            },
        )
        assert stale.status_code == 422, stale.text
    effective_a = await _effective_field(
        database, facts.workspace_a_id, facts.counter_field_id
    )
    assert effective_a is not None
    assert effective_a["producer_operation_id"] == (facts.patch_a_operation_id)
    assert int(effective_a["definition_version"]) == (
        facts.counter_base_definition_version + 1
    )
    assert len(await _facts_rows(database)) == 2

    # --- Exact idempotent replay: stored body, same operation, no new
    #     stamp, no new fact.
    async with _agent_client(database) as client:
        replay = await client.patch(
            _patch_path(facts),
            json={
                "localized": facts.patch_a_localized_observed,
                "expected_definition_version": (facts.counter_base_definition_version),
            },
            headers={
                **_headers(facts.token_a),
                "Idempotency-Key": "08316-a-field-patch-a",
            },
        )
        assert replay.status_code == 200, replay.text
        replay_body = cast("dict[str, Any]", replay.json())
        assert replay_body["operation_id"] == str(facts.patch_a_operation_id)
        assert int(replay_body["record"]["definition_version"]) == (
            facts.counter_base_definition_version + 1
        )
    effective_a = await _effective_field(
        database, facts.workspace_a_id, facts.counter_field_id
    )
    assert effective_a is not None
    assert effective_a["producer_operation_id"] == (facts.patch_a_operation_id)
    assert int(effective_a["definition_version"]) == (
        facts.counter_base_definition_version + 1
    )
    assert len(await _facts_rows(database)) == 2

    # --- Real late fault on the 078 journal insert: the whole
    #     transaction rolls back, no stamp, no fact, no completion, no
    #     retained reservation; the same-key retry records exactly once
    #     with a fresh stamp.
    key = "08320-b-late"
    body = {
        "localized": facts.patch_b_localized_observed,
        "expected_definition_version": (facts.counter_base_definition_version + 1),
    }
    async with _owner(database) as owner:
        completions_before = await owner.fetchval(
            "SELECT count(*) FROM audit.mutation_completion WHERE workspace_id = $1",
            facts.workspace_b_id,
        )
        await owner.execute(_LATE_FAULT_TABLE_SQL)
        await owner.execute(_LATE_FAULT_FUNC_SQL)
        await owner.execute(_LATE_FAULT_TRIGGER_SQL)
        await owner.execute(
            "INSERT INTO control.field_def_patch_late_fault (workspace_id) VALUES ($1)",
            facts.workspace_b_id,
        )
    assert int(completions_before) >= 1
    try:
        async with _agent_client(database) as client:
            failed = await client.patch(
                _patch_path(facts),
                json=body,
                headers={
                    **_headers(facts.token_b),
                    "Idempotency-Key": key,
                },
            )
            assert failed.status_code == 503, failed.text
        effective_b = await _effective_field(
            database, facts.workspace_b_id, facts.counter_field_id
        )
        assert effective_b is not None
        # The failed write left the overlay at its pre-attempt image,
        # stamp and counter included.
        assert effective_b["producer_operation_id"] == (facts.patch_b_operation_id)
        assert int(effective_b["definition_version"]) == (
            facts.counter_base_definition_version + 1
        )
        async with _owner(database) as owner:
            completions_after = await owner.fetchval(
                "SELECT count(*) FROM audit.mutation_completion"
                " WHERE workspace_id = $1",
                facts.workspace_b_id,
            )
            late_reservations = await owner.fetchval(
                "SELECT count(*) FROM control.agent_idempotency"
                " WHERE workspace_id = $1 AND idempotency_key = $2",
                facts.workspace_b_id,
                key,
            )
            open_reservations = await owner.fetchval(
                "SELECT count(*) FROM control.agent_idempotency"
                " WHERE workspace_id = $1 AND status_code IS NULL",
                facts.workspace_b_id,
            )
        assert int(completions_after) == int(completions_before)
        assert int(late_reservations) == 0
        assert int(open_reservations) == 0
        assert len(await _facts_rows(database)) == 2
    finally:
        async with _owner(database) as owner:
            await owner.execute(_LATE_FAULT_DROP_TRIGGER_SQL)
            await owner.execute(_LATE_FAULT_DROP_FUNC_SQL)
            await owner.execute(_LATE_FAULT_DROP_TABLE_SQL)

    # Same-key, same-payload retry on the clean reservation.
    async with _agent_client(database) as client:
        retried = await client.patch(
            _patch_path(facts),
            json=body,
            headers={
                **_headers(facts.token_b),
                "Idempotency-Key": key,
            },
        )
        assert retried.status_code == 200, retried.text
        retried_body = cast("dict[str, Any]", retried.json())
        retried_op = UUID(str(retried_body["operation_id"]))
        assert int(retried_body["record"]["definition_version"]) == (
            facts.counter_base_definition_version + 2
        )
    assert retried_op != facts.patch_b_operation_id
    effective_b = await _effective_field(
        database, facts.workspace_b_id, facts.counter_field_id
    )
    assert effective_b is not None
    assert effective_b["producer_operation_id"] == retried_op
    assert int(effective_b["definition_version"]) == (
        facts.counter_base_definition_version + 2
    )
    rows = await _facts_rows(database, facts.workspace_b_id)
    assert len(rows) == 2
    retried_row = next(row for row in rows if row["operation_id"] == retried_op)
    assert retried_row["capability_id"] == facts.capability_b_id
    assert retried_row["localized_before"] is facts.patch_b_localized_observed
    assert retried_row["definition_version_before"] == (
        facts.counter_base_definition_version + 1
    )
    assert retried_row["localized_after"] is facts.patch_b_localized_observed
    assert retried_row["definition_version_after"] == (
        facts.counter_base_definition_version + 2
    )


def _all_keys(node: Any) -> set[str]:
    """Every dict key reached recursively inside one JSON value."""

    if isinstance(node, dict):
        keys: set[str] = set(node)
        for value in node.values():
            keys |= _all_keys(value)
        return keys
    if isinstance(node, list):
        keys = set()
        for value in node:
            keys |= _all_keys(value)
        return keys
    return set()


@pytest.mark.asyncio
async def test_083_20a_serializer_shapes_hide_the_internal_key(
    agent_site_database: AgentSiteDatabase,
    tmp_path: Path,
) -> None:
    """No serializer exposes the internal producer key."""

    database = agent_site_database
    facts = await seed_field_input_pair(database)
    pool = await _worker_pool(database)
    boundary = MediaBoundary(settings=_media_settings(database, tmp_path / "media"))
    try:
        # Publish A so the canonical counter row carries a REAL stamp:
        # every shape below is then observed over a stamped prior value.
        await _publish_workspace_a(
            database,
            facts,
            pool,
            boundary,
            ("frp-shp-freeze-a", "frp-shp-accept-a"),
        )
        canon = await _canonical_counter_field(database, facts.counter_field_id)
        assert canon["producer_operation_id"] == facts.patch_a_operation_id

        # One fresh workspace with the content-model write scopes.
        token_c, workspace_c_id = await _freeze_ready_workspace_capability(
            database,
            {"site_id": facts.site_id, "delegator_id": facts.delegator_id},
            [
                "site:read",
                "content-model:read",
                "field-definition:write",
                "field-definition:create",
                "field-definition:delete",
            ],
            "083-20-a Shapes",
        )
        # The capability's delete_quota column defaults to 0; the one
        # real DELETE in this test needs its exact authorized amount
        # (the established test_agent_mutations pattern of an explicit
        # quota on the fixture's own capability).
        async with _owner(database) as owner:
            await owner.execute(
                "UPDATE control.capability SET delete_quota=1 WHERE workspace_id=$1",
                workspace_c_id,
            )
        label_op: UUID
        extra_field_id: UUID
        async with _agent_client(database) as client:
            created = await client.post(
                f"/api/agent/v1/content-model/types/{facts.type_id}/fields",
                json={
                    "key": "note_extra",
                    "label": "Note extra",
                    "field_type": "short_text",
                },
                headers={
                    **_headers(token_c),
                    "Idempotency-Key": "08320-a-create",
                },
            )
            assert created.status_code == 201, created.text
            created_body = cast("dict[str, Any]", created.json())
            assert set(created_body["record"]) == _PUBLIC_FIELD_KEYS
            extra_field_id = UUID(str(created_body["record"]["id"]))

            # httpx DELETE takes no body kwargs; client.request carries
            # the exact JSON body the route contract declares.
            deleted = await client.request(
                "DELETE",
                f"/api/agent/v1/content-model/types/{facts.type_id}"
                f"/fields/{facts.ref_field_id}",
                json={"expected_definition_version": 1},
                headers={
                    **_headers(token_c),
                    "Idempotency-Key": "08320-a-delete",
                },
            )
            assert deleted.status_code == 200, deleted.text

            labelled = await client.patch(
                _patch_path(facts),
                json={
                    "label": "Note body 083-20 shapes",
                    "expected_definition_version": int(canon["definition_version"]),
                },
                headers={
                    **_headers(token_c),
                    "Idempotency-Key": "08320-a-label",
                },
            )
            assert labelled.status_code == 200, labelled.text
            label_op = UUID(str(labelled.json()["operation_id"]))
            labelled_body = cast("dict[str, Any]", labelled.json())
            assert set(labelled_body["record"]) == _PUBLIC_FIELD_KEYS

            # Public Agent reads over the stamped prior value.
            get_field = await client.get(_patch_path(facts), headers=_headers(token_c))
            assert get_field.status_code == 200, get_field.text
            assert set(get_field.json()) == _PUBLIC_FIELD_KEYS
            list_fields = await client.get(
                f"/api/agent/v1/content-model/types/{facts.type_id}/fields",
                headers=_headers(token_c),
            )
            assert list_fields.status_code == 200, list_fields.text
            for record in list_fields.json():
                assert set(record) == _PUBLIC_FIELD_KEYS

        # The decisive C overlay row carries C's own trusted stamp over
        # the stamped canonical prior value.
        effective_c = await _effective_field(
            database, workspace_c_id, facts.counter_field_id
        )
        assert effective_c is not None
        assert effective_c["producer_operation_id"] == label_op

        # --- Real freeze of C: the 076 frozen field documents and the
        #     deployed 082 read model are the two review serializers.
        response = await _control_post(
            database,
            workspace_c_id,
            "freeze/",
            facts.delegator_id,
            facts.site_id,
        )
        assert response.status_code == 202, response.text
        result_c, _ = await _freeze_claim_run(
            database,
            workspace_id=workspace_c_id,
            site_id=facts.site_id,
            delegator_id=facts.delegator_id,
            pool=pool,
            claimant="frp-shp-freeze-c",
        )
        assert result_c.status == "SUCCEEDED", result_c.error
        status_c, pointer_c = await _workspace_state(database, workspace_c_id)
        assert status_c == "REVIEW"
        assert pointer_c is not None
        snapshot_c = await _snapshot_row(database, pointer_c)
        payload_c = _json(snapshot_c["payload"])
        field_docs = payload_c["content"]["fields"]
        by_key = {doc["key"]: doc for doc in field_docs}
        # Every frozen field document is exactly the 15 explicit keys -
        # over stamped and unstamped rows alike.
        for doc in field_docs:
            assert set(doc) == _PUBLIC_FIELD_KEYS
        assert by_key["note_extra"]["id"] == str(extra_field_id)
        assert "note_ref" not in by_key  # deleted rows are not canonical
        # The frozen document of the stamped counter field hides the
        # internal key although the canonical row carries a stamp.
        assert (
            by_key["note_body"]["definition_version"]
            == int(canon["definition_version"]) + 1
        )

        # --- The deployed 082 read model: added, modified and deleted
        #     field shapes over the stamped prior value.
        doc = await _read_model(
            database, workspace_c_id, facts.site_id, facts.delegator_id
        )
        fields_family = doc["resource_diff"]["fields"]
        added = {row["id"]: row for row in fields_family["added"]}
        deleted_rows = {row["id"]: row for row in fields_family["deleted"]}
        modified = {row["id"]: row["fields"] for row in fields_family["modified"]}
        # The added and deleted rows are full field rows, exactly the
        # public shape.
        assert len(added) == 1
        (added_row,) = added.values()
        assert added_row["key"] == "note_extra"
        assert set(added_row) == _PUBLIC_FIELD_KEYS
        assert len(deleted_rows) == 1
        (deleted_row,) = deleted_rows.values()
        assert deleted_row["key"] == "note_ref"
        assert set(deleted_row) == _PUBLIC_FIELD_KEYS
        # The modified pair for the counter field: exactly the changed
        # public keys; the internal key is absent from both sides even
        # though the prior value carried a real stamp and the new value
        # carries a different one.
        assert set(modified) == {str(facts.counter_field_id)}
        pair = modified[str(facts.counter_field_id)]
        assert set(pair) == {"label", "definition_version"}
        assert pair["label"]["before"] == "Note body"
        assert pair["label"]["after"] == "Note body 083-20 shapes"
        assert pair["definition_version"]["before"] == int(canon["definition_version"])
        assert (
            pair["definition_version"]["after"] == int(canon["definition_version"]) + 1
        )
        # No serializer key or serialized text leaks the internal key.
        assert "producer_operation_id" not in _all_keys(fields_family)
        assert "producer_operation_id" not in json.dumps(fields_family)
    finally:
        await pool.close()


@pytest.mark.asyncio
async def test_083_20a_downgrade_ratchet_and_grant_boundaries(
    agent_site_database: AgentSiteDatabase,
) -> None:
    """The direct downgrade refuses unconditionally; grants stay exact."""

    database = agent_site_database
    facts = await seed_field_input_pair(database)
    async with _owner(database) as owner:
        head_before = await owner.fetchval(_HEAD_SQL)
        canon_before = await owner.fetch(
            "SELECT * FROM content.field_definition_base"
            " WHERE site_id = $1 ORDER BY id",
            facts.site_id,
        )
        facts_before = await owner.fetch(
            f"SELECT * FROM {_FACTS_TABLE} ORDER BY operation_id"
        )
    assert head_before == "087_001"

    # --- The direct Alembic one-step downgrade: the unconditional
    #     ratchet refuses before any effect.
    with pytest.raises(DBAPIError) as exc_info:
        await run_migration(
            database.settings.resolved_owner_dsn(),
            expected_database=database.name,
            operation="downgrade",
            revision="086_001",
        )
    underlying = exc_info.value.orig
    assert "FIELD_REVISION_PRODUCER_DOWNGRADE_UNSUPPORTED" in str(underlying)
    assert getattr(underlying, "sqlstate", None) == "P0001"

    # --- A deep direct downgrade crosses the same ratchet first.
    with pytest.raises(DBAPIError) as deep_info:
        await run_migration(
            database.settings.resolved_owner_dsn(),
            expected_database=database.name,
            operation="downgrade",
            revision="080_001",
        )
    deep_underlying = deep_info.value.orig
    assert "FIELD_REVISION_PRODUCER_DOWNGRADE_UNSUPPORTED" in str(deep_underlying)
    assert getattr(deep_underlying, "sqlstate", None) == "P0001"

    async with _owner(database) as owner:
        head_after = await owner.fetchval(_HEAD_SQL)
        canon_after = await owner.fetch(
            "SELECT * FROM content.field_definition_base"
            " WHERE site_id = $1 ORDER BY id",
            facts.site_id,
        )
        facts_after = await owner.fetch(
            f"SELECT * FROM {_FACTS_TABLE} ORDER BY operation_id"
        )
        column_still = await owner.fetchval(
            "SELECT count(*) FROM information_schema.columns"
            " WHERE table_schema = 'content'"
            " AND table_name = 'field_definition_base'"
            " AND column_name = $1",
            _COLUMN,
        )
    assert head_after == "087_001"
    assert [dict(row) for row in canon_after] == [dict(row) for row in canon_before]
    assert [dict(row) for row in facts_after] == [dict(row) for row in facts_before]
    assert int(column_still) == 1

    # --- The operator downgrade chain: the existing 081 retained
    #     heading facts guard refuses first, exactly as before.
    with pytest.raises(BootstrapStateError, match="retained heading review facts"):
        await downgrade(database.settings)
    async with _owner(database) as owner:
        head_still = await owner.fetchval(_HEAD_SQL)
        cow_enabled = bool(
            (await get_cow_status(AsyncpgExecutor(owner), schema="content"))["enabled"]
        )
    assert head_still == "087_001"
    assert cow_enabled is True

    # --- Grant boundaries: no table grants changed for the new
    #     column, no new function overloads, the two bounded writers
    #     keep their exact EXECUTE surface.
    async with _owner(database) as owner:
        # The new column carries no column-level ACL of its own:
        # runtime access stays exactly the tables' existing grant
        # surface.  (information_schema.column_privileges also lists
        # the owner's implicit per-column privileges for every named
        # column, so it cannot prove absence of direct grants.)
        new_column_acls = await owner.fetchval(
            "SELECT count(*) FROM pg_attribute a"
            " JOIN pg_class c ON c.oid = a.attrelid"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = 'content'"
            " AND c.relname IN ('field_definition_base','field_definition')"
            " AND a.attname = 'producer_operation_id' AND a.attnum > 0"
            " AND a.attacl IS NOT NULL"
        )
        for schema, function_name in (
            ("content", "slaif_agent_field_definition_update"),
            ("content", "slaif_field_definition_update"),
            ("control", "slaif_review_read_model"),
        ):
            overloads = await owner.fetchval(
                "SELECT count(*) FROM pg_proc p"
                " JOIN pg_namespace n ON n.oid = p.pronamespace"
                " WHERE n.nspname = $1 AND p.proname = $2",
                schema,
                function_name,
            )
            assert int(overloads) == 1, function_name
    assert int(new_column_acls) == 0
    surface = await _writer_executes(database)
    assert surface["agent"]["slaif_agent_runtime"] is True
    assert surface["agent"]["slaif_owner"] is True
    assert all(
        value is False
        for role, value in surface["agent"].items()
        if role not in ("slaif_agent_runtime", "slaif_owner")
    )
    assert surface["human"]["slaif_editor_runtime"] is True
    assert surface["human"]["slaif_control"] is True
    assert surface["human"]["slaif_owner"] is True
    assert all(
        value is False
        for role, value in surface["human"].items()
        if role not in ("slaif_editor_runtime", "slaif_control", "slaif_owner")
    )
