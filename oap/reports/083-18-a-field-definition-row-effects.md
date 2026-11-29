# OAP Coding-Agent Report — 083-18-a

## Work order

- Round: `083-18-a` (objective 083, increment 083/18, `CREATE_NEW_PR`)
- Order: `oap/orders/083-18-a-field-definition-row-effects.md`
  (SHA256 58dd5edf0bc266ddb89688c8a9fdd73b912af9b6b46e72d7e55e76968aa2ad7e,
  committed byte-for-byte with the implementation)
- Base: verified GitHub `main` `1b0140c3cf7c43919dc78ef5386e5dae0672a486`

## Status

COMPLETE

## PR mode

CREATED_NEW_PR (draft, open; strategy accepts and merges)

## Executive summary

Increment 083/18 records the effective row transition of each completed
Agent field-definition PATCH as one bounded
`field-definition-patch-row-effect/v1` fact. The real
`content.slaif_agent_field_definition_update` definer (047 body,
reinstalled by 048) is re-emitted byte-identical except that the
decisive statement becomes a two-CTE same-statement capture: `prior`
selects the field row's `localized` boolean and definition counter by
exact row identity, `post` performs the original guarded update with
`RETURNING`, and the outer `SELECT ... INTO ... FROM prior CROSS JOIN
post` captures both pairs in the same statement. The fact is staged
only after the existing parent-type bump, gated on the operation's
live Agent reservation (P0001
`FIELD_DEFINITION_PATCH_ROW_EFFECT_RESERVATION_UNBOUND`), reuses the
established operation-ID advisory lock before staging, and is bound at
commit by a deferred constraint trigger that requires the genuine 078
completed Agent operation (P0001
`FIELD_DEFINITION_PATCH_ROW_EFFECT_COMPLETION_UNBOUND`). Storage is
owner-only with the ten runtime roles revoked and proven denied by real
logins (42501). Downgrade is a safe conditional rollback: it refuses
under an ACCESS EXCLUSIVE fact-table lock when any fact row exists and,
when empty, restores the exact prior (047) writer with its exact grant
surface. The bootstrap operator preflight adds the matching conditional
refusal immediately after the existing 084 retention guard. All five
observable contract criteria are proven with real Agent HTTP on a
native owned PostgreSQL 18 fixture; one complete owned frozen native
suite run on the exact final implementation tree passed, and the
draft PR's protected CI (including the PG14-18 matrix with the new
module as the twelfth TC path) is the authoritative remote record
(the intermediate heads' CI observations are recorded exactly in
"GitHub CI / required checks").

## Authoritative GitHub state

- Repository: `ulfe-lmi/slaif-agent-site`
- PR: #130 (draft, OPEN) — <https://github.com/ulfe-lmi/slaif-agent-site/pull/130>
- Base: `main`
- Head branch: `oap/083-18-a-field-definition-row-effects`
- Starting remote SHA (verified main): 1b0140c3cf7c43919dc78ef5386e5dae0672a486
- Implementation head SHA: 70e45a9352b23605582cbf40063e608f7f8fe033
- Report publication commit: SELF
- Remote PR head after publication: SELF
- Pushed implementation commits (forward-only, no amend):
  - f3b5588 (oap(083-18-a): record Agent field-definition PATCH row
    effects) — the scoped implementation plus the byte-for-byte order
    and `oap/active`
  - 2ae3c6f (oap(083-18-a): correct the field-definition capture
    docs) — docs-only; the tree diff against f3b5588 touches
    `docs/SECURITY.md` and `docs/TESTING.md` only (12 insertions,
    7 deletions), and the source/test/CI delta versus f3b5588 is
    empty
  - 70e45a9352b23605582cbf40063e608f7f8fe033 (oap(083-18-a): correct the zero-arg procedure
    lookup and trusted race reservation) — test-only repairs of two
    defects found by the native full run and the PG14/15 CI children
    (see "Changes made", item 9); the product source is unchanged
- New PR created: yes; amended same PR: yes (one docs-only and one
  test-only implementation correction, both forward commits); second
  PR: no
