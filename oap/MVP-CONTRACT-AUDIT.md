# Contract-First MVP Audit

**Audit date:** 2026-09-14 (current-truth reconciliation for 078-z)
**Authoritative audited source revision:** Verified merged `main` `214909f3adf86b8dd4b9fa4a3b1ea9fca78faa2c` on 2026-10-06 (the 083/2 merge), re-verified at the 083/3 current-truth reconciliation (2026-10-06), with the 078-z (2026-09-14) baseline and the 081, 082/1, 082/2, 083/1, and 083/2 reconciliation revisions retained as historical, and the 2026-12-03 083/20 verified-contract correction (`oap/governance/2026-12-03-verified-contract-corrections.md`) reconciling the Human Editor field-writer proof level; GitHub state is authoritative for live acceptance and merge state
**Normative contract:** `ARCHITECTURE.md`, Revision 2.1, read in full  
**Verdict:** **CONTRACTUAL MVP NOT COMPLETE**

This document supersedes the current-state conclusions and queue in
`oap/MVP-CLOSURE-AUDIT.md` while preserving that earlier audit as historical
evidence. A completed narrow objective is not evidence for a broader product
capability. Percentages and file presence are not acceptance evidence.

## Status vocabulary

- `COMPLETE — E2E PROVEN`: merged production behavior exercised through its
  intended product boundary with relevant negative evidence.
- `IMPLEMENTED — E2E PENDING`: production behavior exists on `main`, but the
  contractual end-to-end proof is incomplete.
- `PARTIAL`: a safe useful subset exists, but the architecture promises more.
- `SCAFFOLD ONLY`: types/routes/helpers/status values exist without an honest
  production lifecycle.
- `NOT IMPLEMENTED`: the required production behavior is absent.
- `CONTRACT/PLANNING CONFLICT`: planning or status documents contradict the
  architecture or actual code.

## Contract matrix

