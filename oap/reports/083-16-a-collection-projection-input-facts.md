# OAP round 083-16-a report — deliver collection projection input facts with clean evidence

- Round: `083-16-a` (Objective 083, increment 083/16), `CREATED_NEW_PR`
- Order: `oap/orders/083-16-a-collection-projection-input-facts.md` (6270 bytes, sha256 `4e38f55d23897c1b9640f500e57dc21d66a18d20e082b2cef62c2d2f365ea303`), committed byte-exact with the implementation
- `oap/active` committed as exactly `083-16-a` + LF (9 bytes, sha256 `3fb04efe4d87be3971c09ac5f23aba48af9a513396b2dbdb7e6b22a4947b40f5`)
- Status: COMPLETE (local gates complete; final-head GitHub CI authoritative: see states below)
- Repo: `ulfe-lmi/slaif-agent-site`
- Base: verified protected remote `main` `2bcd92a693da9f856f48cd1bd0464433176c3bfc` (PR #126 / 084/2 merged)
- Branch: `oap/083-16-a-collection-projection-input-facts`
- PR: #128 <https://github.com/ulfe-lmi/slaif-agent-site/pull/128> (draft, the single fresh replacement PR for this increment; the closed unmerged PR #127 and its branch are historical and share no ancestry with this branch)
- Starting remote SHA: `2bcd92a693da9f856f48cd1bd0464433176c3bfc`
- Implementation head SHA (report parent): `e1d64ec369f3e12fac95c4d899dd0b2fa2f6141f`
- Pushed commits: `e1d64ec369f3e12fac95c4d899dd0b2fa2f6141f` (implementation, 27 paths), plus the report-only commit whose sole parent is `e1d64ec369f3e12fac95c4d899dd0b2fa2f6141f`

Implementation head SHA: e1d64ec369f3e12fac95c4d899dd0b2fa2f6141f

Report publication commit: SELF

## What this increment does

RECORDS the actual semantic inputs used by Agent collection
projection validation. This is the re-delivery, on a fresh branch and
PR, of the scoped implementation of the abandoned 083/15 round
(PR #127 closed unmerged because its report embedded a fixture
credential in a verification command line). The content diff of the
independently reviewed implementation `575ed834a911204b735d3cfd60723002fbf65e58`
against verified main was transferred; the only content deltas are
the round-identity references (083-15-a -> 083-16-a, including test
names and fixture labels) and the ledger reconciliation. Every other
byte of the transferred source, tests, CI pin and docs equals the
reviewed implementation.

In the existing Agent collection-view create route, an explicit field
projection (`{"fields": [...]}`) is validated by the 056 wrapper
resolving the requested field keys against the effective field
definitions of the creating workspace; the parent definition version
and stored field keys alone cannot identify the actual field state
the validator observed. This increment makes the deciding read
authoritative: the re-emitted 048 create definer delegates to a new
private create-only variant of the 056 wrapper whose
explicit-projection branch performs the existing shape, bounds,
existence, reserved-name and localized checks in the same bounded
per-field validation loop and returns the exact field records that
loop used (field id, key, definition version and the
validator-relevant `localized` fact — including the localized-skip
decision rows). The captured records are stored as ONE bounded
`collection-view-field-input/v1` row per covered operation in
`audit.collection_view_field_input` in the SAME transaction as the
COW view write, the family audit row and the 078 trusted completion,
under the transaction-scoped advisory lock on the operation id (the
same key as the 078 completion journal), so the two locks compose.

A stored EMPTY array means an explicit empty projection; NO record
means the operation is uncovered or historical (a projection without
a `fields` key, the update and Editor entry points, and pre-083
operations all leave no rows). No record can commit unbound: a
DEFERRABLE INITIALLY DEFERRED constraint trigger re-checks at COMMIT
time that the same operation carries a genuine completed 078
completion (the exact `audit.mutation_completion` row, the matching
`audit.agent_mutation` row and the completed family ledger
reservation) and a well-formed member shape, refusing and rolling
the staged view write and the record back together otherwise. The
historical shared validator is untouched for the update definer and
all other callers; 048 still stores the raw projection unchanged
and 056 narrows only the projection delegated to its base
validator — both semantics preserved.

No HTTP API, no public endpoint, no grant surface beyond the
re-secured create definer (the exact 048 surface), no capability,
quota or scope change and no foundation change. The downgrade is a
SAFE CONDITIONAL rollback: an empty table restores the legacy 048
create body (byte-identical apart from the declared result type,
which the online migration preserves exactly from the existing
definer bound to the 048 signature via `to_regprocedure`) with its
exact grant surface; recorded facts ratchet the downgrade
(`COLLECTION_VIEW_FIELD_INPUT_DOWNGRADE_UNSUPPORTED`, P0001) with an
ACCESS EXCLUSIVE facts-table lock held across the emptiness test and
the drop, and the bootstrap operator path carries the matching
conditional preflight after the existing 081 guard.

## Files changed (27)

Product:

- `services/backend/src/slaif_agent_site/db/alembic/versions/083_001_collection_view_field_input.py` (NEW, 617 lines) — the facts table (bounded shape: at most 16 members, at most 8192 octets, version-pinned), the owner-only deferred check function and constraint trigger, the private create-only validator variant derived from the committed 056 source with the single-occurrence anchors, the re-emitted 048 create definer with the bounded capture at the deciding seam (facts return, one record INSERT, the `COLLECTION_VIEW_FIELD_INPUT_CONTEXT` 22023 context refusal), the preserved-declared-result-type handling (offline SQL keeps the original declaration; online reads `pg_get_function_result` bound to the exact 048 signature and refuses a missing definer), and the safe conditional downgrade.
- `services/backend/src/slaif_agent_site/bootstrap/service.py` (+40) — the operator-path conditional downgrade preflight (`_assert_collection_view_field_input_downgrade`), wired after the existing 081 guard so the existing refusal ordering and messages are unchanged.

Native tests (owned disposable PG18, function-scoped fixture):

- `services/backend/tests/integration/cv_field_input_fixture.py` (NEW, 412 lines) — `seed_field_input_pair`: real Agent HTTP seeding of one site/type with three fields (including an unreferenced `note_ref`), two genuine workspaces A/B with equal field-definition version counters and OPPOSITE effective `localized` values (a legal localized change in A, a compatible label edit retaining the original localization in B), real field PATCHes through the product route and validator, four distinct operations, and independent public re-reads (`FieldInputFacts`).
- `services/backend/tests/integration/test_collection_view_field_input.py` (NEW, 851 lines) — the four real native tests described below, with owner-only inspection queries, real provisioned-login authority checks and the legacy-site downgrade helpers.

Test pins and matrix:

- 14 integration modules — exact `082_001` -> `083_001` head pins only (no behavior change)
- `services/backend/tests/unit/test_control_database.py`, `services/backend/tests/unit/test_foundation_contract.py` — migration-graph and head pins including the new module
- `.github/workflows/ci.yml` (+1) — the new module appended unfiltered as the tenth exact module path of the trusted mutation-completion (TC) command in the existing PG14-18 Group B children
- `tests/repository/test_foundation_ci.py` (+1) — the same module added at the same position of the byte-pinned `_COMPLETION` list so the repository gate verifies the added coverage (23/23 repository tests pass)

Docs and OAP:

- `docs/TESTING.md` (+69) — new section "Collection projection field inputs (083/16)"
- `docs/SECURITY.md` (+93) — new section for the 083/16 boundary
- `oap/orders/083-16-a-collection-projection-input-facts.md` (NEW, byte-exact from the canonical transcript checkout)
- `oap/active` — `083-16-a` + LF
- `oap/INCREMENTS.md`, `oap/MVP-PROGRESS.md` — already-merged 084/2 recorded as accepted and merged in PR #126 at `2bcd92a693da9f856f48cd1bd0464433176c3bfc` on 2026-11-28 (both ledgers, historical prose preserved); the Objective-084 conflict-safe review proof recorded as covered by the accepted 084/1 (`f370c647fcca3e4a027b96dbb6d82575d817cbe5`) and 084/2 (`2bcd92a693da9f856f48cd1bd0464433176c3bfc`) increments plus the retained concurrency, authority and recovery regressions, with the remaining 084 scope open; 083/15 recorded as abandoned (PR #127 closed unmerged on 2026-11-29); 083/16 recorded in flight at `083-16-a` (branch, base `2bcd92a`); 083 stays open

## Exact observations by criterion (local native PG18, focused module)

The four real native tests on the fresh owned disposable cluster
(`test_collection_view_field_input.py`, all on the fresh function-scoped fixture, owner inspection only; the fixture's superuser credential is a per-run generated value held only in the test process environment):

1. `test_083_16a_captures_exact_projection_field_inputs` —
   exact capture (criterion 1/2/3). Real Agent HTTP creates in
   workspaces A and B (equal definition-version counters, opposite
   effective localized values) store exactly ONE
   `collection-view-field-input/v1` record per covered operation,
   bound to the exact operation, site, workspace, type and created
   view; the stored `projection_fields` is the exact set of field
   records the deciding validation used (field id, key, definition
   version, localized fact), including the localized-skip decision
   rows; the unreferenced type field never appears; the two
   workspaces' stored records prove the equal-counter divergence
   field-for-field, corroborated by the fixture's independent
   public re-reads. Field PATCHes commit no record. Explicit empty
   projection stores the exact empty array; a bare projection
   without a `fields` key stores no record; a domain-rejected
   unknown field answers 422 with no view, record or completion; a
   capability lacking `collection-view:create` answers 403 with no
   view, record or completion; a real view UPDATE goes through the
   update definer without adding or altering a record. The
   idempotent replay of the successful create under the same key
   returns the stored 201 with the original view and operation IDs
   and leaves the exact record and count unchanged. Every runtime
   principal (control, editor, agent, reviewer, review worker,
   public and preview readers, scheduler, media) is denied SELECT
   and INSERT on the facts table at its real provisioned login, and
   `has_function_privilege` is false for every runtime role on both
   the private validator and the deferred check function (only the
   owner holds table access).
2. `test_083_16a_late_rollback_leaves_no_state` — real late
   rollback (criterion 2). A fixture-only armed fault (installed
   before the request, restored on every exit) fires after the 078
   completion journal row is staged but before the mutation
   transaction commits: the request answers 503, the created view is
   absent from the in-workspace list (the seeded view remains), and
   no fact row or completion row was committed; the exact-once retry
   under the same idempotency key succeeds with 201 and records
   exactly once.
3. `test_083_16a_terminal_cleanup_preserves_facts` — durable
   per-operation facts through the terminal scenario (criterion
   2/3). The covered operation's record is read field-for-field
   before a real freeze + real human accept through the real review
   worker (freeze-ready workspaces seeded with the trusted 076
   version pin; `run_freeze_job` and `run_accept_job` both
   SUCCEEDED); after the terminal COW cleanup the workspace is
   ACCEPTED, the view is canonical, and the facts table still holds
   exactly that record, byte-for-byte.
4. `test_083_16a_downgrade_safe_conditional_and_ratchet` — safe
   conditional downgrade (criterion 2). Real migrations to the
   083_001 head (upgrade + COW reconcile): with an EMPTY facts table
   the direct one-step downgrade to 082_001 runs, restores the
   legacy 048 create body (no 083 additions in the served source)
   with its exact grant surface, and drops the trigger, check
   function, private validator and table; the restored legacy
   definer serves a real Agent create (a dedicated minimal site)
   without the facts table; a re-upgrade restores the capture
   surface. Once genuine records exist (the real seed pair), the
   operator downgrade refuses first at the existing 081 ratchet and
   the direct one-step downgrade raises
   `COLLECTION_VIEW_FIELD_INPUT_DOWNGRADE_UNSUPPORTED` (P0001)
   before any effect, leaving the head and every record exactly as
   found.

No deciding input was manufactured or directly rewritten after
baseline setup (the opposite localized values arise from legal
field PATCHes through the product route and validator before the
covered creates), and no credential, capability or fixture value
appears in any assertion or output (capability tokens are used only
as request headers and asserted by shape/status/fixed label where
asserted at all).

## Local verification (exact commands, owned disposable PG18)

Owned fixture: fresh disposable PostgreSQL 18.6 cluster created for
this round at `/tmp/oap-083-16-a-pg` (initdb, `listen_addresses='::1'`,
port 5432, owned Unix socket path). Its superuser credential was
generated for this run only (32 random URL-safe characters, stored in
a mode-0600 file and supplied to each test process through the
PGPASSWORD environment variable; the value is not recorded anywhere
in this report, in any log, or in any committed artifact). The
stopped 083/15 cluster at `/tmp/oap-083-15-a-pg` was left offline and
untouched. Single test runner at a time.

All commands below are value-free as written; the per-run superuser
credential was provided out-of-band to the test process environment
for the PG invocations.

- Focused module, final source:
  `PGHOST=::1 PGPORT=5432 uv run --frozen pytest services/backend/tests/integration/test_collection_view_field_input.py -q -p no:cacheprovider`
  -> 4 passed in 57.84s, native exit 0 (log `oap-083-16-a-module.log`).
- Full owned frozen native integration suite:
  `PGHOST=::1 PGPORT=5432 uv run --frozen pytest services/backend/tests/integration -q -p no:cacheprovider`
  -> 480 passed, 0 failed in 1:22:50 (log `oap-083-16-a-full-integration.log`, sha256 `dda6bf859fc5203324509eb7644198b94b944d8998060c5fcf926d8564625216`)
- `uv run --frozen pytest services/backend/tests/unit tests/repository -q -p no:cacheprovider` -> 947 passed, 29 subtests passed, native exit 0 (includes the updated byte-pinned foundation CI test, 23/23).
- `uv lock --check` -> resolved, exit 0.
- `uv run --frozen ruff check services/backend tests/repository tools` -> all checks passed; `uv run --frozen ruff format --check services/backend tests/repository tools` -> 365 files already formatted.
- `uv run --frozen mypy` -> success, no issues found in 343 source files.
- `uv build --out-dir /tmp/slaif-agent-site-distributions` -> sdist + wheel built, exit 0.
- All ten `uv run --frozen python -m slaif_agent_site.<module> --check` process smokes (control_api, editor_api, agent_api, render_api, mcp_adapter, media_service, review_worker, scheduler, media_gc, bootstrap) -> exit 0 each.
- Node (Node v24.22.0, pnpm 11.22.0, frozen lock): `pnpm install --frozen-lockfile`, `pnpm lint`, `pnpm format:check`, `pnpm typecheck`, `pnpm test`, `pnpm build`, `pnpm licenses list --json` -> all native exit 0 (log `oap-083-16-a-node-gates.log`).
- Preparation: `python -m compileall -q tools tests/repository` -> exit 0; `python -m unittest discover -s tests/repository -p 'test_*.py'` -> OK (23 tests); `python tools/check_repository.py` -> PASS repository policy; `python tools/check_mermaid.py` -> PASS (16 diagrams in 3 files, 668 Markdown files scanned, pinned CLI 11.16.0); `npx --yes markdownlint-cli2@0.23.2 "**/*.md"` -> 0 issues in 659 files, exit 0.

## GitHub CI (implementation head `e1d64ec369f3e12fac95c4d899dd0b2fa2f6141f`)

CI run `46245502645` and CodeQL run `46245502532` on the PR
branch (pull_request trigger), both completed/success on the
implementation head:

CI jobs (25 total, all success):

- Compose and edge packaging — success
- Dependency review — success
- Foundation PG Group A PostgreSQL 14 — success
- Foundation PG Group A PostgreSQL 15 — success
- Foundation PG Group A PostgreSQL 16 — success
- Foundation PG Group A PostgreSQL 17 — success
- Foundation PG Group A PostgreSQL 18 — success
- Foundation PG Group B PostgreSQL 14 — success
- Foundation PG Group B PostgreSQL 15 — success
- Foundation PG Group B PostgreSQL 16 — success
- Foundation PG Group B PostgreSQL 17 — success
- Foundation PG Group B PostgreSQL 18 — success
- Foundation PostgreSQL 14 — success
- Foundation PostgreSQL 15 — success
- Foundation PostgreSQL 16 — success
- Foundation PostgreSQL 17 — success
- Foundation PostgreSQL 18 — success
- Markdown — success
- Mermaid — success
- Node contracts — success
- Python 3.12 quality and package — success
- Python 3.13 quality and package — success
- Python 3.14 quality and package — success
- Repository policy — success
- Supply-chain evidence — success

CodeQL: success (run 46245502532, all four analyses); PR check
rollup 30/30 checks SUCCESS (the 25 CI jobs plus the CodeQL suite
checks).

Supply-chain evidence job: SUCCESS on the implementation head — six
images, zero Critical (the accepted high-severity set unchanged),
checksums OK (artifact `15304166090`). Compose and edge packaging
job: SUCCESS (19 projects / six device targets, the existing matrix
unchanged). The ten actual PostgreSQL 14-18 matrix children
(Group A + Group B) all succeeded with the new module running
unfiltered as the tenth exact TC module path in the Group B
children, and the five Foundation PostgreSQL fail-closed
aggregators are green.

## GitHub CI (final report head)

The report-only SELF commit (this commit, whose sole parent is the
implementation head `e1d64ec369f3e12fac95c4d899dd0b2fa2f6141f`) is
the final PR head. Its CI runs are triggered by the report push.
Following the established convention (083-14-a), this report records
the exact states observed for the literal implementation head before
the report commit; strategy independently waits and verifies the
report-head runs. Pending/missing/cancelled/failed is never reported
as success. Every required check identity (the 20 matching-app
required checks, the ten actual PG14-18 matrix jobs, Compose,
supply-chain) is defined in the workflow and was demonstrated green
on the implementation head of this same branch; the report commit
changes only this report file.

## Local setup and dependencies

- uv `0.12.5`, `uv run --frozen` / `uv sync --frozen` only; lock unchanged (`uv lock --check` clean).
- Fresh owned disposable PostgreSQL 18.6 with per-run generated local authentication material (loopback-only); no foreign cluster, service or Docker touched; the stopped 083/15 fixture left offline; no credentials or fixture secrets in any output, log or committed file.
- Node v24.22.0, pnpm `11.22.0`, TypeScript and the full frozen dependency closure unchanged.
- No new production dependency, no SDK or foundation change, no network egress beyond the standard tooling (GitHub, npm registry, the pinned Mermaid CLI).

## Documentation

- `docs/TESTING.md`: new "Collection projection field inputs (083/16)" section describing the four real native tests, the covered semantics (explicit empty vs uncovered/historical), the replay/UPDATE non-capture behavior, the authority denials, the late rollback, the terminal cleanup and the safe conditional downgrade, and the module's position as the tenth exact TC module path of the PG14-18 Group B children.
- `docs/SECURITY.md`: new 083/16 section describing the same-transaction capture at the deciding seam (authoritative loop, no redundant projection reads), the commit-time completion binding and malformed-shape refusal, the exact grant surface (owner-only table/check function/private validator, exact 048 create EXECUTE surface), the runtime principal denials, and the safe conditional downgrade contract with the recorded-facts ratchet.

## Credential hygiene

- Verification commands in this report are value-free: no password
  assignment, no database URL containing credentials, no capability,
  no authorization value, no cookie and no secret appears in this
  document or in any log produced this round.
- The per-run fixture credential was generated for this round, used
  only through the test process environment, and is not recorded.
- The rejected 083/15 report and its command lines were not copied.
- The owned fixture is stopped once verification and evidence are
  complete (pg_ctl fast shutdown; no server process and no loopback
  listener remain).

## Confirmations

- One fresh draft PR (#128) for this increment; no second PR; forward-only history; no merge or auto-merge by the executor; the closed unmerged PR #127 branch and commits remain historical and share no ancestry with this branch.
- The activated order and `oap/active` bytes are committed byte-exact with the implementation; previous orders/reports/active history untouched.
- No public endpoint, no authorization loosening, no foundation dependency change, no release or readiness claim.
- Only owned disposable resources used (the fresh `/tmp/oap-083-16-a-pg` PG18 fixture and /tmp scratch logs); no external service, no broad deletion.
- The complete local owned frozen verification set ran on the final implementation subject; the CI states above are the authoritative final-head evidence.
- `COMPLETE`/`OK` in this report is a delivery statement, not an acceptance; strategic review owns acceptance and merge.

## Limitations and remaining scope

- Capture is limited to explicit field projections on Agent collection-view creation. Field producer origin attribution, filter and sort references, the update and Editor paths, generalized dependency closure, and immutable review binding with an authorized read for this new fact family remain separate scope (per the order).
- The facts are product-owned evidence for the consuming operation; they are not an input to any approval and are not exposed through any endpoint.
- Objective 083 remains PARTIAL (this increment is in flight pending strategic review of PR #128); 083/15 is abandoned; 084's remaining scope stays open per the reconciled ledgers.
