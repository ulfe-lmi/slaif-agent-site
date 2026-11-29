# ruff: noqa: E501
"""Record the field inputs used by Agent collection projection validation (083-15-a).

A successful Agent collection-view creation with an explicit field
projection stores ONE bounded fact record in
``audit.collection_view_field_input`` in the SAME transaction as the COW
view write, the family audit row and the 078 trusted completion:

- the exact server-owned Agent operation (``operation_id`` is the
  primary key: the same operation records at most once and a
  rolled-back request leaves no row);
- site, workspace, content type and the created view;
- ``projection_fields``: the exact bounded array of field records the
  deciding projection validation used, one object per projected field
  with ``field_id``, ``field_key``, ``definition_version`` and the
  validator-relevant decision fact ``localized``.  The 056 wrapper
  skips exactly the fields whose effective row reports
  ``localized = true``; the stored array therefore records both the
  validated non-localized fields and the localized-skip decision.  A
  stored EMPTY array means an explicit empty projection
  (``{"fields": []}``); NO record means the operation is uncovered or
  historical (a projection without a ``fields`` key, the update and
  Editor entry points, and pre-083 operations all leave no rows);
- ``schema_version`` ``collection-view-field-input/v1`` and a trusted
  ``occurred_at``.

The facts are captured INSIDE the actual projection validation: the
re-emitted 048 create definer delegates to a new private
(owner-only, no role EXECUTE) create-only variant,
``content.slaif_agent_collection_view_query_validate_facts``.  That
variant is the 056 wrapper with one bounded difference: its explicit
projection branch performs the existing shape, bounds, existence,
reserved-name and localized checks in the same bounded per-field
validation loop and returns the exact field records that loop used
(the same row that drove the existence and localized handling),
instead of re-reading the projection afterwards.  The unchanged
non-projection validation (filter, sort, pagination, shape, size and
node bounds) is delegated to the historical base validator with an
already validated empty projection, so the projection rows are never
re-read and the captured record cannot diverge from the deciding row.
The historical shared validator is untouched for the update definer and
all other callers, and 048 still stores the raw projection unchanged
in ``projection_spec`` while 056 narrows only the projection delegated
to its base validator - both semantics preserved.

The re-emitted definer passes the returned facts (including the
explicit empty array) into the mutation transaction after the view
receives its ID, taking the transaction-scoped advisory lock on the
operation id (same key as the 078 completion journal) before inserting,
so the two locks compose.  Every existing validation, bound, scope,
option and error behavior is preserved; the only added effects are the
facts return, the one record INSERT and the bounded context refusal
(``COLLECTION_VIEW_FIELD_INPUT_CONTEXT``, 22023) when the server COW
context is missing.

No record can commit unbound: a DEFERRABLE INITIALLY DEFERRED
constraint trigger re-checks at COMMIT time that the same operation has
a genuine completed 078 completion - the exact
``audit.mutation_completion`` row (operation, family ``agent``, site,
workspace, resource type ``collection_view``, resource id = the created
view, disposition ``completed``), the matching family audit row
(``audit.agent_mutation``) and the family ledger reservation in
completed state (``control.agent_idempotency`` ``status_code NOT
NULL``).  A missing or mismatched completion refuses the commit
(``COLLECTION_VIEW_FIELD_INPUT_COMPLETION_UNBOUND``, P0001) and rolls
back the staged COW view write and the record together; the same
deferred constraint trigger also refuses a malformed member shape (an
element that is not an object, is missing any of the four keys, or
carries a malformed field id, field key or definition version, a
non-boolean localized fact, or a duplicated field key) with
``COLLECTION_VIEW_FIELD_INPUT_MALFORMED``, P0001 - defense-in-depth
over the trusted constructor that is the only writer; the check
function is owner-only with no role EXECUTE and no new grant surface.

Downgrade is a SAFE CONDITIONAL rollback (unlike the immutable 078-082
ratchets): it first preserves every recorded fact (refusal with
``COLLECTION_VIEW_FIELD_INPUT_DOWNGRADE_UNSUPPORTED``, P0001, before
any effect when the table holds rows, holding an ACCESS EXCLUSIVE lock
on the facts table across the emptiness test and the drop so a
concurrent insertion cannot land between them) and, only for an empty
table,
restores the legacy 048 create body (re-emitted from the 048_001
source, byte-identical apart from the declared result type, which is
preserved exactly from the existing definer bound to the 048
signature: COW enablement renames the table and leaves that result
type bound to the renamed base-table type, so PostgreSQL refuses a
re-point at the view type; a missing definer refuses the online
migration) with its exact grant surface, then drops the constraint
trigger, the check function, the private validator variant and the
table.  The bootstrap operator path adds its own conditional preflight
after the 081 guard so the existing refusal ordering and messages are
unchanged.

This revision adds no HTTP API, no public endpoint, no new grant
surface beyond the re-secured create definer (exact 048 surface) and no
foundation change; the re-emitted body keeps every existing validation
and the exact existing EXECUTE grant surface.
"""

