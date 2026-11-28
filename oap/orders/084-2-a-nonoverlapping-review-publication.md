# 084-2-a — publish independent Heading edits after human re-review

## Identity and authority

Objective 084, increment 084/2, round `084-2-a`, `CREATE_NEW_PR`.
Use a fresh isolated checkout at
`/home/janezp/codex-work/slaif-agent-site-084-2-a` on
`oap/084-2-a-nonoverlapping-review-publication`, based on verified
GitHub `main` at `b14330ebcc7e8b3a2e0d14ba2b184092fd32f481`.
No existing PR or remote branch for this increment. Open one draft PR
against `main`. The incremental prototype continuation is human-authorized.
Apply the 2026-11-26 operating rhythm.

084/1 merged in PR #124 at `f370c647fcca3e4a027b96dbb6d82575d817cbe5`.
It establishes stale acceptance refusal, authorized in-place re-review with
retained immutable history, and terminal overlap detection at the foundation.
The existing 083/4 two-workspace E2E freezes the second workspace for the first
time after sibling publication and stops before a second approval. This
increment proves the positive path after a prior immutable review went stale.

## Observable contract

1. Seed one same-site page with two existing Heading rows and identifiable
   initial values at canonical revision A. Create two same-site Agent
   workspaces W and X and issue bounded capabilities through human Control.
   Use the real Agent PATCH surface to change one distinct Heading in each
   workspace. Capture each exact row ID, row version, operation ID and its
   corresponding retained Heading facts. Freeze both through human Control at A.
   Prove the A snapshots are distinct, show only their own proposed edits,
   and bind each approval to its own immutable identity and both digests.
2. Approve X's A snapshot through human Control and the actual review worker.
   Check that the canonical revision advances once to B, X's row reflects the
   approved edit, and W's row and public output remain at the expected baseline.
   Attempt W's approval at A. Observe durable `SITE_REVISION_CHANGED`
   with no second publication, publication outbox event, or canonical mutation.
   Verify W's pending work and original reviewed snapshot survive.
3. Request authorized human re-review of W using its current A snapshot.
   Preserve the workspace ID, first-touch evidence and pending operation
   identity. Confirm W stays closed to editing and its capability stays revoked.
   Read the resulting W snapshot at B using the existing trusted current
   pointer. It must show X's already published Heading and W's pending Heading,
   with retained facts bound to the new snapshot and only W's operation.
   The prior W snapshot, its immutable data and both digests, and its retained
   facts remain unchanged and available through the authorized exact-snapshot
   reads. Verify the old approval is refused after the pointer advances and
   creates no new approval job.
4. Approve W's B snapshot using its exact current identity and both digests.
   Require the real worker's successful terminal result using the existing
   whole-session conflict policy. Verify the site revision advances once from
   B to C, the real public render shows both approved values, W's row version
   changes once, and X's canonical row and version remain exactly as at B.
   Verify W's pending operation was consumed, terminal workspace and job
   state are correct, and one W publication audit and its cache event
   correspond to the approved operation and B-to-C transition. Confirm
   both immutable W snapshots and their facts remain unchanged after acceptance.

Use the actual public NGINX paths and human and Agent requests, the real
worker and Render, and frozen PyPI COW on stock PostgreSQL. Test setup may seed
the site, users and A baseline. After setup, edits, freeze, re-review and
approval must use the product surfaces. Use independent read-only queries
for precise persistence and authority assertions. Keep the existing overlap
proof active and require it still reaches `BASE_ROW_CHANGED`.

## Scope and verification

Prefer scoped additions to existing integration and E2E fixtures. If the
positive path exposes a defect, make the smallest safe in-scope correction.
Preserve closed-world approval, immutable snapshot history, role split,
request identity, concurrency and replay semantics. Exclude edit reopening,
automatic rebase or field merge, selective acceptance, new review UI,
new scopes, other content families, dependency changes, MCP, and release
claims. Stop for a genuine contract-code contradiction, a required gate
that would need a policy exception, or any new human credential or
infrastructure need.

Run the targeted native PG18 tests and full owned frozen native repository
verification. Add the new proof to the appropriate existing PG14–18 batch and
the NGINX E2E suite without removing coverage. Require the 20 bound checks,
ten actual PostgreSQL matrix jobs, full 19-project Compose evidence including
all six device targets, and fresh six-image supply-chain evidence on the
final tested subject. Keep repository unit, lint, typing, security, CodeQL,
packaging, frozen lock, and supply-chain gates intact. Preserve the earlier
retained Heading, overlap, MCP, media, isolated worker and Apache evidence.
Record actual tests, subjects and results. Protect fixture credentials and
keep durable records free of runtime handles and transport metadata.

Update focused verification documentation with the delivered behavior and any
limitations. Reconcile already merged 080/1 and 084/1 where stale in the
current increment and progress ledgers. Record only 084/2 delivery for this
round. Keep broader objectives open and strategic acceptance separate.

## Delivery

Receive one exact ASCII `OK` and EOF before resolving the selected order.
Read applicable coding instructions and reconcile the verified base and branch
before mutation. Commit the exact activated order and `oap/active` with the
scoped changes. Push and open the single draft PR. Use forward-only commits.
No merge, branch rewrite, or additional round activation.

Publish `oap/reports/084-2-a-nonoverlapping-review-publication.md` only after
the implementation head and PR exist remotely. Include branch, base, PR
identity, exact observations by criterion, tests and outcomes, CI and supply
subjects, documentation changes, and remaining scope. Include a literal
`Implementation head SHA: <40-hex>` and `Report publication commit: SELF`.
Lint the complete temporary report using the repository configuration.
Publish byte-identical canonical and branch copies. The remote report commit
must contain only the report and have the literal implementation SHA as its
sole parent. Verify the remote PR head and send exactly one ASCII `OK` to
the verified response FIFO and close. Strategic review and merge follow.
