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
test_creation: Audit Risk (title mandatory), Audit Procedure Template Item (Procedure ID required),
Audit Procedure Catalog (link to Audit Procedure TEST not found), Audit Control (control_title mandatory).
test_basic_creation: Audit Report (audit_plan mandatory), Audit Report Engagement Reference and
Audit Report Finding (child tables: parent/parenttype missing).
Cause: the auto-generated test stubs do not fill required fields. Not an install problem.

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
