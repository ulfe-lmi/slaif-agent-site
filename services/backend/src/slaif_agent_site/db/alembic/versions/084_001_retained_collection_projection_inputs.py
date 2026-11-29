# ruff: noqa: E501
"""Retain the recorded collection projection inputs in the immutable
review.

The 083/16 increment recorded one exact
``collection-view-field-input/v1`` row per successful Agent
collection-view creation with an explicit projection (the 048 create
definer, in the same transaction as the COW view write and the 078
trusted completion).  Those facts live in
``audit.collection_view_field_input`` bound to the workspace - and
they already survive COW cleanup (acceptance or discard settles the
pending rows, never the audit evidence).  What a COW workspace's
pending rows cannot preserve is the REVIEW association of those
facts: which exact immutable review reviewed the operation that
captured them.  This migration binds the 083_001 facts of the
reviewed operations to the immutable review created by the actual
freeze worker, so the per-operation input images of a reviewed
session stay recoverable through that review.

Two functions and one table, nothing else (the 081_001 retained
heading facts pattern, applied to the 083_001 capture family):

1. ``control.collection_projection_review_retention`` - at most one
   row per review snapshot, owner-only (no PUBLIC, no role grants;
   the two definers below run as the owner).  The row binds the
   retained facts to the EXACT immutable review identity:

   - the snapshot id (primary key, referencing
     ``control.review_snapshot``), plus the snapshot's own digest
     and the site/workspace the snapshot names;
   - the reviewed-operations companion's ``manifest_digest``
     (``control.review_operation_manifest`` for the same snapshot),
     so the retained set is bound to the exact reviewed operation
     set as well as the exact frozen content;
   - ``schema_version`` ``retained-collection-projection-inputs/v1``,
     the ordered ``facts`` JSON array, its count, its exact
     canonical UTF-8 byte count and its SHA-256 ``facts_digest``
     over the 070 canonical serialization - an explicit version
     and digest for deterministic exact read and replay.

   The snapshot digest is over the frozen content only; the
   retained facts are review evidence attached to the immutable
   review, never an input to the existing accept approval
   (snapshot id + domain digest + manifest digest), which is
   preserved byte-for-byte.

2. ``control.slaif_review_retain_collection_projection_inputs(uuid,
   uuid)`` - owner-only SECURITY DEFINER, EXECUTE for
   ``slaif_review_worker`` only, called by the freeze worker INSIDE
   the one locked freeze transaction, after the snapshot +
   companion + REVIEW transition (and the 081 heading capture) and
   before the job's SUCCEEDED terminal, so the capture is atomic
   with the review it describes: any refusal below rolls back the
   snapshot row, the companion row, the pointer and the job state
   together (no partial freeze or review state, the workspace stays
   FREEZING, the earlier committed mutation facts are untouched).

   The capture selects the ACTUAL 083_001 fact rows of the exact
   reviewed operation set - the exact companion's stored
   ``operation_ids`` - WITHOUT any site/workspace pre-filter: a
   fact row whose operation is a member of the reviewed set but
   whose own site or workspace diverges from the reviewed binding
   is a known inconsistent candidate and is REFUSED
   (``COLLECTION_PROJECTION_RETENTION_BINDING_MISMATCH``), never
   silently omitted or filtered away.  Every selected fact must
   additionally carry the trusted binding of its operation, using
   BOTH trusted sources: the ACTUAL completed 078 journal row
   (``audit.mutation_completion`` for that operation - family
   ``agent``, the reviewed site and workspace, resource type
   ``collection_view``, resource the created view, disposition
   ``completed``) AND the manifest companion's completion identity
   of that exact operation agreeing with the journal
   field-for-field (operation, family, principal type
   ``capability``, principal the journal's ``capability_id``,
   resource type, created view).  A selected fact that fails
   either side of the cross-check is a known inconsistent state
   and is refused before any write.  The retained record
   preserves the fields, their order, definition versions and
   localized values exactly as captured (``projection_fields``
   is stored verbatim), plus the exact operation identity and the
   matched identity's principal (the 083_001 fact row stores no
   principal column; the journal cross-checked identity is the
   trusted source, re-checked at read time).  A reviewed
   operation with NO fact row is uncovered or historical (a
   field PATCH, a projection without a ``fields`` key, a pre-083
   operation) - it is neither retained nor claimed as reviewed, so
   its absence never implies that no field was used; a covered
   operation whose explicit projection was empty IS retained with
   its exact empty ``projection_fields`` array.

   Ordering is deterministic WITHOUT a causal claim: at most one
   fact per operation (the fact table's primary key), so the
   native UUID order of ``operation_id`` fully determines the
   array order - stable and locale-independent, but explicitly
   not a statement about when unrelated operations were made.

   Budgets are checked BEFORE measurement, materialization or
   aggregation:

   - at most 256 retained records per review: the EXACT
     candidate rows selected by the exact reviewed operation set
     (the companion's stored ``operation_ids``) are counted
     before anything else - including any divergent
     site/workspace candidates, which the binding check refuses -
     so operations the reviewed set excludes (historical or
     otherwise) never consume this feature's retention budget;
   - each selected record's stored ``projection_fields`` carries
     the accepted 083_001 source limits re-asserted on the
     trusted path (at most 16 members, at most 8192 octets, the
     exact per-member shape; the 083_001 table constraint and
     deferred check already bound the source);
   - the EXACT canonical UTF-8 byte size of the selected record
     array enforced as the first byte gate, in its own statement,
     BEFORE the aggregation is even computed: the selected record
     shape is written ONCE as the migration-local
     ``_RECORD_PROJECTION_SQL`` constant and consumed by TWO
     separate statements - first the exact byte total (the 070
     canonical array encoding is exactly the two brackets, one
     comma between every pair of adjacent records, and each
     record's own canonical serialization, the recursive
     serializer rendering a value identically at any depth: the
     exact pre-assembly encoded size, no estimate), refused when
     it alone exceeds the envelope ceiling, and only then the
     aggregation of the SAME projection (one record shape, so the
     two measures cannot drift); an over-ceiling set is refused
     before the array is ever built; an in-budget set is never
     refused by the measurement; and the definitive
     post-assembly measurement must equal that pre-assembly
     total exactly (a broken measurement invariant refuses
     under the same stable code);
   - the whole retained envelope - the ordered facts array - at
     most 1048576 exact canonical UTF-8 bytes (070 canonical
     serialization), the separate budget on the full envelope,
     with the same cheap conservative lower-bound pre-check the
     079 and 081 companions use, and the definitive exact
     post-assembly measurement retained as the final invariant.

   A budget violation is a stable terminal refusal
   (``COLLECTION_PROJECTION_RETENTION_OVER_BUDGET``) that rolls
   back the entire freeze transaction.

3. ``control.slaif_review_collection_projection_inputs_read(uuid,
   uuid, uuid, uuid)`` - owner-only SECURITY DEFINER, STABLE,
   EXECUTE for ``slaif_control`` only (the existing authorized
   review boundary; the Control process calls it behind the same
   human membership gate as the 071 review read model and the 081
   heading effects read).  Current human membership (or platform
   administration) is re-checked, and the resolved snapshot row's
   OWN site and workspace are bound to the authorized site and
   workspace.  The third argument names the exact retained
   snapshot: absent (NULL), the CURRENT review follows the
   trusted pointer (``control.workspace.review_snapshot_id``);
   present, the retained lookup binds the EXACT requested
   snapshot, whose site/workspace association is checked against
   the snapshot row itself.  The served row is additionally bound
   to its exact companion (manifest digest, site, workspace) and
   every served record is re-checked at read time against the
   companion's completion identities (operation, family,
   principal, resource type ``collection_view`` and created
   view), so the served set is exactly the retained
   reviewed-operation subset.  A pre-feature snapshot (frozen
   before this revision, no retention row) is represented as
   ``status: unavailable`` with the reason
   ``pre_feature_snapshot``; a genuinely captured empty set (a
   review with no captured operations) is ``status: captured``
   with an empty facts array; a captured operation whose explicit
   projection was empty is a served record whose
   ``projection_fields`` is the exact empty array - the three
   cases are distinguished in the response, and only gate
   failures (not a member, wrong site, unknown id, no review)
   take the existing uniform 404 behavior.  The document is
   narrow (binding + digest + the retained facts) and is never
   echoed into error responses; the worker and this read are the
   only exposure of the owner-restricted table.

The new ``control`` table receives no grants at all: the worker
inserts through its one definer and the human review read goes
through its own; no other role gains any access to the retained
facts.

Downgrade is a SAFE CONDITIONAL rollback (the 083_001 contract,
not an unconditional ratchet): retained rows reference snapshot
rows and re-derive from 083_001 facts, so a downgrade that would
remove the retention surface while rows exist is refused before
any effect - under an ACCESS EXCLUSIVE retention-table lock held
across the emptiness test and the drop, so a concurrent
insertion cannot land between them - with the stable
``COLLECTION_PROJECTION_RETENTION_DOWNGRADE_UNSUPPORTED`` (P0001)
code.  Only an EMPTY retention table rolls back, dropping
exactly the read definer, the capture definer and the table; no
canonical, pending, audit, snapshot or heading retention state
is touched on either path.  The bootstrap operator path carries
the matching conditional preflight (the operator stays behind
the existing 081 retained heading facts guard on any hardened
deployment), and this migration's own downgrade body is the
conditional line of defense for direct migration invocations.
This revision adds no new grant surface beyond the two narrow
definers and no foundation change.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "084_001"
down_revision: str | Sequence[str] | None = "083_001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Finite work budgets (historical literals of this migration; the
# freeze worker and the tests mirror the exact values).  The
# per-record limits are the accepted 083_001 source limits for
# projection_fields (the table constraint and deferred check of
# that revision); the record and envelope limits bound the
# retained set and its full array.
_MAX_RETAINED_RECORDS = 256
_MAX_PROJECTION_FIELDS_MEMBERS = 16
_MAX_PROJECTION_FIELDS_OCTETS = 8192
_MAX_RETAINED_FACTS_BYTES = 1048576
_HEX64_RE = "^[0-9a-f]{64}$"
# Plain string on purpose: a brace quantifier written directly inside
# the capture f-string would be consumed by Python format-field
# interpolation before the SQL is rendered, so every regex used in
# rendered SQL lives in a constant that the f-string interpolates.
_UUID_RE = (
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)

_RETENTION_TABLE = "control.collection_projection_review_retention"
_CAPTURE_FUNCTION = (
    "control.slaif_review_retain_collection_projection_inputs(uuid, uuid)"
)
_READ_FUNCTION = (
    "control.slaif_review_collection_projection_inputs_read(uuid, uuid, uuid, uuid)"
)
# The retained record shape, written EXACTLY ONCE and consumed by
# BOTH capture statements: first the exact pre-aggregation byte
# measurement, then (only after it has passed) the aggregation.
# Keeping the shape in one migration-local constant interpolated
# into both statements is what keeps the two measures from
# drifting apart (no temporary table, no new grant, no runtime
# API).  It is raw PL/pgSQL text whose identifiers resolve in the
# definer's scope; it interpolates into the capture body below as
# a subquery producing exactly these two columns.
#
# SELECTION: the rows are chosen by the exact reviewed operation
# set alone (``operation_id = ANY(man_ops)``) - deliberately NO
# site/workspace pre-filter.  A fact row whose operation is
# reviewed but whose own site/workspace diverges from the
# reviewed binding is still SELECTED here and is then identified
# as a known inconsistent candidate by the binding check, which
# refuses the whole capture; it is never silently omitted or
# filtered away by a site/workspace predicate.  The record's
# principal comes from the matched completion identity (the
# 083_001 fact row stores no principal column); the binding check
# that runs before any measurement guarantees the identity is
# cross-checked against the actual completed 078 journal row, so
# the value stored here is the journal-verified principal.
_RECORD_PROJECTION_SQL = """
    SELECT jsonb_build_object(
        'operation_id', f.operation_id::text,
        'family', 'agent',
        'principal_type', 'capability',
        'principal_id',
            (SELECT ci.value->>'principal_id'
               FROM jsonb_array_elements(man_identities) AS ci(value)
              WHERE (SELECT count(*)
                      FROM jsonb_object_keys(ci.value)) = 9
                AND ci.value->>'operation_id'
                    = f.operation_id::text
                AND ci.value->>'family' = 'agent'
                AND ci.value->>'principal_type' = 'capability'
                AND ci.value->>'resource_type' = 'collection_view'
                AND ci.value->>'resource_id'
                    = f.view_id::text
              LIMIT 1),
        'type_id', f.type_id::text,
        'view_id', f.view_id::text,
        'projection_fields', f.projection_fields
    ) AS rec,
       f.operation_id
    FROM audit.collection_view_field_input AS f
    WHERE f.operation_id = ANY(man_ops)
