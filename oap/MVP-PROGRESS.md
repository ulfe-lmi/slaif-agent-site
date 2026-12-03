# MVP Progress Tracker

This tracker uses the contract-audit status vocabulary rather than file
presence or completion estimates. The authoritative baseline is
[`MVP-CONTRACT-AUDIT.md`](MVP-CONTRACT-AUDIT.md). Objective-078 increments are
merged on `main`: 078/1 at `3cae3d6cef2a92e7068856d21bc9a47b8190c22e`, 078/2
at `a9d3e6800d5e8b5fd5c9cd9e0be5010184058c6b` (PR #79), 078/3 at
`fe31c9f30a7797d0916ad7f8fb56344bc61526f3` (PR #80), and 078/4 at
`26cafc1c0c91de5eee8406e8d477c50ea0208058` (PR #81). The 078-y continuation
was the final 078/4 page-style proof-closure round on that branch.

## Current verdict

**CONTRACTUAL MVP NOT COMPLETE.** Objectives 065–077 and Objective-078
increments 078/1 through 078/4 are accepted and merged for their bounded
contracts. PR #77 contains the accepted component composition/local-design
slice and its 078-m/078-n/078-o closure repairs; it merged at `3cae3d6`.
The bounded site-theme token data plane was closed and qualified on merged
PR #79 (`a9d3e68`), and PR #80 closed the 078/3 browser-scan maintenance
continuation (`fe31c9f`).
The 078-i theme implementation is preserved in history and reused deliberately
here. PR #81 closed the 078/4 page-style increment, including the 078-y
proof-closure continuation (`26cafc1`).
The Objective 078 global-region/header-footer increment is accepted and
merged in PR #85 at `2746c9f08c00fd84dff59bfd1536ce7319e16ff9` on 2026-09-19;
remaining Objective 078 catalog work belongs to a later separate bounded
increment.
Later numbered objectives own media, MCP, exact-workspace Puck, review,
publication, reconstruction and operations; they are not unfinished PR #77
scope.

## Merged narrow slices

| Objectives | Narrow evidence credited | Status |
|---|---|---|
| 065–066 | Runtime ContentModel wiring and capability/Agent edge checks | COMPLETE — E2E PROVEN |
| 067 | Five capability-bound, COW-confined, idempotent, audited create operations | COMPLETE — E2E PROVEN |
| 068 | Human Puck composition editing through the Editor boundary | COMPLETE — E2E PROVEN |
| 069 | Seven capability-bound COW reads and workspace/tombstone identity behavior | COMPLETE — E2E PROVEN |
| 070 | Immutable content-addressed media upload and lifecycle safety | COMPLETE — E2E PROVEN |
| 071 | Canonical and authorized active-workspace rendering | COMPLETE — E2E PROVEN |
| 072 | Confined Chromium runs, durable artifacts, retrieval, restart/outage/revoke negatives | COMPLETE — E2E PROVEN |

These statuses are narrow evidence claims. They do not make Agent semantics,
MCP, review snapshots, promotion, publication, source reconstruction, or
operations complete.

## Merged 073–077 prefix

These rows are credited from the merged GitHub PRs and their production-boundary
evidence, not from the existence of files or the confidence of an execution
report.

| Objective | Merged evidence credited | Status |
|---|---|---|
| 073 / [PR #69](https://github.com/ulfe-lmi/slaif-agent-site/pull/69) | Truthful MVP audit/control-state and roadmap repair, merged as `74d9c189fe241356fbe03f2632197ecbb1ce53a3` | COMPLETE — CURRENT-STATE AUDITED |
| 074 / [PR #70](https://github.com/ulfe-lmi/slaif-agent-site/pull/70) | Public human Agent workspace/capability issuance, site/CSRF/policy authority, idempotency, audit, revoke, and restart proof, merged as `ef456e63abadddfc7d90794c03be3a63677c87f9` | COMPLETE — E2E PROVEN |
| 075 / [PR #71](https://github.com/ulfe-lmi/slaif-agent-site/pull/71) | Editable-domain substrate, validators, query contract, locale/navigation/redirect integrity, production COW upgrade, and Agent binding, merged as `0e83b26bf9a9f63bff6756d65cbfd527d215ec51` | COMPLETE — E2E PROVEN |
| 076 / [PR #72](https://github.com/ulfe-lmi/slaif-agent-site/pull/72) | Capability-bound Agent model/type/field/item/translation/relation/collection-view REST semantics, strict policy/audit/COW/concurrency, canonical OpenAPI, public NGINX evidence, and PostgreSQL 14–18 CI, merged as `067676314e0d9664d40cb8514ea549b966a4eb2d` | COMPLETE — E2E PROVEN |
| 077 / [PR #74](https://github.com/ulfe-lmi/slaif-agent-site/pull/74) | Agent pages/locales/navigation/redirects and dynamic Render, accepted and merged 2026-09-08 as `ae3a4a681bb888260192b7bb1b2a337b4906828d` | COMPLETE — E2E PROVEN |

## Objective 077 source revision

The protocol-final 077 source revision on [PR #74](https://github.com/ulfe-lmi/slaif-agent-site/pull/74)
maps the immutable 077-a through 077-z transcript to executable Agent,
Editor, Render, NGINX/browser, migration, concurrency, recovery, contract, and
hostile-negative evidence for bounded pages, locales, navigation, redirects,
and dynamic collection rendering. Its narrow information-architecture
contract is **COMPLETE — E2E PROVEN** and was accepted and merged through PR #74
on 2026-09-08. Its merge commit is the verified main/base stated above. The
contractual MVP remains **NOT COMPLETE**.

## Objective 078 source revision

The 078-m closure of the 078-j source revision on [PR #77](https://github.com/ulfe-lmi/slaif-agent-site/pull/77)
maps the immutable 078-a through 078-f transcript to the existing public Agent
and shared Render/Web/browser boundaries. Its bounded component slice is
**COMPLETE — E2E PROVEN** at the merged source revision: a clean NGINX-only
workflow creates and reads an empty-to-nested Section/Container/Heading/RichText
composition, updates content props, moves with semantic anchors, preserves
IDs/props/hierarchy/order/versions across Agent/Render/Web restarts, deletes
leaves then parents, and proves private browser artifacts, hostile negatives,
idempotency/audit/quota/COW isolation, and canonical non-change. The 078-g
continuation added the typed `design-system/v1` authority and bounded local
variant/layout/responsive mutation; 078-j repairs its exact property-level
scope/OpenAPI truth, initial design selection, removal/replay/no-effect
semantics, and classifies the existing Button/Image/CollectionGrid visual
properties. The 078-k audit closed full validation, responsive CREATE, renderer
cascade, human Editor/Puck preservation, and migration reversibility. The 078-l
continuation closes the responsive Agent MOVE and guarded 061-to-060 downgrade
proof, and 078-m records strategic technical acceptance after the approved
078-j whitespace correction. Focused public-Agent/PostgreSQL/Render/Web/Puck
evidence is retained and credited for technical acceptance. The accepted
Objective-077 revision is in history; PR #77 is now merged at `3cae3d6`.
Site-global theme precedence, global-region, exact-workspace Puck, review,
promotion, and publication remained **PARTIAL/NOT IMPLEMENTED** at the
time of the 078/2 increment; the accepted
078/2 theme increment does not claim that the contractual MVP is complete. Its
bounded V1–V2 renderer/browser evidence and diagnostic closure are complete on
merged PR #79; PR #80 separately closed the unqualified Chrome scan-coverage
gap. 078-v through 078-y implemented only the bounded page-style slice,
accepted and merged in PR #81 at `26cafc1`; global regions and catalog
expansion remained deferred at 078/4 (global regions were delivered in
078/5; catalog breadth is in delivery from 078/7 onward).

The 078-n continuation repaired the approved consumed-order link formatting
without changing the product tree. The historical 078-o continuation qualified
Next.js `16.3.3` against the two newly surfaced Critical advisories, with
matching lock/inventory/assertion updates and the required remote supply-chain
evidence. Its result is included in the accepted and merged 078/1 revision.

## Active and remaining sequence

`oap/active` names the last activated round until the next activation.
078/1, 078/2, 078/3, 078/4, 078/5, 078/6, and 078/7 are all accepted
and merged (verified merge SHAs per `oap/INCREMENTS.md`: PR #77 at
`3cae3d6cef2a92e7068856d21bc9a47b8190c22e`, PR #79 at
`a9d3e6800d5e8b5fd5c9cd9e0be5010184058c6b`, PR #80 at
`fe31c9f30a7797d0916ad7f8fb56344bc61526f3`, PR #81 at
`26cafc1c0c91de5eee8406e8d477c50ea0208058`, PR #85 at
`2746c9f08c00fd84dff59bfd1536ce7319e16ff9`, PR #86 at
`0faebd98cc0d9b14d4e00b7da165f08b815e7df6`, PR #87 at
`d9a7555662a976483b9716e41863de8ecd00decf`); increment 078/8 is accepted and merged in PR #88 at `ddd1559f021762316f5a64989a307355acb4aab2` on
2026-09-19; increment 078/9 is accepted and merged in PR #89 at `d8b1d360add9d583fa2cc64c451dd5d6faad8730` on 2026-09-20; increment 079/1 is accepted and merged in PR #92 at `577509e7bc990d85a10af5954bee3c6f7c888a4f` on 2026-09-22; increment 079/2 (Gallery + LogoGrid) is accepted and merged in PR #93 at `c149c39e66978c9ee53a7d92300a64e4297cfa56` on 2026-10-04; increment 079/3 (DocumentList + document class) is accepted and merged in PR #95 at `550c42c387bcddf12356ba2db299ef5bf99dd818` on 2026-10-04 (catalog 32/32); increment 081/1 (human Puck editing in the exact Agent workspace) is accepted and merged in PR #96 at `c48849f149417fccf5cc0a152bc3ca39aaaf49ba` on 2026-10-04; increment 082/1 (immutable freeze and review snapshot) is accepted and merged in PR #97 at `e689076cda0a882ad13f7b641ebdf8efdacba773` on 2026-10-05; increment 082/2 (human review surface, read-only) is accepted and merged in PR #98 at `f754e075364b56571307a41abc4b9dcf3f6f6af0` on 2026-10-05; increment 083/1 (real human accept) is accepted and merged in PR #99 at `22f38c783d062a9c5352f7bdde8607d9ac299f26` on 2026-10-05; increment 083/2 (real discard: the conflict remedy) is accepted and merged in PR #101 at `214909f3adf86b8dd4b9fa4a3b1ea9fca78faa2c` on 2026-10-06; increment 083/3 (outbox consumer and public media finalization) is accepted and merged in PR #102 at `c5b5d425b9600ef7ee85c22453bb4122bf1fbfa9` on 2026-10-18; increment 083/4 (freeze-time canonical revision coherence) is accepted and merged in PR #106 at `4bf74fdc8e74323045a7f8830cf393493e75fe0d` on 2026-10-18; increment 083/5 (faithful frozen review: the complete v2 snapshot format, the faithful shared frozen render read with private snapshot-scoped media bytes, and the 075->076->075 retained-snapshot rollback guard) is accepted and merged in PR #107 at `f35ec75319afd966d02ee2b7b8cb1db1eb4cd144` on 2026-10-25; increment 083/6 (frozen review control reliability: bounded operation-level diagnostics for the same-path frozen-review control sequence plus the fresh-main-document proof, with the postmerge 600 s CI stall diagnosis) is accepted and merged in PR #110 at `df307a955c5c39276fa34934395c7c2c1372ac1e` on 2026-10-26; increment 083/7 (certifi installer-copy remediation: exact patched certifi 2026.10.19 test lock, measured backend installer-copy removal, and the fail-closed merged-filesystem guard) is accepted and merged in PR #111 at `d18b6e4c9423f61de99b516be90619bf2ab5d3e0` on 2026-10-27; increment 083/8 (public whole-session promotion qualification (PUBLIC_API_QUALIFICATION_ONLY): the generic whole-session COW promotion/rollback mechanism qualified through the public 0.2.0 API on an owned disposable cluster) is accepted and merged in PR #112 at `d888b37f` on 2026-11-12 (rounds a-i closed PARTIAL, closed by the accepted final round 083-8-z); increment 083/9 (Node, Brotli, Chrome, and Python runtime security prerequisite) is accepted and merged in PR #113 at `40cd172109a22ef5f342589b59a4293f35379651` on 2026-11-02; increment 083/10 (workspace-isolated media) is accepted and merged in PR #116 at `e46ac542786e35e8c58eab507d7cfff547e74aff` on 2026-11-13; increment 083/11 (trusted mutation completion provenance) is accepted and merged in PR #117 at `d129c02c9ec398e09f012041d38e39ed9984344d` on 2026-11-13; 083/12 (reviewed whole-session operation binding: the reviewed-operations/v1 companion manifest, the product-owned proposed-side-effect producer provenance, the dual-digest approval transport, the 072 accept non-bypassability closure, and the 017 CT model PATCH repair) is accepted and merged in PR #118 at `eadca4e2c279d2e1dda8917a24058841a2ed9f93` on 2026-11-25; increment 083/13 (exact same-transaction heading-props row effects: the Agent and Human-on-Agent Editor capture boundary, first-touch qualification, and attribution/isolation evidence) is accepted and merged in PR #119 at `0731cb46f3f5328e1837954849d66874a8fae38e` on 2026-11-26; increment 083/14 (retain Heading row effects in the immutable review: the 081 retention binding of the recorded 080 facts of reviewed operations to the exact site, workspace, snapshot and manifest identity, the authorized current-pointer and exact-named-snapshot read, and the real lifecycle, refusal, atomic-rollback and downgrade proof) is accepted and merged in PR #123 at `6306b8c4bc3b47bdbef53c3aaf17bba1b22eeadf` on 2026-11-27; 083/14 is closed; increment 084/1 (same-workspace overlapping Heading review: the verified stale-revision human re-review of the current trusted snapshot with both snapshots retained, the guarded legacy-freeze retry, and the trusted-pointer review read selection) is accepted and merged in PR #124 at `f370c647fcca3e4a027b96dbb6d82575d817cbe5` on 2026-11-28; increment 080/1 (real MCP semantic parity: the capability-bound read-only `site.describe` discovery tool on the MCP 2026-07-28 Streamable HTTP (JSON mode) wire contract, replacing the dead `/mcp/v1` scaffold) is accepted and merged in PR #125 at `b14330ebcc7e8b3a2e0d14ba2b184092fd32f481` on 2026-11-28; increment 084/2 (publish independent Heading edits after human re-review: the positive path after an immutable review went stale, with distinct same-site Heading edits by two workspaces, sibling publication, the durable stale-refusal, the authorized re-review at the new revision, and the B-to-C publication of both approved values) is accepted and merged in PR #126 at `2bcd92a693da9f856f48cd1bd0464433176c3bfc` on 2026-11-28; increment 083/15 (record the field inputs used by Agent collection projection validation: the bounded fact record of the field identity and validator-relevant definition facts that the trusted projection validation actually used, captured in the deciding per-field read, persisted in the same semantic mutation transaction as the COW view write and the 078 trusted completion) was abandoned with PR #127 closed unmerged on 2026-11-29; increment 083/16 (the re-delivery of the abandoned 083/15 scope, unchanged in substance) is accepted and merged in PR #128 at `fa2bc58f04580ca8824e3003ce308bcdfb80bbea` on 2026-11-29; increment 083/17 (retain collection projection input facts in the immutable review: the binding of the 083/16 `collection-view-field-input/v1` records of the exact reviewed operation set to the frozen immutable review inside the existing locked freeze transaction, with the trusted journal/manifest binding verification, the pre-aggregation budgets and exact read-back validation, the one authorized Control review read on the existing workspace review boundary, and the conditional downgrade protection) is accepted and merged in PR #129 at `1b0140c3cf7c43919dc78ef5386e5dae0672a486` on 2026-11-29; increment 083/18 (record Agent field-definition PATCH row effects: the bounded `field-definition-patch-row-effect/v1` fact capturing in the decisive update statement the exact preceding effective field row's localized boolean and definition counter and the actual resulting values returned by the write, bound to the exact server operation, capability, site, workspace, type and field, persisted in the same semantic mutation transaction as the COW field write and the 078 trusted completion, with the commit-time completion binding, the runtime direct-entry refusal, and the safe conditional downgrade) is accepted and merged in PR #130 at `737269580090189f23e9da7c3c877e0058f095e4` on 2026-11-29; increment 083/19 (retain field-definition PATCH effects in immutable reviews: the binding of the 083/18 `field-definition-patch-row-effect/v1` records of the exact reviewed operation set to the frozen immutable review inside the existing locked freeze transaction, with the trusted journal/manifest binding verification, the pre-aggregation budgets and exact read-back validation, the one authorized Control review read on the existing workspace review boundary, and the conditional downgrade protection) is accepted and merged in PR #131 at `42e808c9d57ae5776656edef95ce45ba3447403b` on 2026-11-30; increment 083/20 (identify the Agent PATCH producer on the effective field revision: the nullable product-owned UUID `producer_operation_id` on the actual effective `content.field_definition` row set in the decisive existing Agent field-definition PATCH UPDATE to the associated trusted server operation ID, cleared by a successful human Editor field writer, excluded from every public serializer, installed only through the documented quiesced operator transition with an unconditional downgrade ratchet) is in flight at `083-20-a` (branch `oap/083-20-a-field-revision-producer`, base `42e808c`). Acceptance and containment in `main` are
determined by OAP and GitHub state, not this document; GitHub remains
authoritative for live acceptance and merge state. All later order
files remain inert until strategy selects and signals them.

| Order | Contractual scope | Current status |
|---|---|---|
| 077 | Agent page, navigation, redirect, and bounded dynamic collection Render semantics | COMPLETE — E2E PROVEN and accepted/merged in PR #74 on 2026-09-08 at `ae3a4a6` |
| 078 | Agent composition and design semantics; bounded component, site-theme, and page-style data planes | COMPLETE — 078/1 is accepted and merged in PR #77 at `3cae3d6`; 078/2 is accepted and merged in PR #79 at `a9d3e68`; 078/3 is accepted and merged in PR #80 at `fe31c9f`; 078/4 is accepted and merged in PR #81 at `26cafc1`; 078/5 is accepted and merged in PR #85 at `2746c9f08c00fd84dff59bfd1536ce7319e16ff9`; 078/6 is accepted and merged in PR #86 at `0faebd98cc0d9b14d4e00b7da165f08b815e7df6`; 078/7 is accepted and merged in PR #87 at `d9a7555662a976483b9716e41863de8ecd00decf`; increment 078/8 is accepted and merged in PR #88 at `ddd1559f021762316f5a64989a307355acb4aab2` on 2026-09-19 and increment 078/9 is accepted and merged in PR #89 at `d8b1d360add9d583fa2cc64c451dd5d6faad8730` on 2026-09-20; the 078-bound catalog scope was closed by increments 079/1-3 (catalog 32/32); numeric 078 COMPLETE (reclassified 2026-10-04 by post-merge strategy bookkeeping after independent evidence verification per human D1) |
| 079 | Agent media semantics and references | COMPLETE (scoped) — 079/1 is accepted and merged in PR #92 at `577509e7bc990d85a10af5954bee3c6f7c888a4f` on 2026-09-22; 079/2 is accepted and merged in PR #93 at `c149c39e66978c9ee53a7d92300a64e4297cfa56` on 2026-10-04; 079/3 is accepted and merged in PR #95 at `550c42c387bcddf12356ba2db299ef5bf99dd818` on 2026-10-04; the 083-bound public-namespace retention/GC is explicitly excluded |
| 080 | Real MCP semantic parity | PARTIAL — increment 080/1 (the capability-bound read-only `site.describe` discovery tool on the MCP 2026-07-28 Streamable HTTP (JSON mode) wire contract, replacing the dead `/mcp/v1` scaffold) is accepted and merged in PR #125 at `b14330ebcc7e8b3a2e0d14ba2b184092fd32f481` on 2026-11-28; 080/1 is closed; the curated model/content/composition/design and browser tool families remain open |
| 081 | Human Puck editing in the exact Agent workspace | COMPLETE — 081/1 is accepted and merged in PR #96 at `c48849f149417fccf5cc0a152bc3ca39aaaf49ba` on 2026-10-04; numeric 081 complete (081/1 is the only planned 081 increment; no 081/2 is planned) |
| 082 | Immutable freeze and review snapshot | COMPLETE — 082/1 is accepted and merged in PR #97 at `e689076cda0a882ad13f7b641ebdf8efdacba773` on 2026-10-05; 082/2 (read-only review surface) is accepted and merged in PR #98 at `f754e075364b56571307a41abc4b9dcf3f6f6af0` on 2026-10-05; numeric 082 complete |
| 083 | Real human accept/discard promotion lifecycle | PARTIAL — 083/1 (real human accept) is accepted and merged in PR #99 at `22f38c783d062a9c5352f7bdde8607d9ac299f26` on 2026-10-05; 083/2 (real discard: the conflict remedy) is accepted and merged in PR #101 at `214909f3adf86b8dd4b9fa4a3b1ea9fca78faa2c` on 2026-10-06; 083/3 (outbox consumer and public media finalization) is accepted and merged in PR #102 at `c5b5d425b9600ef7ee85c22453bb4122bf1fbfa9` on 2026-10-18; 083/4 (freeze-time canonical revision coherence: the trusted materializer locks the canonical site revision at freeze time and acceptance rejects a stale snapshot with SITE_REVISION_CHANGED before digest replay, while old snapshots remain unchanged and viewable) is accepted and merged in PR #106 at `4bf74fdc8e74323045a7f8830cf393493e75fe0d` on 2026-10-18; 083/5 (faithful frozen review: the complete v2 snapshot format, the faithful shared frozen render read with private snapshot-scoped media bytes, and the 075->076->075 retained-snapshot rollback guard) is accepted and merged in PR #107 at `f35ec75319afd966d02ee2b7b8cb1db1eb4cd144` on 2026-10-25; 083/6 (frozen review control reliability) is accepted and merged in PR #110 at `df307a955c5c39276fa34934395c7c2c1372ac1e` on 2026-10-26; 083/7 (certifi installer-copy remediation) is accepted and merged in PR #111 at `d18b6e4c9423f61de99b516be90619bf2ab5d3e0` on 2026-10-27; 083/8 (public whole-session promotion qualification (PUBLIC_API_QUALIFICATION_ONLY)) is accepted and merged in PR #112 at `d888b37f` on 2026-11-12 (rounds a-i closed PARTIAL, closed by the accepted final round 083-8-z); 083/9 (Node, Brotli, Chrome, and Python runtime security prerequisite) is accepted and merged in PR #113 at `40cd172109a22ef5f342589b59a4293f35379651` on 2026-11-02; 083/10 (workspace-isolated media) is accepted and merged in PR #116 at `e46ac542786e35e8c58eab507d7cfff547e74aff` on 2026-11-13; 083/11 (trusted mutation completion provenance) is accepted and merged in PR #117 at `d129c02c9ec398e09f012041d38e39ed9984344d` on 2026-11-13; 083/12 (reviewed whole-session operation binding: the reviewed-operations/v1 companion manifest, the product-owned proposed-side-effect producer provenance, the dual-digest approval transport, the 072 accept non-bypassability closure, and the 017 CT model PATCH repair) is accepted and merged in PR #118 at `eadca4e2c279d2e1dda8917a24058841a2ed9f93` on 2026-11-25; increment 083/13 (exact same-transaction heading-props row effects: the Agent and Human-on-Agent Editor capture boundary, first-touch qualification, and attribution/isolation evidence) is accepted and merged in PR #119 at `0731cb46f3f5328e1837954849d66874a8fae38e` on 2026-11-26; increment 083/14 (retain Heading row effects in the immutable review: the 081 retention binding of the recorded 080 facts of reviewed operations to the exact site, workspace, snapshot and manifest identity, the authorized current-pointer and exact-named-snapshot read, and the real lifecycle, refusal, atomic-rollback and downgrade proof) is accepted and merged in PR #123 at `6306b8c4bc3b47bdbef53c3aaf17bba1b22eeadf` on 2026-11-27; 083/14 is closed; increment 083/15 (record the field inputs used by Agent collection projection validation: the bounded fact record of the field identity and validator-relevant definition facts that the trusted projection validation actually used, captured in the deciding per-field read, persisted in the same semantic mutation transaction as the COW view write and the 078 trusted completion, with the commit-time completion binding, the runtime principal denial, and the safe conditional downgrade) was abandoned with PR #127 closed unmerged on 2026-11-29; increment 083/16 (the re-delivery of the abandoned 083/15 scope, unchanged in substance) is accepted and merged in PR #128 at `fa2bc58f04580ca8824e3003ce308bcdfb80bbea` on 2026-11-29; increment 083/17 (retain collection projection input facts in the immutable review: the binding of the 083/16 `collection-view-field-input/v1` records of the exact reviewed operation set to the frozen immutable review inside the existing locked freeze transaction, with the trusted journal/manifest binding verification, the pre-aggregation budgets and exact read-back validation, the one authorized Control review read on the existing workspace review boundary, and the conditional downgrade protection) is accepted and merged in PR #129 at `1b0140c3cf7c43919dc78ef5386e5dae0672a486` on 2026-11-29; increment 083/18 (record Agent field-definition PATCH row effects: the bounded `field-definition-patch-row-effect/v1` fact capturing in the decisive update statement the exact preceding effective field row's localized boolean and definition counter and the actual resulting values returned by the write, bound to the exact server operation, capability, site, workspace, type and field, persisted in the same semantic mutation transaction as the COW field write and the 078 trusted completion, with the commit-time completion binding, the runtime direct-entry refusal, and the safe conditional downgrade) is accepted and merged in PR #130 at `737269580090189f23e9da7c3c877e0058f095e4` on 2026-11-29; increment 083/19 (retain field-definition PATCH effects in immutable reviews: the binding of the 083/18 `field-definition-patch-row-effect/v1` records of the exact reviewed operation set to the frozen immutable review inside the existing locked freeze transaction, with the trusted journal/manifest binding verification, the pre-aggregation budgets and exact read-back validation, the one authorized Control review read on the existing workspace review boundary, and the conditional downgrade protection) is accepted and merged in PR #131 at `42e808c9d57ae5776656edef95ce45ba3447403b` on 2026-11-30; increment 083/20 (identify the Agent PATCH producer on the effective field revision: the nullable product-owned UUID `producer_operation_id` on the actual effective `content.field_definition` row set in the decisive existing Agent field-definition PATCH UPDATE to the associated trusted server operation ID, cleared by a successful human Editor field writer, excluded from every public serializer, installed only through the documented quiesced operator transition with an unconditional downgrade ratchet) is in flight at `083-20-a` (branch `oap/083-20-a-field-revision-producer`, base `42e808c`); 083 remains PARTIAL until the remaining 083 increments are merged (084+ planned) |
| 084 | Conflict-safe review lifecycle | PARTIAL — increment 084/1 (same-workspace overlapping Heading review: the verified stale-revision human re-review of the current trusted snapshot with both snapshots retained, the guarded legacy-freeze retry, and the trusted-pointer review read selection) is accepted and merged in PR #124 at `f370c647fcca3e4a027b96dbb6d82575d817cbe5` on 2026-11-28; increment 084/2 (publish independent Heading edits after human re-review: the positive path after an immutable review went stale, with distinct same-site Heading edits by two workspaces, sibling publication, the durable stale-refusal, the authorized re-review at the new revision, and the B-to-C publication of both approved values) is accepted and merged in PR #126 at `2bcd92a693da9f856f48cd1bd0464433176c3bfc` on 2026-11-28; the Objective-084 conflict-safe review proof is recorded as covered by the accepted 084/1 (`f370c647fcca3e4a027b96dbb6d82575d817cbe5`) and 084/2 (`2bcd92a693da9f856f48cd1bd0464433176c3bfc`) increments plus the retained concurrency, authority and recovery regressions; the remaining 084 scope stays open |
| 085 | Dynamic News product vertical | NOT IMPLEMENTED |
| 086 | Destructive Agent isolation proof | NOT IMPLEMENTED |
| 087 | Approved-origin source tools and responsive sweep | NOT IMPLEMENTED |
| 088 | Contractual fixture reconstruction | NOT IMPLEMENTED |
| 089 | Expiry, cleanup, and worker-claim lifecycle | PARTIAL |
| 090 | Backup and restore operational proof | NOT IMPLEMENTED |
| 091 | Final hostile MVP truth gate | NOT IMPLEMENTED |

This document does not activate any order. Objective 088 is a contractual MVP
objective, not post-MVP work.

## Evidence policy

Acceptance requires production behavior through its intended public boundary,
relevant negative evidence, and the architecture invariants. A green check or
the existence of a route, type, helper, or order file is not evidence that the
corresponding contractual capability is complete.
