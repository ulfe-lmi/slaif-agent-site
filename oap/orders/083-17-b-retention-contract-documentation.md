# 083-17-b — correct the retained projection evidence documentation

## Identity and review disposition

Objective 083, increment 083/17, round `083-17-b`,
`AMEND_EXISTING_PR`. Amend draft PR #129
(<https://github.com/ulfe-lmi/slaif-agent-site/pull/129>) on its
existing branch `oap/083-17-a-retain-collection-projection-inputs`.
Verified protected `main` is
`fa2bc58f04580ca8824e3003ce308bcdfb80bbea`. The exact delivery
head is `a6afa3cb7aa2d948f8aac86a366f8f20b9bdc05d` with sole
implementation parent `87f682d786d6b96f38fdbff39aee5ac85af0fc85`.
The 083-17-a response closed on 2026-11-29 at 18:14:06 UTC.
Use the existing isolated checkout for this PR. Preserve published
commits, orders and reports byte-for-byte. Do not open another PR.

The 083-17-a review found incorrect product documentation, so
the first delivery was not accepted. This is the single allowed
repair under the 2026-11-26 operating rhythm. Source review and
runtime evidence substantiate the behavior below. Correct the
documentation to that behavior. Preserve product code, tests,
workflows, dependencies, rules and policy.

## Required correction

1. In the 083/17 section of `docs/SECURITY.md`, remove the
   pre-feature snapshot from the uniform 404 cases. A currently
   authorized human whose site, workspace and snapshot bind
   receives HTTP 200 with `status: unavailable` and
   `reason: pre_feature_snapshot` for a valid pre-feature review.
   The successful captured states distinguish zero covered
   operations from a covered operation whose projection was
   explicitly empty. Unknown, foreign, or inconsistent binding
   takes the existing uniform 404. A malformed snapshot UUID is
   rejected by framework validation with 422. Describe only the
   authentication and other status distinctions supported by the
   actual route and existing coverage.
2. Describe the authority precisely. The retention table is
   owner-only and no runtime role receives direct table access.
   The review worker can execute the capture definer and the
   Control role can execute the read definer behind the human
   authorization boundary. Neither runtime role gets the other
   definer. Other ordinary runtime roles get neither. Do not
   count the owner as an ordinary runtime role or claim all of
   these assertions were exercised through real logins when
   evidence uses privilege introspection for some roles.
3. Correct the misleading nine-key list and byte terminology in
   the same section. The trusted 079 manifest admission verifies
   the exact completion envelope against the journal. The 084
   retention binding re-checks the fact and journal site/workspace,
   completed Agent operation and view, and the matching nine-key
   manifest identity's operation, family, principal type, actual
   capability principal, resource type and view. Do not call
   site/workspace fields in the nine-key identity or claim 084
   rechecks request keys. The per-projection 8192 limit measures
   PostgreSQL JSONB text octets. The full retained envelope uses
   the exact canonical UTF-8 representation before aggregation
   and on read-back.
4. In the 083/17 section of `docs/TESTING.md`, describe the real
   provisioned cross-definer denials separately from table and
   grant introspection. Name the non-GET methods tested in the
   actual cases where the text implies every method was exercised.
   State the authorized pre-feature response status explicitly.
   Preserve the six native and public edge evidence honestly.

Do not redesign the runtime, change the schema, add or weaken tests,
introduce another role, broaden scope into producer origin or closure,
or change any earlier transcript. Keep the correction scoped to
these two documentation sections, the exact new order and active
pointer, and the new executor report. Record the corrections in the
new report so the contradictory lines in the immutable a report
are explicitly superseded for this increment.

## Verification and delivery

Receive exactly ASCII `OK` and EOF, resolve the selected order, and
reconcile the named PR and exact head. Work forward-only on its
existing branch. Before pushing, verify the product, test, dependency
and policy bytes are identical to the verified a delivery and list
every changed path. The verified 486-test owned serial native run
and focused evidence on `87f682d786d6b96f38fdbff39aee5ac85af0fc85`
apply when those bytes match. Record the exact result and comparison.
Run the relevant text and repository gates on the repair, including
the pinned Markdownlint and Mermaid verifier. Keep all final
required checks, ten actual PostgreSQL matrix jobs, all 19 Compose
projects and six device profiles with the new public proof, CodeQL
and fresh six-image evidence. Preserve the 2026-11-26 reporting
and stop conditions.

Commit the exact order and `oap/active` with the docs-only repair.
Push the existing draft PR forward. Write a new concise report
only at `oap/reports/083-17-b-retention-contract-documentation.md`.
Include the literal implementation SHA, the `SELF` publication
marker, exact observed gate subjects and a correction to the a
report's misleading behavior claims. Lint the exact report bytes
with repository configuration and run
`/tmp/oap-083-17-b-control/check-report.py` before any publication.
Keep passwords, secrets, connection material and runtime handles
out of all artifacts and output. Commit that report alone on top
of the literal implementation head, verify exact remote and
canonical bytes, and send one exact ASCII `OK` and EOF. Root owns
review and merge.
