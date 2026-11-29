# ruff: noqa: E501
"""085_001: record Agent field-definition PATCH row effects.

083/16 records the exact effective field input consumed by Agent
collection projection validation; 083/17 retains those observed
inputs in the exact immutable review.  Equal definition counters can
arise independently in different workspaces, so the next bounded D5
requirement is a producer-side fact about ONE actual field write: the
effective row transition of the decisive Agent
``PATCH /api/agent/v1/content-model/types/{type_id}/fields/{field_id}``
write.

On the existing definer ``content.slaif_agent_field_definition_update``
(the 047 body, reinstalled by 048; the live definition is verified by
the exact-signature ``to_regprocedure`` preflight below), this
revision records exactly one bounded
``field-definition-patch-row-effect/v1`` fact per completed field
update, with the accepted 080 two-CTE same-statement capture shape:
within ONE statement, a ``prior`` CTE selects the preceding
effective row's ``localized`` boolean and definition counter by the
exact row identity, a data-modifying ``post`` CTE performs the
original guarded UPDATE (``FROM prior``, the same identity and
version predicate) with ``RETURNING`` the localized and definition
counter, and the outer ``SELECT ... INTO`` captures both pairs into
local values.  The version-precondition ``locked`` row is kept only
for the existing precondition and identity checks.  The record is
staged only after the existing parent-type bump, and staging
additionally verifies that the current operation holds a live
matching Agent reservation (the idempotency row for this operation,
workspace and capability, not yet completed); the deferred
commit-time completed-binding check is preserved.  The definer's
legacy re-read and RETURN QUERY are preserved unchanged for wire
compatibility, independent of the fact capture, and the fact is
bound to the server operation (``app.operation_id``), the resolved
capability, and the field's identity.  Neither value is derived from
request input, an earlier validation read, later state, an existing
projection-input fact, or a canonical lookup; the pair represents
that write's effective row transition, with no claim about the
foundation conflict baseline or the origin of the preceding or
subsequently observed row.  A legitimate label-only update advances
the counter without changing ``localized`` and preserves the pair
exactly.

The fact is owner-only append-only storage with one row per server
operation (``operation_id`` primary key) and bounded typed values
(the pair is re-checked by the table constraint
``definition_version_after = definition_version_before + 1``, the
exact increment of the decisive write).  The same semantic
transaction that runs the two writes (field row, parent type row)
also stages the fact, so the three are atomic.  A DEFERRABLE
INITIALLY DEFERRED constraint trigger requires, at commit, a genuine
078 completed Agent operation for ``resource_type='field_definition'``
and the same field id, with matching principal (the capability) and
placement (site and workspace), plus the real Agent reservation and
the idempotency completion, before any fact may commit.

The definer's return signature, field/type identity, allowed writes,
workspace and model locks, authorization and quota, version
precondition, parent-type version bump, completion and idempotency,
and HTTP response and errors are preserved; the exact existing
writer definer grant (EXECUTE for ``slaif_agent_runtime`` only) is
re-asserted, and the table, the check function and the trigger are
owner-only.  No caller supplies the fact, the workspace or the
operation id.

Downgrade is a SAFE CONDITIONAL rollback (the 083_001/084_001
contract, not an unconditional ratchet): with recorded facts the
direct one-step downgrade to 084_001 refuses before any effect
(``FIELD_DEFINITION_PATCH_ROW_EFFECT_DOWNGRADE_UNSUPPORTED``, P0001)
under an ACCESS EXCLUSIVE fact-table lock held across the emptiness
test and the drop, so a concurrent insertion cannot land between
them.  An EMPTY fact table rolls back, restoring the exact prior
writer (the 047 body, byte-identical from the committed source) with
the exact existing grant surface, and dropping the trigger, check
function and table.  No canonical, pending, audit, idempotency,
snapshot or retention state is touched on either path.  The
bootstrap operator path carries the matching conditional preflight
behind the existing 084 retained collection projection inputs guard,
so the established refusal ordering and messages are unchanged.

This increment performs no field producer origin attribution beyond
the one recorded write, no Editor field PATCH, create/delete or
model-wide changes, no other audit facts, no additional producer
families, and no changes to the 083/16 or 083/17 fact structures.
"""