- Merge: NO (strategy alone accepts and merges)

## Changes made

1. Migration `085_001` (down revision `084_001`):
   `services/backend/src/slaif_agent_site/db/alembic/versions/085_001_field_definition_patch_row_effect.py`
   - `audit.field_definition_patch_row_effect` (schema version
     `field-definition-patch-row-effect/v1`, `operation_id` primary
     key, `definition_version_after = definition_version_before + 1`
     CHECK), owner-only, `REVOKE ALL` from PUBLIC and the ten runtime
     roles.
   - Deferred constraint trigger
     `field_definition_patch_row_effect_completion_binding` with the
     owner-only check function: each fact requires the genuine 078
     completed journal row (family `agent`, bound site/workspace/
     capability, `resource_type field_definition`, resource the
     updated field, disposition `completed`), the matching
     `audit.agent_mutation` row and the completed reservation.
   - The live field update definer re-emitted from the committed 047
     source with the single decisive-statement replacement (two-CTE
     same-statement capture); every existing validation, lock, grant
     and error code is preserved, and the definer is re-secured to
     the exact existing grant surface.
   - Safe conditional downgrade: ACCESS EXCLUSIVE fact-table lock held
     across the emptiness test and the drop; rows refuse (P0001
     `FIELD_DEFINITION_PATCH_ROW_EFFECT_DOWNGRADE_UNSUPPORTED`); empty
     restores the byte-identical prior (047) writer with its grants,
     then drops trigger, check function and table.
2. `services/backend/src/slaif_agent_site/bootstrap/service.py`:
   operator-path conditional preflight
   `_assert_field_definition_patch_row_effects_downgrade`, ordered
   immediately after the existing 084 retention guard (refusal
   ordering and messages of all existing guards unchanged).
3. Native integration module
   `services/backend/tests/integration/test_field_definition_patch_row_effects.py`
   (five tests, included as the twelfth exact module path of the
   trusted mutation-completion (TC) command in the PG14-18 Group B
   children, no `-k` selection).
4. Test-only helper
   `services/backend/tests/integration/pre085_field_effect_arrangement.py`
   (asserts the exact recorded shape of the named operations' facts,
   removes only those provably-recorded rows, verifies emptiness).
5. Historical downgrade fixtures arranged for the new head (test-only,
   production guards unchanged): `test_retained_heading_review_facts.py`
   and `test_trusted_completion_upgrade_preservation.py` (provably-empty
   084 companion rows arranged; fixtures perform no field-definition
   write so the 085 facts table is empty and its step passes through
   the chain); `test_retained_collection_projection_inputs.py` and
   `test_collection_view_field_input.py` (pre085 arrangement).
6. `test_collection_view_field_input.py::test_083_16a_downgrade_safe_conditional_and_ratchet`
   split per strategy review into
   `test_083_16a_downgrade_safe_conditional_and_restore` (empty
   rollback, legacy-body proof, and the re-upgrade of every surface to
   the current head on one database) and
   `test_083_16a_downgrade_recorded_facts_ratchet` (fresh per-test
   database starting at the current head, where the real seed's field
   PATCHes record the two decisive 085 facts). The split is required
   because the legacy proof leaves real pending COW operations in its
   workspace and the operator upgrade correctly refuses to migrate
   past pending work; the historical guards and assertions are all
   preserved.
7. Current-head bumps in the historical fixtures that assert the
   Alembic head after `upgrade()`/`status()`/CLI (test-only):
   `test_database_bootstrap.py`, `test_same_workspace_re_review.py`,
   `test_media_workspace_privileges.py`, `test_agent_page_style.py`,
   `test_cache_outbox_consumer.py`,
   `test_control_database_integration.py`,
   `test_editable_domain_proof.py`, `test_heading_row_effects.py`,
   `test_human_agent_session_control.py`, `test_real_human_discard.py`,
   `test_reviewed_operation_binding_authority.py`,
   `test_retained_heading_review_facts.py`,
   `test_trusted_completion_upgrade_preservation.py`,
   `test_control_database.py`, `test_foundation_contract.py`,
   `test_foundation_ci.py` and `.github/workflows/ci.yml` (TC module
   list: eleven -> twelve exact module paths).
