# 083-18-a — record Agent field-definition PATCH row effects

## Identity and verified state

Objective 083, increment 083/18, round `083-18-a`, `CREATE_NEW_PR`.
Use a fresh isolated checkout at
`/home/janezp/codex-work/slaif-agent-site-083-18-a` on
`oap/083-18-a-field-definition-row-effects`, based on verified GitHub
`main` `1b0140c3cf7c43919dc78ef5386e5dae0672a486`. There is no
existing increment branch or PR. Open one draft PR against `main`.
Apply the 2026-11-26 operating rhythm.

083/16 records the exact effective field input consumed by Agent
collection projection validation. 083/17 retains those observed
inputs in the exact immutable review. Equal definition counters can
arise independently in different workspaces. The next bounded D5
requirement is a producer-side fact about one actual field write.
083/13 supplies the bounded same-statement row-effect precedent.

## Observable contract

1. On the existing Agent HTTP
   `PATCH /api/agent/v1/content-model/types/{type_id}/fields/{field_id}`,
   record exactly one bounded `field-definition-patch-row-effect/v1`
   fact per completed field update. Capture the exact preceding
   effective field row's `localized` boolean and definition counter
   in the decisive update statement and the actual resulting values
   returned by the write. Bind field identity to the row subject to
   that update. Preserve the pair when a legitimate label-only update
   advances the counter without changing `localized`. Do not derive
   either value from request input, an earlier validation read, later
   state, an existing projection-input fact, or a canonical lookup.
   The pair represents that write's effective row transition, with no
   claim about the foundation conflict baseline or origin of the
   preceding or subsequently observed row.
2. Use the actual existing `content.slaif_agent_field_definition_update`
   definer (047 body, reinstalled by 048; verify the live definition).
   Preserve the existing return signature, field/type identity, allowed
   writes, workspace and model locks, authorization and quota, version
   precondition, parent-type version bump, completion and idempotency,
   and HTTP response and errors. Keep the two writes and a bounded fact
   atomic. Capture only the field's boolean and counter pair, and the
   binding metadata needed to prove its exact operation and field.
   One forward Alembic migration and strictly related reconciliation
   and bootstrap guards are in scope. Leave historical migrations intact.
3. Use product-owned append-only storage with one fact per server
   operation and bounded typed values. Bind it in the same semantic
   transaction to the real Agent reservation and resolved capability,
   site, workspace, type and field. Require at commit a genuine 078
   completed Agent operation for `resource_type=field_definition`
   and the same field ID, with matching principal and placement.
   Preserve exactly the existing writer definer grant. Any private
   recorder/verifier and the table are owner-only. Runtime and other
   service principals get no direct storage, recorder, verifier or
   additional content authority. Keep startup privilege reconciliation
   fail-closed. No caller supplies the fact, workspace or operation ID.
4. Prove the normal product path with real Agent HTTP and native
   PostgreSQL. In two workspaces patch the same field from a shared
   starting definition counter to equal resulting counters with opposite
   actual `localized` values and distinct operations. Show exactly bound
   facts and 078 completions, unchanged canonical/sibling state, and the
   preserved parent counter and wire result. Reuse the current projection
   fixture where helpful. Also prove a label-only update and its true
   before/after boolean and version, exact idempotent replay without a
   duplicated fact or version bump, and a stale/rejected write leaving
   no fact. Exercise a late private fact/completion-binding failure in a
   focused disposable fixture through the real mutation path and verify
   no durable field or parent write, fact, completion, or reservation
   from the failure. Prove denied direct entry/storage for the runtime
   and preserve unrelated principal denials.
5. A downgrade must refuse before history or live/pending workspace
   state can be affected if any of these facts exist. Follow the existing
   safe maintenance-state and transactional-lock precedent for an
   empty-fact downgrade. Verify allowed empty state and restoration of
   the exact prior writer with preserved existing grants, plus refusal
   with real recorded evidence. Match the direct migration and operator
   bootstrap paths. Preserve existing snapshot and retention semantics.

## Scope and verification

This is write-time evidence for one Agent PATCH only. No new public API
or schema, snapshot format, review read/write or UI, Editor field PATCH,
create/delete/model-wide changes, other audit facts, additional producer
families, stable causal link from another operation, presumed canonical
origin, first-touch baseline claim, selective acceptance, change to
publication or re-review, deployment change, private foundation API or
tables, dependency refresh, policy change, or release claim. No changes
to the 083/16 and 083/17 fact structures. Reconcile verified 083/17
merge `1b0140c3cf7c43919dc78ef5386e5dae0672a486` in the increment
and progress ledgers. Document precise scope, bindings, grants,
retention limit and tested downgrade behavior in the relevant docs.

Use an owned disposable PostgreSQL 18 fixture with fresh private
authentication material. Pass private values only to test processes.
Keep passwords, capabilities and connection credentials out of pane
output, logs, reports and commits. Use value-free report commands and
stop only the owned fixture after verification.

Run focused native tests and the complete owned frozen native suite,
plus existing repository process, backend unit/package/quality,
contract, Node and Markdown checks. Include the new native tests
in the actual PG14–18 matrix without displacing earlier coverage.
Preserve all 20 required matching-app checks, ten actual PG matrix
jobs, all 19 Compose projects and six device profiles, Heading facts,
both 084 lifecycle proofs, the retained projection NGINX proof, MCP,
media, isolated browsers, Apache and fresh six-image supply evidence.
Report exact subjects and statuses. Escalate for the human's stated
stop conditions. Keep governance records durable.

## Delivery

First receive exactly ASCII `OK` and EOF, then resolve the exact
selected order. Read and apply the coding instructions. Commit the
activated order and `oap/active` byte-for-byte with the scoped
implementation. Push only the named fresh branch and open one draft
PR. Preserve all published history. Strategic review owns merge.

Draft the complete report privately. Distinguish implementation-head
CI observed at report time from the report-head gates. Use literal
`Implementation head SHA: <40-hex>` and
`Report publication commit: SELF`. Lint with the exact repository
configuration and run `/tmp/oap-083-18-a-control/check-report.py`
on the same final report bytes before publication. Resolve any safe
finding before publishing. Do not copy fixture values. Publish only
`oap/reports/083-18-a-field-definition-row-effects.md`. Push it as
a report-only commit, sole parent the literal implementation head.
Verify exact remote PR head and canonical report bytes before sending
one exact ASCII `OK` and EOF to the response FIFO.