from __future__ import annotations

import inspect
from collections.abc import Sequence
from importlib import import_module
from pathlib import Path
from typing import Any

from alembic import op

revision: str = "085_001"
down_revision: str | Sequence[str] | None = "084_001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_M047: Any = import_module(
    "slaif_agent_site.db.alembic.versions.047_001_repair_item_semantics_and_translations"
)

_FACTS_TABLE = "audit.field_definition_patch_row_effect"
_CHECK = "control.slaif_field_definition_patch_row_effect_completion_check"
_TRIGGER = "field_definition_patch_row_effect_completion_binding"
_UPDATE_SIGNATURE = (
    "uuid,uuid,uuid,text,boolean,boolean,integer,integer,jsonb,jsonb,integer"
)
_UPDATE_QUALIFIED = f"content.slaif_agent_field_definition_update({_UPDATE_SIGNATURE})"
_ROLES_WITHOUT_FACTS_ACCESS = (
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

_FACTS_TABLE_SQL = """
        CREATE TABLE audit.field_definition_patch_row_effect (
            operation_id uuid PRIMARY KEY,
            schema_version text NOT NULL
                DEFAULT 'field-definition-patch-row-effect/v1',
            site_id uuid NOT NULL,
            workspace_id uuid NOT NULL,
            capability_id uuid NOT NULL,
            type_id uuid NOT NULL,
            field_id uuid NOT NULL,
            localized_before boolean NOT NULL,
            definition_version_before integer NOT NULL,
            localized_after boolean NOT NULL,
            definition_version_after integer NOT NULL,
            occurred_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT field_definition_patch_row_effect_schema_version CHECK (
                schema_version = 'field-definition-patch-row-effect/v1'
            ),
            CONSTRAINT field_definition_patch_row_effect_transition CHECK (
                definition_version_before >= 1
                AND definition_version_after = definition_version_before + 1
            )
        )
"""

_CHECK_SQL = """
        CREATE FUNCTION control.slaif_field_definition_patch_row_effect_completion_check()
        RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog AS $fn$
        BEGIN
            -- 083-18-a: commit-time completion binding.  The typed
            -- pair columns make the member shape structural; what
            -- must be re-checked at commit is that the fact is bound
            -- to a GENUINE completed 078 Agent operation for
            -- resource_type 'field_definition' and the same field,
            -- with the matching principal (the resolved capability)
            -- and placement (site and workspace), the real Agent
            -- reservation and the idempotency completion.  A
            -- unbound record refuses the whole semantic
            -- transaction (the field write, the parent bump and the
            -- fact roll back together).
            IF NOT EXISTS (
                SELECT 1 FROM audit.mutation_completion AS j
                WHERE j.operation_id = NEW.operation_id
                  AND j.family = 'agent'
                  AND j.site_id = NEW.site_id
                  AND j.workspace_id = NEW.workspace_id
                  AND j.capability_id = NEW.capability_id
                  AND j.resource_type = 'field_definition'
                  AND j.resource_id = NEW.field_id
                  AND j.disposition = 'completed'
            ) OR NOT EXISTS (
                SELECT 1 FROM audit.agent_mutation AS t
                WHERE t.operation_id = NEW.operation_id
                  AND t.workspace_id = NEW.workspace_id
                  AND t.site_id = NEW.site_id
                  AND t.capability_id = NEW.capability_id
                  AND t.resource_type = 'field_definition'
                  AND t.resource_id = NEW.field_id
            ) OR NOT EXISTS (
                SELECT 1 FROM control.agent_idempotency AS r
                WHERE r.operation_id = NEW.operation_id
                  AND r.workspace_id = NEW.workspace_id
                  AND r.capability_id = NEW.capability_id
                  AND r.status_code IS NOT NULL
            ) THEN RAISE EXCEPTION
                'FIELD_DEFINITION_PATCH_ROW_EFFECT_COMPLETION_UNBOUND'
                USING ERRCODE = 'P0001';
            END IF;
            RETURN NEW;
        END;
        $fn$
"""

_TRIGGER_SQL = f"""
        CREATE CONSTRAINT TRIGGER {_TRIGGER}
        AFTER INSERT ON {_FACTS_TABLE}
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW
        EXECUTE FUNCTION {_CHECK}()
"""

# --- The live field update definer (047 body, reinstalled by 048) --

_UPDATE_MARKER = (
    "CREATE OR REPLACE FUNCTION content.slaif_agent_field_definition_update("
)
_BLOCK_END = "END; $fn$"

_DECLARE_ANCHOR = (
    "        DECLARE workspace_id uuid; capability_id uuid; "
    "constraints record;\n"
    "            parent content.content_type; "
    "locked content.field_definition;\n"
    "            updated content.field_definition;\n"
)
_DECLARE_ADDENDUM = (
    "            localized_before boolean; "
    "definition_version_before integer;\n"
    "            localized_after boolean; "
    "definition_version_after integer;\n"
    "            operation_id uuid;\n"
    "            res_operation_id uuid; res_workspace_id uuid;\n"
    "            res_capability_id uuid;\n"
)

_UPDATE_ANCHOR = """            UPDATE content.field_definition f SET label=coalesce(p_label,f.label),
                required=coalesce(p_required,f.required),localized=coalesce(p_localized,f.localized),
                cardinality=coalesce(p_cardinality,f.cardinality),"position"=coalesce(p_position,f."position"),
                validation=coalesce(p_validation,f.validation),ui_options=coalesce(p_ui_options,f.ui_options),
                definition_version=f.definition_version+1,updated_at=now()
                WHERE f.id=locked.id AND f.site_id=p_site_id
                  AND f.definition_version=locked.definition_version;
"""
_UPDATE_REPLACEMENT = """            WITH prior AS (
                SELECT f.localized,f.definition_version
                FROM content.field_definition f
                WHERE f.id=locked.id AND f.site_id=p_site_id
            ), post AS (
                UPDATE content.field_definition f SET label=coalesce(p_label,f.label),
                    required=coalesce(p_required,f.required),localized=coalesce(p_localized,f.localized),
                    cardinality=coalesce(p_cardinality,f.cardinality),"position"=coalesce(p_position,f."position"),
                    validation=coalesce(p_validation,f.validation),ui_options=coalesce(p_ui_options,f.ui_options),
                    definition_version=f.definition_version+1,updated_at=now()
                FROM prior
                WHERE f.id=locked.id AND f.site_id=p_site_id
                  AND f.definition_version=locked.definition_version
                RETURNING f.localized,f.definition_version
            )
            SELECT prior.localized,prior.definition_version,
                   post.localized,post.definition_version
            INTO localized_before,definition_version_before,
                   localized_after,definition_version_after
            FROM prior CROSS JOIN post;
"""

_RECORD = """\
            -- 083-18-a: exactly one bounded fact for this completed
            -- write: the preceding effective row's localized
            -- boolean and definition counter and the actual
            -- resulting values, both captured in the same statement
            -- as the decisive UPDATE (the prior/post CTE pair) and
            -- staged only after the parent bump, bound to this
            -- server operation, the resolved capability and the
            -- updated field's identity.  Staging also requires the
            -- current operation's live Agent reservation (not yet
            -- completed); the commit-time completed binding is
            -- enforced by the deferred trigger.  A label-only
            -- update preserves the pair with unchanged localized;
            -- a stale or rejected write never reaches this point.
            operation_id := NULLIF(current_setting('app.operation_id',true),'')::uuid;
            IF operation_id IS NULL THEN
                RAISE EXCEPTION 'FIELD_DEFINITION_PATCH_ROW_EFFECT_CONTEXT'
                USING ERRCODE = '22023';
            END IF;
            -- Unambiguous aliases: inside a query, a name that also
            -- exists as a column of the queried table resolves to the
            -- column, so the reservation comparison uses locals that
            -- no agent_idempotency column shares.
            res_operation_id := operation_id;
            res_workspace_id := workspace_id;
            res_capability_id := capability_id;
            IF NOT EXISTS (
                SELECT 1 FROM control.agent_idempotency AS r
                WHERE r.operation_id = res_operation_id
                  AND r.workspace_id = res_workspace_id
                  AND r.capability_id = res_capability_id
                  AND r.status_code IS NULL
            ) THEN
                RAISE EXCEPTION
                    'FIELD_DEFINITION_PATCH_ROW_EFFECT_RESERVATION_UNBOUND'
                    USING ERRCODE = 'P0001';
            END IF;
            PERFORM pg_advisory_xact_lock(
                hashtextextended(operation_id::text,280));
            INSERT INTO audit.field_definition_patch_row_effect(
                operation_id,site_id,workspace_id,capability_id,type_id,
                field_id,localized_before,definition_version_before,
                localized_after,definition_version_after
            ) VALUES (
                operation_id,p_site_id,workspace_id,capability_id,
                p_type_id,p_field_id,
                localized_before,definition_version_before,
                localized_after,definition_version_after
            );
"""
_RECORD_ANCHOR_HEAD = (
    "            IF NOT FOUND THEN RAISE EXCEPTION 'STALE_DEFINITION' "
    "USING ERRCODE='P0003'; END IF;\n"
)
_RECORD_ANCHOR_TAIL = (
    "            SELECT f.* INTO updated FROM content.field_definition f "
    "WHERE f.id=locked.id;\n"
)
_RECORD_ANCHOR = _RECORD_ANCHOR_HEAD + _RECORD_ANCHOR_TAIL


def _source_text(module: Any) -> str:
    return Path(inspect.getfile(module)).read_text(encoding="utf-8")


def _extract_update_block() -> str:
    """The exact live field update definer text from the committed 047 source.

    048's upgrade re-runs 047's upgrade, so the committed 047 block IS
    the live definition (the order's "verify the live definition"
    requirement).  Reading the committed source (instead of
    transcribing) keeps the re-emitted bodies byte-identical to the
    approved DDL; the single-occurrence assertions fail before any
    effect if the source ever drifts.
    """
    source = _source_text(_M047)
    if source.count(_UPDATE_MARKER) != 1:
        raise RuntimeError(
            f"085_001: field update marker count={source.count(_UPDATE_MARKER)}"
        )
    start = source.find(_UPDATE_MARKER)
    end = source.find(_BLOCK_END, start)
    if end == -1:
        raise RuntimeError("085_001: field update block terminator missing")
    return source[start : end + len(_BLOCK_END)]


def _replace_once(body: str, anchor: str, replacement: str, what: str) -> str:
    count = body.count(anchor)
    if count != 1:
        raise RuntimeError(f"085_001: {what} anchor count={count}")
    return body.replace(anchor, replacement, 1)


def _update_block(capture: bool) -> str:
    body = _replace_once(
        _extract_update_block(),
        _UPDATE_MARKER,
        "CREATE OR REPLACE FUNCTION content.slaif_agent_field_definition_update(",
        "update marker",
    )
    if not capture:
        return body
    body = _replace_once(
        body,
        _DECLARE_ANCHOR,
        _DECLARE_ANCHOR + _DECLARE_ADDENDUM,
        "update DECLARE",
    )
    body = _replace_once(
        body,
        _UPDATE_ANCHOR,
        _UPDATE_REPLACEMENT,
        "decisive update RETURNING",
    )
    return _replace_once(
        body,
        _RECORD_ANCHOR,
        _RECORD_ANCHOR_HEAD + _RECORD + _RECORD_ANCHOR_TAIL,
        "update record anchor",
    )


def _assert_live_definer_present() -> None:
    """The online migration requires the live 047/048 definer.

    Revision 047 installed it and 048 reinstalled it; a current
    database missing the exact signature has already lost the
    trusted writer and must not be "repaired" by this migration.
    (Offline SQL renders have no live connection and keep the
    original DDL.)
    """
    context = op.get_context()
    if context.as_sql:
        return
    connection = context.connection
    if connection is None:
        raise RuntimeError(
            "085_001: the online migration requires the live owner "
            "connection to verify the existing definer"
        )
    row = connection.exec_driver_sql(
        "SELECT to_regprocedure($1) IS NOT NULL", (_UPDATE_QUALIFIED,)
    ).first()
    if not row or not row[0]:
        raise RuntimeError(
            "085_001: the 047/048 field update definer is missing; "
            "the online migration refuses to install the capture "
            "over an absent trusted writer"
        )


def _secure_writer() -> None:
    """Re-assert the exact existing writer definer grant surface."""
    op.execute(f"ALTER FUNCTION {_UPDATE_QUALIFIED} OWNER TO slaif_owner")
    op.execute(f"REVOKE ALL ON FUNCTION {_UPDATE_QUALIFIED} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {_UPDATE_QUALIFIED} TO slaif_agent_runtime")


def _secure_owner_only(qualified: str) -> None:
    op.execute(f"ALTER FUNCTION {qualified} OWNER TO slaif_owner")
    op.execute(f"REVOKE ALL ON FUNCTION {qualified} FROM PUBLIC")
    for role in _ROLES_WITHOUT_FACTS_ACCESS:
        op.execute(f"REVOKE ALL ON FUNCTION {qualified} FROM {role}")


def upgrade() -> None:
    _assert_live_definer_present()
    op.execute(_FACTS_TABLE_SQL)
    op.execute(f"ALTER TABLE {_FACTS_TABLE} OWNER TO slaif_owner")
    op.execute(f"REVOKE ALL ON TABLE {_FACTS_TABLE} FROM PUBLIC")
    for role in _ROLES_WITHOUT_FACTS_ACCESS:
        op.execute(f"REVOKE ALL ON TABLE {_FACTS_TABLE} FROM {role}")

    op.execute(_CHECK_SQL)
    _secure_owner_only(f"{_CHECK}()")

    # Commit-time completion binding: the deferred constraint
    # trigger refuses any row-effect fact that is not bound to a
    # genuine completed 078 Agent operation, rolling back the field
    # write, the parent bump and the fact together.
    op.execute(_TRIGGER_SQL)

    # The live field update definer re-emitted with the bounded
    # same-statement capture at the decisive seam; every existing
    # validation, lock and the exact grant surface are preserved.
    op.execute(_update_block(capture=True))
    _secure_writer()


def downgrade() -> None:
    # Safe conditional rollback: recorded facts are preserved
    # (refusal before any effect when the table holds rows, under
    # an ACCESS EXCLUSIVE fact-table lock held across the emptiness
    # test and the drop); only an EMPTY fact table rolls back,
    # restoring the exact prior writer (the 047 body) with the
    # exact existing grants, then dropping the trigger, check
    # function and table.  No canonical, pending, audit,
    # idempotency or snapshot state is touched on either path.
    op.execute(
        """
        DO $guard$
        BEGIN
            -- Serialize against a concurrent row-effect insertion
            -- so a row cannot land between the emptiness test and
            -- the table drop; the lock is held until the downgrade
            -- transaction ends and covers the drop below.
            LOCK TABLE audit.field_definition_patch_row_effect
                IN ACCESS EXCLUSIVE MODE;
            IF EXISTS (
                SELECT 1 FROM audit.field_definition_patch_row_effect
            ) THEN
                RAISE EXCEPTION
                    'FIELD_DEFINITION_PATCH_ROW_EFFECT_DOWNGRADE_UNSUPPORTED'
                    USING ERRCODE = 'P0001';
            END IF;
        END $guard$;
        """
    )
    op.execute(f"DROP TRIGGER {_TRIGGER} ON {_FACTS_TABLE}")
    op.execute(_update_block(capture=False))
    _secure_writer()
    op.execute(f"DROP FUNCTION {_CHECK}()")
    op.execute(f"DROP TABLE {_FACTS_TABLE}")