8. Docs: `docs/SECURITY.md`, `docs/TESTING.md` (new 083/18 sections:
   scope, bindings, grants, downgrade contract, lock reuse, and the
   test evidence with the owner-side canonical oracle distinguished
   from the public sibling overlay reads); `oap/INCREMENTS.md` and
   `oap/MVP-PROGRESS.md` (083/17 recorded as merged in PR #129 at
   `1b0140c3`; 083/18 in flight at `083-18-a`).
9. Test-only repairs on the same branch (commit 70e45a9352b23605582cbf40063e608f7f8fe033, no
   product source change):
   - `test_field_definition_patch_row_effects.py::test_083_18a_downgrade_empty_restores_exact_legacy_writer`:
     the zero-arg completion check is looked up with its exact
     `to_regprocedure` signature (explicit `()`); PG14/15 reject a
     bare zero-arg function name (`InvalidTextRepresentationError`)
     while PG16+ accepted it. The prior-writer and grant assertions
     are unchanged.
   - `test_agent_mutations.py::test_field_update_delete_resources_are_db_enforced_and_concurrency_safe`:
     the 085 staging gate requires the current operation's live Agent
     reservation and the deferred binding requires the trusted 078
     completion, so both racers now reserve through the real
     `control.slaif_agent_idempotency_begin` in the same disposable
     COW transaction and the winner completes through the real
     13-arg semantic `control.slaif_agent_idempotency_complete`. The
     database-level simultaneous-arrival barrier, the two independent
     connections, the exact stale loser (`STALE_DEFINITION`) and all
     row/counter assertions are preserved; the loser's reservation
     rolls back with its stale refusal.

## Files changed

- .github/workflows/ci.yml (M)
- docs/SECURITY.md (M)
- docs/TESTING.md (M)
- oap/INCREMENTS.md (M)
- oap/MVP-PROGRESS.md (M)
- oap/active (M, byte-for-byte `083-18-a`)
- oap/orders/083-18-a-field-definition-row-effects.md (new,
  byte-for-byte)
- services/backend/src/slaif_agent_site/bootstrap/service.py (M)
- services/backend/src/slaif_agent_site/db/alembic/versions/085_001_field_definition_patch_row_effect.py (new)
- services/backend/tests/integration/pre085_field_effect_arrangement.py (new)
- services/backend/tests/integration/test_field_definition_patch_row_effects.py (new)
- services/backend/tests/integration/test_agent_mutations.py (M,
  repair commit only)
- services/backend/tests/integration/test_agent_page_style.py (M)
- services/backend/tests/integration/test_cache_outbox_consumer.py (M)
- services/backend/tests/integration/test_collection_view_field_input.py (M)
- services/backend/tests/integration/test_control_database_integration.py (M)
- services/backend/tests/integration/test_database_bootstrap.py (M)
- services/backend/tests/integration/test_editable_domain_proof.py (M)
- services/backend/tests/integration/test_heading_row_effects.py (M)
- services/backend/tests/integration/test_human_agent_session_control.py (M)
- services/backend/tests/integration/test_media_workspace_privileges.py (M)
- services/backend/tests/integration/test_real_human_discard.py (M)
- services/backend/tests/integration/test_retained_collection_projection_inputs.py (M)
- services/backend/tests/integration/test_retained_heading_review_facts.py (M)
- services/backend/tests/integration/test_reviewed_operation_binding_authority.py (M)
- services/backend/tests/integration/test_same_workspace_re_review.py (M)
- services/backend/tests/integration/test_trusted_completion_upgrade_preservation.py (M)
- services/backend/tests/unit/test_control_database.py (M)
- services/backend/tests/unit/test_foundation_contract.py (M)
- tests/repository/test_foundation_ci.py (M)

29 files in the implementation commit (f3b5588): 2038 insertions,
77 deletions. The docs-only commit (2ae3c6f) touches the two docs
files only. The test-repair commit (70e45a9352b23605582cbf40063e608f7f8fe033) touches the two
test files only: `test_agent_mutations.py` (+52/-1) and
`test_field_definition_patch_row_effects.py` (+1/-1).

