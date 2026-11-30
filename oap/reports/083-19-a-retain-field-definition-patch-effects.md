# OAP Coding-Agent Report — 083-19-a

## Work order

- Round: `083-19-a` (objective 083, increment 083/19, `CREATE_NEW_PR`)
- Order: `oap/orders/083-19-a-retain-field-definition-patch-effects.md`
  (SHA256 180562db164a90f56e3e44e9da58d60c1f6be853234f4edb504d7e907fbc1f99,
  committed byte-for-byte with the implementation)
- Base: verified GitHub `main` `737269580090189f23e9da7c3c877e0058f095e4`

## Status

COMPLETE

## PR mode

CREATED_NEW_PR (draft, open; strategy accepts and merges)

## Executive summary

Increment 083/19 retains the 083/18 field-definition PATCH row effects
admitted into one authorized immutable review. New revision `086_001`
adds `control.field_definition_review_retention` (schema version
`retained-field-definition-patch-effects/v1`), one immutable bounded
envelope per review: the versioned facts array of the 085_001
`field-definition-patch-row-effect/v1` records of the exact reviewed
operation set, bound to the exact site, workspace, snapshot ID and
digest and the manifest digest, with the exact count, canonical byte
count and digest measured before aggregation from one shared record
projection and a single canonical serialization pass. The worker-only
capture definer
(`control.slaif_review_retain_field_definition_patch_effects`) runs in
the real review worker's existing locked freeze transaction after the
snapshot, companion and REVIEW transition and the 081/084 companion
captures; it selects candidates by the reviewed operation set alone
(no site/workspace pre-filter) and cross-checks every candidate
against BOTH trusted sources — the actual completed 078 journal row
and the companion's completion identity — refusing a known
inconsistent candidate (`FIELD_DEFINITION_RETENTION_BINDING_MISMATCH`,
P0001) rather than silently omitting it. A read definer
(`control.slaif_review_field_definition_patch_effects_read`) is exposed
only through the one new human Control GET on the existing site
workspace review boundary (current pointer, or the exact stored
snapshot by ID), distinguishing `unavailable`/`pre_feature_snapshot`
from a genuinely captured empty set, revalidating the stored envelope
at read time, and mapping every gate failure to the uniform 404
class. Storage is owner-only (no runtime role holds any table
privilege); downgrade is the safe conditional refusal (P0001
`FIELD_DEFINITION_RETENTION_DOWNGRADE_UNSUPPORTED` under an ACCESS
EXCLUSIVE lock when rows exist) with the operator preflight added
immediately after the existing 085 guard. All four observable
contract criteria are proven with real Agent and human Control HTTP
and the actual freeze and terminal workers on a native owned
PostgreSQL 18 fixture (six new native tests, one new NGINX
review-surface E2E case), one complete owned frozen native suite run
on the exact final implementation tree passed, and the draft PR's
protected CI (including the PG14-18 matrix with the new module as the
thirteenth TC path) is the authoritative remote record.

## Authoritative GitHub state

- Repository: `ulfe-lmi/slaif-agent-site`
- PR: #131 (draft, OPEN) — <https://github.com/ulfe-lmi/slaif-agent-site/pull/131>
- Base: `main`
- Head branch: `oap/083-19-a-retain-field-definition-patch-effects`
- Starting remote SHA (verified main): 737269580090189f23e9da7c3c877e0058f095e4
- Implementation head SHA: 0adb08b26f24fdf14c87232841440d322cf2a067
- Report publication commit: SELF
- Remote PR head after publication: SELF
- Pushed implementation commits (forward-only, no amend):
  - d1d8c6a (oap(083-19-a): retain field-definition PATCH effects in
    immutable reviews) — the scoped implementation plus the
    byte-for-byte order and `oap/active`
  - 0adb08b (oap(083-19-a): clarify the reviewed-no-fact and
    binding-refusal docs) — docs-only plus one test docstring hunk:
    the tree diff against d1d8c6a touches `docs/SECURITY.md`,
    `docs/TESTING.md` and the docstring of
    `test_binding_refusals_leave_no_partial_state` (27 insertions,
    19 deletions across three files); no product source, no test
    logic and no CI bytes changed (verified by diff: the test-file
    hunk is the docstring only)
- New PR created: yes; second PR: no
- Merge: NO (strategy alone accepts and merges)

## Changes made

