# progress: am-install (STEPS 1.1)

## Done
- `scripts/am_local_bench.sh` (up IMAGE_TAG / sync / test / noerpnext / down), prefix `am-`, no host ports.
- Install on r3 and r4 with `erpnext` + `audit_management`; `migrate` ok on both. Logs in `~/am-logs/`.

## Pinned facts
| | r3 `v16.54.0-r3` | r4 `v16.62.0-r4` |
|---|---|---|
| image id | sha256:6f91afa5e8e5... | sha256:8e1ee4595b2b... |
| Frappe | 16.55.2 | 16.63.1 |
| ERPNext | 16.54.0 | 16.62.0 |
| tests ran/passed/failed/skipped | 20/13/7 (all errors, 0 failures)/0 | 20/13/7/0 |

Note: the r3 tag says 16.54 but its Frappe is 16.55.2 (the tag follows ERPNext).
No difference between r3 and r4 in test results.

## Failing tests (same 7 on both images, not fixed here)
They are hand-written upstream tests (commit 7ccdd4e, "First Commit"), in nested packages
`doctype/<dt>/test_<dt>/test_<dt>.py`, not auto-generated stubs. Each inserts a document with one field or none.
Causes, from the tracebacks (`am-install-r3-test.log`) and the doctype JSON:
| Test | Cause |
|---|---|
| Audit Risk `test_creation` | sets only `risk_id`; `title` is mandatory |
| Audit Report `test_basic_creation` | required link `audit_plan` not set |
| Audit Report Engagement Reference | child table (`istable=1`) inserted on its own; parent/parenttype missing |
| Audit Procedure Template Item | `LinkValidationError: Could not find Audit Procedure: TEST001` (its `audit_procedure` links to a Catalog record that does not exist); also a child table |
| Audit Procedure Catalog | `Procedure ID is required` (named after `procedure_id`; test sets only `procedure_title`) |
| Audit Control | `control_title` is mandatory |
| Audit Report Finding | child table inserted on its own |
Three of the seven can never pass as written (child tables cannot be inserted alone). Not an install problem.

## The 13 passes are mostly dummies (auditor F2)
- 8 of the 13 are `test_dummy` with `assertTrue(True)`; only 5 exercise anything.
- The source has 21 `def test_` methods but 20 run: `audit_report/test_audit_report.py::TestAuditReport.test_dummy`
  never runs, because the package `audit_report/test_audit_report/` (with `__init__.py`) shadows the module of the same name.
- So "13 passed" overstates how much of the app is tested. Not fixed in this step.

## Finding: install without ERPNext (fixed in follow-up)
Before: `required_apps` commented out, so on a Frappe-only site `install-app audit_management` exited 0 (`am-noerpnext-r3.log`, red).
Fix: `required_apps = ["erpnext"]` in hooks.py. Proof on r3 (logs `~/am-logs/am-requiredapps-*.log`):
- Site with ERPNext, fresh `up`: install + migrate pass; tests still 20 ran / 13 pass / 7 error.
- Frappe-only site on a bench that has erpnext: Frappe does NOT fail; it installs erpnext first, then the app (exit 0, `am-requiredapps-noerpnext-r3.log`).
  So the dependency is enforced by installing it, not by failing.
- Bench without erpnext (erpnext removed from sites/apps.txt): install exits 1, `Exception: App erpnext not in apps.txt`, app not installed (`am-requiredapps-erpnext-not-in-bench-r3.log`). The message names erpnext but is a raw traceback.
pyproject `[tool.bench.frappe-dependencies]`: unchanged. It only supports frappe-style version pins for frappe; no evidence for an erpnext pin, and hooks.py `required_apps` is what Frappe's installer reads.

## Deviations
- Added a `noerpnext` subcommand for the negative check (brief listed four subcommands).
- Bench `get-app` needs a git repo, so the script copies the tree without `.git` and makes a one-commit repo in the container.
- Negative check run on r3 only.

## Not verified
- Browser/UI behaviour, any test beyond the app's own suite, whether the app's doctypes with ERPNext links are broken on a no-ERPNext site.

