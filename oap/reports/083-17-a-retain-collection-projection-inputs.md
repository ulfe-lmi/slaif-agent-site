# OAP round 083-17-a report — retain collection projection input facts in the immutable review

- Round: `083-17-a` (Objective 083, increment 083/17), `CREATED_NEW_PR`
- Order: `oap/orders/083-17-a-retain-collection-projection-inputs.md` (7026 bytes, sha256 `fbfd7151c1c43b34a938c049a6a591a23a03136d5a301be80190152d4ef9473c`), committed byte-exact with the implementation
- `oap/active` committed as exactly `083-17-a` + LF (9 bytes, sha256 `7e9a879bbc067a309ee823acd6d77122883971a2d7f9556c292beeaffc2e1bbd`)
- Status: COMPLETE (local gates complete; final-head GitHub CI authoritative: see states below)
- Repo: `ulfe-lmi/slaif-agent-site`
- Base: verified protected remote `main` `fa2bc58f04580ca8824e3003ce308bcdfb80bbea` (PR #128 / 083/16 merged)
- Branch: `oap/083-17-a-retain-collection-projection-inputs`
- PR: #129 <https://github.com/ulfe-lmi/slaif-agent-site/pull/129> (draft, the single fresh PR for this increment)
- Starting remote SHA: `fa2bc58f04580ca8824e3003ce308bcdfb80bbea`
- Implementation head SHA (report parent): `87f682d786d6b96f38fdbff39aee5ac85af0fc85`
- Pushed commits: `c9c7f66c96ee23cb3af3bff07e21a76b3bf85cfe` (implementation, 35 paths), `83de5cac7cf8151e244d770d00e8899e2473c066` (review-surface field-decision oracle and the re-review downgrade fixture shapes, 2 paths), `87f682d786d6b96f38fdbff39aee5ac85af0fc85` (the remaining historical downgrade fixture shapes via the shared test-only helper, 4 paths), plus the report-only commit whose sole parent is `87f682d786d6b96f38fdbff39aee5ac85af0fc85`

Implementation head SHA: 87f682d786d6b96f38fdbff39aee5ac85af0fc85

Report publication commit: SELF

## What this increment does

RETAINS the genuine 083/16 `collection-view-field-input/v1` records of
the exact reviewed operation set in the immutable review, and serves
them through one narrow authorized Control read.

Inside the real review worker's existing locked freeze transaction —
after the snapshot row and the companion operation manifest are
staged, so the retention commit and the review commit are one atomic
unit — the trusted capture definer
`control.slaif_review_retain_collection_projection_inputs` selects
ONLY the fact rows whose operation id is a member of the exact
reviewed operation set stored in the companion manifest. For each
selected candidate it cross-checks the stored 078 completion
identity against the manifest's completed identity (the exact
nine-key match: operation, family `agent`, principal type
`capability`, principal id, site, workspace, resource type
`collection_view` and resource id equal to the created view) plus the
fact row's site and workspace against the retention binding. A known
inconsistent candidate for a reviewed operation refuses the whole
freeze (`COLLECTION_PROJECTION_RETENTION_BINDING_MISMATCH`, P0001);
it is never silently omitted, and no fact from another snapshot, the
current field state, or any operation outside the reviewed set can
enter the retained array. The stored record keeps the exact captured
field records, their order, versions and localized values; the
principal is the reviewed completed identity, not a re-derivation.

