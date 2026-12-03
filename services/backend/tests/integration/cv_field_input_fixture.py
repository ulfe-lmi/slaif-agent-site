"""083-16-a integration fixture - the two-workspace field input pair.

Integrates the PEER private field-input proposal (adapted to the verified
base) with one extension: a third, UNREFERENCED field (``note_ref``) on the
neutral type so the capture must contain exactly the two projected fields,
never a type-wide field scan.  This module supplies ONLY the fixture portion
of the integration test; PRIMARY owns the migration and the assertions.

It reuses actual repo fixtures and Agent HTTP helpers verbatim
(``test_agent_mutations._seed`` / ``_workspace_capability`` /
``_agent_settings``, the product agent app and the owner connection) to build
the input state the main test asserts against:

  1. A neutral canonical content type with three short_text fields on the
     seeded site: ``note_body`` (the counter subject), ``note_tag`` (stable,
     never mutated) and ``note_ref`` (unreferenced by any projection).
     Canonical base rows are owner-seeded exactly as the repo seeds
     ``canonical-type`` rows.
  2. Two authorized same-site Agent workspaces with real one-time
     capability tokens (scopes: read + field-definition:write +
     collection-view create/read), created freeze-ready with the
     trusted 076 version-facts pin so a real freeze can run on them.
  3. One legal Agent HTTP field PATCH per workspace, both targeting the
     SAME field row definition_version counter (canonical base 1, expected
     1) with OPPOSITE localized values (workspace A sets true, workspace B
     sets false). Each workspace then re-reads the field through the public
     Agent GET, observing its own overlay value.
  4. One collection view per workspace created through real Agent HTTP, each
     projecting both fields (never ``note_ref``), so the raw stored
     projection is identical while the per-workspace observed field fact
     differs.

It declares the resulting IDs, counter versions, observed values and
server-selected operation IDs in :class:`FieldInputFacts`.

Out of scope (owned by PRIMARY, deliberately omitted):
  - The new fact-table schema; this module references no new tables.
  - Negative/refusal cases and snapshot-retention assertions.
  - Freeze/accept/promotion or any review-lifecycle step; every mutation
    here is left PENDING in its workspace overlay.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, cast
from uuid import UUID, uuid4

import httpx
from conftest import AgentSiteDatabase
from slaif_agent_site.agent_api.app import create_app as create_agent_app
from slaif_agent_site.agent_state.capability import generate_capability_token
from slaif_agent_site.config import ServiceSettings
from slaif_agent_site.db.connections import owner_connection
from test_agent_mutations import (
    _TEST_CAPABILITY_BY_WORKSPACE,
    _agent_settings,
    _seed,
)

TYPE_KEY = "neutral-note"
COUNTER_FIELD_KEY = "note_body"
STABLE_FIELD_KEY = "note_tag"
UNREFERENCED_FIELD_KEY = "note_ref"
PROJECTION_FIELDS: tuple[str, str] = (COUNTER_FIELD_KEY, STABLE_FIELD_KEY)

MODEL_SCOPES: list[str] = [
    "site:read",
    "content-model:read",
    "field-definition:write",
    "collection-view:create",
    "collection-view:read",
    "collection-view:write",
]

# The trusted 076 version-facts pin: workspaces seeded with the empty
# default pin cannot be frozen (REVIEW_WORKSPACE_VERSION_UNKNOWN), so
# the pair's workspaces carry the established freeze-ready pin exactly
# as the repo's freeze fixtures do.
_CURRENT_VERSION_FACTS = (
    '\'{"catalog":"catalog-v1","composition_schema":"site-composition/v1",'
    '"content_model":"content-model/v1","design_system":"design-system/v1",'
    '"puck":"0.20.2","renderer":"renderer-v1"}\'::jsonb'
)


async def _freeze_ready_workspace_capability(
    database: AgentSiteDatabase,
    seeded: dict[str, UUID],
    scopes: list[str],
    title: str,
) -> tuple[str, UUID]:
    """One workspace created freeze-ready plus its real capability.

    Mirrors the established freeze-ready workspace fixture (trusted
    076 version-facts pin) with the same capability registration as
    ``test_agent_mutations._workspace_capability``.
    """
    async with owner_connection(
        database.settings.resolved_owner_dsn(), expected_database=database.name
    ) as owner:
        workspace_id = await owner.fetchval(
            "INSERT INTO control.workspace (site_id, created_by, delegator_id,"
            " title, delegation_preset, effective_scopes, version_facts,"
            " status, expires_at) VALUES ($1,$2,$2,$3,'L4',$4::jsonb,"
            + _CURRENT_VERSION_FACTS
            + ", 'ACTIVE', now() + interval '1 hour') RETURNING id",
            seeded["site_id"],
            seeded["delegator_id"],
            title,
            json.dumps(scopes),
        )
        token, public_id, digest = generate_capability_token()
        await owner.execute(
            "INSERT INTO control.capability (workspace_id, public_id,"
            " secret_digest, scopes, expires_at) VALUES ($1,$2,$3,"
            "$4::jsonb, now() + interval '30 minutes')",
            workspace_id,
            public_id,
            digest,
            json.dumps(scopes),
        )
        capability_id = await owner.fetchval(
            "SELECT id FROM control.capability WHERE public_id=$1", public_id
        )
    _TEST_CAPABILITY_BY_WORKSPACE[workspace_id] = capability_id
    return token, workspace_id


@dataclass(frozen=True)
class FieldInputFacts:
    """Declared inputs for the 083-16-a main test.

    ``*_observed`` values are what each workspace's own COW overlay
    reported through the public Agent surface after its mutation;
    ``*_base`` values are the canonical row values before any mutation.
    No credential material is declared here.
    """

    site_id: UUID
    delegator_id: UUID
    type_id: UUID
    type_definition_version_base: int
    counter_field_id: UUID
    counter_field_key: str
    counter_base_definition_version: int
    counter_base_localized: bool
    stable_field_id: UUID
    stable_field_key: str
    ref_field_id: UUID
    ref_field_key: str
    workspace_a_id: UUID
    workspace_b_id: UUID
    capability_a_id: UUID
    capability_b_id: UUID
    # Test-internal one-time capability tokens for follow-up Agent
    # calls in A/B; never printed, logged or asserted on by value.
    token_a: str
    token_b: str
    patch_a_operation_id: UUID
    patch_a_definition_version_observed: int
    patch_a_localized_observed: bool
    patch_b_operation_id: UUID
    patch_b_definition_version_observed: int
    patch_b_localized_observed: bool
    read_a_definition_version_observed: int
    read_a_localized_observed: bool
    read_b_definition_version_observed: int
    read_b_localized_observed: bool
    view_a_id: UUID
    view_a_operation_id: UUID
    view_a_row_version: int
    view_a_definition_version: int
    view_a_projection: tuple[str, ...]
    view_b_id: UUID
    view_b_operation_id: UUID
    view_b_row_version: int
    view_b_definition_version: int
    view_b_projection: tuple[str, ...]


async def seed_field_input_pair(
    database: AgentSiteDatabase,
    *,
    historical_head: str | None = None,
    same_localized: bool = False,
) -> FieldInputFacts:
    """Build the two-workspace field input pair and declare its facts.

    Leaves both workspaces' mutations PENDING in their overlays; the
    canonical rows are asserted unchanged at the end.
    ``historical_head`` boots the released head instead of the current
    one (test-only staging for historical downgrade subjects; the
    default keeps the current-head behavior for every other caller).
    ``same_localized`` drives BOTH real Agent PATCH requests with the
    same ``localized`` boolean (True, a genuine change from the False
    canonical base) for the 083/20 equal-counter sibling proof; the
    default keeps the opposite-flag A True / B False behavior for
    every prior caller.
    """
    _seed_token, seeded = await _seed(database, historical_head=historical_head)
    site_id = seeded["site_id"]
    delegator_id = seeded["delegator_id"]
    type_id = uuid4()
    counter_field_id = uuid4()
    stable_field_id = uuid4()
    ref_field_id = uuid4()

    # --- 1. Neutral canonical type + fields (owner seed, repo pattern) ---
    async with owner_connection(
        database.settings.resolved_owner_dsn(), expected_database=database.name
    ) as owner:
        await owner.execute(
            """
            INSERT INTO content.content_type_base (
                id, site_id, "key", labels, slug_pattern, status,
                definition_version, settings
            ) VALUES ($1, $2, 'neutral-note', '{"en":"Neutral note"}'::jsonb,
                      '/neutral-notes/{slug}', 'ACTIVE', 1, '{}'::jsonb)
            """,
            type_id,
            site_id,
        )
        await owner.execute(
            """
            INSERT INTO content.field_definition_base (
                id, site_id, type_id, "key", label, field_type, required,
                localized, cardinality, "position", validation, ui_options,
                definition_version
            ) VALUES
            ($1, $2, $3, 'note_body', 'Note body', 'short_text', false, false,
             1, 0, '{}'::jsonb, '{}'::jsonb, 1),
            ($4, $2, $3, 'note_tag', 'Note tag', 'short_text', false, false,
             1, 1, '{}'::jsonb, '{}'::jsonb, 1),
            ($5, $2, $3, 'note_ref', 'Note ref', 'short_text', false, false,
             1, 2, '{}'::jsonb, '{}'::jsonb, 1)
            """,
            counter_field_id,
            site_id,
            type_id,
            stable_field_id,
            ref_field_id,
        )
        type_definition_version_base = await owner.fetchval(
            "SELECT definition_version FROM content.content_type_base"
            " WHERE id=$1 AND site_id=$2",
            type_id,
            site_id,
        )
        counter_base = await owner.fetchrow(
            "SELECT definition_version, localized"
            " FROM content.field_definition_base WHERE id=$1",
            counter_field_id,
        )
    assert counter_base is not None
    counter_base_definition_version = int(counter_base["definition_version"])
    counter_base_localized = bool(counter_base["localized"])
    assert type_definition_version_base == 1
    assert counter_base_definition_version == 1
    assert counter_base_localized is False

    # --- 2. Two authorized same-site workspaces (real capability tokens) ---
    token_a, workspace_a_id = await _freeze_ready_workspace_capability(
        database, seeded, MODEL_SCOPES, "083-16-a Field Input A"
    )
    token_b, workspace_b_id = await _freeze_ready_workspace_capability(
        database, seeded, MODEL_SCOPES, "083-16-a Field Input B"
    )
    capability_a_id = _TEST_CAPABILITY_BY_WORKSPACE[workspace_a_id]
    capability_b_id = _TEST_CAPABILITY_BY_WORKSPACE[workspace_b_id]

    patch_path = (
        f"/api/agent/v1/content-model/types/{type_id}/fields/{counter_field_id}"
    )
    view_path = f"/api/agent/v1/collection-views/types/{type_id}"
    projection = {"fields": list(PROJECTION_FIELDS)}

    facts_parts: dict[str, Any] = {}
    app = create_agent_app(
        settings=ServiceSettings.for_test(),
        database_settings=_agent_settings(database),
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://agent.test"
        ) as client:
            # --- 3+4. Per workspace: PATCH, public re-read, view create ---
            localized_b = True if same_localized else False
            for label, token, _workspace_id, localized, view_key in (
                ("a", token_a, workspace_a_id, True, "08316-a-view"),
                ("b", token_b, workspace_b_id, localized_b, "08316-b-view"),
            ):
                headers = {"Authorization": f"Bearer {token}"}
                patch = await client.patch(
                    patch_path,
                    json={
                        "localized": localized,
                        "expected_definition_version": 1,
                    },
                    headers={
                        **headers,
                        "Idempotency-Key": f"08316-a-field-patch-{label}",
                    },
                )
                assert patch.status_code == 200, patch.text
                patch_body = cast(dict[str, Any], patch.json())
                patch_record = cast(dict[str, Any], patch_body["record"])
                assert patch_record["localized"] is localized
                assert int(patch_record["definition_version"]) == (
                    counter_base_definition_version + 1
                )

                read = await client.get(patch_path, headers=headers)
                assert read.status_code == 200, read.text
                read_record = cast(dict[str, Any], read.json())
                assert read_record["localized"] is localized
                assert int(read_record["definition_version"]) == (
                    counter_base_definition_version + 1
                )

                view = await client.post(
                    view_path,
                    json={
                        "type_id": str(type_id),
                        "key": view_key,
                        "filter_spec": {},
                        "sort_spec": {},
                        "projection_spec": projection,
                        "pagination_spec": {"limit": 10, "offset": 0},
                    },
                    headers={
                        **headers,
                        "Idempotency-Key": f"08316-a-view-{label}",
                    },
                )
                assert view.status_code == 201, view.text
                view_body = cast(dict[str, Any], view.json())
                view_record = cast(dict[str, Any], view_body["record"])
                assert view_record["key"] == view_key
                assert [
                    str(item) for item in view_record["projection_spec"]["fields"]
                ] == list(PROJECTION_FIELDS)

                facts_parts[f"patch_{label}_operation_id"] = UUID(
                    str(patch_body["operation_id"])
                )
                facts_parts[f"patch_{label}_definition_version_observed"] = int(
                    patch_record["definition_version"]
                )
                facts_parts[f"patch_{label}_localized_observed"] = bool(
                    patch_record["localized"]
                )
                facts_parts[f"read_{label}_definition_version_observed"] = int(
                    read_record["definition_version"]
                )
                facts_parts[f"read_{label}_localized_observed"] = bool(
                    read_record["localized"]
                )
                facts_parts[f"view_{label}_id"] = UUID(str(view_record["id"]))
                facts_parts[f"view_{label}_operation_id"] = UUID(
                    str(view_body["operation_id"])
                )
                facts_parts[f"view_{label}_row_version"] = int(
                    view_record["row_version"]
                )
                facts_parts[f"view_{label}_definition_version"] = int(
                    view_record["definition_version"]
                )
                facts_parts[f"view_{label}_projection"] = tuple(
                    str(item) for item in view_record["projection_spec"]["fields"]
                )

    operations = [
        facts_parts[f"patch_{label}_operation_id"] for label in ("a", "b")
    ] + [facts_parts[f"view_{label}_operation_id"] for label in ("a", "b")]
    assert len({str(value) for value in operations}) == 4

    # --- 5. Canonical rows are still exactly as seeded (inputs pending) ---
    async with owner_connection(
        database.settings.resolved_owner_dsn(), expected_database=database.name
    ) as owner:
        counter_now = await owner.fetchrow(
            "SELECT definition_version, localized"
            " FROM content.field_definition_base WHERE id=$1",
            counter_field_id,
        )
        type_now = await owner.fetchval(
            "SELECT definition_version FROM content.content_type_base WHERE id=$1",
            type_id,
        )
        canonical_views = await owner.fetchval(
            "SELECT count(*) FROM content.collection_view_base"
            " WHERE id = ANY($1::uuid[])",
            [
                facts_parts["view_a_id"],
                facts_parts["view_b_id"],
            ],
        )
    assert counter_now is not None
    assert int(counter_now["definition_version"]) == counter_base_definition_version
    assert bool(counter_now["localized"]) is counter_base_localized
    assert int(type_now) == type_definition_version_base
    assert int(canonical_views) == 0

    return FieldInputFacts(
        site_id=site_id,
        delegator_id=delegator_id,
        type_id=type_id,
        type_definition_version_base=type_definition_version_base,
        counter_field_id=counter_field_id,
        counter_field_key=COUNTER_FIELD_KEY,
        counter_base_definition_version=counter_base_definition_version,
        counter_base_localized=counter_base_localized,
        stable_field_id=stable_field_id,
        stable_field_key=STABLE_FIELD_KEY,
        ref_field_id=ref_field_id,
        ref_field_key=UNREFERENCED_FIELD_KEY,
        workspace_a_id=workspace_a_id,
        workspace_b_id=workspace_b_id,
        capability_a_id=capability_a_id,
        capability_b_id=capability_b_id,
        token_a=token_a,
        token_b=token_b,
        **facts_parts,
    )