## Audit fixes (audit of e436dcc)
| Finding | Commit | Result |
|---|---|---|
| F1 causes of 7 failing tests, F2 dummies/unrun test | 0f962a3 | progress.md corrected (above) |
| F3 `noerpnext` asserts real behaviour | 3543a7b | (a) erpnext pulled in, both installed: PASS; (b) no erpnext in apps.txt: exit non-zero, names erpnext, app not installed: PASS (`~/am-logs/am-audit-fix-r4-noerpnext.log`) |
| F6 disk check | 0dc581f | `up` refuses under 8 GB free in /var/lib/docker (20 GB free at run time) |
| F5 commit in logs, r4 re-run | bc6eb9b | r4 `v16.62.0-r4`: install + migrate ok; 20 ran / 13 passed / 7 errors (same 7) |
F5 logs: `~/am-logs/am-audit-fix-r4-{up,test,noerpnext}.log`; line "commit under test: bc6eb9b..." is inside the logs. The only later commit changes progress.md.
F4: no code (Director accepted Frappe's auto-install behaviour).

# progress: am-followup (STEPS 1.2)

## Done
- `follow_up_audit.py` `validate()` rewritten. Director's four defects all verified in the JSON:
  1. Real DocType is `Audit Finding`, not `Audit Findings` (confirmed; the code raised `DocType Audit Findings not found`).
  2. Neither `Audit Finding` nor `CAPA` has `follow_up_audit` (confirmed). Real chain: `Follow-Up Audit.capa` -> `CAPA.reference_finding` -> `Audit Finding`.
  3. `CAPA.status` is `Open|In Progress|Pending Verification|Closed`; no "Overdue" (confirmed). A real field exists instead: `CAPA.is_overdue` (set in CAPA.validate), now used.
  4. `all([])` made an empty follow-up Resolved (confirmed).
- Note: the DocType name is `Follow-Up Audit` (hyphen), not "Follow Up Audit".
- Status rules: no CAPA -> `Not Started`; CAPA Closed and its finding Closed -> `Resolved`; CAPA Open or overdue -> `Unresolved`; anything else (In Progress, Pending Verification, closed CAPA with open finding) -> `In Progress`.
- Zero-item rule chosen: nothing linked is `Not Started` (an existing status option). Reason: no work exists, so nothing can be "resolved"; it needs no schema change.
- Tests: 8 real tests in `test_follow_up_audit.py` (the old dummy is kept untouched).
- Full suite on r3: 28 ran, 21 pass, 7 errors = the same 7 upstream errors (was 20 ran / 13 pass / 7).

## Deviations
- Test module sets `IGNORE_TEST_RECORD_DEPENDENCIES` (Audit Engagement, CAPA, User): without it Frappe's generated dependency records fail on ERPNext's `Payment Gateway`.
- Tests roll back in cleanup because `Audit Plan` has a fixed name (`audit_title-`), so a second insert would collide.

## Open questions
- "Several open items": a follow-up links one CAPA, and a CAPA one finding, so the most it can see is two items (CAPA + finding). "Several" CAPAs/findings per follow-up would need a child table or reverse link field: a schema change, not done. Owner decision needed if wanted.
- Not verified: browser path by hand; the `.js` client script is a stub (its doctype name `FollowUpAudit` is also wrong, left alone: not in the brief).

## Audit follow-up fixes (audit of 55d8e90 / 1edb192)
| Finding | Commit | Result |
|---|---|---|
| F5 draft CAPA counted as Resolved | 1181b95 | CAPA is submittable (`is_submittable: 1`). Rule: only a submitted CAPA (docstatus 1) can give Resolved; draft or cancelled, once closed, gives In Progress. Tests `test_closed_draft_capa_is_not_resolved`, `test_cancelled_capa_is_not_resolved`; the existing Resolved tests now submit the CAPA. Mutation (drop the docstatus check): exactly those 2 tests fail (`am-followup-fix-mut-docstatus.log`) |
| F6 type hint | c4c8b55 | `get_status_from_linked_records(self) -> str` |
| F3 one-open-item built with db.set_value | 1ea1941 | test now makes a second real CAPA on the finding (saved through CAPA validate/on_update) so the finding is "Under Review" by the real path; first CAPA closed and submitted |
Not code, recorded only:
- F1 (Medium, waiting on the owner): "several open items" cannot be expressed. `Follow-Up Audit` has one `capa` Link; more would need a child table or reverse link (schema change). Nothing added.
- F2: `CAPA.is_overdue` is a stored field set only in CAPA.validate, so it goes stale (e.g. target date passes while nobody saves the CAPA). Our status logic trusts it. Not changed.
- F4: red logs `am-followup-red.log` and `am-followup-red-final.log` print "commit under test: 2384e8e" but the script prints HEAD while `sync`/`up` copy the working tree; the test file they ran was the d119ed9 version (the "Audit Findings not found" red, 184 matches). So they cover d119ed9's test file, not 2384e8e. `am-followup-green.log` header says d119ed9 but ran with the fix in the tree (fix commit 55d8e90 was uncommitted then); `am-followup-full.log` and `mut1/mut2` say 55d8e90.
- Test-order note: running the module after the full suite on the same site fails with a duplicate `Audit Plan` `audit_title-` (some other test leaves one behind); run the module on a fresh site or first.

Re-run on r3 (`~/am-logs/am-followup-fix-*.log`, triage `.triage.txt`), commit under test 1ea1941 (clean tree):
- module: 10 ran, OK. Full: 10 (follow-up) + 20 (rest) = 30 ran, 23 pass, 7 errors (same 7 upstream). Mutation run used an uncommitted edit (reverted) on a fresh site.

# progress: am-roles (STEPS 1.4)

## Done
- Roles `Audit Staff`, `Audit Reviewer`, `Engagement Manager`: created by `before_install` (`audit_management/install.py`) and by pre-model-sync patch `create_audit_roles` for existing sites. Created before DocType sync because DocType permission rows name them.
- 15 non-child DocTypes got three extra permission rows; the System Manager row is untouched. Child tables still grant nobody (they follow the parent).
- `licence-request.md` drafted. Not sent, no upstream issue.

## Role matrix (rights shown are the write-type rights; read on all; see "Audit fixes" for print/report/export/email/share)
| DocType group | Audit Staff | Audit Reviewer | Engagement Manager |
|---|---|---|---|
| Audit Finding, Audit Risk, Audit Control, Audit Procedure Control, Audit Procedure Risk, Follow-Up Audit, CAPA | write, create | write, create, (CAPA) submit | write, create, delete, (CAPA) submit, cancel, amend |
| Audit Program | write (see M2) | write (see M2) | write, create, delete |
| Audit Plan, Audit Engagement, Auditable Entity, Audit Business Process, Audit Procedure Catalog, Audit Procedure Template | read only | read only | write, create, delete |
| Audit Report | read only | write | write, create, delete |
No audit role has delete except Engagement Manager. None holds any role from the powerful list; no non-audit DocType has a permission row for them.

## Choices where the plan was silent
- Procedure Catalog and Template are read-only for staff and reviewer (reference data).
- Reviewer may write an Audit Report (to review it) but not create it.
- Extra powerful roles tested beyond the named ones: Administrator, Script/Workspace/Website Manager, Auditor, Purchase/Sales/Stock/HR Manager.
- Frappe has no role inheritance; the test checks the roles a user resolves to, and that no DocPerm / Custom DocPerm row of the audit roles lies outside the audit app.
- Roles are not restricted on the workspace/report JSON; not needed for this step.

## Tests (`audit_management/tests/test_audit_roles.py`, 10 tests) — SUPERSEDED, first round only
*(Superseded: the module now has 25 tests; the final counts are in the "Final run" line at the end and in the PR body.)*
Full suite r3: 40 ran (the runner lists the integration set and the whole set), 33 pass, 7 errors = the same 7 upstream errors. Logs `~/am-logs/am-roles-*.log`.
Mutation proof: `Accounts User` added to the Audit Staff user in `test_audit_staff_cannot_touch_accounts_documents` -> that test FAILS (`Lists differ: [('Sales Invoice','read'), ...] != []`, `am-roles-mutation.log`); reverted, green.

## Not verified
Browser/desk behaviour; r4 image; Custom DocPerm edits made by an owner on a live site (the test would flag audit-role rows outside the app).

Note: a second full run on the SAME site gives 10 errors (Duplicate entry from upstream tests that commit data); a fresh `up` gives 33 pass / 7 errors. Final log `am-roles-final.log` is the fresh run.

## Audit fixes (second audit of 1.4)
Commit map: M1 `584f78d`, M2 `2f22b52`, L3 `1445949`, L1 `174bdae`, L2 `8951a8c`, L4 `8a282a1`. Each carries its test; red proof logs `~/am-logs/am-roles-fix-*-red.log`, mutation logs `*-mutation.log`.
- **M1** No audit role has `share` anywhere. No audit role holds a right System Manager lacks on the same DocType, with ONE justified exception: `report` on Audit Finding and CAPA (the ref DocTypes of the shipped script reports Open Audit Findings and CAPA Tracker; those reports have no role table, so running them needs `report` on the ref DocType). That is the allow-list `REPORT_RIGHT_EXCEPTIONS` in the test. Otherwise `print`/`report` kept only where System Manager has them (Procedure Control, Procedure Risk, Report, Auditable Entity); `export`/`email` only for Engagement Manager and only where System Manager has them; Staff and Reviewer have neither anywhere. Side effect: `print` was dropped on the 11 DocTypes where System Manager lacks it. If the owner wants print, give System Manager `print` too.
- **M2 (revised, permlevel)** Audit Staff and Audit Reviewer have `write` (level 0) on Audit Program, no create, no delete, so they can do the procedure work in the child table. My earlier claim that a narrower right "would need a schema change" was wrong: `permlevel` is a field property, no column moves. Now:
  - Audit Program HEADER fields (title, audit_engagement, engagement_milestone, objective, prepared_by, prepared_on, status, remarks, audit_plan, auditable_entity, naming_series and the fetched title/business-process fields) are permlevel 1. Write at level 1: Engagement Manager and System Manager only. Staff and Reviewer read level 1.
  - Audit Procedure `reviewed_by` and `reviewed_on` are permlevel 2 (child fields take the parent's permission rows). Write at level 2: Audit Reviewer, Engagement Manager, System Manager. Staff read only. Level 2, not 1, so a Reviewer can sign off without getting header write.
  - Frappe does not raise on a forbidden level change: it silently resets the field to the stored value on save. The tests check the reloaded value.
  - *(Superseded by the Row sign-off guard, the freeze and F1 below; see "What each role can really do after the whole branch".)* Staff/Reviewer CAN: open Audit Programs, edit procedure rows (result, performed_by/on, remarks, working paper, test steps), add and delete rows, set a row `status`. Reviewer additionally sets reviewed_by/reviewed_on. They CANNOT: create/delete a program, re-link it to another engagement, change the program status/title/objective/prepared_by, set reviewed_by/reviewed_on (Staff).
  - **(Superseded by "Row sign-off guard" below.) OWNER QUESTION (permlevel cannot express it):** a row `status` is one field: permlevel can allow or forbid all of its values, not "Completed yes, Reviewed no". Staff can therefore still set a row to `status = Reviewed` (without reviewed_by/reviewed_on, which they cannot set). Moving `status` to level 2 would stop Staff marking rows Completed. Choosing between that and a controller check is the owner's call; I added neither. Also open: Staff and Reviewer can still add/delete procedure rows (the `procedures` table is one field; locking it would stop them recording results), and Audit Program on_update still triggers the engagement's `update_status_based_on_programs` (db_set) when program statuses change, which now only an Engagement Manager can do at header level, but a row-status edit by Staff does reach the same method.
  - Red: `test_audit_staff_cannot_change_audit_program_header_fields` (`'AEN-#-#' != 'AEN-#-#'`), `test_audit_staff_cannot_forge_the_reviewer_sign_off_fields` (`('Administrator', date) != (None, None)`), `am-roles-perm-red.log`. Mutation (all permlevels removed from both JSONs): the same two fail, `am-roles-perm-mutation.log`. Existing Staff-records-result and Reviewer-signs-off tests stay green.
- **L1** replaced the two-constant test and its duplicate with one test over `frappe.get_roles` of a real user per audit role. Mutation (Report Manager added to that user) fails it.
- **L2** `test_install_hook_and_patch_create_the_roles`: hook registered (`frappe.get_hooks`), patch listed, and `ensure_audit_roles` recreates a deleted role. Mutation: `before_install` commented out in hooks.py fails it.
- **L4 (revised)** The earlier comment ("no permission check can be satisfied yet") was wrong: install and migrate run as Administrator, which passes every check. The flag was unneeded, so `ignore_permissions` is removed from install.py (the app now has none outside tests). The boundary test is renamed `test_ensure_audit_roles_creates_only_the_three_roles_as_administrator`; the whitelist mutation still fails it. Step 1.3's grep audit has no site to whitelist.
- **L3** bench script stamps the host HEAD (+ "uncommitted working-tree changes" when dirty) inside the bench at `up`/`sync`; `test` prints that stamp. Verified on a dirty tree (`am-roles-fix-L3-dirty.log`) and a clean one.
- Final run on r3 (`new-corp-erpnext-ci:v16.54.0-r3`), FRESH site, commit under test `8a282a1` (clean tree): module 26 ran OK (16 roles + 10 follow-up), rest 20 ran, 7 errors (the same 7 upstream). Total 46 ran, 39 pass, 7 errors; before the fixes it was 40/33/7. Log `~/am-logs/am-roles-fix-full.log`. The red proofs and mutations ran on one long-lived site, not fresh.
- Final run after the M2/L4 revision (r3, FRESH site, commit under test `a72e0b2`, clean tree): roles module 19 ran OK; full suite 29 ran OK + 20 ran with the same 7 upstream errors = 49 ran, 42 pass, 7 errors (was 46/39/7). Logs `~/am-logs/am-roles-perm-{module,full}.log`.

## Row sign-off guard (step 1.4 last gap)
- Owner decision: a controller check, not a further permlevel change (row `status` at level 2 would stop Staff marking rows Completed). `AuditProgram.validate` refuses a row whose `status` is `Reviewed` when the stored row was not already `Reviewed`, unless the session user holds `Audit Reviewer`, `Engagement Manager` or `System Manager` (`frappe.get_roles`). Fail closed: a user with none of them, including Guest, is refused. Administrator holds all roles, so install/migrate (run as Administrator) is unaffected. Unchanged Reviewed rows pass, so Staff can keep saving a program that has them. Rows are matched to the stored copy by row name; a row with no stored copy counts as new.
- Tests: `test_audit_staff_cannot_set_a_procedure_row_to_reviewed` (new, ValidationError) and `test_audit_staff_can_save_a_program_whose_row_is_already_reviewed` (new). Existing tests cover Reviewer can (`test_audit_reviewer_can_mark_a_procedure_reviewed...`) and Staff Completed + result (`test_audit_staff_can_record_a_procedure_result...`).
- Red (fix absent, r3): `AssertionError: ValidationError not raised`, 21 ran, 1 failure (`~/am-logs/am-roles-signoff-red.log`). Mutation (guard call replaced by `pass`): the same test fails (`am-roles-signoff-mutation.log`); restored, green.
- **Known and accepted (owner, Director's step-1.4 decision):** Audit Staff and Audit Reviewer can add and delete procedure rows in an Audit Program (the `procedures` table is one field). Not changed in this step. Candidate for step 1.3 (record-level isolation) or a later step.
- Final run (r3 `new-corp-erpnext-ci:v16.54.0-r3`, FRESH site, commit under test `1b751d8`, clean tree): roles module 21 ran OK; full suite 31 ran OK + 20 ran with the same 7 upstream errors = 51 ran, 44 pass, 7 errors (was 49/42/7). Logs `~/am-logs/am-roles-signoff-{module,full}.log`.

## Frozen sign-off (audit of a5cc4f9: M1, M2, L1, L2, L3)
- **M1** (97a1c1f): a user without Audit Reviewer / Engagement Manager / System Manager is refused any change to a level-0 field of a row whose STORED status is Reviewed, including moving it away from Reviewed. This supersedes "Unchanged Reviewed rows pass" above: a Reviewed row is frozen for Staff, except deletion and reordering (see "Final state" below). Tests: `test_audit_staff_cannot_edit_or_unreview_a_reviewed_procedure_row` (result, remarks, test_steps, status; message asserted), `test_audit_reviewer_can_edit_a_reviewed_procedure_row`; `test_audit_staff_can_save_a_program_whose_row_is_already_reviewed` now edits the other row. Red: 2 failures `ValidationError not raised` (`~/am-logs/am-roles-frozen-red.log`).
- **M2** (3dbc566): REPRODUCED on r3 (`~/am-logs/am-roles-frozen-m2-repro.log`): a crafted save with another program's row name moved that row into this program with `reviewed_by=Administrator`, `reviewed_on` set. Fix: for a non-reviewer, a row that is not new and has no stored copy is refused ("not part of this program"). After the fix the same payload is refused and the row stays in its program (`am-roles-frozen-m2-after.log`). Test `test_audit_staff_cannot_forge_sign_off_through_a_row_borrowed_from_another_program` builds the payload.
- **L1**: the old OWNER QUESTION line is marked superseded.
- **L3** (44c8a35): the guard test asserts the message "Only an Audit Reviewer or Engagement Manager can set".
- **L2**: proven on an installed site (`~/am-logs/am-roles-frozen-l2-patch.log`): roles and the patch-log row deleted, `bench migrate` printed "Executing audit_management.patches.create_audit_roles", the three roles are listed again. (The earlier "51 DocPerm rows" is NOT evidence for the patch: those rows are synced from the DocType JSONs and survive deleting the Role records. The evidence is the "Executing ...create_audit_roles" line plus the roles listed again.)
- Unchanged: Administrator holds all roles (install/migrate unaffected); Guest/unknown user/no roles are refused. Add/delete of rows remains the accepted gap (step 1.3).

## Audit of 285584d: F1, F3, L2 (step 1.4 final state)
- **F1** (fetch_from regression, REPRODUCED on r3, `~/am-logs/am-roles-fetch-red.log`): with a Reviewed row linked to a catalog entry, editing the catalog entry made the next Staff save of that program fail with "Only an Audit Reviewer or Engagement Manager can change a reviewed procedure (row 1)", because Frappe refetches `fetch_from` fields (procedure_title, expected_outcome, test_steps) on every draft save before `validate`. Fix: those fields are left out of the freeze for a row that has a `procedure_id`; `procedure_id` itself stays frozen. Deviation from the auditor's one-liner: for a Reviewed row WITHOUT `procedure_id` they stay frozen, because nothing refetches them there and `test_audit_staff_cannot_edit_or_unreview_a_reviewed_procedure_row` (test_steps edit) must keep passing. Test: `test_audit_staff_can_save_after_the_catalog_entry_behind_a_reviewed_row_is_edited` (Staff save succeeds after the catalog edit; Staff cannot change the row's remarks or its procedure_id; a forged procedure_title is reset to the catalog value).
- **F3** what the freeze covers and does not: it compares every row that is PRESENT in the saved payload with its stored copy. It covers editing and un-reviewing a Reviewed row, and setting a row to Reviewed. It does NOT cover (a) deleting a Reviewed row (Frappe deletes stored rows missing from the payload, the guard only loops over rows present), so Staff can erase a sign-off, and can re-add the row as Completed with no sign-off (re-adding it as Reviewed is refused); (b) reordering rows (`idx`). This is the accepted add/delete gap for step 1.3; not changed here.
- **What each role can really do after the whole branch (Audit Program):**
  - Audit Staff: read programs; edit procedure-row working fields (result, performed by/on, remarks, working paper) and set a row status up to Completed; add and delete rows (accepted gap). Cannot: create or delete programs, change program header fields, set a row to Reviewed, set reviewed_by/reviewed_on (a crafted payload is refused since 3dbc566), edit or un-review a row whose stored status is Reviewed (except by deleting it, see F3).
  - Audit Reviewer: all of the Staff rights, plus set a row to Reviewed, set reviewed_by/reviewed_on, edit a Reviewed row. Cannot create/delete programs or change header fields.
  - Engagement Manager (and System Manager): as Reviewer, plus program header fields, create and delete programs.
  - Not done: record-level isolation (step 1.3).
- Test counts for the final run are in the PR body (they cannot be in this file without another commit changing the tested tree).

## Corrections and known gaps at sign-off (Director, 17 Dec)

Added after the sign-off audit, which approved the step. Everything above stays as written; these lines win where they disagree.

1. **The text a reviewer signed follows later catalog edits.** A Reviewed row's `procedure_title`, `expected_outcome` and `test_steps` are `fetch_from` fields. Only Engagement Manager and System Manager can edit the catalog, and Staff cannot choose the new value, but after such an edit **the next save of the program by anyone, Staff included, silently writes the new catalog text into the Reviewed row**. An empty catalog value is written as empty. `Audit Program` has no `track_changes`, so no Version record is kept. This is the price of fixing the lock-out (F1); it is not a privilege hole, but a reviewer's sign-off can come to describe text they never saw.
   Candidate fix for a later step: `track_changes` on Audit Program, or copying the catalog text onto the row at sign-off.
2. **Fragility to watch (L4):** the `fetch_from` exclusion is only safe because none of the three fields uses `fetch_if_empty` and no Staff save path sets `ignore_links`. Adding either would silently change the freeze.
3. Earlier sections marked SUPERSEDED above were true when written and are kept for the record.