from __future__ import annotations

import inspect
from collections.abc import Sequence
from importlib import import_module
from pathlib import Path
from typing import Any

from alembic import op

revision: str = "083_001"
down_revision: str | Sequence[str] | None = "082_001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_M048: Any = import_module(
    "slaif_agent_site.db.alembic.versions.048_001_agent_relations_and_collection_views"
)
_M056: Any = import_module(
    "slaif_agent_site.db.alembic.versions.056_001_dynamic_render_collection_contract"
)

_FACTS_TABLE = "audit.collection_view_field_input"
_CHECK = "control.slaif_collection_view_field_input_completion_check"
_FACTS_VALIDATOR = (
    "content.slaif_agent_collection_view_query_validate_facts"
    "(uuid,jsonb,jsonb,jsonb,jsonb)"
)
_CREATE = (
    "content.slaif_agent_collection_view_create"
    "(uuid,uuid,text,jsonb,jsonb,jsonb,jsonb,integer)"
)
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
        CREATE TABLE audit.collection_view_field_input (
            operation_id uuid PRIMARY KEY,
            schema_version text NOT NULL DEFAULT 'collection-view-field-input/v1',
            site_id uuid NOT NULL,
            workspace_id uuid NOT NULL,
            type_id uuid NOT NULL,
            view_id uuid NOT NULL,
            projection_fields jsonb NOT NULL,
            occurred_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT collection_view_field_input_schema_version CHECK (
                schema_version = 'collection-view-field-input/v1'
            ),
            CONSTRAINT collection_view_field_input_shape CHECK (
                jsonb_typeof(projection_fields) = 'array'
                AND jsonb_array_length(projection_fields) <= 16
                AND octet_length(projection_fields::text) <= 8192
            )
        )
"""

_CHECK_SQL = """
        CREATE FUNCTION control.slaif_collection_view_field_input_completion_check()
        RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog AS $fn$
        BEGIN
            -- 083-15-a: member shape (defense-in-depth over the trusted
            -- constructor, the only writer): each element must be an
            -- object carrying the four exact keys, a well-formed
            -- (version-agnostic) field id, a 1..63 character field key,
            -- a canonical-int definition version and a boolean localized
            -- fact, with no duplicated field key.
            IF EXISTS (
                SELECT 1
                FROM jsonb_array_elements(NEW.projection_fields) AS e(value)
                WHERE jsonb_typeof(e.value) <> 'object'
                   OR NOT (
                       e.value ?& ARRAY['field_id','field_key','definition_version','localized']::text[]
                   )
                   OR e.value->>'field_id'
                      !~ '^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'
                   OR length(e.value->>'field_key') NOT BETWEEN 1 AND 63
                   OR e.value->>'definition_version' !~ '^(0|[1-9][0-9]*)$'
                   OR jsonb_typeof(e.value->'localized') <> 'boolean'
            ) OR EXISTS (
                SELECT 1
                FROM jsonb_array_elements(NEW.projection_fields) AS e(value)
                GROUP BY e.value->>'field_key'
                HAVING count(*) > 1
            ) THEN RAISE EXCEPTION
                'COLLECTION_VIEW_FIELD_INPUT_MALFORMED'
                USING ERRCODE = 'P0001';
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM audit.mutation_completion AS j
                WHERE j.operation_id = NEW.operation_id
                  AND j.family = 'agent'
                  AND j.site_id = NEW.site_id
                  AND j.workspace_id = NEW.workspace_id
                  AND j.resource_type = 'collection_view'
                  AND j.resource_id = NEW.view_id
                  AND j.disposition = 'completed'
            ) OR NOT EXISTS (
                SELECT 1 FROM audit.agent_mutation AS t
                WHERE t.operation_id = NEW.operation_id
                  AND t.workspace_id = NEW.workspace_id
                  AND t.site_id = NEW.site_id
                  AND t.resource_type = 'collection_view'
                  AND t.resource_id = NEW.view_id
            ) OR NOT EXISTS (
                SELECT 1 FROM control.agent_idempotency AS r
                WHERE r.operation_id = NEW.operation_id
                  AND r.workspace_id = NEW.workspace_id
                  AND r.status_code IS NOT NULL
            ) THEN RAISE EXCEPTION
                'COLLECTION_VIEW_FIELD_INPUT_COMPLETION_UNBOUND'
                USING ERRCODE = 'P0001';
            END IF;
            RETURN NEW;
        END;
        $fn$