## Acceptance-criteria evidence

### Criterion 1 — one bounded fact per completed field update (same-statement capture)

Real Agent HTTP `PATCH /api/agent/v1/content-model/types/{type_id}/fields/{field_id}`
in two authorized workspaces patch the same field from a shared
starting definition counter to equal resulting counters with opposite
actual `localized` values through distinct operations
(`test_field_definition_patch_row_effects.py::test_same_statement_pair_...`).
Each decisive PATCH records exactly one
`field-definition-patch-row-effect/v1` fact, bound field-for-field to
the exact server operation, capability, site, workspace, type and
field; the expected pair is derived only from the fixture history
(canonical base row owner-read before any mutation plus each
workspace's declared localized input and the write's exact +1
counter). A label-only update in workspace A records exactly one
further fact with the pair preserved (`localized` unchanged, counter
+1). The exact idempotent replay of A's first PATCH returns the stored
body and original operation id, recording no duplicate fact and no
version bump. A stale `expected_definition_version` write is the prior
047 refusal (422 validation) and leaves no fact and no counter
movement. The canonical base rows are asserted unchanged through
owner-side fixture queries, the sibling workspace overlay through the
real Agent HTTP public reads, and no open reservation remains.

### Criterion 2 — the actual existing definer, preserved behavior

The migration extracts the update block from the committed 047 source
(048 re-runs 047's upgrade, so the committed 047 block is the live
definition), asserts the live definer is present before installing,
and re-emits it byte-identical except the single decisive statement
(the two-CTE capture). The return signature, allowed writes,
workspace/model locks, authorization and quota, version precondition,
parent-type bump, completion, idempotency and error codes are all
preserved (the new module asserts the exact definer shape and the real
stale/refusal behavior; the historical 047-era downgrade tests pass
unchanged in the full suite). The two writes and the bounded fact are
atomic: the late-fault test shows the whole semantic transaction rolls
back (no durable field or parent write, no fact, no 078 completion,
no retained reservation) and a same-key retry lands exactly one new
fact and one genuine completed 078 journal row.

### Criterion 3 — append-only product storage, owner-only, commit binding, preserved writer grant

`audit.field_definition_patch_row_effect` is owner-only with `REVOKE
ALL` from PUBLIC and the ten runtime roles; every one of those roles
receives 42501 on SELECT, INSERT, UPDATE, DELETE and TRUNCATE of the
table and on EXECUTE of the completion check function, on the real
provisioned logins (direct-entry refusal test). An owner-inserted
fact without a completed 078 operation for its id refuses the whole
commit at the deferred check (P0001, rolled back). The definer's
live-reservation gate refuses a server operation with no live Agent
reservation (P0001) and rolls the field write and parent bump back.
The writer keeps exactly the existing grant surface (EXECUTE for
`slaif_agent_runtime` only, plus the implicit owner; every other role
and PUBLIC denied), asserted from the catalog. No caller supplies the
fact, workspace or operation identity.

### Criterion 4 — normal path plus fault, denial and refusal proofs

Covered by the five-test native module on the disposable PG18
cluster: the same-statement pair with label-only, idempotent replay
and stale refusal; the late private fact/completion-binding failure
through the real mutation path (fixture-owned AFTER INSERT trigger on
`audit.mutation_completion`, workspace-scoped, dropped in finally);
and the direct-entry/storage denial matrix with the unrelated
principal denials preserved. All five tests pass natively
(`test_field_definition_patch_row_effects.py`: 5 passed).

### Criterion 5 — safe conditional downgrade, both paths

