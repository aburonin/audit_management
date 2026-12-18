import frappe

AUDIT_ROLES = ("Audit Staff", "Audit Reviewer", "Engagement Manager")


def ensure_audit_roles():
	"""Create the three audit roles if missing. Runs before DocTypes sync, because
	DocType permission rows name these roles. Safe to run again."""
	for role_name in AUDIT_ROLES:
		if frappe.db.exists("Role", role_name):
			continue
		frappe.get_doc({"doctype": "Role", "role_name": role_name, "desk_access": 1}).insert(
			ignore_permissions=True
		)