The retained set is bounded BEFORE aggregation on the shared record
projection: at most 256 exact candidates; per record the existing
083 limits (at most 16 members, at most 8192 canonical UTF-8 octets
in `projection_fields`); and the whole ordered envelope at most
1048576 exact canonical UTF-8 bytes. The byte total is measured in
the first statement of the shared projection (the exact 070 canonical
array encoding: the two brackets, one comma per adjacent pair, each
record's canonical serialization) and the freeze refuses under the
stable `COLLECTION_PROJECTION_RETENTION_OVER_BUDGET` code before the
array is ever built; the aggregation re-uses the identical
projection and the definitive post-assembly measurement must equal
the pre-assembly total exactly. The array order is the deterministic
native UUID order of the reviewed operations (at most one fact per
operation, the fact table's primary key).

The authorized read is the one narrow Control GET on the existing
workspace review boundary (the same human membership gate as the
review document and the retained heading effects read):
`GET /api/control/v1/sites/{site_id}/workspaces/{workspace_id}/review/collection-projection-inputs/`.
The default follows the trusted current review pointer, and an
optional `?snapshot_id=` binds that exact snapshot through its own
stored site/workspace association, so a retained review can be
reopened independently of the pointer. Every unavailable case —
unknown workspace, stranger, wrong-site binding, pre-feature
snapshot, corrupted or diverged binding — is the same uniform `404`;
the read distinguishes only three served states (a pre-feature
review is `unavailable`, a review with no captured operations is
`captured` with the exact empty array, and a captured operation
whose explicit projection was empty is a served record with the exact
empty `projection_fields`), and an uncovered or historical operation
never implies that no field was used. The read re-derives the byte
count and digest ONCE from the stored array and refuses the document
on any divergence (exact read-back validation), with the companion
`snapshot_digest` re-checked against the resolved snapshot row. The
feature records and exposes no request keys, credentials or raw
queries.

The grant surface adds no role access: the retention table
`control.collection_projection_review_retention` is owner-owned with
no PUBLIC or role grants; the capture definer has EXECUTE for
`slaif_review_worker` only (the existing review-worker authority,
inside its existing locked freeze transaction); the read definer
`control.slaif_review_collection_projection_inputs_read` has EXECUTE
for `slaif_control` only, behind the existing human membership gate.
Downgrade protects the retained history: with rows present the
direct one-step downgrade to 083_001 refuses before any effect
(`COLLECTION_PROJECTION_RETENTION_DOWNGRADE_UNSUPPORTED`, P0001),
holding an ACCESS EXCLUSIVE retention-table lock across the
emptiness test and the drop; with an empty table it drops only the
new artifacts (read definer, capture definer, table) and the
re-upgrade restores the surface and the exact grants. The bootstrap
operator path carries the matching conditional preflight, but it
stays BEHIND the existing 081 retained-heading guard, so the
established refusal ordering and messages are unchanged. No field
producer origin attribution, no other query inputs, no other Agent
or Editor producers, no acceptance or re-review redesign, no
foundation change.
## Files changed (36)

Product:

- `services/backend/src/slaif_agent_site/db/alembic/versions/084_001_retained_collection_projection_inputs.py` (NEW, 749 lines) — the owner-only `control.collection_projection_review_retention` table (snapshot PK, binding columns, bounded stored envelope with shape CHECKs), the trusted capture definer (reviewed-set selection, nine-key journal/manifest binding cross-check, pre-aggregation exact canonical byte measurement on the shared record projection with the 256-record and 1 MiB envelope gates, the deterministic UUID-order aggregation, the post-assembly exact equality invariant, the stored digest), the authorized read definer (trusted pointer or exact named snapshot, uniform unavailability gate, three-way state distinction, exact read-back validation, companion digest re-check), the exact EXECUTE grants, and the safe conditional downgrade (ACCESS EXCLUSIVE across the emptiness test and the drop; refuse-with-rows / drop-when-empty).
- `services/backend/src/slaif_agent_site/review_worker/freeze_job.py` (+34) — the `collection_retention` phase inside the existing locked freeze transaction (after the snapshot and companion staging), with the stable terminal-code mapping.
- `services/backend/src/slaif_agent_site/control_api/route_policy.py` (+6) — the one read path on the existing review boundary (reads-only policy: non-GET 405).
- `services/backend/src/slaif_agent_site/control_api/workspace_http.py` (+43) — the one narrow GET route behind the existing human membership gate, with the uniform 404 mapping and the 422 framework validation of the optional named snapshot.
- `services/backend/src/slaif_agent_site/control_api/database.py` (+40) — the one narrow retained inputs read on the Control database surface.
- `services/backend/src/slaif_agent_site/db/privileges.py` (+122) — the phase-guarded grant surface and the verifier functions for the new head (owner-only table, worker-only capture, control-only read).
- `services/backend/src/slaif_agent_site/bootstrap/service.py` (+43) — the operator-path conditional downgrade preflight, wired AFTER the existing 081 guard so the established refusal ordering and messages are unchanged.

Native tests (owned disposable PG18, function-scoped fixture):

- `services/backend/tests/integration/test_retained_collection_projection_inputs.py` (NEW, 1584 lines) — the six real native tests described below, with owner-only inspection, real provisioned-login authority checks, and the exact 084_001 migration module imported as the single source of truth for the owner byte re-measurement.

Public edge:

- `tests/e2e/review-surface.spec.ts` (+380) — the `review-surface-retained-collection-projection-inputs` case through public NGINX on the existing `review-surface` Playwright project (19-project matrix unchanged). The fixture oracle for the stored 083/16 field decisions reads `projection_fields` as one JSON value and compares the parsed rows in the test (no value is embedded inside a SQL string literal).

Test-only historical-shape support:

- `services/backend/tests/integration/pre084_companion_arrangement.py` (NEW, 94 lines) — `arrange_pre084_companion_shape`: asserts the 084 companion rows' exact captured-empty shape against the exactly named snapshots (retained schema version, zero fact count, empty facts array, bound to real review snapshot rows), removes ONLY those provably-empty rows, and verifies the retention table is empty afterwards. Used by the four pre-084 historical downgrade tests so the historical 082/081/080 chain is the one exercised; test-only setup, never called from product code.

Test pins and matrix:

- 14 integration modules — exact `083_001` -> `084_001` head pins, plus the 083/16 module's rework to exercise the new 084_001 step (safe-empty downgrade, re-upgrade, direct revision traversal) on top of its original 083_001-targeted flow. Three of the pinned historical downgrade tests (`test_same_workspace_re_review`, `test_retained_heading_review_facts`, `test_trusted_completion_upgrade_preservation`) additionally carry the documented test-only pre-084 companion arrangement described above, because the real freezes in their fixtures capture provably-empty 084 companion rows that the (unchanged) 084 downgrade guard refuses; their expected historical guard refusals, state-as-found and ratchet assertions are preserved.
- `services/backend/tests/unit/test_control_database.py`, `test_foundation_contract.py`, `test_health_apps.py`, `test_route_policy.py` — migration-graph and head pins, the new public-surface route entry and the route-policy totals.
- `.github/workflows/ci.yml` (+1, count comment corrected) — the new module appended unfiltered as the eleventh exact module path of the trusted mutation-completion (TC) command in the existing PG14-18 Group B children.
- `tests/repository/test_foundation_ci.py` (+1) — the same module added at the same position of the byte-pinned `_COMPLETION` list so the repository gate verifies the added coverage.

Docs and OAP:

- `docs/TESTING.md` (+95) — new section "Retained collection projection inputs (083/17)".
- `docs/SECURITY.md` (+110) — new 083/17 section for the retention boundary.
- `oap/orders/083-17-a-retain-collection-projection-inputs.md` (NEW, byte-exact from the canonical transcript checkout)
- `oap/active` — `083-17-a` + LF
- `oap/INCREMENTS.md`, `oap/MVP-PROGRESS.md` — the verified 083/16 merge reconciled (accepted and merged in PR #128 at `fa2bc58f04580ca8824e3003ce308bcdfb80bbea` on 2026-11-29, in both ledgers, historical prose preserved); 083/17 recorded in flight at `083-17-a` (branch `oap/083-17-a-retain-collection-projection-inputs`, base `fa2bc58`); 083 stays open.

## Exact observations by criterion (local native PG18, focused module)

The six real native tests on the fresh owned disposable cluster
(`test_retained_collection_projection_inputs.py`, all on the fresh
function-scoped fixture, owner inspection only; the fixture's
superuser credential is a per-run generated value held only in the
test process environment):

1. `test_real_lifecycle_retains_exact_collection_projection_inputs`
   — the real end-to-end lifecycle (order criterion 4, with 1 and 3).
   ALL FOUR human operations (freeze, accept, re-review, discard)
   stage through the REAL public Control HTTP routes (202 durable
   job, real worker claim and run); the owner inspects the durable
   state. Workspace A freezes first at the base revision and retains
   exactly one `retained-collection-projection-inputs/v1` record,
   field-for-field the stored 083/16 fact record (the principal
   resolved from the companion manifest's completed 078 identity,
   the exact stored `projection_fields` array in stored order), bound
   to the exact site, workspace, snapshot id and digest and the
   operation manifest digest. Workspace B freezes second with the
   equal-definition-counter pair of 083/16, so the retained field
   state differs across workspaces exactly in the `localized` fact.
   A real accept of B publishes (the site revision advances) and
   leaves B's retained row byte-for-byte unchanged; a stale HTTP
   accept of A's snapshot is a durable `SITE_REVISION_CHANGED`
   refusal with A's snapshot row, pointer and payload byte-identical;
   a re-review naming B's snapshot is the typed `409` stale refusal;
   the real re-review of A's snapshot re-freezes on the new base
   revision with the new pointer while the old snapshot row stays
   byte-identical and the new review retains the same field facts
   (equal `facts_digest`, distinct `snapshot_digest`). The
   current-pointer read follows the new pointer, the named read of
   the older snapshot serves its exact original document, and
   cross-workspace or unknown named lookups take the uniform `404`.
   A real discard settles the COW state (terminal cleanup leaves the
   single base row) while both retained rows survive, and the named
   older-snapshot read stays `200` after the discard because the
   read is not gated on workspace status. The same case pins the
   uniform denial matrix (unknown workspace, stranger human session,
   wrong-site binding, fresh workspace without a review, crafted
   `?snapshot_id=not-a-uuid` as the framework `422`), the exact
   review-fingerprint invariance across repeated reads, and the
   `405` for every non-GET method on the new path.
2. `test_pre_feature_unavailable_captured_empty_and_explicit_empty`
   — the three read states stay distinct (order criterion 3). A real
   freeze of a workspace with no covered collection-view operations
   captures the explicitly empty set (`captured`, `fact_count 0`,
   the exact canonical bytes of `[]`, its sha256); the same review
   with no retention row — the shape of a pre-feature snapshot —
   answers `unavailable` with `pre_feature_snapshot` while the old
   review document stays readable; and a real Agent HTTP view create
   whose explicit projection is the exact empty array stores the
   fact row with `projection_fields == []`, so its freeze retains a
   served record whose `projection_fields` is the exact empty array
   (distinct from both of the other two states, and from an
   uncovered operation, which stores no record at all).
3. `test_binding_refusals_leave_no_partial_state` — bounded binding
   refusal (order criterion 1). After a real one-record freeze,
   making the stored companion identity disagree with the fact's
   principal (a different identity's corruption would not touch the
   selected record's binding) refuses the trusted capture
   (`COLLECTION_PROJECTION_RETENTION_BINDING_MISMATCH`, P0001) with
   the existing retention row untouched, and the authorized read's
   identity re-check serves the uniform `404` until the exact stored
   identity is restored (the read then serves the byte-equal
   document); moving the fact row's workspace binding away from the
   reviewed workspace is refused the same way, so a known
   inconsistent candidate for a reviewed operation is rejected and
   never silently omitted.
4. `test_canonical_byte_measurement_matches_retained_facts` — the
   exact canonical byte measurement (order criterion 2). Two further
   genuine Agent HTTP collection-view creates join the fixture's
   covered operation, so the real freeze retains three REAL reviewed
   records; the stored `facts_bytes` equals the exact pre-assembly
   total re-measured by the owner over the 084_001 migration's OWN
   shared record projection (imported from the migration module,
   never re-typed — the two brackets, one comma per adjacent pair,
   each record's own 070 canonical serialization: the post-assembly
   equality the definer enforces), the served array is in the
   deterministic native UUID order of the reviewed operations, and
   the served count, bytes and digest are the stored verified
   values. The real set sits far inside both production ceilings;
   the boundary gates themselves are the reviewed migration
   statements (256 exact candidates, the 083 per-record limits, the
   1 MiB envelope, the pre-aggregation statement ordering).
5. `test_freeze_fault_after_manifest_staging_rolls_back_atomically`
   — the real late retention failure (order criterion 2). A
   fixture-only armed fault (fixture-owned table, function and
   AFTER INSERT trigger on the retention table, restored on every
   exit) fires inside the freeze transaction after the retention
   staging: the whole locked transaction rolls back — no snapshot,
   no manifest, no retention row, no pointer, the workspace
   FREEZING and the 083/16 fact row byte-identical — and the
   supported retry path (the FREEZING re-enqueue claim) completes
   with exactly one correctly bound retained record.
6. `test_retention_authority_boundaries_and_downgrade` — authority
   and conditional downgrade (order criteria 2 and 3). The retention
   table is owner-only across every runtime role, the capture
   definer is worker-only and the read definer is control-only, and
   the cross-denials hold at the real provisioned logins
   (control and worker each denied the other definer). The operator
   downgrade refuses first at the existing 081 ratchet ("retained
   heading review facts", head unchanged); the direct one-step
   downgrade to 083_001 with retention rows present raises the 084
   ratchet (`COLLECTION_PROJECTION_RETENTION_DOWNGRADE_UNSUPPORTED`,
   P0001) before any effect, leaving the head, the row (byte-equal)
   and the read surface exactly as found; with an EMPTY retention
   table the same direct downgrade safely drops only the new
   artifacts (read definer, capture definer, table) with the 083
   surface intact, and the re-upgrade restores the surface and the
   exact grants (worker capture, control read, agent runtime denied).

Diagnostic history (labeled): the first four focused runs of this
new module on this fixture were diagnostic and preserved under
distinct log paths (`oap-083-17-a-new-module-1..4.log`): run 1
(5 failed / 1 passed) exposed four test-side fixture defects (a
`Record`-vs-`dict` snapshot comparison, a wrong Agent create URL in
the explicit-empty case, a `type_id` parameter bound to the count
column in the then-synthetic seed, and the owner role missing from
the table-privilege denial loop's expected-implicit handling); run 2
(4 failed / 2 passed) the second `Record`-vs-`dict` comparison, the
seed's generated `view_id` unbound as UUID, and the owner's implicit
function-owner EXECUTE; run 3 (3 failed / 3 passed) the 404 body
compared as a bare dict instead of the API's error envelope, and the
freeze-ready fixture's `(token, workspace)` return unpacked in
reverse; run 4 (2 failed / 4 passed) the synthetic budget fixture's
own parameter inference failure. ROOT reviewed run 4's failure and
ruled that owner-seeded audit/ledger rows without real pending COW
operations cannot be reviewed operations: the synthetic aggregate
cases were removed and replaced with the real-operation canonical
byte measurement (test 4 above) and the focused fixture-only
binding refusals on a genuine captured operation (test 3 above), per
the ruling. No product defect was indicated by any of the four
diagnostic runs; the product migration and worker passed every run
they reached.

The first GitHub CI run against `c9c7f66c96ee23cb3af3bff07e21a76b3bf85cfe`
(run 46276265020; CodeQL run 46276265077 succeeded) failed in three
related places, all diagnosed and repaired forward-only on the same
branch:

1. Compose and edge packaging (job 141388089450) failed immediately
   after the four existing review-surface cases: the new case's psql
   projection-containment probe embedded each interpolated UUID in
   single quotes inside a single-quoted JSON literal (breaking the SQL
   string) and compared concatenated boolean text `t|t`. Repair
   (commit `83de5cac7cf8151e244d770d00e8899e2473c066`): the stored
   `projection_fields` is read as one JSON value and the parsed rows
   are compared in the test; the real Agent and NGINX proofs are
   unchanged.
2. All five Foundation PG Group B children (jobs 141388089408,
   141388089499, 141388089501, 141388089590, 141388089421) failed with
   exactly two test failures each (`2 failed, 82 passed` in the
   affected step): the two pre-084 re-review downgrade tests in
   `test_same_workspace_re_review` crossed the new 084_001 step, and
   the real freezes in their fixtures had captured provably-empty 084
   companion rows that the (correct) 084 downgrade guard refused
   before the historical 082 guard could run.
3. The five `Foundation PostgreSQL 14-18` waiter jobs (141391966699,
   141391966796, 141391966711, 141391966683, 141391966737) failed by
   dependency propagation on the Group B children.

The first local full-suite run on that same source (diagnostic, log
`oap-083-17-a-full-integration-1.log`) showed the same root cause in
two further pre-084 historical tests that the aborted CI Group B steps
never reached — native result `4 failed, 482 passed in 4777.06s`:

```text
FAILED services/backend/tests/integration/test_retained_heading_review_facts.py::test_retention_authority_boundaries_and_downgrade_ratchet
FAILED services/backend/tests/integration/test_same_workspace_re_review.py::test_re_review_downgrade_refuses_multi_snapshot_atomic
FAILED services/backend/tests/integration/test_same_workspace_re_review.py::test_re_review_downgrade_safe_rollback_single_snapshot
FAILED services/backend/tests/integration/test_trusted_completion_upgrade_preservation.py::test_quiescent_078_to_079_upgrade_preserves_history
```

Repair (commit `87f682d786d6b96f38fdbff39aee5ac85af0fc85`): the shared
test-only helper arranges the exact pre-084 shape in all four
historical fixtures (shape asserted first, only provably-empty
companion rows removed, real snapshots and manifests preserved); the
084 production ratchet and its own preservation test are unchanged.
The four affected tests then passed natively (`4 passed in 56.79s`,
native exit 0, log `oap-083-17-a-historical-four-1.log`), and a fresh
full serial run on the corrected source followed (Local verification
below).
## Local verification (exact commands, owned disposable PG18)

Owned fixture: the disposable PostgreSQL 18.6 cluster created for
this round at `/tmp/oap-083-17-a-pg` (`listen_addresses='::1'`, port
5432, owned Unix socket path). Its superuser credential was
generated for this run only (32 random URL-safe characters, stored
in a mode-0600 file and supplied to each test process through the
PGPASSWORD environment variable; the value is not recorded anywhere
in this report, in any log, or in any committed artifact). The
stopped 083/15 and 083/16 clusters and the foreign loopback
`127.0.0.1:5432` endpoint were left offline and untouched. Single
test runner at a time on the owned fixture.

All commands below are value-free as written; the per-run superuser
credential was provided out-of-band to the test process environment
for the PG invocations.

- Focused module, diagnostic runs (labeled): runs 1-4 under distinct
  logs `oap-083-17-a-new-module-1.log` .. `oap-083-17-a-new-module-4.log`
  (see the diagnostic history above for the exact native results of
  each: `5 failed, 1 passed`, `4 failed, 2 passed`, `3 failed, 3
  passed`, `2 failed, 4 passed`).
- Focused module, FINAL source:
  `PGHOST=::1 PGPORT=5432 uv run --frozen pytest services/backend/tests/integration/test_retained_collection_projection_inputs.py -q -p no:cacheprovider`
  -> native pytest summary `6 passed in 69.34s` (log
  `oap-083-17-a-new-module-5.log`; zero failures — the
  summary line is the captured native result: the background
  wrapper's trailing exit-echo was lost to session reaping, so no
  exit-status line follows the summary in the log).
- Four historical downgrade tests, FINAL source:
  `PGHOST=::1 PGPORT=5432 uv run --frozen pytest services/backend/tests/integration/test_same_workspace_re_review.py::test_re_review_downgrade_refuses_multi_snapshot_atomic services/backend/tests/integration/test_same_workspace_re_review.py::test_re_review_downgrade_safe_rollback_single_snapshot services/backend/tests/integration/test_retained_heading_review_facts.py::test_retention_authority_boundaries_and_downgrade_ratchet services/backend/tests/integration/test_trusted_completion_upgrade_preservation.py::test_quiescent_078_to_079_upgrade_preserves_history -q -p no:cacheprovider`
  -> native pytest summary `4 passed in 56.79s` with native exit 0
  (log `oap-083-17-a-historical-four-1.log`).
- Full owned frozen native integration suite:
  `PGHOST=::1 PGPORT=5432 uv run --frozen pytest services/backend/tests/integration -q -p no:cacheprovider`
  -> run 1 (diagnostic, pre-repair source): `4 failed, 482 passed in
  4777.06s` (log `oap-083-17-a-full-integration-1.log`; the four
  failures are listed above and were all repaired before run 2).
  -> run 2 (FINAL source, fresh serial run): native pytest summary
  `486 passed in 4989.94s (1:23:09)` with zero failure markers (log
  `oap-083-17-a-full-integration-2.log`, sha256
  `0c00995484b778cbd23976977315ebd7fc561dc592a31a00f679f19fba0ed64f`;
  same native-capture note as the focused module: the summary line is
  the captured native result, the background wrapper's trailing
  exit-echo was lost to session reaping). All four repaired historical
  downgrade tests and the new module's six tests are inside this run.
- `uv run --frozen pytest services/backend/tests/unit tests/repository -q -p no:cacheprovider` -> 947 passed, 3 warnings, 29 subtests passed in 37.59s, native exit 0, re-run on the final source (log `oap-083-17-a-final-unitrepo.log`; includes the updated byte-pinned foundation CI test with the eleventh TC module path).
- `uv lock --check` -> resolved, exit 0.
- `uv run --frozen ruff check services/backend tests/repository tools` -> all checks passed; `uv run --frozen ruff format --check services/backend tests/repository tools` -> 368 files already formatted (both on the final source; log `oap-083-17-a-final-ruff.log`).
- `uv run --frozen mypy` -> success, no issues found in 346 source files (final source).
- `uv build --out-dir /tmp/slaif-agent-site-distributions` -> sdist + wheel built, exit 0.
- All ten `uv run --frozen python -m slaif_agent_site.<module> --check` process smokes (control_api, editor_api, agent_api, render_api, mcp_adapter, media_service, review_worker, scheduler, media_gc, bootstrap) -> exit 0 each.
- The `uv build` and process-smoke results were re-verified on the final source (no product source changed after the implementation commit; the two repair commits touched integration tests and the e2e spec only).
- Node (Node v24.22.0, pnpm 11.22.0, frozen lock): `pnpm install --frozen-lockfile` -> 0; `pnpm lint` -> 0; `pnpm typecheck` -> 0; `pnpm test` -> 0; `pnpm build` -> 0; `pnpm licenses list --json` -> 0 (log `oap-083-17-a-node-1.log`). `pnpm format:check` on the FIRST set pass exited 1 against the newly appended spec (diagnostic: that byte state was never the pushed subject); the prettier reflow of the appended case is zero-semantic, and `pnpm format:check` on the final pushed bytes -> 0 (log `oap-083-17-a-node-format-final.log`). After the review-surface oracle repair (commit `83de5ca...`), the frozen Node gate was re-run on the final bytes with the installed Node v24 bin on PATH: `pnpm install --frozen-lockfile` -> 0, `pnpm lint` -> 0, `pnpm format:check` -> 0, `pnpm typecheck` -> 0, `pnpm test` -> 0, `pnpm build` -> 0, `pnpm licenses list --json` -> 0 (logs `oap-083-17-a-node-gates-2.log`, `oap-083-17-a-node-final-test.log`, `oap-083-17-a-node-final-build.log`).
- Preparation: `python -m compileall -q tools tests/repository` -> exit 0; `python -m unittest discover -s tests/repository -p 'test_*.py'` -> OK (23 tests); `python tools/check_repository.py` -> PASS repository policy; `python tools/check_mermaid.py` -> PASS (16 diagrams in 3 files, 670 Markdown files scanned, pinned CLI 11.16.0) — including the exact retry with the already-installed Node v24 bin on PATH (log `oap-083-17-a-mermaid-2.log`, `PASS Mermaid rendering: 16 diagram(s) in 3 file(s); 670 Markdown file(s) scanned; CLI 11.16.0`, exit 0); `npx --yes markdownlint-cli2@0.23.2 "**/*.md"` -> 0 issues in 661 files, exit 0.

## GitHub CI (per-head runs, exact states)

- Run 46276265020 (head `c9c7f66c96ee23cb3af3bff07e21a76b3bf85cfe`,
  first implementation push): FAILURE. Compose and edge packaging
  (job 141388089450) failed on the new review-surface case's broken
  psql oracle after the four existing cases passed; Foundation PG
  Group B PostgreSQL 14-18 (jobs 141388089408/499/501/590/421) failed
  with exactly the two pre-084 re-review downgrade tests each (`2
  failed, 82 passed` in the affected step, PG18: 443.31s); the five
  `Foundation PostgreSQL 14-18` waiter jobs failed by propagation. All
  other jobs succeeded (Dependency review; Python 3.12/3.13/3.14
  quality and package; Foundation PG Group A PostgreSQL 14-18;
  Markdown; Repository policy; Mermaid; Node contracts; Supply-chain
  evidence). CodeQL run 46276265077 on the same head: SUCCESS (all
  three analyses and the rollup).
- Run 46281695669 (head `83de5cac7cf8151e244d770d00e8899e2473c066`,
  after the review-surface oracle and re-review fixture repairs):
  FAILURE, narrowed. Compose and edge packaging SUCCEEDED (16:02:01Z
  to 16:17:02Z); all Foundation PG Group A PostgreSQL 14-18, all
  static jobs and Supply-chain evidence SUCCEEDED. Foundation PG
  Group B PostgreSQL 14-18 failed with exactly the two remaining
  pre-084 historical tests each (PG18: `2 failed, 83 passed in
  568.07s` — `test_retention_authority_boundaries_and_downgrade_ratchet`
  and `test_quiescent_078_to_079_upgrade_preserves_history`, both the
  same captured-empty companion root cause); the five waiter jobs
  failed by propagation. CodeQL run 46281695670 on the same head:
  SUCCESS.
- Runs 46284953447 (workflow) and 46284953438 (CodeQL) (head
  `87f682d786d6b96f38fdbff39aee5ac85af0fc85`, the final
  implementation head, after the remaining historical fixture-shape
  repairs): SUCCESS. Workflow run 46284953447: all 25 jobs
  successful — Compose and edge packaging (16:36:22Z to 16:52:38Z,
  the public NGINX matrix including the new review-surface case),
  Dependency review, Foundation PG Group A PostgreSQL 14-18,
  Foundation PG Group B PostgreSQL 14-18 (the new module running
  unfiltered as the eleventh TC module path), the five
  `Foundation PostgreSQL 14-18` waiter jobs, Markdown, Mermaid, Node
  contracts, Python 3.12/3.13/3.14 quality and package, Repository
  policy, and Supply-chain evidence. CodeQL run 46284953438 on the
  same head: SUCCESS (all three analyses and the rollup). PR #129
  check rollup at the final head: 30 passed / 0 failed; headRefOid
  `87f682d786d6b96f38fdbff39aee5ac85af0fc85`, state OPEN, isDraft
  true, mergeStateStatus CLEAN.

## GitHub CI (final report head)

The report-only SELF commit (this commit, whose sole parent is the
implementation head `87f682d786d6b96f38fdbff39aee5ac85af0fc85`) is
the final PR head. Its CI runs are triggered by the report push.
Following the established convention, this report records the exact
states observed for the literal implementation head before the
report commit; strategy independently waits and verifies the
report-head runs. Pending/missing/cancelled/failed is never reported
as success. Every required check identity (the 20 matching-app
required checks, the ten actual PG14-18 matrix jobs, Compose,
supply-chain) is defined in the workflow and demonstrated on the
implementation head of this same branch; the report commit changes
only this report file.

## Local setup and dependencies

- uv `0.12.5`, `uv run --frozen` / `uv sync --frozen` only; lock unchanged (`uv lock --check` clean).
- Owned disposable PostgreSQL 18.6 with per-run generated local authentication material (loopback-only); no foreign cluster, service or Docker touched; the stopped 083/15 and 083/16 fixtures left offline; no credentials or fixture secrets in any output, log or committed file.
- Node v24.22.0, pnpm `11.22.0`, TypeScript and the full frozen dependency closure unchanged.
- No new production dependency, no SDK or foundation change, no network egress beyond the standard tooling (GitHub, npm registry, the pinned Mermaid CLI).

## Documentation

- `docs/TESTING.md`: new "Retained collection projection inputs (083/17)" section describing the six real native tests (the real HTTP lifecycle with all four human routes, the three-way read-state distinction, the binding refusals, the exact canonical byte measurement over the migration's own shared projection, the atomic late-fault rollback, the authority and conditional downgrade), the public NGINX case in the existing review-surface project, and the module's position as the eleventh exact TC module path of the PG14-18 Group B children.
- `docs/SECURITY.md`: new 083/17 section describing the same-transaction capture after the snapshot and companion staging (reviewed-set-only selection, the nine-key journal/manifest cross-check, the refusal of known inconsistent candidates), the pre-aggregation budgets and post-assembly equality on the shared record projection, the one authorized read boundary (uniform 404, three-way distinction, exact read-back validation, companion digest re-check), the zero-role grant surface, and the conditional downgrade behind the existing 081 ratchet.

## Credential hygiene

- Verification commands in this report are value-free: no password
  assignment, no database URL containing credentials, no capability,
  no authorization value, no cookie and no secret appears in this
  document or in any log produced this round.
- The per-run fixture credential was generated for this round, used
  only through the test process environment, and is not recorded.
- The owned fixture is stopped once verification and evidence are
  complete (pg_ctl fast shutdown; no server process and no loopback
  listener remain).

## Confirmations

- One fresh draft PR (#129) for this increment; no second PR; forward-only history; no merge or auto-merge by the executor.
- The activated order and `oap/active` bytes are committed byte-exact with the implementation; previous orders/reports/active history untouched.
- No public endpoint beyond the one authorized read on the existing review boundary, no authorization loosening, no foundation dependency change, no release or readiness claim.
- Only owned disposable resources used (the `/tmp/oap-083-17-a-pg` PG18 fixture and /tmp scratch logs); no external service, no broad deletion.
- The complete local owned frozen verification set ran on the final implementation subject; the CI states above are the authoritative final-head evidence.
- `COMPLETE`/`OK` in this report is a delivery statement, not an acceptance; strategic review owns acceptance and merge.

## Limitations and remaining scope

- The retained evidence is the 083/16 field input records of the
  exact reviewed operation set: no field producer origin
  attribution, no other query inputs (filter/sort references), no
  other Agent or Editor producers, no generalized causal closure,
  no selective acceptance changes, no approval or re-review
  redesign (per the order's D5 limits).
- The pre-aggregation boundary gates (256 exact candidates, the
  1 MiB envelope) are the reviewed production migration
  statements; the native module proves the binding refusals, the
  atomic rollback, the authority surface, the downgrade contract
  and the EXACT canonical byte measurement over real reviewed
  operations (the measurement the gates consume), not a synthetic
  boundary crossing.
- The public NGINX case rides the existing `review-surface`
  Playwright project (19-project matrix, six device profiles,
  unchanged); it is exercised in the Compose gate, not locally.
- Objective 083 remains PARTIAL (this increment is in flight
  pending strategic review of PR #129); 084's remaining scope stays
  open per the reconciled ledgers.