"""

_TRIGGER_SQL = f"""
        CREATE CONSTRAINT TRIGGER collection_view_field_input_completion_binding
        AFTER INSERT ON {_FACTS_TABLE}
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW
        EXECUTE FUNCTION {_CHECK}()
"""

# --- Private create-only validator variant (from the 056 wrapper) -----

_WRAPPER_MARKER = (
    "CREATE FUNCTION content.slaif_agent_collection_view_query_validate(\n"
    "            p_type_id uuid,p_filter jsonb,p_sort jsonb,p_projection jsonb,\n"
    "            p_pagination jsonb\n"
    "        ) RETURNS void LANGUAGE plpgsql SECURITY DEFINER"
)
_WRAPPER_END = "END; $fn$"
_WRAPPER_NAME_REPLACEMENT = (
    "CREATE FUNCTION content.slaif_agent_collection_view_query_validate_facts(\n"
    "            p_type_id uuid,p_filter jsonb,p_sort jsonb,p_projection jsonb,\n"
    "            p_pagination jsonb\n"
    "        ) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER"
)
_WRAPPER_DECLARE_ANCHOR = (
    "        DECLARE name text; field record; filtered_projection jsonb;\n"
    "            serialized text; projection jsonb;\n"
)
_WRAPPER_DECLARE_REPLACEMENT = (
    "        DECLARE name text; field record;\n"
    "            serialized text; projection jsonb; projection_facts jsonb;\n"
)
_WRAPPER_LOOP_ANCHOR = (
    "                FOR name IN\n"
    "                    SELECT value #>> '{}' FROM jsonb_array_elements(projection)\n"
    "                LOOP\n"
)
_WRAPPER_LOOP_INIT = "                projection_facts := '[]'::jsonb;\n"
_WRAPPER_LOCALIZED_ANCHOR = (
    "                    IF field.localized IS TRUE THEN CONTINUE; END IF;\n"
    "                END LOOP;\n"
)
_WRAPPER_LOCALIZED_REPLACEMENT = (
    "                    -- 083-15-a: the deciding read's exact bounded\n"
    "                    -- record: the same row that drove the existence\n"
    "                    -- and reserved checks above and the localized\n"
    "                    -- handling of the delegated validation.\n"
    "                    projection_facts := projection_facts || jsonb_build_object(\n"
    "                        'field_id', field.id,\n"
    "                        'field_key', name,\n"
    "                        'definition_version', field.definition_version,\n"
    "                        'localized', field.localized\n"
    "                    );\n"
    "                    IF field.localized IS TRUE THEN CONTINUE; END IF;\n"
    "                END LOOP;\n"
)
_WRAPPER_DELEGATE_ANCHOR = (
    "                SELECT jsonb_build_object(\n"
    "                    'fields', coalesce(jsonb_agg(value), '[]'::jsonb)\n"
    "                ) INTO filtered_projection\n"
    "                FROM jsonb_array_elements(projection)\n"
    "                WHERE NOT EXISTS (\n"
    "                    SELECT 1 FROM content.field_definition f\n"
    "                    WHERE f.type_id=p_type_id AND f.\"key\"=value #>> '{}'\n"
    "                      AND f.localized\n"
    "                );\n"
    "                PERFORM content.slaif_agent_collection_view_query_validate_base_056(\n"
    "                    p_type_id,p_filter,p_sort,filtered_projection,p_pagination\n"
    "                );\n"
    "                RETURN;\n"
)
_WRAPPER_DELEGATE_REPLACEMENT = (
    "                -- 083-15-a: the per-field loop above is the single\n"
    "                -- deciding read of the explicit projection; delegate\n"
    "                -- the unchanged non-projection validation (filter,\n"
    "                -- sort, pagination) to the historical base with the\n"
    "                -- already validated empty projection so the\n"
    "                -- projection rows are never re-read, and return the\n"
    "                -- exact bounded facts the deciding loop used (an\n"
    "                -- explicit empty projection returns the empty\n"
    "                -- array).\n"
    "                PERFORM content.slaif_agent_collection_view_query_validate_base_056(\n"
    "                    p_type_id,p_filter,p_sort,\n"
    "                    jsonb_build_object('fields','[]'::jsonb),p_pagination\n"
    "                );\n"
    "                RETURN projection_facts;\n"
)
_WRAPPER_FINAL_ANCHOR = (
    "            PERFORM content.slaif_agent_collection_view_query_validate_base_056(\n"
    "                p_type_id,p_filter,p_sort,p_projection,p_pagination\n"
    "            );\n"
    "        END; $fn$"
)
_WRAPPER_FINAL_REPLACEMENT = (
    "            PERFORM content.slaif_agent_collection_view_query_validate_base_056(\n"
    "                p_type_id,p_filter,p_sort,p_projection,p_pagination\n"
    "            );\n"
    "            RETURN NULL;\n"
    "        END; $fn$"
)


def _replace_once(body: str, anchor: str, replacement: str, what: str) -> str:
    count = body.count(anchor)
    if count != 1:
        raise RuntimeError(
            f"083_001: {what} anchor not found exactly once (count={count})"
        )
    return body.replace(anchor, replacement, 1)


def _source_text(module: Any) -> str:
    return Path(inspect.getfile(module)).read_text(encoding="utf-8")


def _extract_block(module: Any, marker: str, what: str) -> str:
    """Extract the exact function text from a committed migration source.

    Reading the committed source (instead of transcribing) keeps the
    re-emitted bodies byte-identical to the approved DDL; the
    single-occurrence assertions fail before any effect if the source
    ever drifts.
    """
    source = _source_text(module)
    if source.count(marker) != 1:
        raise RuntimeError(f"083_001: {what} marker count={source.count(marker)}")
    start = source.find(marker)
    end = source.find(_WRAPPER_END, start)
    if end == -1:
        raise RuntimeError(f"083_001: {what} terminator missing")
    return source[start : end + len(_WRAPPER_END)]


def _legacy_create_block() -> str:
    marker = "CREATE FUNCTION content.slaif_agent_collection_view_create("
    return _extract_block(_M048, marker, "048 create")


def _wrapper_block() -> str:
    return _extract_block(_M056, _WRAPPER_MARKER, "056 wrapper")


def _facts_validator_block() -> str:
    body = _replace_once(
        _wrapper_block(),
        _WRAPPER_MARKER,
        _WRAPPER_NAME_REPLACEMENT,
        "wrapper header",
    )
    body = _replace_once(
        body,
        _WRAPPER_DECLARE_ANCHOR,
        _WRAPPER_DECLARE_REPLACEMENT,
        "wrapper DECLARE",
    )
    body = _replace_once(
        body,
        _WRAPPER_LOOP_ANCHOR,
        _WRAPPER_LOOP_INIT + _WRAPPER_LOOP_ANCHOR,
        "wrapper loop init",
    )
    body = _replace_once(
        body,
        _WRAPPER_LOCALIZED_ANCHOR,
        _WRAPPER_LOCALIZED_REPLACEMENT,
        "wrapper localized check",
    )
    body = _replace_once(
        body,
        _WRAPPER_DELEGATE_ANCHOR,
        _WRAPPER_DELEGATE_REPLACEMENT,
        "wrapper delegation",
    )
    body = _replace_once(
        body,
        _WRAPPER_FINAL_ANCHOR,
        _WRAPPER_FINAL_REPLACEMENT,
        "wrapper final branch",
    )
    return body


_CREATE_DECLARE_ANCHOR = (
    "        DECLARE workspace_id uuid; capability_id uuid; "
    "parent content.content_type; constraints record; "
    "created content.collection_view; created_id uuid;\n"
)
_CREATE_DECLARE_ADDENDUM = "            projection_facts jsonb; operation_id uuid;\n"
_CREATE_VALIDATE_ANCHOR = (
    "            PERFORM content.slaif_agent_collection_view_query_validate("
    "p_type_id,p_filter,p_sort,p_projection,p_pagination);\n"
)
_CREATE_VALIDATE_REPLACEMENT = (
    "            projection_facts := "
    "content.slaif_agent_collection_view_query_validate_facts("
    "p_type_id,p_filter,p_sort,p_projection,p_pagination);\n"
)
_CREATE_RECORD = """\
            -- 083-15-a: persist the exact bounded field record the
            -- deciding projection validation used, bound to this
            -- server operation and the created view.  An explicit
            -- empty projection stores the empty array; a projection
            -- without a fields key (and historical operations) stores
            -- no record.
            IF projection_facts IS NOT NULL THEN
                operation_id := NULLIF(current_setting('app.operation_id',true),'')::uuid;
                IF operation_id IS NULL THEN
                    RAISE EXCEPTION 'COLLECTION_VIEW_FIELD_INPUT_CONTEXT'
                    USING ERRCODE = '22023';
                END IF;
                PERFORM pg_advisory_xact_lock(
                    hashtextextended(operation_id::text,280));
                INSERT INTO audit.collection_view_field_input(
                    operation_id,site_id,workspace_id,type_id,view_id,
                    projection_fields
                ) VALUES (
                    operation_id,p_site_id,workspace_id,p_type_id,
                    created_id,projection_facts
                );
            END IF;