1. `services/backend/src/slaif_agent_site/db/alembic/versions/086_001_retained_field_definition_patch_effects.py`
   (new, 854 lines): the `control.field_definition_review_retention`
   table (snapshot PK → `control.review_snapshot`, site, workspace,
   schema version, snapshot digest, operation manifest digest, facts
   jsonb, fact count, facts bytes, facts digest; CHECKs including
   `fact_count = jsonb_array_length(facts) AND fact_count <= 256` and
   the 1 MiB byte ceiling), the worker-only capture definer, the
   control-only STABLE read definer, and the guarded downgrade.
   Selection is by the companion's stored reviewed operation IDs
   alone; every selected record is cross-checked field-for-field
   against the actual completed 078 journal row (family `agent`, the
   reviewed site and workspace, the fact's capability, resource type
   `field_definition`, resource the updated field, disposition
   `completed`) and against the companion's completion identity of
   that exact operation. Count (256 ceiling) and the exact canonical
   byte total (1 MiB envelope) are measured before
   `jsonb_agg`, from one shared record projection text consumed by
   two statements; the assembled array is serialized exactly once
   and the same bytes feed the length, the digest, the INSERT and
   the RETURN, with the stored post-assembly count equal to the
   pre-assembly count. The downgrade takes ACCESS EXCLUSIVE across
   the emptiness check and the drop, refuses with rows (P0001
   `FIELD_DEFINITION_RETENTION_DOWNGRADE_UNSUPPORTED`), and when
   empty drops exactly the read definer, the capture definer and the
   table.
2. `services/backend/src/slaif_agent_site/review_worker/freeze_job.py`:
   the new `field_retention` phase (step 6d) in the existing locked
   freeze transaction after the 081/084 companion captures, with
   `FIELD_DEFINITION_RETENTION_FAILED` in the phase error-code map,
   so a refusal rolls back the whole freeze (no partial review
   state; the workspace stays FREEZING).
3. `services/backend/src/slaif_agent_site/db/privileges.py`:
   `RETAINED_FIELD_DEFINITION_PATCH_EFFECTS_HEAD = 86` with the
   phase-guarded EXECUTE grants (capture definer to
   `slaif_review_worker` only, read definer to `slaif_control` only)
   and the owner-only table (no runtime role holds any table
   privilege), plus the verifier entries for the new control
   objects.
4. `services/backend/src/slaif_agent_site/bootstrap/service.py`:
   `_assert_retained_field_definition_patch_effects_downgrade` in the
   operator preflight immediately after the existing 085 guard (the
   081 ratchet stays first).
5. `services/backend/src/slaif_agent_site/control_api/database.py`:
   `HUMAN_AGENT_WORKSPACE_FIELD_DEFINITION_PATCH_EFFECTS_READ_SQL`
   and the `human_agent_workspace_review_field_definition_patch_effects_read`
   wrapper on the existing control database.
6. `services/backend/src/slaif_agent_site/control_api/workspace_http.py`:
   the one new GET `/{workspace_id}/review/field-definition-patch-effects/`
   on the existing site workspace review boundary — same human
   membership gate and uniform 404 mapping as the review document and
   the 081/084 reads; without `snapshot_id` the CURRENT review
   follows the trusted pointer, with it the exact stored snapshot is
   bound (its site/workspace association checked against the
   snapshot row itself).
7. `services/backend/src/slaif_agent_site/control_api/route_policy.py`:
   the one new GET entry (registry total 201, control 39).
8. `services/backend/tests/integration/test_retained_field_definition_patch_effects.py`
   (new, six real native tests): the full lifecycle on the 083/16
   two-workspace pair fixture (equal counter advance, opposite
   `localized` images, one further label-only PATCH recording an
   unchanged flag at a further counter; real freeze, real B accept,
   A's durable stale refusal, real re-review, named A1 read after
   the pointer move with exact stored bytes/digest, real human
   discard terminal cleanup with the retained history and audit
   facts surviving; the denial matrix, malformed-snapshot 422 and
   side-effect-free fingerprint with the POST/PATCH/DELETE 405s);
   pre-feature `unavailable`/`pre_feature_snapshot` versus captured
   empty; the three binding-refusal corruptions (stored manifest
   identity → capture refusal plus the authorized named read
   uniformly unavailable through the read-time identity recheck;
   moved source fact and diverged capability → capture refusals
   only, the read checking the immutable stored envelope) with no
   partial state and the exact restore; the exact canonical byte
   measurement over a real three-Reviewed-PATCH set through the
   migration's own shared projection; the late AFTER-INSERT fault
   with full rollback and the retry capturing one correctly bound
   record; and the authority matrix plus the safe conditional
   downgrade (refuse with rows, empty drop, re-upgrade restoring the
   exact surface and grants).
