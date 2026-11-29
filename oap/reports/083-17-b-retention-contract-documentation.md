# OAP round 083-17-b report — correct the retained projection evidence documentation

- Round: `083-17-b` (Objective 083, increment 083/17), `AMENDED_EXISTING_PR`
- Order: `oap/orders/083-17-b-retention-contract-documentation.md` (5574 bytes, sha256 `663859a9026726b92535fef915773e3342d394168c54df0df8b3efc516a897ca`), committed byte-exact with the repair
- `oap/active` committed as exactly `083-17-b` + LF (9 bytes, sha256 `b8ead4f72ab7aaaf2cf30137f33aa01955bbbace81cea6a885626fac36914cc0`)
- Status: COMPLETE (the docs-only repair is delivered; local text/repository gates on the repair are green; implementation-head CI observed in flight at publication and independently verified by strategy at the final report head)
- Repo: `ulfe-lmi/slaif-agent-site`
- Base: verified protected remote `main` `fa2bc58f04580ca8824e3003ce308bcdfb80bbea`
- Branch: `oap/083-17-a-retain-collection-projection-inputs` (the existing branch, amended forward-only)
- PR: #129 <https://github.com/ulfe-lmi/slaif-agent-site/pull/129> (draft; the single PR for this increment, amended — no new PR)
- Verified a delivery head: `a6afa3cb7aa2d948f8aac86a366f8f20b9bdc05d` (a report commit; implementation parent `87f682d786d6b96f38fdbff39aee5ac85af0fc85`)
- Starting remote SHA (a delivery): `a6afa3cb7aa2d948f8aac86a366f8f20b9bdc05d`
- Implementation head SHA (report parent): `d79b815e146712908ba0b93e0754d490452447b5` (sole parent `a6afa3cb7aa2d948f8aac86a366f8f20b9bdc05d`)
- Pushed commits: `d79b815e146712908ba0b93e0754d490452447b5` (the docs-only repair, 4 paths), plus the report-only commit whose sole parent is `d79b815e146712908ba0b93e0754d490452447b5`

Implementation head SHA: d79b815e146712908ba0b93e0754d490452447b5

Report publication commit: SELF

## What this round does

One bounded documentation repair on the live draft PR #129: the 083/17
sections of `docs/SECURITY.md` and `docs/TESTING.md` are corrected to
the behavior the a-round source review and runtime evidence
substantiate. No product code, tests, workflows, dependencies, rules,
policies, schema, roles or transcripts changed; no new PR; forward-only
history on the existing branch.

## The four corrections

1. `docs/SECURITY.md`: the pre-feature snapshot is removed from the
   uniform 404 cases. A currently authorized human whose site,
   workspace and snapshot bind receives HTTP `200` with
   `status: unavailable` and `reason: pre_feature_snapshot` for a
   valid pre-feature review; the successful captured states
   distinguish zero covered operations (`captured`, exact empty
   array) from a covered operation whose projection was explicitly
   empty (served record, exact empty `projection_fields`); unknown,
   foreign or inconsistent binding keeps the existing uniform `404`;
   a malformed snapshot UUID is the framework `422`. Only the
   authentication and other status distinctions the actual route and
   existing coverage support are described (`401` framework session
   gate, uniform `404`, `422`, routing `405`, the three `200` served
   states).
2. `docs/SECURITY.md`: the authority is described precisely. The
   retention table is owner-only and no runtime role receives direct
   table access (no SELECT/INSERT/UPDATE privilege, established by
   introspection); the review worker can execute the capture definer
   and the Control role can execute the read definer behind the human
   authorization boundary; neither runtime role gets the other
   definer, and that cross-denial is the one proven at the real
   provisioned logins; the other ordinary runtime roles get neither
   definer and no table access, established by privilege
   introspection; the owner is the implicit table and function
   owner, not counted as an ordinary runtime role, and holds no
   runtime grant.
3. `docs/SECURITY.md`: the nine-key manifest identity is the
   completion envelope the trusted 079 manifest admission verifies
   field-for-field against the journal — including its request
   identity and request digest keys, which the 084 re-check does not
   repeat; the 084 retention binding re-checks the fact and journal
   site/workspace, the completed Agent operation and view, and the
   matching nine-key identity's operation, family, principal type,
   actual capability principal, resource type and view; site and
   workspace are bound at the manifest and journal level, not
   identity keys. The per-projection 8192 limit is measured in
   PostgreSQL JSONB text octets (`projection_fields::text`); the full
   retained envelope uses the exact canonical UTF-8 representation
   before aggregation and on read-back.
4. `docs/TESTING.md`: the real provisioned cross-definer denials (the
   `slaif_control` login refused the capture definer, the
   `slaif_review_worker` login refused the read definer) are described
   separately from the table and grant introspection; the non-GET
   methods actually exercised are named — POST, PATCH and DELETE — in
   both the native case and the NGINX case; the authorized pre-feature
   response status is stated explicitly (HTTP `200`,
   `status: unavailable`, `reason: pre_feature_snapshot`); the six
   real native tests and the public edge evidence are preserved
   honestly.

The contradictory lines of the immutable 083-17-a report — the
pre-feature snapshot listed among uniform 404 cases, "proven at the
real provisioned logins" claimed for the whole role-denial surface,
the nine-key list including site and workspace, "every non-GET
method", and "8192 canonical UTF-8 octets" — are explicitly
superseded for this increment by the corrected sections and this
report.