"""

_ROLES_WITHOUT_RETENTION_ACCESS = (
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

_RETENTION_TABLE_SQL = f"""
        CREATE TABLE {_RETENTION_TABLE} (
            snapshot_id uuid PRIMARY KEY
                REFERENCES control.review_snapshot(id),
            site_id uuid NOT NULL,
            workspace_id uuid NOT NULL,
            schema_version text NOT NULL
                DEFAULT 'retained-collection-projection-inputs/v1',
            snapshot_digest text NOT NULL,
            operation_manifest_digest text NOT NULL,
            facts jsonb NOT NULL,
            fact_count integer NOT NULL,
            facts_bytes integer NOT NULL,
            facts_digest text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT collection_projection_review_retention_schema_version CHECK (
                schema_version = 'retained-collection-projection-inputs/v1'
            ),
            CONSTRAINT collection_projection_review_retention_digest_shape CHECK (
                snapshot_digest ~ '{_HEX64_RE}'
                AND operation_manifest_digest ~ '{_HEX64_RE}'
                AND facts_digest ~ '{_HEX64_RE}'
            ),
            CONSTRAINT collection_projection_review_retention_facts_array CHECK (
                jsonb_typeof(facts) = 'array'
            ),
            CONSTRAINT collection_projection_review_retention_count_shape CHECK (
                fact_count >= 0 AND fact_count = jsonb_array_length(facts)
            ),
            CONSTRAINT collection_projection_review_retention_bytes_shape CHECK (
                facts_bytes >= 0
                AND facts_bytes <= {_MAX_RETAINED_FACTS_BYTES}
            )
        )