Empty facts: the direct one-step downgrade to 084_001 restores the
exact prior (047) writer (byte-identical decisive statement, legacy
re-read/return, no capture marker) with the exact grant surface, and
the restored writer performs a real field write through a direct
definer call with the trusted GUC context (returned record, effective
overlay image and unchanged canonical base all asserted with no facts
table present); the re-upgrade restores the capture writer and
grants. Recorded facts: the downgrade is refused before any effect at
both the operator preflight (behind the existing 081 guard, ordering
preserved) and the direct Alembic ratchet (P0001), with the head and
every fact row asserted exactly as found. The existing snapshot and
retention semantics are preserved: the historical 081/082/083/084
downgrade and retention regressions all pass on the new head (the two
known prior-downgrade fixtures were arranged for the captured shapes;
see "Local verification").

## Local verification

Owned disposable PostgreSQL 18.6 fixture (IPv6 loopback `::1`, port
5432, fresh private authentication material passed to test processes
via an admin env file never printed); single PG test runner at a
time on the cluster.

- Focused native regressions (final corrected tree 70e45a9352b23605582cbf40063e608f7f8fe033):
  `uv run --frozen pytest -q -p no:cacheprovider <15 exact node ids:
  the five-test new module, the two split 083/16a downgrade tests,
  the retained collection projection downgrade test, the two
  re-review downgrade tests, the three bootstrap head tests, the 076
  media privilege test, and the repaired two-connection field-update
  race test>` — PASSED (15 passed in 172.29s, focused6.log). The
  earlier focused5.log (16 passed in 216.99s) ran on the pre-repair
  tree and is preserved alongside it.
- Complete owned frozen native suite (the required exact-tree
  proof): `uv run --frozen pytest
  services/backend/tests/integration -q -p no:cacheprovider` on
  implementation head 70e45a9352b23605582cbf40063e608f7f8fe033 (started
  2026-11-29 22:16:38 UTC, single runner on the owned fixture) —
  RESULT: PASSED — 492 passed in 4642.66s (1:17:22), PYTEST_RC=0,
  no failure or error markers (full3.log). The docs-only commit
  2ae3c6f
  has an empty source/test/CI delta versus f3b5588 (verified by
  `git diff f3b5588 2ae3c6f -- services tests .github tools` =
  empty, tree diff = the two docs files only), and the repair commit
  changes test files only, so this run is the exact-source evidence
  for the final implementation tree.
- Superseded diagnostic full runs (recorded honestly): full1.log
  (started 2026-11-29 20:47 UTC against the pre-correction source,
  before the two prior-downgrade fixture corrections and the 083/16a
  split) was stopped by signal at about 29% progress after seven
  observed failures, all attributable to those known pre-correction
  incompatibilities; full2.log (against f3b5588) reached its first
  failure at the collected race test
  `test_agent_mutations.py::test_field_update_delete_resources_are_db_enforced_and_concurrency_safe`
  (both racers refused by the new 085 live-reservation gate because
  the pre-repair contenders called the definer without the trusted
  reservation/completion), was stopped by signal to keep the single
  runner available for the isolated reproduction (solo1.log), and is
  therefore diagnostic only. Both partial logs are preserved as
  full1-superseded-diagnostic.partial.log and
  full2-superseded-diagnostic.partial.log. They are superseded by
  the exact-source full run above.
- Unit and repository: `uv run --frozen pytest
  services/backend/tests/unit tests/repository -q
  -p no:cacheprovider` — PASSED (947 passed, 29 subtests passed;
  re-run on the final tree: 947 passed, 29 subtests passed, UNIT_RC=0, unit3.log)
- Quality: `uv run --frozen ruff check` and `ruff format --check`
  over the gate paths — PASSED (all checks passed; re-run on the
  final tree: quality-final.log, all four gates RC=0); `uv run
  --frozen mypy` — PASSED (no issues found in 349 source files);
  `uv lock --check` — PASSED; `uv build --out-dir
  /tmp/slaif-agent-site-distributions` — PASSED (sdist+wheel)
- Node (exact pinned toolchain, Node 24.22.0 / pnpm 11.22.0):
  `pnpm install --frozen-lockfile`, `pnpm lint`, `pnpm format:check`,
  `pnpm typecheck`, `pnpm test`, `pnpm build`, `pnpm licenses
  list --json` — all PASSED (node-*.log)
