# ruff: noqa: E501
"""087_001: stamp the Agent field PATCH producer on the effective field revision.

083/16 records the field inputs that actual Agent collection projection
validation used; 083/18 records the exact localized flag and definition
counter before and after an Agent field PATCH; 083/19 retains those
admitted facts in each exact immutable review.  An ID and a definition
counter can be identical in independent workspaces, so this increment
establishes only the internal write-side identity on the actual
effective ``content.field_definition`` row: a nullable product-owned
UUID ``producer_operation_id`` that the decisive existing Agent
field-definition PATCH UPDATE sets to the associated trusted server
operation ID - the same operation identity the 085_001 fact and the
eventual 078 completion bind, including a genuine label-only PATCH.

One forward revision, four bounded artifacts:

1. ``ALTER TABLE content.field_definition ADD COLUMN
   producer_operation_id uuid`` - nullable, no default, no constraint:
   historical and newly created rows keep the unknown origin (NULL).
   The migration runs only on the ORDINARY product table: the
   documented quiesced bootstrap transition (public pending-operation
   inspection, public COW disable, migration, public
   reconcile/harden/privilege validation) is the supported path, and
   the upgrade preflight refuses before any effect when the relation
   is the COW view, so a direct online upgrade over a live foundation
   state cannot partially add the column.  When COW is re-enabled the
   foundation rebuilds its change log from the base table, so pending
   and canonical rows both carry the column and the existing
   schema-driven promotion carries it to canonical only through an
   authorized publication of the corresponding row.

2. The live Agent field update definer (the 085_001 capture
   re-emission of the 047 body - the exact assembled text is sha256
   pinned below and re-derived from the committed 085_001 module)
   re-emitted with ONE change at the decisive seam: the trusted
   operation identity (``app.operation_id``, the transaction value the
   foundation session sets - never request input) is read once before
   the decisive write and the data-modifying ``post`` CTE UPDATE
   carries ``producer_operation_id = <that value>`` in the same
   statement that advances ``definition_version``.  The exact 085
   before/after fact, the parent-type version bump, the trusted
   reservation check, the commit-time 078 completion binding, the
   legacy re-read/return wire shape, the version precondition, the
   locks, authorization and quota, and the exact
   ``slaif_agent_runtime``-only grant surface are all preserved; the
   085_001 record staging is unchanged except that its duplicate
   ``app.operation_id`` read is removed because the same local now
   holds the value read before the write (same value, same 22023
   invariant, and a refused, stale or rolled-back write leaves the
   prior field, type and producer state).  A replay never reaches the
   definer (the idempotency reservation returns the stored response),
   so it creates no new stamp and no extra effect.

3. The live human Editor field writer (the 040_001 upgrade body with
   its original explicit 15-column return and its original grant
   surface - the separate 040 downgrade body has a different SETOF
   signature and is never used) re-emitted with TWO bounded changes.
   First, its decisive UPDATE is re-qualified with the target alias
   (the 047 agent definer's convention): the 040 body declares its
   15 output columns as RETURNS TABLE, so those PL/pgSQL variables
   make the body's unqualified target-column references ambiguous
   (SQLSTATE 42702) once the writer is actually executed - a defect
   inherited from the historical 040 bytes, which no merged test
   ever exercised through a real human field write (established by
   the 083-20-a native diagnostic on the released 086_001 head; the
   2026-12-03 verified-contract-corrections record).  The
   qualification changes no semantics: the same SET expressions over
   the target column's pre-update values, the same guard, the same
   NOT_FOUND behavior, the same explicit return columns, function
   signature, grant surface, authorization, workspace semantics and
   idempotency envelope; the historical 040_001 migration stays
   immutable.  Second, the UPDATE additionally sets
   ``producer_operation_id = NULL``, so a successful field PATCH
   through the existing human writer - both the ordinary Human and
   the Human-on-Agent HTTP request contexts, which both reach this
   one definer - clears any previous Agent attribution on the row it
   writes.  No inferred or backfilled origin exists anywhere: only
   the decisive Agent write stamps and only the human writer clears,
   and the canonical field receives a stamp or a cleared state only
   through ordinary authorized publication of the corresponding row.
   The complete bounded field writer inventory is these two UPDATE
   definers; the create definers insert explicit column lists (new
   rows start NULL) and the delete definer deletes rows.

4. The deployed 082_001 pointer revision of the 071_001 human review
   read model re-emitted (the exact assembled text is sha256 pinned
   below and re-derived through the committed 082_001 module, which
   itself verifies the committed 071_001 bytes) with the internal key
   excluded from the EXISTING fields family projection only: the
   key joins the fields family's fixed change-row exclusion list
   (its ``current_json`` and ``diff_after`` shaping, so the full
   added/deleted field rows never expose it) and is excluded from
   that family's diff baseline key set as well, so the baseline and
   updated sides of a modified field diff - including one over a
   stamped prior value - never expose it.  The other fifteen family
   blocks are byte-identical to the deployed 082 text.  The 082
   trusted pointer, authorization, field and other family semantics
   are otherwise unchanged, and the 076_001 frozen field documents
   (15 explicit keys), the Agent and Editor field response shapes
   (15 explicit keys) and all existing 081/084/086 evidence and
   approval bytes are preserved.

The UUID stays internal: no client supplies it, no new route, API
field, privilege or resource is added, and no foundation internals
are queried or generated relations edited (the change log is rebuilt
by the foundation itself when COW is re-enabled).

Downgrade is an UNCONDITIONAL ratchet (the 078_001/079_001/
080_001/081_001 contract): the direct one-step downgrade to 086_001
refuses before any effect
(``FIELD_REVISION_PRODUCER_DOWNGRADE_UNSUPPORTED``, P0001) on every
state, including a quiesced, unstamped database - the physical
revision (the column on the ordinary product table) is not
rollback-able on any supported path, and no conditional drop is
provided.  No canonical, pending, audit, idempotency, snapshot,
retention, writer or readiness state is touched on either path, and
the operator downgrade chain is unchanged (the existing unconditional
081_001 guard already refuses first on a hardened deployment, so no
bootstrap preflight is added for this revision).

This increment performs no consumer-side inference, no dependency or
graph construction, no wider producer coverage, no selection or
approval change, no conflict redesign, and no other write-side
change.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from importlib import import_module
from typing import Any

from alembic import op

revision: str = "087_001"
down_revision: str | Sequence[str] | None = "086_001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_M085: Any = import_module(
    "slaif_agent_site.db.alembic.versions.085_001_field_definition_patch_row_effect"
)
_M082: Any = import_module(
    "slaif_agent_site.db.alembic.versions.082_001_same_workspace_re_review"
)

_COLUMN = "producer_operation_id"
_TABLE = "content.field_definition"
_AGENT_SIGNATURE = (
    "uuid,uuid,uuid,text,boolean,boolean,integer,integer,jsonb,jsonb,integer"
)
_AGENT_QUALIFIED = f"content.slaif_agent_field_definition_update({_AGENT_SIGNATURE})"
_HUMAN_SIGNATURE = "uuid,text,boolean,boolean,integer,integer,jsonb,jsonb"
_HUMAN_QUALIFIED = f"content.slaif_field_definition_update({_HUMAN_SIGNATURE})"
_READ_MODEL_QUALIFIED = "control.slaif_review_read_model(uuid,uuid,uuid)"

# The exact 085_001 capture definer assembled by the committed 085
# module (047 body + 085 same-statement capture), pinned so any drift
# of the historical source fails closed before any effect.
_AGENT_085_SHA256 = "db8ceb73fef57ade32b6a9bdef5bdb7a4c3d92fd3712830a55fb97ec54034a8b"
# The exact 040_001 upgrade human writer body (deployed form: explicit
# 15-column RETURN TABLE, the single guarded UPDATE), pinned the same
# way; the 040 grant surface is re-asserted by _secure_human_writer.
_HUMAN_040_SHA256 = "11031c1b9e976569273d73982b3d624a85440dca21d1de1af71e8f8dc66c5cb9"
# The exact 082_001 pointer revision of the 071 read model assembled
# by the committed 082 module (which verifies the 071 bytes), pinned
# the same way.
_READ_MODEL_082_SHA256 = (
    "966d81f5e17f4853d0fd6d7e9919c3d6322c98df7b29217b71bf119313a1dad5"
)

# The 040_001 upgrade body of the human Editor field writer, exactly
# as deployed (header keyword re-emitted as CREATE OR REPLACE, the
# documented 075/076/082 convention).  The 040 downgrade body is a
# different signature (SETOF) and is never re-emitted.
_HUMAN_UPDATE_040_DDL = (
    "CREATE FUNCTION content.slaif_field_definition_update(p_field_id uuid,"
    "p_label text,p_required boolean,p_localized boolean,p_cardinality integer,"
    "p_position integer,p_validation jsonb,p_ui_options jsonb) "
    "RETURNS TABLE(id uuid,site_id uuid,type_id uuid,key text,label text,"
    "field_type text,required boolean,localized boolean,cardinality integer,"
    '"position" integer,validation jsonb,ui_options jsonb,definition_version integer,'
    "created_at timestamptz,updated_at timestamptz) "
    "LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$ "
    "BEGIN UPDATE content.field_definition SET label=coalesce(p_label,label),"
    "required=coalesce(p_required,required),localized=coalesce(p_localized,localized),"
    'cardinality=coalesce(p_cardinality,cardinality),"position"=coalesce(p_position,"position"),'
    "validation=coalesce(p_validation,validation),ui_options=coalesce(p_ui_options,ui_options),"
    "definition_version=definition_version+1,updated_at=now() WHERE id=p_field_id; "
    "IF NOT FOUND THEN RAISE EXCEPTION 'NOT_FOUND' USING ERRCODE='P0002'; END IF; "
    "RETURN QUERY SELECT * FROM content.slaif_field_definition_get(p_field_id); "
    "END $$"
)
_HUMAN_CREATE = "CREATE FUNCTION content.slaif_field_definition_update("
_HUMAN_CREATE_OR_REPLACE = (
    "CREATE OR REPLACE FUNCTION content.slaif_field_definition_update("
)
# The 040 body's decisive UPDATE exactly as deployed (single
# occurrence in the pinned DDL above).  The re-emission replaces the
# whole statement: the 040 body's unqualified target-column
# references are ambiguous (SQLSTATE 42702) against the RETURNS
# TABLE output variables once the writer is executed, so the
# repaired statement qualifies every ambiguous reference with the
# target alias (the 047 agent definer's convention) and carries the
# clear in the same statement.
_HUMAN_UPDATE_STATEMENT = (
    "UPDATE content.field_definition SET label=coalesce(p_label,label),"
    "required=coalesce(p_required,required),localized=coalesce(p_localized,localized),"
    'cardinality=coalesce(p_cardinality,cardinality),"position"=coalesce(p_position,"position"),'
    "validation=coalesce(p_validation,validation),ui_options=coalesce(p_ui_options,ui_options),"
    "definition_version=definition_version+1,updated_at=now() WHERE id=p_field_id;"
)
_HUMAN_UPDATE_STATEMENT_REPAIRED = (
    "UPDATE content.field_definition f SET label=coalesce(p_label,f.label),"
    "required=coalesce(p_required,f.required),localized=coalesce(p_localized,f.localized),"
    'cardinality=coalesce(p_cardinality,f.cardinality),"position"=coalesce(p_position,f."position"),'
    "validation=coalesce(p_validation,f.validation),ui_options=coalesce(p_ui_options,f.ui_options),"
    "definition_version=f.definition_version+1,producer_operation_id=NULL,"
    "updated_at=now() WHERE f.id=p_field_id;"
)

# The 085_001 capture definer anchors (single-occurrence in the exact
# assembled 085 text).
_AGENT_OPERATION_ASSIGNMENT = (
    "            operation_id := NULLIF(current_setting('app.operation_id',true),'')::uuid;\n"
    "            IF operation_id IS NULL THEN\n"
    "                RAISE EXCEPTION 'FIELD_DEFINITION_PATCH_ROW_EFFECT_CONTEXT'\n"
    "                USING ERRCODE = '22023';\n"
    "            END IF;\n"
)
_AGENT_PRE_WRITE_ANCHOR = "            WITH prior AS (\n"
_AGENT_PRE_WRITE_INSERT = (
    "            -- 083-20-a: the trusted server operation identity,\n"
    "            -- read once before the decisive write (the same value\n"
    "            -- the staged fact and the eventual 078 completion\n"
    "            -- bind); the same-statement write below stamps the\n"
    "            -- field row with it.  A missing context is the same\n"
    "            -- 22023 invariant the record staging enforced, now\n"
    "            -- raised before any write.\n"
    "            operation_id := NULLIF(current_setting('app.operation_id',true),'')::uuid;\n"
    "            IF operation_id IS NULL THEN\n"
    "                RAISE EXCEPTION 'FIELD_DEFINITION_PATCH_ROW_EFFECT_CONTEXT'\n"
    "                USING ERRCODE = '22023';\n"
    "            END IF;\n"
    "            WITH prior AS (\n"
)
_AGENT_SET_ANCHOR = (
    "definition_version=f.definition_version+1,updated_at=now()\n"
    "                FROM prior"
)
_AGENT_SET_STAMP = (
    "definition_version=f.definition_version+1,"
    "producer_operation_id=operation_id,updated_at=now()\n"
    "                FROM prior"
)
# The 085 record section's own operation read, removed because the
# pre-write read now supplies the same local; the trailing comment
# line disambiguates it from the inserted pre-write block.
_AGENT_RECORD_DEDUP_ANCHOR = (
    _AGENT_OPERATION_ASSIGNMENT
    + "            -- Unambiguous aliases: inside a query, a name that also\n"
)
_AGENT_RECORD_DEDUP_KEEP = (
    "            -- Unambiguous aliases: inside a query, a name that also\n"
)

# The deployed 082 read-model fields-family block delimiters
# (single-occurrence in the exact assembled 082 text).
_READ_MODEL_FIELDS_START = (
    "'fields', (\n            SELECT jsonb_build_object(\n                'added'"
)
_READ_MODEL_FIELDS_END = "),\n        'content_types', (\n"
_READ_MODEL_RESERVED_KEYS = (
    "kv.k NOT IN ('session_id','operation_id','_cow_deleted',"
    "'_cow_updated_at','_cow_order','_cow_base_exists',"
    "'_cow_base_row','_cow_base_schema')"
)
_READ_MODEL_RESERVED_KEYS_INTERNAL = (
    "kv.k NOT IN ('session_id','operation_id','_cow_deleted',"
    "'_cow_updated_at','_cow_order','_cow_base_exists',"
    "'_cow_base_row','_cow_base_schema','producer_operation_id')"
)
_READ_MODEL_BASELINE_NOISE = "WHERE k NOT IN ('updated_at','row_version')"
_READ_MODEL_BASELINE_INTERNAL = (
    "WHERE k NOT IN ('updated_at','row_version')\n"
    "                            AND k <> 'producer_operation_id'"
)


def _replace_once(body: str, anchor: str, replacement: str, what: str) -> str:
    count = body.count(anchor)
    if count != 1:
        raise RuntimeError(f"087_001: {what} anchor count={count}")
    return body.replace(anchor, replacement, 1)


def _agent_update_block() -> str:
    """The exact 085_001 capture definer with the trusted stamp.

    The committed 085 module assembles the definer from the committed
    047 source (reading source instead of transcribing keeps the body
    byte-identical to the approved DDL); the sha256 pin fails closed
    before any effect if that historical assembly ever drifts.
    """

    body = _M085._update_block(capture=True)
    actual = hashlib.sha256(body.encode("utf-8")).hexdigest()
    if actual != _AGENT_085_SHA256:
        raise RuntimeError(
            "085 capture definer source moved; refusing a 087_001 "
            f"re-emission against unverified bytes (actual sha256 {actual})"
        )
    body = _replace_once(
        body,
        _AGENT_PRE_WRITE_ANCHOR,
        _AGENT_PRE_WRITE_INSERT,
        "agent pre-write operation read",
    )
    body = _replace_once(
        body, _AGENT_SET_ANCHOR, _AGENT_SET_STAMP, "agent decisive UPDATE stamp"
    )
    return _replace_once(
        body,
        _AGENT_RECORD_DEDUP_ANCHOR,
        _AGENT_RECORD_DEDUP_KEEP,
        "agent record operation read dedup",
    )


def _human_update_block() -> str:
    """The exact 040_001 human writer, alias-repaired and with the
    clear (module docstring item 3)."""

    body = _HUMAN_UPDATE_040_DDL
    actual = hashlib.sha256(body.encode("utf-8")).hexdigest()
    if actual != _HUMAN_040_SHA256:
        raise RuntimeError(
            "040 human writer body moved; refusing a 087_001 "
            f"re-emission against unverified bytes (actual sha256 {actual})"
        )
    body = body.replace(_HUMAN_CREATE, _HUMAN_CREATE_OR_REPLACE)
    if body.count(_HUMAN_CREATE_OR_REPLACE) != 1:
        raise RuntimeError("087_001: human update marker count drifted")
    return _replace_once(
        body,
        _HUMAN_UPDATE_STATEMENT,
        _HUMAN_UPDATE_STATEMENT_REPAIRED,
        "human UPDATE target-alias repair and clear",
    )


def _read_model_sql() -> str:
    """The exact 082_001 pointer read model with the fields-family
    internal-key exclusion (the other fifteen family blocks stay
    byte-identical)."""

    # The imported 082 module is untyped; the sha256 gate immediately
    # below encodes the exact text, which asserts the str type.
    sql: str = _M082._read_model_sql(pointer=True)
    actual = hashlib.sha256(sql.encode("utf-8")).hexdigest()
    if actual != _READ_MODEL_082_SHA256:
        raise RuntimeError(
            "082 read-model source moved; refusing a 087_001 "
            f"re-emission against unverified bytes (actual sha256 {actual})"
        )
    start = sql.find(_READ_MODEL_FIELDS_START)
    end = sql.find(_READ_MODEL_FIELDS_END)
    if sql.count(_READ_MODEL_FIELDS_START) != 1 or start == -1:
        raise RuntimeError("087_001: read-model fields block start moved")
    if sql.count(_READ_MODEL_FIELDS_END) != 1 or end == -1 or not start < end:
        raise RuntimeError("087_001: read-model fields block end moved")
    block = sql[start:end]
    if block.count(_READ_MODEL_RESERVED_KEYS) != 2:
        raise RuntimeError("087_001: fields family reserved-key list count drifted")
    block = block.replace(_READ_MODEL_RESERVED_KEYS, _READ_MODEL_RESERVED_KEYS_INTERNAL)
    block = _replace_once(
        block,
        _READ_MODEL_BASELINE_NOISE,
        _READ_MODEL_BASELINE_INTERNAL,
        "fields family diff baseline exclusion",
    )
    return sql[:start] + block + sql[end:]


def _assert_live_state() -> None:
    """The online migration requires the quiesced product table and
    the three live definers (the 085 capture definer, the 040 human
    writer and the 082 pointer read model).  A database missing any
    of them has already lost the trusted surface and must not be
    "repaired" by this migration.  (Offline SQL renders have no live
    connection and keep the original DDL.)"""

    context = op.get_context()
    if context.as_sql:
        return
    connection = context.connection
    if connection is None:
        raise RuntimeError(
            "087_001: the online migration requires the live owner "
            "connection to verify the existing surface"
        )
    row = connection.exec_driver_sql(
        "SELECT c.relkind::text FROM pg_class c "
        "JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'content' AND c.relname = 'field_definition'"
    ).first()
    if not row or row[0] != "r":
        raise RuntimeError(
            "087_001: content.field_definition is not the ordinary "
            "product table; the supported transition is the quiesced "
            "operator path (public COW disable, migration, reconcile)"
        )
    for qualified in (_AGENT_QUALIFIED, _HUMAN_QUALIFIED, _READ_MODEL_QUALIFIED):
        present = connection.exec_driver_sql(
            "SELECT to_regprocedure($1) IS NOT NULL", (qualified,)
        ).first()
        if not present or not present[0]:
            raise RuntimeError(
                f"087_001: the live definer {qualified} is missing; "
                "the online migration refuses to install the producer "
                "surface over an absent trusted writer"
            )


def _secure_human_writer() -> None:
    """Re-assert the exact 040_001 human writer grant surface."""

    op.execute(f"REVOKE ALL ON FUNCTION {_HUMAN_QUALIFIED} FROM PUBLIC")
    op.execute(
        f"GRANT EXECUTE ON FUNCTION {_HUMAN_QUALIFIED} "
        "TO slaif_editor_runtime, slaif_control"
    )


def upgrade() -> None:
    _assert_live_state()
    # The column on the ordinary product table (nullable, no default,
    # no constraint): historical and newly created rows keep the
    # unknown origin, and only the two bounded writers below ever
    # touch it.
    op.execute(f"ALTER TABLE {_TABLE} ADD COLUMN {_COLUMN} uuid")
    # The live Agent field update definer re-emitted with the trusted
    # operation stamp at the decisive seam; every existing validation,
    # lock and the exact grant surface are preserved.
    op.execute(_agent_update_block())
    _M085._secure_writer()
    # The live human Editor field writer re-emitted with the target-
    # alias repair and the clear; the original 15-column return and
    # the exact grant surface are preserved.
    op.execute(_human_update_block())
    _secure_human_writer()
    # The deployed 082 pointer read model re-emitted with the
    # fields-family internal-key exclusion; every other family block
    # and all 082 pointer/authorization semantics are preserved.
    op.execute(_read_model_sql())


def downgrade() -> None:
    # Unconditional ratchet: the physical revision (the column on the
    # ordinary product table) is not rollback-able on any supported
    # path - including a quiesced, unstamped database - so the direct
    # one-step downgrade to 086_001 refuses before any effect.  No
    # canonical, pending, audit, idempotency, snapshot, retention,
    # writer or readiness state is touched on either path.
    op.execute(
        """
        DO $guard$
        BEGIN
            RAISE EXCEPTION
                'FIELD_REVISION_PRODUCER_DOWNGRADE_UNSUPPORTED'
                USING ERRCODE = 'P0001';
        END $guard$;
        """
    )
