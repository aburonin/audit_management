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