"""

_CAPTURE_SQL = f"""
        CREATE FUNCTION control.slaif_review_retain_collection_projection_inputs(
            p_workspace_id uuid, p_site_id uuid
        ) RETURNS text LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog AS $fn$
        DECLARE
            v_snapshot_id uuid;
            snap_id uuid;
            snap_digest text;
            snap_site uuid;
            snap_workspace uuid;
            snap_status text;
            man_snapshot_digest text;
            man_digest text;
            man_site uuid;
            man_workspace uuid;
            man_ops uuid[];
            man_identities jsonb;
            n bigint;
            facts jsonb;
            facts_bytes bigint;
        BEGIN
            IF p_workspace_id IS NULL OR p_site_id IS NULL
            THEN RAISE EXCEPTION 'COLLECTION_PROJECTION_RETENTION_INPUT'
                USING ERRCODE = 'P0001';
            END IF;
            -- Trusted pointer: the snapshot this freeze transaction
            -- just completed (never caller-selected).
            SELECT control.workspace.review_snapshot_id
              INTO v_snapshot_id
            FROM control.workspace WHERE id = p_workspace_id;
            IF NOT FOUND OR v_snapshot_id IS NULL THEN
                RAISE EXCEPTION
                    'COLLECTION_PROJECTION_RETENTION_NOT_READY'
                    USING ERRCODE = 'P0001';
            END IF;
            SELECT id, digest, site_id, workspace_id, status
              INTO snap_id, snap_digest, snap_site, snap_workspace,
                   snap_status
            FROM control.review_snapshot WHERE id = v_snapshot_id;
            IF NOT FOUND
               OR snap_status IS DISTINCT FROM 'COMPLETE'
               OR snap_site IS DISTINCT FROM p_site_id
               OR snap_workspace IS DISTINCT FROM p_workspace_id
            THEN RAISE EXCEPTION 'COLLECTION_PROJECTION_RETENTION_BINDING'
                USING ERRCODE = 'P0001';
            END IF;
            -- The companion of that exact snapshot: re-resolved
            -- from the stored row with a column-qualified predicate
            -- against the v_snapshot_id variable (never a same-name
            -- column), binding the exact reviewed operation set.
            SELECT snapshot_digest, manifest_digest, site_id,
                   workspace_id, operation_ids, completion_identities
              INTO man_snapshot_digest, man_digest, man_site,
                   man_workspace, man_ops, man_identities
            FROM control.review_operation_manifest
            WHERE control.review_operation_manifest.snapshot_id
                  = v_snapshot_id;
            IF NOT FOUND
               OR man_snapshot_digest IS DISTINCT FROM snap_digest
               OR man_site IS DISTINCT FROM p_site_id
               OR man_workspace IS DISTINCT FROM p_workspace_id
            THEN RAISE EXCEPTION 'COLLECTION_PROJECTION_RETENTION_BINDING'
                USING ERRCODE = 'P0001';
            END IF;
            -- Exact candidate budget BEFORE measurement,
            -- materialization or aggregation: the bound covers the
            -- EXACT candidate rows selected by the exact reviewed
            -- operation set - every fact row whose operation is a
            -- member of the reviewed set, INCLUDING any divergent
            -- site/workspace candidates that the binding check
            -- below refuses.  Operations the reviewed set excludes
            -- (historical or otherwise) never consume this
            -- feature's retention budget.
            SELECT count(*) INTO n
            FROM audit.collection_view_field_input AS f
            WHERE f.operation_id = ANY(man_ops);
            IF n > {_MAX_RETAINED_RECORDS} THEN
                RAISE EXCEPTION
                    'COLLECTION_PROJECTION_RETENTION_OVER_BUDGET'
                    USING ERRCODE = 'P0001';
            END IF;
            -- Trusted binding of the RETAINED set: the capture
            -- selects from the ACTUAL reviewed operation set (the
            -- exact companion's stored operation_ids) WITHOUT any
            -- site/workspace pre-filter, and every selected fact
            -- must carry the trusted binding of its operation,
            -- cross-checked against BOTH trusted sources: its own
            -- site/workspace equal to the reviewed binding, the
            -- ACTUAL completed 078 journal row (audit
            -- mutation_completion: family agent, the reviewed site
            -- and workspace, resource type collection_view,
            -- resource the created view, disposition completed)
            -- AND the manifest companion's completion identity of
            -- that exact operation agreeing with the journal
            -- field-for-field (operation, family, principal type
            -- capability, principal the journal's capability_id,
            -- resource type, created view).  A selected fact that
            -- fails either side of the cross-check - including a
            -- site/workspace divergence, which is identified here
            -- instead of being filtered away - is a known
            -- inconsistent candidate: refuse before any write.
            -- Facts whose operation is outside the reviewed set
            -- are not retained and are not claimed as reviewed; a
            -- reviewed operation with no fact row is uncovered or
            -- historical, not a candidate at all.
            SELECT count(*) INTO n
            FROM audit.collection_view_field_input AS f
            WHERE f.operation_id = ANY(man_ops)
              AND NOT (
                  f.site_id = p_site_id
                  AND f.workspace_id = p_workspace_id
                  AND EXISTS (
                      SELECT 1
                      FROM audit.mutation_completion AS j
                      WHERE j.operation_id = f.operation_id
                        AND j.family = 'agent'
                        AND j.site_id = p_site_id
                        AND j.workspace_id = p_workspace_id
                        AND j.resource_type = 'collection_view'
                        AND j.resource_id = f.view_id
                        AND j.disposition = 'completed'
                        AND EXISTS (
                            SELECT 1
                            FROM jsonb_array_elements(man_identities)
                                 AS ci(value)
                            WHERE (SELECT count(*)
                                    FROM jsonb_object_keys(ci.value)) = 9
                              AND ci.value->>'operation_id'
                                  = f.operation_id::text
                              AND ci.value->>'family' = 'agent'
                              AND ci.value->>'principal_type' = 'capability'
                              AND ci.value->>'principal_id'
                                  = j.capability_id::text
                              AND ci.value->>'resource_type'
                                  = 'collection_view'
                              AND ci.value->>'resource_id'
                                  = f.view_id::text
                        )
                  )
              );
            IF n <> 0 THEN
                RAISE EXCEPTION
                    'COLLECTION_PROJECTION_RETENTION_BINDING_MISMATCH'
                    USING ERRCODE = 'P0001';
            END IF;
            -- Per-record shape and byte limits re-asserted on the
            -- trusted path for exactly the selected records that
            -- will be stored: the accepted 083_001 source limits
            -- for projection_fields (16 members, 8192 octets) and
            -- the exact per-member shape (the 083_001 table
            -- constraint and deferred check already bound every
            -- source row); an out-of-shape selected row is
            -- refused, never stored.
            IF EXISTS (
                SELECT 1 FROM audit.collection_view_field_input AS f
                WHERE f.operation_id = ANY(man_ops)
                  AND (
                      jsonb_typeof(f.projection_fields) <> 'array'
                      OR jsonb_array_length(f.projection_fields)
                          > {_MAX_PROJECTION_FIELDS_MEMBERS}
                      OR octet_length(f.projection_fields::text)
                          > {_MAX_PROJECTION_FIELDS_OCTETS}
                      OR EXISTS (
                          SELECT 1
                          FROM jsonb_array_elements(f.projection_fields)
                               AS e(value)
                          WHERE jsonb_typeof(e.value) <> 'object'
                             OR NOT (
                                 e.value ?& ARRAY['field_id','field_key',
                                                  'definition_version',
                                                  'localized']::text[]
                             )
                             OR e.value->>'field_id'
                                !~ '{_UUID_RE}'
                             OR length(e.value->>'field_key')
                                NOT BETWEEN 1 AND 63
                             OR e.value->>'definition_version'
                                !~ '^(0|[1-9][0-9]*)$'
                             OR jsonb_typeof(e.value->'localized')
                                <> 'boolean'
                      )
                      OR EXISTS (
                          SELECT 1
                          FROM jsonb_array_elements(f.projection_fields)
                               AS e(value)
                          GROUP BY e.value->>'field_key'
                          HAVING count(*) > 1
                      )
                  )
            ) THEN
                RAISE EXCEPTION
                    'COLLECTION_PROJECTION_RETENTION_OVER_BUDGET'
                    USING ERRCODE = 'P0001';
            END IF;
            -- Exact pre-aggregation byte total over the SHARED
            -- selected-record projection: the record shape is the
            -- migration-local _RECORD_PROJECTION_SQL constant,
            -- written ONCE and consumed by BOTH statements below,
            -- so the two measures cannot drift (no temporary
            -- table, no new grant, no runtime API).  The total is
            -- the exact pre-assembly encoded size: the 070
            -- canonical array encoding is exactly the two
            -- brackets, one comma between every pair of adjacent
            -- records, and each record's own canonical
            -- serialization (the recursive serializer renders a
            -- value identically at any depth), summed per record
            -- and plus the delimiters - no estimate, and no loose
            -- bound that could reject an in-budget set.  The total
            -- is measured and refused in its OWN statement BEFORE
            -- the aggregation below is computed at all, so an
            -- over-ceiling set is refused before the array is ever
            -- built.  The deterministic ordering without a causal
            -- claim: at most one fact per operation (the fact
            -- table's primary key), so the native UUID order of
            -- operation_id fully determines the array order.
            SELECT coalesce(sum(octet_length(convert_to(
                       control.slaif_canonical_jsonb_text(rows.rec),
                       'UTF8'))), 0)
                   + 2 + GREATEST(coalesce(count(*), 0) - 1, 0)
              INTO n
            FROM ({_RECORD_PROJECTION_SQL})
                 AS rows(rec, operation_id);
            IF n > {_MAX_RETAINED_FACTS_BYTES} THEN
                RAISE EXCEPTION
                    'COLLECTION_PROJECTION_RETENTION_OVER_BUDGET'
                    USING ERRCODE = 'P0001';
            END IF;
            -- The aggregation runs ONLY after the exact total has
            -- passed, over the SAME shared projection (the
            -- identical record shape and ordering input).
            SELECT coalesce(
                jsonb_agg(rows.rec ORDER BY rows.operation_id),
                '[]'::jsonb
            ) INTO facts
            FROM ({_RECORD_PROJECTION_SQL})
                 AS rows(rec, operation_id);
            -- Cheap conservative canonical-byte LOWER BOUND before
            -- the expensive serialization (the 079 and 081
            -- companion pattern): native jsonb text minus the
            -- separator space after each structural ':' and ',';
            -- literal replacement, so identical patterns inside
            -- string values only make the bound tighter.  The
            -- exact 070 canonical check below measures the actual
            -- canonical encoding (070 ASCII-escapes Unicode) and
            -- can never be shorter than this bound, so an
            -- in-budget set can never be refused here.
            IF octet_length(convert_to(
                   replace(replace(facts::text, ': ', ':'), ', ', ','),
                   'UTF8')) > {_MAX_RETAINED_FACTS_BYTES}
            THEN
                RAISE EXCEPTION
                    'COLLECTION_PROJECTION_RETENTION_OVER_BUDGET'
                    USING ERRCODE = 'P0001';
            END IF;
            facts_bytes := length(convert_to(
                control.slaif_canonical_jsonb_text(facts), 'UTF8'));
            -- Post-assembly EXACT equality: the assembled array's
            -- canonical size must equal the shared pre-assembly
            -- total (same record set, same 070 canonical
            -- contract).  A divergence is a broken measurement
            -- invariant, refused under the same stable budget code
            -- (one terminal refusal, whole transaction rolled
            -- back).
            IF facts_bytes <> n THEN
                RAISE EXCEPTION
                    'COLLECTION_PROJECTION_RETENTION_OVER_BUDGET'
                    USING ERRCODE = 'P0001';
            END IF;
            IF facts_bytes > {_MAX_RETAINED_FACTS_BYTES} THEN
                RAISE EXCEPTION
                    'COLLECTION_PROJECTION_RETENTION_OVER_BUDGET'
                    USING ERRCODE = 'P0001';
            END IF;
            INSERT INTO {_RETENTION_TABLE} (
                snapshot_id, site_id, workspace_id,
                snapshot_digest, operation_manifest_digest, facts,
                fact_count, facts_bytes, facts_digest
            ) VALUES (
                v_snapshot_id, p_site_id, p_workspace_id,
                snap_digest, man_digest, facts,
                jsonb_array_length(facts), facts_bytes,
                encode(sha256(convert_to(
                    control.slaif_canonical_jsonb_text(facts), 'UTF8'
                )), 'hex')
            );
            RETURN encode(sha256(convert_to(
                control.slaif_canonical_jsonb_text(facts), 'UTF8'
            )), 'hex');
        END;
        $fn$
"""

_READ_SQL = """
        CREATE FUNCTION control.slaif_review_collection_projection_inputs_read(
            p_workspace_id uuid, p_site_id uuid, p_snapshot_id uuid,
            p_user_account_id uuid
        ) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER STABLE
        SET search_path = pg_catalog AS $fn$
        DECLARE
            ws_site uuid;
            v_snapshot_id uuid;
            snap control.review_snapshot%ROWTYPE;
            man_snapshot_digest text;
            man_digest text;
            man_site uuid;
            man_workspace uuid;
            man_identities jsonb;
            row control.collection_projection_review_retention%ROWTYPE;
            canonical_text text;
            stored_bytes bigint;
            stored_digest text;
            n bigint;
        BEGIN
            -- The existing authorized review boundary: the same
            -- uniform gate class as the 071 review read model and
            -- the 081 heading effects read, so the HTTP layer maps
            -- every gate failure to the same uniform 404 (no
            -- oracle distinguishes "not a member", "unknown id",
            -- "wrong site" and "no review").
            IF p_workspace_id IS NULL OR p_site_id IS NULL
               OR p_user_account_id IS NULL
               OR NOT EXISTS (
                   SELECT 1 FROM control.site WHERE id = p_site_id
               ) THEN
                RAISE EXCEPTION 'REVIEW_READ_UNAVAILABLE'
                    USING ERRCODE = 'P0002';
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM control.platform_administrator
                WHERE user_account_id = p_user_account_id
            ) AND NOT EXISTS (
                SELECT 1 FROM control.slaif_effective_human_membership(
                    p_user_account_id, p_site_id
                )
            ) THEN
                RAISE EXCEPTION 'REVIEW_READ_UNAVAILABLE'
                    USING ERRCODE = 'P0002';
            END IF;
            SELECT site_id INTO ws_site
            FROM control.workspace WHERE id = p_workspace_id;
            IF NOT FOUND OR ws_site IS DISTINCT FROM p_site_id THEN
                RAISE EXCEPTION 'REVIEW_READ_UNAVAILABLE'
                    USING ERRCODE = 'P0002';
            END IF;
            -- Absent named snapshot: the CURRENT review follows the
            -- trusted pointer.  Present: the retained lookup binds
            -- the EXACT requested snapshot, independent of the
            -- pointer.
            IF p_snapshot_id IS NULL THEN
                SELECT control.workspace.review_snapshot_id
                  INTO v_snapshot_id
                FROM control.workspace WHERE id = p_workspace_id;
                IF NOT FOUND OR v_snapshot_id IS NULL THEN
                    RAISE EXCEPTION 'REVIEW_READ_UNAVAILABLE'
                        USING ERRCODE = 'P0002';
                END IF;
            ELSE
                v_snapshot_id := p_snapshot_id;
            END IF;
            SELECT * INTO snap FROM control.review_snapshot
            WHERE id = v_snapshot_id;
            IF NOT FOUND
               OR snap.status IS DISTINCT FROM 'COMPLETE'
               OR snap.site_id IS DISTINCT FROM p_site_id
               OR snap.workspace_id IS DISTINCT FROM p_workspace_id
            THEN
                RAISE EXCEPTION 'REVIEW_READ_UNAVAILABLE'
                    USING ERRCODE = 'P0002';
            END IF;
            SELECT * INTO row FROM control.collection_projection_review_retention
            WHERE control.collection_projection_review_retention.snapshot_id
                  = v_snapshot_id;
            IF NOT FOUND THEN
                -- A snapshot frozen before this revision has no
                -- retention row: its missing evidence is
                -- unavailable (distinct from a captured empty set
                -- and from a captured operation whose explicit
                -- projection was empty).
                RETURN jsonb_build_object(
                    'status', 'unavailable',
                    'reason', 'pre_feature_snapshot',
                    'schema_version',
                        'retained-collection-projection-inputs/v1',
                    'snapshot_id', v_snapshot_id::text,
                    'snapshot_digest', snap.digest
                );
            END IF;
            -- Defensive binding integrity: a row whose binding
            -- diverges from the resolved snapshot is never served.
            IF row.site_id IS DISTINCT FROM p_site_id
               OR row.workspace_id IS DISTINCT FROM p_workspace_id
               OR row.snapshot_digest IS DISTINCT FROM snap.digest
            THEN
                RAISE EXCEPTION 'REVIEW_READ_UNAVAILABLE'
                    USING ERRCODE = 'P0002';
            END IF;
            -- Exact read-back validation: the stored count, byte
            -- count and digest are re-derived ONCE from the
            -- bounded stored facts array (the 070 canonical
            -- serialization, the same contract the capture
            -- enforced) and compared to the stored values.  A
            -- divergence is a broken invariant of the immutable
            -- review evidence: a uniform refusal, never served.
            canonical_text := control.slaif_canonical_jsonb_text(
                row.facts);
            stored_bytes := length(convert_to(canonical_text, 'UTF8'));
            stored_digest := encode(sha256(convert_to(
                canonical_text, 'UTF8')), 'hex');
            IF stored_bytes <> row.facts_bytes
               OR stored_digest IS DISTINCT FROM row.facts_digest
               OR jsonb_array_length(row.facts) <> row.fact_count
            THEN
                RAISE EXCEPTION 'REVIEW_READ_UNAVAILABLE'
                    USING ERRCODE = 'P0002';
            END IF;
            -- The exact companion of the resolved snapshot
            -- (column-qualified predicate): the stored row must
            -- bind the same manifest digest, site and workspace,
            -- and the companion must bind the resolved snapshot's
            -- own digest.
            SELECT snapshot_digest, manifest_digest, site_id,
                   workspace_id, completion_identities
              INTO man_snapshot_digest, man_digest, man_site,
                   man_workspace, man_identities
            FROM control.review_operation_manifest
            WHERE control.review_operation_manifest.snapshot_id
                  = v_snapshot_id;
            IF NOT FOUND
               OR man_snapshot_digest IS DISTINCT FROM snap.digest
               OR man_digest IS DISTINCT FROM row.operation_manifest_digest
               OR man_site IS DISTINCT FROM p_site_id
               OR man_workspace IS DISTINCT FROM p_workspace_id
            THEN
                RAISE EXCEPTION 'REVIEW_READ_UNAVAILABLE'
                    USING ERRCODE = 'P0002';
            END IF;
            -- The served set is exactly the retained
            -- reviewed-operation subset: every stored record is
            -- re-checked at read time against the companion's
            -- completion identities (operation, family, principal
            -- and the family-specific resource binding, resource
            -- type collection_view and the created view).  A
            -- divergence from the immutable review identity is a
            -- uniform refusal, never served, and the served set
            -- never claims every prior workspace fact was
            -- reviewed.
            SELECT count(*) INTO n
            FROM jsonb_array_elements(row.facts) AS fact(value)
            WHERE NOT EXISTS (
                SELECT 1
                FROM jsonb_array_elements(man_identities)
                     AS ci(value)
                WHERE (SELECT count(*)
                        FROM jsonb_object_keys(ci.value)) = 9
                  AND ci.value->>'operation_id'
                      = fact.value->>'operation_id'
                  AND ci.value->>'family' = fact.value->>'family'
                  AND ci.value->>'principal_type'
                      = fact.value->>'principal_type'
                  AND ci.value->>'principal_id'
                      = fact.value->>'principal_id'
                  AND ci.value->>'resource_id'
                      = fact.value->>'view_id'
                  AND ci.value->>'resource_type' = 'collection_view'
            );
            IF n <> 0 THEN
                RAISE EXCEPTION 'REVIEW_READ_UNAVAILABLE'
                    USING ERRCODE = 'P0002';
            END IF;
            -- The served byte count and digest are the verified
            -- read-back values (equal to the stored ones, proven
            -- above).
            RETURN jsonb_build_object(
                'status', 'captured',
                'schema_version', row.schema_version,
                'snapshot_id', v_snapshot_id::text,
                'snapshot_digest', row.snapshot_digest,
                'operation_manifest_digest',
                    row.operation_manifest_digest,
                'fact_count', row.fact_count,
                'facts_bytes', stored_bytes,
                'facts_digest', stored_digest,
                'facts', row.facts
            );
        END;
        $fn$
"""


def upgrade() -> None:
    op.execute(_RETENTION_TABLE_SQL)
    op.execute(f"ALTER TABLE {_RETENTION_TABLE} OWNER TO slaif_owner")
    op.execute(f"REVOKE ALL ON TABLE {_RETENTION_TABLE} FROM PUBLIC")
    for role in _ROLES_WITHOUT_RETENTION_ACCESS:
        op.execute(f"REVOKE ALL ON TABLE {_RETENTION_TABLE} FROM {role}")

    op.execute(_CAPTURE_SQL)
    op.execute(f"ALTER FUNCTION {_CAPTURE_FUNCTION} OWNER TO slaif_owner")
    op.execute(f"REVOKE ALL ON FUNCTION {_CAPTURE_FUNCTION} FROM PUBLIC")
    for role in _ROLES_WITHOUT_RETENTION_ACCESS:
        op.execute(f"REVOKE ALL ON FUNCTION {_CAPTURE_FUNCTION} FROM {role}")
    op.execute(f"GRANT EXECUTE ON FUNCTION {_CAPTURE_FUNCTION} TO slaif_review_worker")

    op.execute(_READ_SQL)
    op.execute(f"ALTER FUNCTION {_READ_FUNCTION} OWNER TO slaif_owner")
    op.execute(f"REVOKE ALL ON FUNCTION {_READ_FUNCTION} FROM PUBLIC")
    for role in _ROLES_WITHOUT_RETENTION_ACCESS:
        op.execute(f"REVOKE ALL ON FUNCTION {_READ_FUNCTION} FROM {role}")
    op.execute(f"GRANT EXECUTE ON FUNCTION {_READ_FUNCTION} TO slaif_control")


def downgrade() -> None:
    # Safe conditional rollback: retained rows are preserved
    # (refusal before any effect when the table holds rows, under
    # an ACCESS EXCLUSIVE retention-table lock held across the
    # emptiness test and the drop); only an empty table rolls
    # back, dropping exactly the read definer, the capture
    # definer and the table.  No canonical, pending, audit,
    # snapshot or heading retention state is touched on either
    # path.
    op.execute(
        """
        DO $guard$
        BEGIN
            -- Serialize against a concurrent retention insertion
            -- so a row cannot land between the emptiness test and
            -- the table drop; the lock is held until the
            -- downgrade transaction ends and covers the drop
            -- below.
            LOCK TABLE control.collection_projection_review_retention
                IN ACCESS EXCLUSIVE MODE;
            IF EXISTS (
                SELECT 1 FROM control.collection_projection_review_retention
            ) THEN
                RAISE EXCEPTION
                    'COLLECTION_PROJECTION_RETENTION_DOWNGRADE_UNSUPPORTED'
                    USING ERRCODE = 'P0001';
            END IF;
        END $guard$;
        """
    )
    op.execute(f"DROP FUNCTION {_READ_FUNCTION}")
    op.execute(f"DROP FUNCTION {_CAPTURE_FUNCTION}")
    op.execute(f"DROP TABLE {_RETENTION_TABLE}")
