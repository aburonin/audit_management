import frappe

AUDIT_ROLES = ("Audit Staff", "Audit Reviewer", "Engagement Manager")


def ensure_audit_roles():
	"""Create the three audit roles if missing. Runs before DocTypes sync, because
	DocType permission rows name these roles. Safe to run again."""
	for role_name in AUDIT_ROLES:
		if frappe.db.exists("Role", role_name):
			continue
		# ignore_permissions: this is the app's only use of it. It runs from before_install / a migrate patch,
		# where no permission check can be satisfied yet, and it can only create the three named roles above.
		# It is not whitelisted, so it is not reachable from the API; the test
		# test_ensure_audit_roles_ignore_permissions_boundary proves that.
		frappe.get_doc({"doctype": "Role", "role_name": role_name, "desk_access": 1}).insert(
			ignore_permissions=True
		)
