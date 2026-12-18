import frappe

AUDIT_ROLES = ("Audit Staff", "Audit Reviewer", "Engagement Manager")


def ensure_audit_roles():
	"""Create the three audit roles if missing. Runs before DocTypes sync, because
	DocType permission rows name these roles. Safe to run again."""
	for role_name in AUDIT_ROLES:
		if frappe.db.exists("Role", role_name):
			continue
		# No ignore_permissions: before_install and migrate patches run as Administrator, which Frappe
		# lets through every permission check, so the flag would add nothing. Not whitelisted, so not
		# reachable from the API; test_ensure_audit_roles_creates_only_the_three_roles_as_administrator proves it.
		frappe.get_doc({"doctype": "Role", "role_name": role_name, "desk_access": 1}).insert()