"""
_CREATE_SELECT_ANCHOR = (
    "            SELECT v.* INTO created FROM content.collection_view v "
    "WHERE v.id=created_id AND v.site_id=p_site_id;\n"
)


def _create_block(capture: bool) -> str:
    return _create_block_impl(capture, _create_return_type())


_CREATE_RETURN_ANCHOR = ") RETURNS SETOF content.collection_view LANGUAGE plpgsql"
_CREATE_RESULT_DEFAULT = "SETOF content.collection_view"


def _create_return_type() -> str:
    """The result type the existing create definer already declares.

    COW enablement renames the table and leaves the definer's declared
    result type bound to its original type, and ``CREATE OR REPLACE``
    refuses to change it.  Preserve the exact declared result type of
    the existing definer, bound to the exact 048 signature, in both
    directions.  The online migration refuses a missing definer
    (revision 048 already installed it); only the offline SQL render
    (no live connection) keeps the original table declaration.
    """
    context = op.get_context()
    if context.as_sql:
        # Offline SQL render: no live database to read the existing
        # definer from; keep the original 048 declaration.
        return _CREATE_RESULT_DEFAULT
    connection = context.connection
    if connection is None:
        raise RuntimeError(
            "083_001: the online migration requires the live owner "
            "connection to read the existing definer"
        )
    row = connection.exec_driver_sql(
        "SELECT pg_get_function_result(p.oid) FROM pg_proc p "
        "WHERE p.oid = to_regprocedure($1)",
        (_CREATE,),
    ).first()
    if row is None or row[0] is None:
        raise RuntimeError(
            "083_001: the 048 create definer is missing; the online "
            "migration requires it to preserve the declared result type"
        )
    return str(row[0])


def _create_block_impl(capture: bool, return_type: str) -> str:
    body = _replace_once(
        _legacy_create_block(),
        "CREATE FUNCTION content.slaif_agent_collection_view_create(",
        "CREATE OR REPLACE FUNCTION content.slaif_agent_collection_view_create(",
        "create marker",
    )
    body = _replace_once(
        body,
        _CREATE_RETURN_ANCHOR,
        f") RETURNS {return_type} LANGUAGE plpgsql",
        "create return type",
    )
    if not capture:
        return body
    body = _replace_once(
        body,
        _CREATE_DECLARE_ANCHOR,
        _CREATE_DECLARE_ANCHOR + _CREATE_DECLARE_ADDENDUM,
        "create DECLARE",
    )
    body = _replace_once(
        body,
        _CREATE_VALIDATE_ANCHOR,
        _CREATE_VALIDATE_REPLACEMENT,
        "create validation call",
    )
    body = _replace_once(
        body,
        _CREATE_SELECT_ANCHOR,
        _CREATE_RECORD + _CREATE_SELECT_ANCHOR,
        "create record anchor",
    )
    return body


def _secure_create() -> None:
    op.execute(f"ALTER FUNCTION {_CREATE} OWNER TO slaif_owner")
    op.execute(f"REVOKE ALL ON FUNCTION {_CREATE} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {_CREATE} TO slaif_agent_runtime")


def _secure_owner_only(qualified: str) -> None:
    op.execute(f"ALTER FUNCTION {qualified} OWNER TO slaif_owner")
    op.execute(f"REVOKE ALL ON FUNCTION {qualified} FROM PUBLIC")
    for role in _ROLES_WITHOUT_FACTS_ACCESS:
        op.execute(f"REVOKE ALL ON FUNCTION {qualified} FROM {role}")


def upgrade() -> None:
    op.execute(_FACTS_TABLE_SQL)
    op.execute(f"ALTER TABLE {_FACTS_TABLE} OWNER TO slaif_owner")
    op.execute(f"REVOKE ALL ON TABLE {_FACTS_TABLE} FROM PUBLIC")
    for role in _ROLES_WITHOUT_FACTS_ACCESS:
        op.execute(f"REVOKE ALL ON TABLE {_FACTS_TABLE} FROM {role}")

    op.execute(_CHECK_SQL)
    _secure_owner_only("control.slaif_collection_view_field_input_completion_check()")

    # Commit-time completion binding: the deferred constraint trigger
    # refuses any field-input record that is not bound to a genuine
    # completed 078 agent operation, rolling back the staged COW view
    # write and the record together.
    op.execute(_TRIGGER_SQL)

    # The private create-only validator variant: the 056 wrapper with
    # the deciding projection read recording the exact bounded field
    # facts it used; owner-only, no role EXECUTE.
    op.execute(_facts_validator_block())
    _secure_owner_only(_FACTS_VALIDATOR)

    # The 048 create definer re-emitted with the bounded capture at the
    # deciding seam; every existing validation and the exact grant
    # surface are preserved.  The declared result type is preserved
    # from the existing definer bound to the exact 048 signature, so
    # the OR REPLACE is accepted whether COW has renamed the table or
    # not.
    op.execute(_create_block(capture=True))
    _secure_create()


def downgrade() -> None:
    # Safe conditional rollback: recorded facts are preserved (refusal
    # before any effect when the table holds rows, under an ACCESS
    # EXCLUSIVE facts-table lock held across the emptiness test and the
    # drop); only an empty table
    # rolls back, restoring the legacy 048 create body (preserving the
    # declared result type of the existing definer) and its grant
    # surface, then dropping the trigger, check function, private
    # validator variant and table.  No canonical, pending, audit,
    # idempotency or snapshot state is touched on either path.
    op.execute(
        """
        DO $guard$
        BEGIN
            -- Serialize against a concurrent field-input insertion so a
            -- row cannot land between the emptiness test and the table
            -- drop; the lock is held until the downgrade transaction
            -- ends and covers the drop below.
            LOCK TABLE audit.collection_view_field_input
                IN ACCESS EXCLUSIVE MODE;
            IF EXISTS (
                SELECT 1 FROM audit.collection_view_field_input
            ) THEN
                RAISE EXCEPTION
                    'COLLECTION_VIEW_FIELD_INPUT_DOWNGRADE_UNSUPPORTED'
                    USING ERRCODE = 'P0001';
            END IF;
        END $guard$;
        """
    )
    op.execute(
        f"DROP TRIGGER collection_view_field_input_completion_binding ON {_FACTS_TABLE}"
    )
    op.execute(_create_block(capture=False))
    _secure_create()
    op.execute(
        "DROP FUNCTION control.slaif_collection_view_field_input_completion_check()"
    )
    op.execute(f"DROP FUNCTION {_FACTS_VALIDATOR}")
    op.execute(f"DROP TABLE {_FACTS_TABLE}")