- Preparation checks: `python -m compileall -q tools
  tests/repository` — PASSED; `python -m unittest discover -s
  tests/repository -p 'test_*.py'` — PASSED (OK); `python
  tools/check_repository.py` — PASSED (repository policy PASS);
  `python tools/check_mermaid.py` — PASSED (16 diagrams, 3 files);
  `npx --yes markdownlint-cli2@0.23.2 "**/*.md"` — PASSED (0 issues
  in 666 files, re-run on the amended docs)
- Process smokes (10 frozen `--check` modules) — all OK
- Local setup: `uv 0.12.5`, frozen lock, disposable PG18 fixture as
  described; no hosted services, no production systems touched

## GitHub CI / required checks

Observed at report time (authoritative remote record; distinct from
the local runs above):

- f3b5588: CI run 46312974607 CANCELLED (superseded by the
  2ae3c6f push to the same draft before completion); CodeQL run
  46312974583 SUCCESS.
- 2ae3c6f: CI run 46313322364 FAILURE — exactly the two Group B
  children PG14 and PG15, each failing only
  `test_field_definition_patch_row_effects.py::test_083_18a_downgrade_empty_restores_exact_legacy_writer`
  with `InvalidTextRepresentationError: expected a left parenthesis`
  (the bare zero-arg `to_regprocedure` lookup), plus the five
  by-design cross-PG gate aggregators ("Foundation PostgreSQL
  14..18") that refuse when any child of either matrix fails. All
  other children succeeded: the five Group A children, Group B
  PG16/17/18, Repository policy, Dependency review, Markdown,
  Mermaid, Python 3.12/3.13/3.14 quality and package, Node
  contracts, Compose and edge packaging, and Supply-chain evidence
  (16 of 23 jobs success). CodeQL run 46313322332 SUCCESS. No
  distinct failure appeared in any Group A or Group B log.
- Final implementation head 70e45a9352b23605582cbf40063e608f7f8fe033: CI run
  46316851578 — SUCCESS: all 25 jobs green, including the ten
  Group A/B matrix children (PG14-18), the five Foundation
  PostgreSQL gate aggregators, Repository policy, Dependency
  review, Markdown, Mermaid, Python 3.12/3.13/3.14 quality and
  package, Node contracts, Compose and edge packaging, and
  Supply-chain evidence; CodeQL run 46316851416 — SUCCESS.
- The report-head (SELF) commit reruns the same required gates; its
  states are recorded by strategy's independent watch and are
  distinguished here from the implementation-head observations.

## Documentation

`docs/SECURITY.md` and `docs/TESTING.md` carry the new 083/18
sections (scope, bindings, grants, retention limit, tested downgrade
behavior, the lock reuse for fact staging, and the native test
evidence with the owner-side canonical oracle distinguished from the
public sibling overlay reads). `oap/INCREMENTS.md` and
`oap/MVP-PROGRESS.md` record 083/17 as merged (PR #129,
`1b0140c3`, 2026-11-29) and 083/18 as in flight at `083-18-a`.
Markdownlint is clean on the amended docs.

## Safety and scope confirmations

- One bounded increment, one draft PR, forward-only history; no merge,
  no second PR, no auto-merge.
- No new public API, schema, snapshot format, review read/write or UI;
  no Editor field PATCH, create/delete or model-wide changes; no other
  audit facts or producer families; no 083/16 or 083/17 structure
  change; no publication/re-review, deployment, policy, dependency or
  release change; historical migrations untouched.
- No fixture passwords, capabilities or connection credentials appear
  in pane output, logs, the report or commits (the report passes the
  exact credential screen).
- Only the owned disposable fixture was used; it remains up until
  final verification and is stopped cleanly afterwards. No
  production, hosted or foreign resource was touched.
- The canonical transcript checkout was left untouched except the
  final byte-identical report copy.

## Known limitations / blockers

None. The owned PG18 fixture is local evidence; the GitHub PG14-18
matrix is the authoritative cross-version record. The superseded
diagnostic runs (full1/full2) and the cancelled f3b5588 CI run are
recorded as such above and are not cited as pass evidence.