9. `services/backend/tests/integration/pre086_retention_arrangement.py`
   (new, test-only): asserts the exact 086 companion shape per named
   snapshot (captured empty unless exact expected facts are given)
   before removing only those rows, so the four historical
   downgrade tests exercise their own target guards after the real
   084_001 head.
10. Historical test updates (head pins 085_001 → 086_001 where the
    current head is asserted, re-upgrade chain extensions with the
    final 086_001 step and retention-surface assertions, and the
    pre086 arrangements above): `test_agent_page_style.py`,
    `test_cache_outbox_consumer.py`, `test_control_database_integration.py`,
    `test_editable_domain_proof.py`, `test_media_workspace_privileges.py`,
    `test_reviewed_operation_binding_authority.py`,
    `test_heading_row_effects.py`, `test_human_agent_session_control.py`,
    `test_real_human_discard.py`, `test_database_bootstrap.py`,
    `test_collection_view_field_input.py`,
    `test_field_definition_patch_row_effects.py`,
    `test_retained_collection_projection_inputs.py` (exact-facts
    arrangement), `test_retained_heading_review_facts.py`,
    `test_same_workspace_re_review.py` (both downgrade tests),
    `test_trusted_completion_upgrade_preservation.py`.
11. Unit/contract updates: `test_foundation_contract.py` (086_001 in
    the inventory, `migration_heads() == ("086_001",)`, history lead,
    the new control read in the exact public-API set),
    `test_control_database.py` (readiness-oracle synthetic pairs
    updated to the 086_001 head, the deliberate different-head case
    preserved), `test_health_apps.py` (the new route in the exact
    route set), `test_route_policy.py` (201 total, control 39).
12. `tests/e2e/review-surface.spec.ts`: the new
    `review-surface-retained-field-patch-effects` public NGINX case
    (real Agent create + two field PATCHes, the pre-freeze psql
    oracle on the 085 facts read as one JSON value, the real freeze,
    the authorized current/named reads through NGINX against the psql
    snapshot and retention rows, the captured-empty second
    workspace, the uniform denial matrix, the side-effect-free
    fingerprint with the 405s). The 19-project matrix is unchanged.
13. `tests/repository/test_foundation_ci.py` and
    `.github/workflows/ci.yml`: the new module as the thirteenth
    exact TC module path in the Group B PG14-18 command.
14. Docs: `docs/SECURITY.md` and `docs/TESTING.md` gain the 083/19
    sections; `oap/INCREMENTS.md` and `oap/MVP-PROGRESS.md` record
    083/18 as accepted and merged in PR #130 at
    `737269580090189f23e9da7c3c877e0058f095e4` on 2026-11-29 (UTC
    merge date) and 083/19 as in flight at `083-19-a`.

## Files changed