| Architecture | Material requirement | Actor / intended interface | Current implementation and proof | Status | Responsible objective and final evidence |
|---|---|---|---|---|---|
| §§6.3, 7, 42.1, 43 | PyPI-only qualified COW foundation, locked hashes, public APIs, PostgreSQL 14–18, licenses/SBOM | Build/runtime | `pyproject.toml`, `uv.lock`, frozen CI, foundation matrix and supply-chain gates | COMPLETE — E2E PROVEN | Retain every CI gate through final Objective 091 |
| §§6.2, 13, 32.2, 46, 52.1 | Clean one-command self-hosted stack, NGINX-only port, Apache adapter, one-time setup | Operator / public NGINX | Compose smoke, real setup/login, edge and Apache tests | COMPLETE — E2E PROVEN | Final clean-clone proof in 090/091 |
| §§18, 32–33, 52.2 | Site-scoped users, roles, memberships, ceilings, multi-site denial | Human Control/Web | Real Control/RBAC data and public governance E2E including cross-site negatives | COMPLETE — E2E PROVEN | Regressions retained; phone acceptance controls added by 082–083 |
| §§15.2, 18–20, 24.2 | Human creates an AGENT workspace and one-time capability, monitors/revokes it | Human Control/Web | Merged Objective 074 / [PR #70](https://github.com/ulfe-lmi/slaif-agent-site/pull/70) proves the public Control workspace/capability issuance path, site/CSRF/policy authority, one-time capability use, durable idempotency/audit/revoke behavior, and Control+Agent restart proof | COMPLETE — E2E PROVEN | Preserve the merged 074 evidence; later review/publication authority remains separate |
| §§16.2, 21, 51.1 | Configurable types, fields, items, translations, relations and collection views as COW data | Human Editor and Agent semantic APIs | Merged Objective 075 / [PR #71](https://github.com/ulfe-lmi/slaif-agent-site/pull/71) proves the editable-domain substrate, bounded validators/query contract, locale/navigation/redirect integrity, production COW upgrade, and Agent binding; its E2E claim through 075/076 is scoped to the surfaces actually exercised (the Agent semantic surface and Human Editor reads) - the human field UPDATE writer (040 upgrade body) was never natively exercised by any merged test, and the 083-20-a native diagnostic on released `086_001` proved its unqualified UPDATE is rejected with SQLSTATE 42702, surfacing as 503 at the mapped boundary for an authorized human field PATCH. 083/20 (`087_001`) repairs the re-emitted human UPDATE by target-alias qualification (the 047 convention; return columns, signature, grants, authorization and semantics preserved; historical 040 immutable) and proves real ordinary Human and Human-on-Agent field writes plus the approved public review path natively | COMPLETE — E2E PROVEN (source revision) | Preserve 075 production-boundary evidence; 076 extends its public Agent surface; the human field-write boundary rests on the 083/20 source revision until merged (2026-12-03 verified-contract correction) |
| §§15.4, 24.4–24.5 | Agent model/content semantic CRUD with scopes, COW, validation, idempotency and audit | External agent / REST/OpenAPI | Merged Objective 076 / [PR #72](https://github.com/ulfe-lmi/slaif-agent-site/pull/72), merged as `067676314e0d9664d40cb8514ea549b966a4eb2d`, proves capability-bound public REST model/type/field/item/translation/relation/collection-view semantics with strict scopes/resources/quotas, COW, idempotency, semantic audit, concurrency, and public NGINX/PG14–18 evidence | COMPLETE — E2E PROVEN | Preserve 076 evidence; broader 077–079 page/composition/media semantics remain partial |
| §§15.4, 21.7–22.5, 24.6–24.7 | Agent pages/routes/navigation/redirects/composition/design/media-reference semantics | External agent / REST/OpenAPI | Protocol-final 077-z source revision developed on [PR #74](https://github.com/ulfe-lmi/slaif-agent-site/pull/74) maps 077-a through 077-z to real public Agent/Editor/Render/NGINX/browser, PostgreSQL, migration, concurrency, recovery, OpenAPI/policy, and hostile-negative evidence for the bounded page/locale/navigation/redirect/dynamic-Render surface. It was accepted and merged on 2026-09-08 at `ae3a4a6`. Composition, design, media-reference, review, and publication remain outside 077. | COMPLETE — E2E PROVEN (source revision) | Preserve accepted 077 evidence; 078–091 remain separate contracts |
| §§15.4, 21.7–22.5, 24.6–24.7, 26–27, 30.6 | Bounded Agent component catalog/composition/design data plane with shared preview and browser evidence | External agent + human preview / REST/OpenAPI → Render/Web → browser worker | Accepted Objective 078/1 on merged [PR #77](https://github.com/ulfe-lmi/slaif-agent-site/pull/77), including the 078-o Next.js 16.3.3 security qualification, remains the source for component/local-design behavior. The 078/2 bounded site-theme closure was accepted and merged in [PR #79](https://github.com/ulfe-lmi/slaif-agent-site/pull/79) at `a9d3e68`; PR #80 accepted and merged the 078/3 browser scan-coverage maintenance at `fe31c9f`; 078/4 closed the 078-v/078-w/078-x page-style proof gaps over existing theme tokens and was accepted and merged in PR #81 at `26cafc1`. Global-region, exact-workspace Puck, review, and publication remain outside these slices. | PARTIAL | Preserve the merged 078/1, 078/2, 078/3, and 078/4 evidence; the global-region/header-footer increment is accepted and merged in PR #85 at `2746c9f08c00fd84dff59bfd1536ce7319e16ff9` on 2026-09-19, and remaining catalog scope stays a separate increment |
| §§24.1, 51.1 | Versioned deterministic Agent OpenAPI describes the real public semantic contract | External agent / OpenAPI | Merged Objective 076 / [PR #72](https://github.com/ulfe-lmi/slaif-agent-site/pull/72) provides the canonical generated Agent OpenAPI through the public path, with bidirectional production-handler/route-policy/schema drift checks and required mutation metadata | COMPLETE — E2E PROVEN | Preserve 076 OpenAPI evidence; MCP parity remains Objective 080 and is not implied by OpenAPI completion |
| §25, §51.1 | Curated MCP model/content/composition/design and browser tools delegate to Agent API | External agent / real MCP | Custom `/mcp/v1/tools` lists five reads; `/call` accepts caller-chosen method/path, references absent production configuration and uses a test-only HTTP dependency; no real call test or write-tool proof. 080-a removed the scaffold and delivered one capability-bound read-only `site.describe` discovery tool on the MCP 2026-07-28 Streamable HTTP (JSON mode) wire contract, with unit and public NGINX E2E evidence | PARTIAL | 080/1 delivered the transport plus the discovery tool; the curated model/content/composition/design and browser tool families remain open for later 080 increments |
| §§14.3, 22.4, 42.4, 52.6 | Human Puck edits the same normalized composition and exact Agent workspace under server policy | Human Web/Puck → Editor API | 081/1 closed the separate-HUMAN-workspace gap: human Puck now edits the exact Agent workspace under server policy (068's separate-HUMAN-workspace resolver is superseded for Agent workspaces), accepted and merged in PR #96 at `c48849f149417fccf5cc0a152bc3ca39aaaf49ba` on 2026-10-04 and E2E-proven on the merged head | COMPLETE — E2E PROVEN | 084/088 reuse it for human adjustment |
| §§14.4, 15.5, 52.6 | Shared trusted canonical and active-workspace renderer | Visitor/human preview / Web+Render | Objective 071 proves canonical and active COW preview with shared renderer, strict authorization and noindex/no-store | IMPLEMENTED — E2E PENDING | Review-snapshot render mode is delivered by 082/2, accepted and merged in PR #98 at `f754e075364b56571307a41abc4b9dcf3f6f6af0` on 2026-10-05 (the 082/1 immutable snapshot data plane is merged at `e689076cda0a882ad13f7b641ebdf8efdacba773`); the faithful frozen review read of the complete v2 snapshot through the shared renderer, with snapshot-scoped private media bytes, is delivered in 083/5, in flight at `083-5-a` (base `4bf74fdc8e74323045a7f8830cf393493e75fe0d`) |
| §§15.7, 30, 52.7–52.8 | Immutable media bytes, private staging, public finalization, replaceable store | Agent/human Media service and review worker | Objective 070 proves immutable human upload/CAS safety; promotion finalization is absent; 079/1 is accepted and merged in PR #92 at `577509e7bc990d85a10af5954bee3c6f7c888a4f` on 2026-09-22 (catalog 29 with real Image; Agent upload/reference semantics, public/preview media core E2E-proven); 079/2 is accepted and merged in PR #93 at `c149c39e66978c9ee53a7d92300a64e4297cfa56` on 2026-10-04 (catalog 31 with Gallery + LogoGrid); 079/3 is accepted and merged in PR #95 at `550c42c387bcddf12356ba2db299ef5bf99dd818` on 2026-10-04 (document class: bounded PDF policy + DocumentList, catalog 32/32; E2E-proven, strategy-verified) | PARTIAL | 083: promotion-time finalization call, anonymous public reads gated on the accepted revision, rollback, public-namespace retention/GC |
| §§15.8, 28.1, 30.6, 52.7 | Real confined preview browser runs and private immutable artifacts | External agent / Agent preview routes | Objective 072 proves real Chromium, capability-bound durable runs, six artifacts, retrieval, restart/outage/revoke/foreign negatives, and canonical independence | COMPLETE — E2E PROVEN | Preserve; do not restart or replace 072 |
| §§23, 24.8, 25.2, 42.4, 51.1 | Approved-origin source inspection and quota-controlled responsive sweep | Level-4 agent / curated REST+MCP | No source tools or source-run production path; preview contract runs one route/target and has no product responsive-sweep orchestration | NOT IMPLEMENTED | 087; DNS/redirect/egress negatives plus real multi-target observation |
| §§26–27, 42.3, 52.8 | Every Agent mutation is durably idempotent and semantically audited in the COW transaction | External agent / semantic services | Merged Objective 076 / [PR #72](https://github.com/ulfe-lmi/slaif-agent-site/pull/72) completes the model/type/field/item/translation/relation/collection-view mutation families with exact idempotency, semantic audit, COW, quota, and concurrency evidence; the broader 077–079 page/composition/design/media mutation surface remains partial | PARTIAL | 077–079 extend the invariant; Objective 091 audits complete route coverage |
| §§10 I-9, 17.5, 28.2, 52.6 | Freeze drains writes, revokes capability and creates immutable complete review snapshot rendered thereafter | Human Control → review worker → Render | 082/1 is accepted and merged in PR #97 at `e689076cda0a882ad13f7b641ebdf8efdacba773` on 2026-10-05: race-safe freeze with capability revocation, durable review job with stale-claim recovery, immutable complete review snapshot with recomputable canonical digest, and bounded browser-run drain, E2E-proven on the exact head; the render-thereafter half (read-only review surface) is delivered in 082/2, accepted and merged in PR #98 at `f754e075364b56571307a41abc4b9dcf3f6f6af0` on 2026-10-05 | PARTIAL (082/1+082/2 scoped delivery COMPLETE) | the scoped freeze data plane is E2E-proven (082/1 merged at `e689076cda0a882ad13f7b641ebdf8efdacba773`) and the scoped read-only snapshot rendering was delivered (082/2 merged at `f754e075364b56571307a41abc4b9dcf3f6f6af0`); the full immutable-complete-snapshot-rendered architecture invariant remains PARTIAL: frozen model/content/style inputs, dynamic query/binding/render fidelity, and immutable operation/dependency/audit binding are not delivered, 083/4 (accepted and merged in PR #106 at `4bf74fdc8e74323045a7f8830cf393493e75fe0d` on 2026-10-18) repairs freeze-time canonical revision coherence, 083/5 (in flight at `083-5-a`, base `4bf74fdc8e74323045a7f8830cf393493e75fe0d`) delivers the faithful frozen v2 read (complete v2 capture with trusted version pins, the shared faithful frozen projection, snapshot-scoped private media bytes, and the retained-v2 076-to-075 downgrade guard), and the remaining closure is the re-review/multiple-snapshot and conflict-safe lifecycle (084 immediately after 083 and later increments) plus the named completeness families |
| §§15.9, 29.1–29.3, 52.3 | Human-only full accept and discard execute real reviewer COW lifecycle atomically | Human Control → review worker | 082/1 landed the durable review-job worker as merged facts in PR #97 at `e689076cda0a882ad13f7b641ebdf8efdacba773` on 2026-10-05; 083/1 (real human accept) is accepted and merged in PR #99 at `22f38c783d062a9c5352f7bdde8607d9ac299f26` on 2026-10-05: the frozen 082/1 snapshot is promoted by one durable ACCEPT job in ONE all-or-nothing reviewer transaction (promotion audit row, exactly one WORKSPACE_ACCEPTED outbox event with the media manifest, stable CONFLICTED terminal on canonical drift, no partial visibility), the review worker is the sole reviewer authority, E2E-proven on the merged head; 083/2 (real discard: the conflict remedy) is accepted and merged in PR #101 at `214909f3adf86b8dd4b9fa4a3b1ea9fca78faa2c` on 2026-10-06: idempotent DISCARD enqueue, single reviewer-transaction discard, terminal DISCARDED, conflict remedy, E2E-proven on the merged head | PARTIAL | 083/3 (outbox consumer and public media finalization) is accepted and merged in PR #102 at `c5b5d425b9600ef7ee85c22453bb4122bf1fbfa9` on 2026-10-18: durable verify-and-consume outbox lifecycle in the review worker plus public-surface proof; 083/4 (freeze-time canonical revision coherence) is in flight at `083-4-a` (branch `oap/083-4-a-freeze-revision-coherence`, base `c5b5d425b9600ef7ee85c22453bb4122bf1fbfa9`); 083 remains PARTIAL until the remaining 083 increments are merged |
| §§17.4, 29.4, 42.3, 53.5 | Reviewed snapshot cannot silently overwrite later canonical state | Human accept lifecycle | 083/1 (merged PR #99 at `22f38c783d062a9c5352f7bdde8607d9ac299f26`) promotes only through one all-or-nothing reviewer transaction with a stable CONFLICTED terminal on canonical drift; 083/4 (in flight at `083-4-a`, base `c5b5d425b9600ef7ee85c22453bb4122bf1fbfa9`) adds freeze-time revision coherence: the trusted materializer locks the canonical site row in the workspace-then-site order and reports the locked revision as `base_site_revision`, and acceptance preflight validates the stored snapshot/site/workspace binding and the trusted stored revision against the locked current revision before replay, so a post-freeze publication fails as `SITE_REVISION_CHANGED` rather than an obscured re-materialized digest mismatch; old snapshots remain unchanged and viewable | PARTIAL | 083/4 is accepted and merged in PR #106 at `4bf74fdc8e74323045a7f8830cf393493e75fe0d` on 2026-10-18 (repairs freeze-time revision coherence; it does not complete the immutable review/publication invariant); 083/5 (faithful frozen review) is in flight at `083-5-a` (base `4bf74fdc8e74323045a7f8830cf393493e75fe0d`); remaining closure: 084 immediately after 083 (stale-revision and foundation-row conflicts through product surfaces, re-review/multiple-snapshot lifecycle) plus generic page-DML promotion, frozen model/content/style inputs, dynamic query/binding/render fidelity, and immutable operation/dependency/audit binding in later increments |
| §§21.6, 42.4, 52.5, 53.2 | Level 4 dynamically creates News/list/detail/navigation without Alembic and publishes after review | External agent + human / product surfaces | Old planned News proof assumed operations and same-workspace Puck behavior that do not exist | NOT IMPLEMENTED | 085 after 074–084; no ORM/SQL/fixture/internal-API mutation |
| §§42.3, 42.5, 53.4 | Legitimate Level-4 agent destructively deletes all editable site state only in its workspace | External agent / Agent API | Existing tests use direct COW SQL for tombstones or cover only five creates; no complete destructive Agent surface | NOT IMPLEMENTED | 086; real Agent DELETE/reset, canonical/other-site/users unchanged, real discard |
| §§23, 42.6, 51.1, 52.6, 53.3 | One fixture reconstruction with dynamic model, source inspection, responsive iteration, Puck adjustment and promotion | Level-4 agent + human / source+semantic+preview+review interfaces | Absent and incorrectly classified as post-MVP in `POST-MVP-WORK-ORDERS.md` | CONTRACT/PLANNING CONFLICT | 088 after 074–087; production interfaces only and code/schema unchanged |
| §§38, 41, 52.8 | Durable jobs, expiry, cleanup and multiple worker claims | Scheduler/review/GC workers | Browser queue is real; generic review/scheduler/media-GC processes remain idle placeholders and no general `control.job` lifecycle exists | PARTIAL | 082–083 introduce review jobs; 089 closes expiry/GC/multi-worker recovery |
| §§39, 42.2, 52.8 | Coordinated database/media backup and clean restore test | Operator tooling | Documentation discusses policy, but no backup/restore tools or real restored-product test exist; current recovery test is object-level scaffold | NOT IMPLEMENTED | 090; clean restore verifies canonical sites, RBAC, audit, media, privilege hardening and invalid credentials |
| §§14.10, 42.4, 52.2 | Critical governance works on phone; six stable Playwright projects cover real product flows | Human public UI | Six projects run current auth/admin flows; review/accept/discard do not exist and therefore are not proven responsively | PARTIAL | 082–083 add review flows; 091 reruns final product matrix |
| §§51–52 | MVP/release claims match checked-out product | Human/docs | Merged Objective 073 / [PR #69](https://github.com/ulfe-lmi/slaif-agent-site/pull/69) repaired the README and current-state claims to describe truthful interim 065–072 evidence and preserve the not-complete/future sequence; this round updates the ledgers to the later 076 baseline and keeps reconstruction and final release proof in the MVP contract | COMPLETE — CURRENT-STATE AUDITED | Objective 091 alone may declare the contractual MVP complete or production-ready |

## Narrowest statements proven by Objectives 065–077

| Objective | What its merged evidence actually proves | It does not prove |
|---|---|---|
| 065 | Runtime ContentModelService wiring and removal of duplicate Agent browser router | Full Agent semantics or product lifecycle |
| 066 | Real capability authentication/lifecycle checks and deployed Agent edge boundary | Human workspace/capability issuance or full semantic authority |
| 067 | Five capability-bound, COW-confined, idempotent, audited create operations: type, field, item, page, component | Update/delete; views/navigation/redirects/theme/media refs; complete Agent API |
| 068 | Real Puck human composition editing through Editor API and normalized composition | Full Agent/Puck parity or review/publication |
| 069 | Seven narrow capability-bound COW read routes and tombstone/workspace identity behavior | Full discovery/read surface or mutations |
| 070 | Immutable content-addressed media upload/storage and lifecycle safety | Promotion-time public media finalization or complete Agent media semantics |
| 071 | Canonical and authorized active-workspace projection through the shared renderer | Immutable review-snapshot rendering or publication |
| 072 | Real confined Chromium preview execution, durable runs and private artifact retrieval | Source inspection, responsive sweep orchestration, MCP completeness or publication |
| 073 | Truthful current-state audit, README/roadmap repair, and dependency-correct sequencing | Any product-completion or release claim |
| 074 | Real public human Agent workspace/capability issuance, policy/CSRF/site authority, idempotency, audit, revoke, and Control+Agent restart proof | Review, promotion, publication, or complete Agent semantic API |
| 075 | Complete editable-domain substrate and bounded validators/query contract with production COW upgrade and Agent binding | Complete public Agent model/content/page/composition/media/MCP surface |
| 076 | Public capability-bound Agent model/type/field/item/translation/relation/collection-view REST semantics, strict scopes/resources/quotas/idempotency/audit/COW/concurrency, generated OpenAPI, public NGINX evidence, and PG14–18 CI | Page/navigation/redirect/composition/design/media completion, MCP parity, review, promotion, or MVP completion |
| 077 source revision | Capability-bound page list/read/create/update/delete/move/restore, locale and navigation/redirect semantics, derived static/dynamic route integrity, shared Render projection, hostile negatives, deterministic concurrency/recovery, and public Agent/Editor/Render/NGINX/browser evidence on PR #74 | Composition/design/media-reference, MCP, exact-workspace Puck, freeze/review, promotion/publication, source reconstruction, cleanup, backup/restore, or contractual MVP completion |
| 078 source revision | Public capability-bound catalog composition data plane plus accepted 078/1–078/4 revisions merged in PRs #77, #79, #80, and #81; the 078/4 page-style proof closure (078-v through 078-y) follows 078-v's rejected completion claim and the 078-w/078-x evidence repairs | Remaining global-region/catalog semantics, exact-workspace Puck, media references, MCP, freeze/review, promotion/publication, source reconstruction, cleanup, backup/restore, or contractual MVP completion |

Historical objectives remain complete for those narrow scopes. None may be
used to mark the broader row complete.

## Completed prefix and dependency-correct remaining sequence

The planned order files are inert until strategy refreshes exact GitHub state,
selects `oap/active`, and signals them. No E2E may provide the actor's product
behavior through direct SQL, ORM, internal service calls, privileged human
routes, filesystem injection or test-only mutation helpers.

```text
COMPLETED ON REMOTE MAIN:
073 truthful audit/control-state repair
  -> 074 human Agent workspace/capability product surface
      -> 075 complete editable-domain substrate and shared validators
          -> 076 Agent model/content/view/relation REST+OpenAPI
              -> 077 page/navigation/redirect/dynamic-Render (PR74 merged ae3a4a6)
                  -> 078/1 component composition/local design (PR77 merged 3cae3d6)
                      -> 078/2 site-theme token data plane (PR79 merged a9d3e68)
                          -> 078/3 browser security refresh (PR80 merged fe31c9f)
                              -> 078/4 page-style overrides (PR81 merged 26cafc1)

AFTER MERGED 078/1-078/5:
Global-region/header-footer increment accepted and merged in PR #85 at
2746c9f08c00fd84dff59bfd1536ce7319e16ff9 on 2026-09-19; remaining catalog
breadth stays a separate increment; 078-i theme history is preserved and was
reused within the bounded 078/2 continuation.
078 Agent composition/design semantics
  -> 079 Agent media semantics
          -> 081 human edits exact Agent workspace in Puck
              -> 082 immutable freeze/review snapshot
                  -> 083 real accept/discard/promotion/media publication
                      -> 084 conflict-safe lifecycle proof
                          -> 080 real curated MCP semantic parity
                              -> 085 dynamic News vertical
                                  -> 086 destructive Agent isolation
          -> 087 approved-source tools and responsive sweep
                      -> 088 contractual fixture reconstruction
                  -> 089 expiry/cleanup/multi-worker lifecycle
                      -> 090 backup/restore operational proof
                          -> 091 final hostile MVP truth gate
```

Sequencing annotations: 080 MCP parity resequenced after 084 (no 081–084
dependency on 080; human decision D5, 2026-09-20); 082/083 pre-split
directions are strategy-approved, contents not advance-accepted.

Objectives 084–087 have independent implementation portions but must not run
before every prerequisite their acceptance proof consumes is merged. One
bounded semantic merge increment maps to one PR; a numeric objective may span
sequential PRs when a strategic continuation explicitly orders it.

## Anti-bypass acceptance law

For every major proof, delete or replace the production feature with a fake
success and confirm the test would fail. In particular:

- Agent semantic tests authenticate a real human-created capability and use
  public Agent REST or MCP; fixture setup may seed neutral canonical input but
  cannot perform the claimed Agent behavior.
- Freeze proof fails if immutable snapshot creation or snapshot rendering is
  removed.
- Promotion proof verifies canonical database state and public rendering after
  acceptance, and canonical non-change after discard/failure.
- Browser/source proof fails if real browser execution disappears.
- Destructive proof fails if any required Agent DELETE operation disappears.
- Conflict proof exercises the real freeze/accept worker path, not a standalone
  CAS or reviewer helper.
- Reconstruction creates its dynamic model/site state through semantic product
  interfaces, not a pre-baked model or fixture injection.

## Binary MVP-complete gate

Only Objective 091 may change the verdict to complete, and only after every
matrix row required by §§51.1 and 52 is `COMPLETE — E2E PROVEN` on remote
`main`; all required CI is green; the clean Compose/restore/product E2E runs;
the temporary Chrome exception is removed or remains valid under an explicit
unexpired human decision; and README/progress/roadmap claims match observed
behavior. Checked boxes, report `COMPLETE`, helper-level tests and green CI do
not substitute for the checked-out product.