## Files changed (4)

- `docs/SECURITY.md` — the 083/17 section only (the four
  corrections 1–3 above)
- `docs/TESTING.md` — the 083/17 section only (correction 4)
- `oap/active` — `083-17-a` to `083-17-b`
- `oap/orders/083-17-b-retention-contract-documentation.md` — the
  exact order, added byte-exact

## Byte identity with the verified a delivery (evidence-reuse gate)

- `git diff --name-status a6afa3cb7aa2d948f8aac86a366f8f20b9bdc05d`
  on the repaired tree lists exactly the four paths above; no path
  outside `docs/` and `oap/` is touched. Product
  (`services/backend/src`), tests (`services/backend/tests`,
  `tests/e2e`, `tests/repository`), dependency
  (`pyproject.toml`, `uv.lock`, `package.json`, `pnpm-lock.yaml`)
  and policy/tooling bytes are byte-identical to the verified a
  delivery.
- Because those bytes match, the verified 486-test owned serial
  native run on the a implementation head
  `87f682d786d6b96f38fdbff39aee5ac85af0fc85` (log
  `/tmp/oap-083-17-a-full-integration-2.log`, sha256
  `0c00995484b778cbd23976977315ebd7fc561dc592a31a00f679f19fba0ed64f`,
  `486 passed in 4989.94s (1:23:09)`, zero FAILED/ERROR markers) and
  the focused evidence recorded in the a report apply to this repair
  without rerun; no product, test or fixture byte changed.

## Local verification (exact commands, subject `d79b815…` tree)

- `npx --yes markdownlint-cli2@0.23.2 "**/*.md"` (pinned, Node
  v24.22.0): `0 issues in 0 files` over 663 Markdown files, RC 0
  (log `/tmp/oap-083-17-b-mdlint.log`)
- `python3 tools/check_mermaid.py`: `PASS Mermaid rendering: 16
  diagram(s) in 3 file(s); 672 Markdown file(s) scanned; CLI
  11.16.0`, RC 0 (log `/tmp/oap-083-17-b-mermaid.log`)
- `python3 -m compileall -q tools tests/repository`: RC 0
- `python3 -m unittest discover -s tests/repository -p
  'test_*.py'`: `Ran 102 tests … OK`, RC 0
  (log `/tmp/oap-083-17-b-repo-units.log`)
- `python3 tools/check_repository.py`: `PASS repository policy`,
  RC 0 (log `/tmp/oap-083-17-b-check-repo.log`)

## GitHub CI (observed states at publication)

Observed at 2026-11-29T18:44:17Z for the implementation head
`d79b815e146712908ba0b93e0754d490452447b5`:

- CI run 46296803214: `in_progress`. Observed job states:
  completed/success — Python 3.12, 3.13 and 3.14 quality and
  package, Repository policy, Mermaid, Markdown, Dependency review;
  in_progress — Compose and edge packaging (the 19-project matrix
  with the six device profiles), Node contracts, Supply-chain
  evidence (the six-image gate), and all ten actual PostgreSQL
  14–18 matrix jobs (Foundation PG Group A and Group B).
- CodeQL run 46296803186: `queued`.

Per the round guidance this docs-only report does not wait solely on
the intermediate head's CI: the states above are recorded exactly as
observed, pending/running is never reported as success, and strategy
independently verifies the full exact final report-head gates —
every required check, the ten actual PostgreSQL 14–18 matrix jobs,
all 19 Compose projects and six device profiles with the new public
proof, CodeQL and the fresh six-image supply-chain evidence — before
acceptance. The report-only commit changes only this report file.

## Documentation

- `docs/SECURITY.md`, `docs/TESTING.md`: only the 083/17 sections
  changed, as itemized above; all other documentation, including the
  083/16 section and every earlier transcript, is untouched.
- The immutable 083-17-a report is preserved byte-for-byte.

## Credential hygiene

- This round is documentation-only: no fixture was started, no
  database or service was contacted, and no credential, password,
  connection material, capability, cookie or runtime handle appears
  in this report or in any output produced this round.

## Confirmations

- `AMENDED_EXISTING_PR`: one existing draft PR (#129) amended
  forward-only (one new commit on the verified a delivery head); no
  second PR; no merge, no auto-merge, no close by the executor.
- No product, test, workflow, dependency, rule or policy byte
  changed (byte-identity proof above); no test added or weakened; no
  new role; no schema or runtime redesign; scope kept to the two
  documentation sections, the exact order and active pointer, and
  this report.
- The activated order and `oap/active` bytes are committed byte-exact
  with the repair; previous orders, reports and active history are
  untouched.
- The 083-17-a response stays closed; no control or response signal
  was read or sent except this round's single received control `OK`
  and this round's final response.
- Only owned scratch files under `/tmp/oap-083-17-b-*` were used; no
  external service, no broad deletion.
- `COMPLETE`/`OK` in this report is a delivery statement, not an
  acceptance; strategic review owns acceptance and merge.

## Limitations and remaining scope

- The GitHub CI states above are observed at publication; the
  authoritative final-check state is established by the report-head
  runs strategy verifies independently.
- No other scope was opened: producer origin attribution, closure,
  runtime redesign, acceptance or re-review semantics remain
  unchanged, and Objective 083's remaining increments stay open per
  the reconciled ledgers.