38 files (3872 insertions, 138 deletions versus base):
`.github/workflows/ci.yml` (1), `docs/SECURITY.md` (92),
`docs/TESTING.md` (94), `oap/INCREMENTS.md` (4/3),
`oap/MVP-PROGRESS.md` (2/2), `oap/active` (1/1),
`oap/orders/083-19-a-retain-field-definition-patch-effects.md` (126,
new), `services/backend/src/slaif_agent_site/bootstrap/service.py`
(43), `services/backend/src/slaif_agent_site/control_api/database.py`
(38), `services/backend/src/slaif_agent_site/control_api/route_policy.py`
(6), `services/backend/src/slaif_agent_site/control_api/workspace_http.py`
(42), `services/backend/src/slaif_agent_site/db/alembic/versions/086_001_retained_field_definition_patch_effects.py`
(854, new), `services/backend/src/slaif_agent_site/db/privileges.py`
(115), `services/backend/src/slaif_agent_site/review_worker/freeze_job.py`
(17), `services/backend/tests/integration/pre086_retention_arrangement.py`
(105, new), `services/backend/tests/integration/test_agent_page_style.py`
(1/1), `services/backend/tests/integration/test_cache_outbox_consumer.py`
(1/1), `services/backend/tests/integration/test_collection_view_field_input.py`
(51/24), `services/backend/tests/integration/test_control_database_integration.py`
(5/5), `services/backend/tests/integration/test_database_bootstrap.py`
(9/9), `services/backend/tests/integration/test_editable_domain_proof.py`
(1/1), `services/backend/tests/integration/test_field_definition_patch_row_effects.py`
(40/11), `services/backend/tests/integration/test_heading_row_effects.py`
(1/1), `services/backend/tests/integration/test_human_agent_session_control.py`
(2/2), `services/backend/tests/integration/test_media_workspace_privileges.py`
(3/3), `services/backend/tests/integration/test_real_human_discard.py`
(1/1), `services/backend/tests/integration/test_retained_collection_projection_inputs.py`
(40/10), `services/backend/tests/integration/test_retained_field_definition_patch_effects.py`
(1654, new), `services/backend/tests/integration/test_retained_heading_review_facts.py`
(14/8), `services/backend/tests/integration/test_reviewed_operation_binding_authority.py`
(1/1), `services/backend/tests/integration/test_same_workspace_re_review.py`
(49/32), `services/backend/tests/integration/test_trusted_completion_upgrade_preservation.py`
(20/14), `services/backend/tests/unit/test_control_database.py` (6/5),
`services/backend/tests/unit/test_foundation_contract.py` (3/1),
`services/backend/tests/unit/test_health_apps.py` (1),
`services/backend/tests/unit/test_route_policy.py` (2/2),
`tests/e2e/review-surface.spec.ts` (426),
`tests/repository/test_foundation_ci.py` (1).

## Acceptance-criteria evidence

### Criterion 1 — retention inside the existing locked freeze transaction, exact binding, dual-source verification

`test_real_lifecycle_retains_exact_field_definition_patch_effects`
freezes workspace A through the real human Control freeze route and
the real worker run. The retention row exists for the exact stored
snapshot with `schema_version`
`retained-field-definition-patch-effects/v1`, the snapshot digest and
the manifest digest equal to the stored snapshot/manifest rows, and
exactly the two reviewed field-definition PATCH operations of A
(never the reviewed collection-view create, which is uncovered and
never retained; never B's sibling fact, which is excluded by the
reviewed operation set alone). The served images are the genuine
write-time values from the independent 085_001 audit rows (owner
oracle), not response-derived. `test_binding_refusals_leave_no_partial_state`
proves the dual-source cross-check: corrupting the stored manifest
completion identity principal, moving the source fact row to the
sibling workspace, or diverging its capability from the actual
completed 078 journal row each refuses the trusted capture with
`FIELD_DEFINITION_RETENTION_BINDING_MISMATCH` (P0001) before any
write, leaves the existing retention row byte-identical, and the
restore re-captures/serves the same set. The corrupted stored
manifest additionally makes the authorized named read uniformly
unavailable through the read-time identity recheck until the exact
stored bytes are restored.

### Criterion 2 — bounded immutable envelope, budgets before aggregation, late failure, downgrade

`test_canonical_byte_measurement_matches_retained_facts` re-measures
the exact pre-assembly canonical byte total over the migration's own
shared record projection for a real three-reviewed-PATCH set and
asserts the stored `facts_bytes` equals it, with the served array in
deterministic operation order and the stored (read-back verified)
count, bytes and digest. The 256-record ceiling and the 1 MiB byte
envelope are enforced in separate statements before `jsonb_agg`
(source order verified in the migration).
`test_freeze_fault_after_manifest_staging_rolls_back_atomically`
installs a fixture-owned AFTER INSERT trigger on the new table,
faults the real freeze after manifest staging, and proves the job
fails `FIELD_DEFINITION_RETENTION_FAILED` with the workspace still
FREEZING, the pointer unset, and no snapshot, manifest, 084
companion or 086 retention row surviving (the 085 facts intact); the
retry produces one correctly bound record.
`test_retention_authority_boundaries_and_downgrade` proves the
owner-only table (no runtime role privilege), the worker-only capture
and control-only read EXECUTE (proven by `has_function_privilege`
over every role and by real role logins' 42501 refusals), the
one-step downgrade refusal with rows (head and every row exactly as
found), the empty drop of exactly the read definer, capture definer
and table, and the re-upgrade restoring the exact surface and
grants.

### Criterion 3 — the one authorized Control read on the existing boundary

`test_pre_feature_unavailable_distinct_from_captured_empty` proves a
real freeze of a no-op workspace is `captured` with the exact empty
facts array (count 0, two canonical bytes, the `[]` digest) while the
same snapshot without its retention row is `unavailable` with the
`pre_feature_snapshot` reason; the review document is preserved in
both cases. The lifecycle test's denial matrix (reference read 404,
cross-workspace and unknown named snapshots, nonmember real and
random credentials, the parity site, a fresh ACTIVE workspace, the
malformed 422) and the side-effect-free fingerprint over three reads
plus the POST/PATCH/DELETE 405s exercise the read through the real
public route; invalid and invisible associations map to the uniform
404 class.

