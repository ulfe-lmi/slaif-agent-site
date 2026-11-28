# OAP round 084-2-a report — publish independent Heading edits after human re-review

- Round: `084-2-a` (Objective 084, increment 084/2), `CREATED_NEW_PR`
- Order: `oap/orders/084-2-a-nonoverlapping-review-publication.md` (6742 bytes, sha256 `8380506575321d126a5f654f4cdb1206678114bbda0eececd5bc9b9008b855ed`), committed byte-exact with the implementation
- `oap/active` committed as exactly `084-2-a` + LF (8 bytes, sha256 `fadf64a1d26a4f05d3d5beed53d72af1df2ca113748345ba0e899be349d735b7`)
- Status: COMPLETE (local gates complete; final-head GitHub CI authoritative: see states below)
- Repo: `ulfe-lmi/slaif-agent-site`
- Base: verified remote `main` `b14330ebcc7e8b3a2e0d14ba2b184092fd32f481` (PR #125 / 080/1 merged)
- Branch: `oap/084-2-a-nonoverlapping-review-publication`
- PR: #126 <https://github.com/ulfe-lmi/slaif-agent-site/pull/126> (draft, single PR for this increment)
- Starting remote SHA: `b14330ebcc7e8b3a2e0d14ba2b184092fd32f481`
- Implementation head SHA (report parent): `34d74a824ab68c935add368acba15c8df501a7f8`
- Pushed commits: `1ad363daf8193dfeab8254d8d239221610bb6961` (implementation, 7 paths), `34d74a824ab68c935add368acba15c8df501a7f8` (review correction: public `/review/` renderer assertions + stored operation-manifest digest comparisons in the E2E spec, and the matching TESTING.md surface wording), plus the report-only commit whose sole parent is `34d74a824ab68c935add368acba15c8df501a7f8`

Implementation head SHA: 34d74a824ab68c935add368acba15c8df501a7f8

Report publication commit: SELF

## What this increment does

PROVES the positive path after an immutable review went stale. Two
same-site Agent workspaces W and X edit DISTINCT Heading rows at
canonical revision A; X's snapshot is approved first (canonical B);
W's stale A approval fails durably (`SITE_REVISION_CHANGED`) with no
publication, outbox or canonical mutation; the authorized human
re-review of W moves the trusted pointer to a B snapshot showing
X's published Heading and W's pending Heading; and W's B snapshot is
approved to the real worker's SUCCEEDED terminal under the existing
whole-session conflict policy, advancing the revision once from B to
C with both approved values public.

No product source changes were required: the positive path is
supported by the merged 084/1 re-review (082_001), the 083/14
retained heading facts (081_001) and the 083/12 reviewed-operation
binding (079_001). The delivery is scoped additions to the existing
integration and E2E fixtures plus ledger/doc reconciliation.

## Files changed (7)

Native tests:

- `services/backend/tests/integration/test_same_workspace_re_review.py` (+798) — new focused test `test_distinct_heading_re_review_positive_publication` (criteria 1-4) with helpers: `_facts_list` (JSONB fact decode, the existing project JSON-value pattern), `_capability_internal_id` (internal capability row id behind the public capability id), `_canonical_heading_texts` (shared public projection on canonical rows), `_agent_settings_0842`; the full criterion 1-4 lifecycle through real Control HTTP (workspace/capability/freeze/re-review/accept/review/heading-effects), real Agent HTTP PATCH, real worker claim/run (`slaif_review_job_claim` + `run_freeze_job`/`run_accept_job`) and read-only owner queries. The existing 084/1 tests in the module (including the `BASE_ROW_CHANGED` overlap proof) are unchanged and still pass.

E2E:

- `tests/e2e/freeze-review-snapshot.spec.ts` (+452) — new scenario `freeze-review-snapshot-distinct-heading-re-review-publication` in the existing `freeze-review-snapshot` spec (19-project matrix unchanged): a page with two Heading rows (one seeded, one seeded by the test), distinct Agent edits through real Agent HTTP PATCH, real human Control freeze/accept/re-review, the public site through the NGINX origin asserted at B (X published, W's baseline heading intact, W's pending marker absent) and at C (both approved values public), the authenticated NGINX review renderer exercised for W's A review before X's publication and for W's B review after the re-review (exact banner digests, coherent drift, rendered overlays), the exact-id internal Render review path serving both retained W snapshots, the retained heading-facts pointer and exact-snapshot reads proven through the authorized endpoint, the stored operation-manifest digest compared with the review-read value at freeze time, after the re-review and after the acceptance, the stale A approval durably refused, and the terminal publication counters, audit/outbox binding and snapshot byte-preservation asserted.

Docs:

- `docs/TESTING.md` (+70/-7, net +59 after the review correction) — new section "Independent Heading publication after re-review (084/2)"; the 084/1 section is preserved verbatim (the net diff is a pure addition)

OAP (exact bytes only):

- `oap/orders/084-2-a-nonoverlapping-review-publication.md` (NEW, byte-exact from the canonical transcript checkout)
- `oap/active` — `084-2-a` + LF
- `oap/INCREMENTS.md` — already-merged 080/1 recorded as accepted/merged in PR #125 at `b14330e` (it was stale "in flight at 080-a"), 084/2 row and history entries added as in flight at `084-2-a`
- `oap/MVP-PROGRESS.md` — same 080/1 reconciliation in the history paragraph and the 080 objective row (IN FLIGHT -> PARTIAL, 080/1 closed), 084/2 in flight appended to the 084 objective row; only 084/2 delivery recorded for this round

## Exact observations by criterion (local native PG18, focused test)

Criterion 1 (distinct rows, real surfaces, distinct A snapshots,
field-exact retained facts):

- Page seeded with two Heading rows at canonical revision A=0: the
  seeded row (level 1, "Accept", row_version 1) and a second row
  (level 1, "084/2 Baseline Two", row_version 1).
- W and X created through real human Control HTTP (201, status
  ACTIVE); bounded capabilities issued through real Control (201;
  the one-time `sas2_` token is asserted by shape only, the
  capability body never echoed).
- Real Agent HTTP PATCH (200) per workspace: W changed the seeded
  row to `{"level":2,"text":"084/2 W edit"}` and X changed the
  second row to `{"level":1,"text":"084/2 X edit"}`, each with
  `expected_row_version` 1; the public operation reads returned
  exactly `[w_op]` and `[x_op]`.
- Real freeze of both at A through the human definer + real worker
  claim (`slaif_review_job_claim`, kinds FREEZE/ACCEPT) +
  `run_freeze_job` SUCCEEDED. Both workspaces REVIEW with distinct
  snapshots, each `base_site_revision` A, each stored digest equal
  to the canonical payload hash.
- Distinct A snapshots: W's heading texts contain W's edit and the
  untouched baseline-two row (not "Accept"); X's contain X's edit
  and the untouched "Accept" row (not baseline two).
- Retained facts per snapshot, decoded from the stored JSONB and
  compared field by field: W's fact = `{operation_id: w_op,
  family: agent, component_id: seeded row, row_version_before: 1,
  row_version_after: 2, props_before: {level 1, "Accept"},
  props_after: {level 2, W edit}, principal_type: capability,
  principal_id: W's internal capability id}`; X's fact is the
  mirror for the second row.

Criterion 2 (X publishes to B; W's stale approval fails durably):

- X's A snapshot approved through real human Control accept (202),
  then real `run_accept_job` SUCCEEDED; canonical revision advanced
  once to B=1; X's row exactly `{level 1, X edit}|2`; W's row
  exactly the baseline `|1`; the shared public projection (real
  Render service on canonical rows via `slaif_public_reader`)
  still shows the baseline values.
- W's A-snapshot approval through the same real path: durable
  `FAILED|SITE_REVISION_CHANGED`, workspace back to REVIEW, the
  pointer still W's A snapshot, the stored payload hash unchanged,
  and zero delta in `audit.promotion`, `control.cache_outbox` and
  canonical rows. W's pending operation and original snapshot
  survive.

Criterion 3 (authorized re-review at B; retained history; old
approval refused):

- Real human Control re-review of W (202, status FREEZING) for its
  current A snapshot; the trusted pointer atomically moved to a
  new W snapshot with `base_site_revision` B, valid stored digest
  and coherent drift (equal true).
- The B snapshot shows X's published Heading AND W's pending
  Heading; its retained facts are bound to the new snapshot and
  equal W's original single-operation fact record (same operation,
  same principal).
- The prior W snapshot, its stored payload (canonical hash) and
  both digests remain byte-retained; the unqualified
  heading-effects read follows the pointer to the B snapshot, the
  exact-snapshot read for the A snapshot still returns its
  ORIGINAL retained facts, and the two agree.
- The old approval identity (W's A snapshot with its digests) is
  refused with 404 and creates no new approval job.

Criterion 4 (W's B snapshot publishes to C; terminal proof):

- Approving W's B snapshot with its exact current identity and
  both digests reached the real worker's SUCCEEDED terminal under
  the existing whole-session conflict policy (no product change).
- Canonical revision advanced once from B to C=2; the real public
  render shows exactly the two approved values; W's row version
  changed exactly once (1 -> 2) with W's approved props, X's
  canonical row and version remained exactly as at B (X edit|2).
- W's pending operation was consumed (public operations empty);
  the workspace is terminal ACCEPTED and its ACCEPT job
  SUCCEEDED with no error.
- Exactly one W `audit.promotion` row (snapshot = W's B snapshot,
  job, base B, new C, committed_operations 1,
  applied_operation_ids = [w_op]) and one W
  `control.cache_outbox` WORKSPACE_ACCEPTED event whose payload
  carries the exact snapshot id, digest, base B and new C; X's
  single audit row (A -> B) is unchanged.
- Both immutable W snapshots and their retained facts (payload
  canonical hashes and facts digests) remain unchanged after
  acceptance.

E2E (public NGINX subject, 19-project Compose matrix — CI):

- The same distinct-Heading scenario end to end; the public site
  through the NGINX origin is asserted at B (X_TEXT public, the
  original W baseline heading public, the pending W marker
  absent) and at C (both approved values public, both baselines
  gone); the authenticated `/review/<workspace>/` page is
  asserted for W's A review (banner digest = A digest, equal
  true, review render mode, W's Heading visible, X's absent)
  before X's publication and for W's B review (banner digest = B
  digest, equal true, both Headings visible) after the
  re-review; the exact-id internal Render review path serves both
  retained W snapshots; the stored operation-manifest digest is
  compared with the review-read value at freeze time, after the
  re-review and after the acceptance; the terminal publication
  counters, the W audit/outbox binding (`snapshot|B|C|1`), the
  single SUCCEEDED W ACCEPT job, both retention rows and both
  snapshot payload hashes are asserted.

## Local verification (exact commands, owned disposable PG18)

Environment: owned disposable PostgreSQL 18.6 cluster on
`[::1]:5432` (single-runner, no concurrent suites), uv 0.12.5,
Node v24.22.0, pnpm 11.22.0; fixture credentials stay in the test
process environment only.

- `uv lock --check` — pass
- `uv run --frozen ruff check services/backend tests/repository tools` — pass ("All checks passed!")
- `uv run --frozen ruff format --check services/backend tests/repository tools` — pass (362 files already formatted)
- `uv run --frozen mypy` — pass ("Success: no issues found in 340 source files")
- `uv run --frozen pytest services/backend/tests/unit tests/repository -q` — pass (947 passed, 29 subtests)
- `PGHOST=::1 PGPORT=5432 uv run --frozen pytest services/backend/tests/integration -q` — pass, native exit 0 (476 passed in 4723.78s / 1:18:43), including the new focused test and the unchanged 084/1 `BASE_ROW_CHANGED` overlap proof
- `uv build --out-dir /tmp/slaif-agent-site-distributions` — pass (wheel + sdist)
- Process smokes: all ten `python -m slaif_agent_site.<module> --check` (control_api, editor_api, agent_api, render_api, mcp_adapter, media_service, review_worker, scheduler, media_gc, bootstrap) — pass
- Node frozen set: `pnpm install --frozen-lockfile`, `pnpm lint`, `pnpm format:check`, `pnpm typecheck`, `pnpm test`, `pnpm build`, `pnpm licenses list --json` — all pass (exit 0)
- `python -m compileall -q tools tests/repository` — pass
- `python -m unittest discover -s tests/repository -p 'test_*.py'` — pass (OK)
- `python tools/check_repository.py` — pass ("PASS repository policy")
- `python tools/check_mermaid.py` — pass (16 diagrams in 3 files; 666 Markdown files scanned; CLI 11.16.0)
- `npx --yes markdownlint-cli2@0.23.2 "**/*.md"` — pass (0 issues)

Diagnostic (not a gate result): the first focused run on a
concurrently shared cluster produced a teardown
`DependentObjectsStillExistError` on a cluster role (test body
passed; the concurrent second runner violated the single-runner
fixture rule). The corrupted run was stopped, the exact orphan
scratch database and its eleven per-run fixture logins were
removed after ownership verification, and the full suite was
rerun alone to the native exit-0 result above.

## GitHub CI (final head `34d74a824ab68c935add368acba15c8df501a7f8`)

CI run `46193796833` and CodeQL run `46193796846` on the PR
branch (pull_request trigger). Observed states at report time:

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

CodeQL: success (run 46193796846); PR check rollup 30/30 checks
SUCCESS (the 25 CI jobs plus the CodeQL suite checks).

Supply-chain evidence job: SUCCESS on the final head (six images,
77 checksums, zero Critical or exceptions); artifact
`15283161702` validated against the synthetic base
`aa8fba954e364cc00335b680d3ef82355a2c4ff3` and the exact branch
policy. Compose and edge packaging job: SUCCESS (19 projects /
six device targets), proving both 084 E2E paths. (The superseded
head `1ad363d` CI run 46191817382 was cancelled by the
forward-only correction and is not the required subject.)

## Local setup and dependencies

- Owned disposable PostgreSQL 18.6 on `[::1]:5432` (socket under
  `/tmp`), created and removed per test by the existing fixture;
  no foreign clusters touched; single runner enforced.
- uv 0.12.5 frozen environment from the committed `uv.lock`;
  Python 3.14 local (CI matrix 3.12/3.13/3.14).
- Node v24.22.0 + pnpm 11.22.0 frozen install (no lock changes).
- No new dependencies of any kind.

## Documentation

- `docs/TESTING.md` — new 084/2 section (084/1 section verbatim).
- `oap/INCREMENTS.md`, `oap/MVP-PROGRESS.md` — 080/1 stale
  "in flight" references corrected to the merged PR #125 state;
  084/2 recorded in flight for this round only.

## Confirmations

- Scope: test/fixture additions + docs/ledger only; no product
  source, migration, privilege, dependency, MCP, media, browser or
  infrastructure changes; no edit reopening, rebase/merge,
  selective acceptance or new review UI/scopes/families.
- Secrets: fixture and one-time capability values stay in test
  process environments; the capability issuance body is asserted
  by status and fixed label only; no credential bytes in this
  report, the commits or the pane output.
- Production: no production system, data or credential touched.
- Skips: none — every claimed gate ran and passed locally; the
  E2E scenario is proven by the required Compose job on the final
  head, not claimed locally.
- Extra PR: none (single draft PR #126 for increment 084/2).
- No merge, no branch rewrite, no additional round activation.

## Limitations and remaining scope

- The 19-project Compose E2E and the PG14-18 matrix are proven by
  GitHub CI on the final head (states above); locally the native
  PG18 full integration suite and the focused test are the
  authoritative runs.
- 084/2 does not close Objective 084; the remaining 084 scope
  stays open for strategy.