### Criterion 4 — real HTTP, real workers, two workspaces, pointer move and terminal cleanup, NGINX proof

The lifecycle fixture is the 083/16 pair: the same definition
counter advances to equal values with opposite `localized` images,
and one further real Agent label-only PATCH records an unchanged
flag at a further counter. Real human Control HTTP drives the
freeze, accept, re-review and discard; the real terminal worker
performs the cleanup. After B's accept publishes and A's stale
accept is durably refused, the real re-review names the new pointer
and the named A1 read serves the exact original bytes and digests;
the retained history of both A reviews and B's review (with the
audit facts) survives the real discard. The new NGINX
review-surface case (`review-surface-retained-field-patch-effects`)
proves the read through public NGINX against the psql snapshot and
retention rows, including the captured-empty second workspace and
the uniform denial matrix. The complete historical guard suite
(hist1/hist2 below) preserves every prior downgrade and retention
proof.

## Local verification

Owned disposable PostgreSQL 18.6 fixture (IPv6 loopback `::1`, port
5432, fresh private authentication material passed to test processes
via an admin env file never printed); single PG test runner at a
time on the cluster; the existing IPv4 loopback service was not
touched.

- Focused historical native selection (16 modules: the six
  arrangement-affected modules and the ten head-pin modules) on the
  owned fixture: hist1.log — 36 passed in 397.84s, EXIT=0;
  hist2.log — 142 passed in 990.53s, EXIT=0.
- New module on the final tree: 6 passed in 60.04s, EXIT=0
  (newmod1.log).
- Complete owned frozen native suite on implementation head d1d8c6a
  (started 2026-11-30 01:56:05 UTC, single runner): full1.log —
  498 passed in 4674.24s (1:17:54), FULL1_EXIT=0, no failure or error markers.
- Complete owned frozen native suite on the exact final
  implementation head 0adb08b26f24fdf14c87232841440d322cf2a067
  (the required exact-tree proof; the 0adb08b delta versus d1d8c6a
  is two docs files plus one test docstring hunk with no product
  source, test logic or CI bytes changed): full2.log —
  498 passed in 4392.77s (1:13:12), FULL2_EXIT=0, no failure or error markers, started 2026-11-30 03:14:16 UTC.
- Unit and repository: `uv run --frozen pytest
  services/backend/tests/unit tests/repository` — PASSED (947
  passed, 38.28s, UNIT_EXIT=0, unit1.log).
- Quality: `uv run --frozen ruff check services/backend
  tests/repository tools` — PASSED; `uv run --frozen ruff format
  --check services/backend tests/repository tools` — PASSED (374
  files already formatted, re-verified after the docs commit);
  `uv run --frozen mypy` — PASSED (no issues found in 352 source
  files); `uv lock --check` — PASSED; `uv sync --frozen --all-groups`
  — PASSED; `uv build --out-dir /tmp/slaif-agent-site-distributions`
  — PASSED (sdist+wheel). (An initial ruff failure on five files
  from the in-flight edits was repaired by applying the
  formatter's exact rewrap; all gates then passed on the final
  tree.)
- Node (exact pinned toolchain, Node 24.22.1 / pnpm 11.22.0 via the
  corepack bin shim; the npx wrapper in the 24.22.1 tarball is
  broken, so markdownlint/mermaid used the cached exact CLIs with
  the verified Node 24.22.0 interpreter per the established
  precedent): `pnpm install --frozen-lockfile`, `pnpm lint`,
  `pnpm format:check` (after one `prettier --write` on the new spec
  file), `pnpm typecheck`, `pnpm test`, `pnpm build`, `pnpm
  licenses list --json` — all PASSED (node-*.log; typecheck and
  test re-verified on the reformatted spec bytes).
- Preparation checks: `uv run --frozen python -m compileall -q
  tools tests/repository` — PASSED; `uv run --frozen python -m
  unittest discover -s tests/repository -p 'test_*.py'` — PASSED;
  `uv run --frozen python tools/check_repository.py` — PASSED;
  `uv run --frozen python tools/check_mermaid.py` — PASSED
  (16 diagrams in 3 files, 676 Markdown files scanned,
  exact CLI 11.16.0);
  markdownlint-cli2 0.23.2 over the full tree — PASSED (0 issues in
  668 files, re-run after the docs corrections).
- Process smokes (10 frozen `--check` modules) — all OK.
- Credential screen: the owned fixture password (48 octets) has
  zero occurrences in any changed file or local log (scanned
  byte-exact, value never printed); the only other matches were
  generic values (`postgres`, `5432`, `::1`, the local username in
  paths).
- Local setup: `uv 0.12.5`, frozen lock, disposable PG18 fixture as
  described; no hosted services, no production systems touched.

## GitHub CI / required checks

Observed at report time (authoritative remote record; distinct from
the local runs above):

- Implementation commit d1d8c6a: CI run 46337773305 —
  CANCELLED (superseded by the 0adb08b push to the same draft
  before completion); CodeQL run 46337773286 — SUCCESS.
- Final implementation head 0adb08b26f24fdf14c87232841440d322cf2a067:
  CI run 46338225760 — SUCCESS: all 26 jobs
  green, including the ten Group A/B matrix children (PG14-18),
  the five Foundation PostgreSQL gate aggregators, Repository
  policy, Dependency review, Markdown, Mermaid, Python 3.12/3.13/
  3.14 quality and package, Node contracts, Compose and edge
  packaging, and Supply-chain evidence; CodeQL run 46338225775 —
  SUCCESS.
- The report-head (SELF) commit reruns the same required gates; its
  states are recorded by strategy's independent watch and are
  distinguished here from the implementation-head observations.

## Documentation

`docs/SECURITY.md` and `docs/TESTING.md` carry the new 083/19
sections (the capture boundary and dual-source binding, the
pre-aggregation budgets and single serialization pass, the read
gate with `unavailable`/`pre_feature_snapshot` versus captured
empty, the owner-only storage and worker/control-only definers, the
tested downgrade behavior, the native test evidence, and the NGINX
case). The 083-19-a docs commit clarifies, per strategic review,
that a reviewed operation lacking a fact is still reviewed (it
contributes no retained fact; historical or uncovered edits are
possible) and that only the corrupted stored manifest is checked
through the read (the source-fact mutations are capture refusals;
the read checks the immutable stored envelope).
`oap/INCREMENTS.md` and `oap/MVP-PROGRESS.md` record 083/18 as
accepted and merged in PR #130 at
`737269580090189f23e9da7c3c877e0058f095e4` on 2026-11-29 and 083/19
as in flight at `083-19-a`. Markdownlint is clean on the amended
docs.

## Safety and scope confirmations

- One bounded increment, one draft PR, forward-only history; no
  merge, no second PR, no auto-merge.
- No new public API beyond the one authorized Control read on the
  existing workspace review boundary; no Editor or other producer
  coverage; no 083/14, 083/16 or 083/17 structure change; no
  publication/re-review, selection/approval, deployment, policy,
  dependency or release change; no private foundation SQL;
  historical migrations and guards untouched (the four historical
  downgrade tests were re-arranged with test-only pre086 shapes and
  all prior assertions preserved).
- No fixture passwords, capabilities or connection credentials
  appear in pane output, logs, the report or commits (the byte-exact
  credential screen above passes).
- Only the owned disposable fixture was used; it was stopped
  cleanly (fast shutdown) after the final native verification,
  with the IPv6 loopback listener removed and the existing IPv4
  service untouched. No production, hosted or foreign
  resource was touched.
- The canonical transcript checkout was left untouched.

## Known limitations / blockers

None. The owned PG18 fixture is local evidence; the GitHub PG14-18
matrix is the authoritative cross-version record. The full1 run was
executed on implementation commit d1d8c6a (before the docs-only
0adb08b commit) and is recorded as such; full2 on the exact final
head 0adb08b is the exact-tree full-suite proof.
