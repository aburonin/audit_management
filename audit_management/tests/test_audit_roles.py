import frappe
from frappe.tests import IntegrationTestCase

from audit_management.install import ensure_audit_roles

AUDIT_ROLES = ("Audit Staff", "Audit Reviewer", "Engagement Manager")

# Roles that must never be given to the audit roles (owner-approved powerful list, plus
# the other accounting/administration roles a shortcut could reach for).
POWERFUL_ROLES = (
	"System Manager",
	"Accounts Manager",
	"Accounts User",
	"Report Manager",
	"Administrator",
	"Script Manager",
	"Workspace Manager",
	"Website Manager",
	"Auditor",
	"Purchase Manager",
	"Sales Manager",
	"Stock Manager",
	"HR Manager",
)

# The only rights an audit role may hold that System Manager lacks on the same DocType: `report` on the
# reference DocTypes of the two shipped script reports (Open Audit Findings, CAPA Tracker), because
# running a report needs `report` on its reference DocType.
REPORT_RIGHT_EXCEPTIONS = {("Audit Finding", "report"), ("CAPA", "report")}

ACCOUNTS_DOCTYPES = ("Sales Invoice", "Journal Entry", "Account", "Payment Entry", "GL Entry")
USER_EMAIL = "am-roles-test@example.com"


def accounts_access_of(user):
	"""Return every (doctype, permission type) pair on an Accounts document the user can reach."""
	reached = []
	for doctype in ACCOUNTS_DOCTYPES:
		for ptype in ("read", "write", "create"):
			if frappe.has_permission(doctype, ptype, user=user):
				reached.append((doctype, ptype))
	return reached


def rights_by_role(doctype):
	"""Map role -> set of rights granted by the shipped DocPerm rows of the DocType."""
	rights = {}
	for row in frappe.get_all("DocPerm", filters={"parent": doctype}, fields=["*"]):
		rights.setdefault(row.role, set()).update(r for r in frappe.permissions.rights if row.get(r))
	return rights


def audit_doctypes_with_permissions():
	names = frappe.get_all("DocType", filters={"module": "Audit Management", "istable": 0}, pluck="name")
	return [name for name in names if rights_by_role(name)]


def make_audit_program_with_one_procedure(procedure_count=1, engagement_name=None):
	"""An Audit Program with planned procedure rows (one by default), built as Administrator."""
	if not engagement_name:
		plan = frappe.get_doc({"doctype": "Audit Plan", "audit_title": "AM roles test plan"}).insert()
		engagement_name = frappe.get_doc(
			{"doctype": "Audit Engagement", "audit_plan": plan.name, "engagement_title": "AM roles test engagement"}
		).insert().name
	return frappe.get_doc(
		{
			"doctype": "Audit Program",
			"title": "AM roles test program",
			"audit_engagement": engagement_name,
			"procedures": [{"status": "Planned"} for _ in range(procedure_count)],
		}
	).insert()


def make_user_with_roles(*roles):
	if frappe.db.exists("User", USER_EMAIL):
		frappe.delete_doc("User", USER_EMAIL, force=True, ignore_permissions=True)
	user = frappe.get_doc(
		{
			"doctype": "User",
			"email": USER_EMAIL,
			"first_name": "AM Roles Test",
			"send_welcome_email": 0,
			"roles": [{"role": role} for role in roles],
		}
	)
	user.insert(ignore_permissions=True)
	return user


class TestAuditRoles(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		if frappe.db.exists("User", USER_EMAIL):
			frappe.delete_doc("User", USER_EMAIL, force=True, ignore_permissions=True)
		frappe.db.rollback()

	def test_three_audit_roles_exist_after_install(self):
		for role in AUDIT_ROLES:
			self.assertTrue(frappe.db.exists("Role", role), f"role {role} was not created by install")

	def test_install_hook_and_patch_create_the_roles(self):
		# DocType sync also creates roles named in permission rows, so existence alone proves nothing
		# about our hook. Check it is registered, and that it (and the patch) recreate a missing role.
		self.assertIn("audit_management.install.ensure_audit_roles", frappe.get_hooks("before_install"))
		with open(frappe.get_app_path("audit_management", "patches.txt")) as patches:
			self.assertIn("audit_management.patches.create_audit_roles", patches.read())
		frappe.db.delete("Role", {"name": ("in", AUDIT_ROLES)})
		self.assertFalse(frappe.db.exists("Role", "Audit Staff"))
		ensure_audit_roles()
		for role in AUDIT_ROLES:
			self.assertTrue(frappe.db.exists("Role", role), role)

	def test_a_user_holding_an_audit_role_resolves_to_no_powerful_role(self):
		# Frappe has no role inheritance; what counts is the roles a real user resolves to.
		for role in AUDIT_ROLES:
			user = make_user_with_roles(role)
			resolved = set(frappe.get_roles(user.name))
			self.assertIn(role, resolved)
			self.assertEqual(resolved & set(POWERFUL_ROLES), set(), f"{role} user resolves to {resolved}")

	def test_no_audit_role_can_share_any_audit_doctype(self):
		doctypes = audit_doctypes_with_permissions()
		self.assertGreaterEqual(len(doctypes), 15)
		for doctype in doctypes:
			granted = rights_by_role(doctype)
			for role in AUDIT_ROLES:
				self.assertNotIn("share", granted.get(role, set()), f"{role} can share {doctype}")
		for role in AUDIT_ROLES:
			user = make_user_with_roles(role)
			for doctype in doctypes:
				self.assertFalse(frappe.has_permission(doctype, "share", user=user.name), f"{role} {doctype}")

	def test_no_audit_role_holds_a_right_system_manager_lacks(self):
		for doctype in audit_doctypes_with_permissions():
			granted = rights_by_role(doctype)
			system_manager = granted.get("System Manager", set())
			for role in AUDIT_ROLES:
				extra = {
					right for right in granted.get(role, set()) - system_manager
					if (doctype, right) not in REPORT_RIGHT_EXCEPTIONS
				}
				self.assertEqual(extra, set(), f"{role} holds rights on {doctype} that System Manager lacks")

	def test_staff_and_reviewer_cannot_export_or_email_any_audit_doctype(self):
		for doctype in audit_doctypes_with_permissions():
			granted = rights_by_role(doctype)
			for role in ("Audit Staff", "Audit Reviewer"):
				self.assertEqual(granted.get(role, set()) & {"export", "email"}, set(), f"{role} {doctype}")

	def test_ensure_audit_roles_creates_only_the_three_roles_as_administrator(self):
		# install.py inserts Roles without ignore_permissions (it runs as Administrator). The boundary: it is
		# not callable from the API, it creates only the three named roles, and an audit user cannot create a Role.
		with self.assertRaises(frappe.PermissionError):
			frappe.is_whitelisted(ensure_audit_roles)
		roles_before = set(frappe.get_all("Role", pluck="name"))
		frappe.db.delete("Role", {"name": ("in", AUDIT_ROLES)})
		ensure_audit_roles()
		self.assertEqual(set(frappe.get_all("Role", pluck="name")), roles_before)
		staff = make_user_with_roles("Audit Staff")
		frappe.set_user(staff.name)
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc({"doctype": "Role", "role_name": "AM Roles Escalation Test"}).insert()

	def test_audit_roles_have_no_permission_row_on_a_non_audit_doctype(self):
		# Role permissions live in DocPerm (shipped) and Custom DocPerm (site changes).
		audit_doctypes = set(frappe.get_all("DocType", filters={"module": "Audit Management"}, pluck="name"))
		for table in ("DocPerm", "Custom DocPerm"):
			rows = frappe.get_all(table, filters={"role": ("in", AUDIT_ROLES)}, fields=["parent", "role"])
			outside = [r for r in rows if r.parent not in audit_doctypes]
			self.assertEqual(outside, [], f"audit role has {table} rows outside the audit app")

	def test_audit_staff_cannot_touch_accounts_documents(self):
		user = make_user_with_roles("Audit Staff")
		self.assertEqual(accounts_access_of(user.name), [])
		frappe.set_user(user.name)
		for doctype in ACCOUNTS_DOCTYPES:
			with self.assertRaises(frappe.PermissionError):
				frappe.get_list(doctype, limit=1)
			with self.assertRaises(frappe.PermissionError):
				frappe.get_doc({"doctype": doctype}).insert()

	def test_every_audit_role_is_kept_out_of_accounts_documents(self):
		for role in AUDIT_ROLES:
			user = make_user_with_roles(role)
			self.assertEqual(accounts_access_of(user.name), [], f"{role} reaches Accounts documents")

	def test_negative_check_goes_red_when_an_accounting_role_is_added(self):
		# Mutation proof inside the suite: the check used above does see Accounts access.
		user = make_user_with_roles("Audit Staff", "Accounts User")
		self.assertTrue(accounts_access_of(user.name))

	def test_audit_staff_can_work_on_findings_but_not_delete_and_manager_can(self):
		staff = make_user_with_roles("Audit Staff")
		self.assertTrue(frappe.has_permission("Audit Finding", "read", user=staff.name))
		self.assertTrue(frappe.has_permission("Audit Finding", "write", user=staff.name))
		self.assertTrue(frappe.has_permission("Audit Finding", "create", user=staff.name))
		self.assertFalse(frappe.has_permission("Audit Finding", "delete", user=staff.name))
		self.assertFalse(frappe.has_permission("Audit Plan", "create", user=staff.name))
		manager = make_user_with_roles("Engagement Manager")
		self.assertTrue(frappe.has_permission("Audit Plan", "create", user=manager.name))
		self.assertTrue(frappe.has_permission("Audit Finding", "delete", user=manager.name))

	def test_reviewer_can_submit_capa_staff_cannot(self):
		staff = make_user_with_roles("Audit Staff")
		self.assertFalse(frappe.has_permission("CAPA", "submit", user=staff.name))
		reviewer = make_user_with_roles("Audit Reviewer")
		self.assertTrue(frappe.has_permission("CAPA", "submit", user=reviewer.name))

	def test_audit_staff_can_record_a_procedure_result_but_not_create_or_delete_programs(self):
		program = make_audit_program_with_one_procedure()
		staff = make_user_with_roles("Audit Staff")
		frappe.set_user(staff.name)
		doc = frappe.get_doc("Audit Program", program.name)
		doc.procedures[0].update(
			{
				"status": "Completed",
				"performed_by": staff.name,
				"result": "Pass",
				"working_paper_reference": "WP-1",
			}
		)
		doc.save()
		row = frappe.get_doc("Audit Program", program.name).procedures[0]
		self.assertEqual((row.result, row.performed_by, row.working_paper_reference), ("Pass", staff.name, "WP-1"))
		self.assertFalse(frappe.has_permission("Audit Program", "create", user=staff.name))
		self.assertFalse(frappe.has_permission("Audit Program", "delete", user=staff.name))

	def test_audit_reviewer_can_mark_a_procedure_reviewed_but_not_create_or_delete_programs(self):
		program = make_audit_program_with_one_procedure()
		reviewer = make_user_with_roles("Audit Reviewer")
		frappe.set_user(reviewer.name)
		doc = frappe.get_doc("Audit Program", program.name)
		doc.procedures[0].update({"status": "Reviewed", "reviewed_by": reviewer.name, "reviewed_on": "2026-01-02"})
		doc.save()
		row = frappe.get_doc("Audit Program", program.name).procedures[0]
		self.assertEqual((row.status, row.reviewed_by), ("Reviewed", reviewer.name))
		self.assertFalse(frappe.has_permission("Audit Program", "create", user=reviewer.name))
		self.assertFalse(frappe.has_permission("Audit Program", "delete", user=reviewer.name))

	def test_audit_staff_cannot_set_a_procedure_row_to_reviewed(self):
		program = make_audit_program_with_one_procedure()
		staff = make_user_with_roles("Audit Staff")
		frappe.set_user(staff.name)
		doc = frappe.get_doc("Audit Program", program.name)
		doc.procedures[0].status = "Reviewed"
		with self.assertRaisesRegex(frappe.ValidationError, "Only an Audit Reviewer or Engagement Manager can set"):
			doc.save()
		frappe.set_user("Administrator")
		self.assertEqual(frappe.get_doc("Audit Program", program.name).procedures[0].status, "Planned")

	def test_audit_staff_can_save_a_program_whose_row_is_already_reviewed(self):
		program = make_audit_program_with_one_procedure(procedure_count=2)
		program.procedures[0].status = "Reviewed"
		program.save()
		staff = make_user_with_roles("Audit Staff")
		frappe.set_user(staff.name)
		doc = frappe.get_doc("Audit Program", program.name)
		doc.procedures[1].remarks = "Staff note on the other row"
		doc.save()
		rows = frappe.get_doc("Audit Program", program.name).procedures
		self.assertEqual((rows[0].status, rows[1].remarks), ("Reviewed", "Staff note on the other row"))

	def test_audit_staff_cannot_edit_or_unreview_a_reviewed_procedure_row(self):
		program = make_audit_program_with_one_procedure()
		program.procedures[0].update({"status": "Reviewed", "result": "Exception", "reviewed_by": "Administrator"})
		program.save()
		staff = make_user_with_roles("Audit Staff")
		for change in ({"result": "Pass"}, {"remarks": "edited"}, {"test_steps": "edited"}, {"status": "Completed"}):
			frappe.set_user(staff.name)
			doc = frappe.get_doc("Audit Program", program.name)
			doc.procedures[0].update(change)
			with self.assertRaisesRegex(frappe.ValidationError, "Only an Audit Reviewer or Engagement Manager can change"):
				doc.save()
		frappe.set_user("Administrator")
		row = frappe.get_doc("Audit Program", program.name).procedures[0]
		self.assertEqual((row.status, row.result, row.reviewed_by), ("Reviewed", "Exception", "Administrator"))

	def test_audit_reviewer_can_edit_a_reviewed_procedure_row(self):
		program = make_audit_program_with_one_procedure()
		program.procedures[0].status = "Reviewed"
		program.save()
		reviewer = make_user_with_roles("Audit Reviewer")
		frappe.set_user(reviewer.name)
		doc = frappe.get_doc("Audit Program", program.name)
		doc.procedures[0].remarks = "Reviewer correction"
		doc.save()
		self.assertEqual(frappe.get_doc("Audit Program", program.name).procedures[0].remarks, "Reviewer correction")

	def test_audit_staff_can_save_after_the_catalog_entry_behind_a_reviewed_row_is_edited(self):
		# procedure_title/expected_outcome/test_steps are fetch_from fields: Frappe refetches them on every save
		# of a draft, before validate, so the freeze must not count them as a Staff edit.
		catalog = frappe.get_doc(
			{"doctype": "Audit Procedure Catalog", "procedure_id": "AM-ROLES-CAT-1", "procedure_title": "Original title"}
		).insert()
		other_catalog = frappe.get_doc(
			{"doctype": "Audit Procedure Catalog", "procedure_id": "AM-ROLES-CAT-2", "procedure_title": "Other title"}
		).insert()
		program = make_audit_program_with_one_procedure(procedure_count=2)
		program.procedures[0].update({"procedure_id": catalog.name, "status": "Reviewed"})
		program.save()
		catalog.procedure_title = "Edited title"
		catalog.save()
		staff = make_user_with_roles("Audit Staff")
		frappe.set_user(staff.name)
		doc = frappe.get_doc("Audit Program", program.name)
		doc.procedures[1].remarks = "Staff note after the catalog edit"
		doc.save()
		doc = frappe.get_doc("Audit Program", program.name)
		self.assertEqual(doc.procedures[1].remarks, "Staff note after the catalog edit")
		# the reviewed row is still not alterable by Staff: not its own fields, not its catalog link
		doc.procedures[0].procedure_title = "Forged title"
		doc.save()
		self.assertEqual(frappe.get_doc("Audit Program", program.name).procedures[0].procedure_title, "Edited title")
		for change in ({"remarks": "edited"}, {"procedure_id": other_catalog.name}):
			doc = frappe.get_doc("Audit Program", program.name)
			doc.procedures[0].update(change)
			with self.assertRaisesRegex(frappe.ValidationError, "Only an Audit Reviewer or Engagement Manager can change"):
				doc.save()

	def test_audit_staff_cannot_forge_sign_off_through_a_row_borrowed_from_another_program(self):
		# Frappe skips the permlevel reset for a row that is not new but has no stored copy in this parent,
		# so the payload of a crafted `savedocs` call is built here: program A plus the row name of program B.
		program_a = make_audit_program_with_one_procedure()
		program_b = make_audit_program_with_one_procedure(engagement_name=program_a.audit_engagement)
		borrowed_name = program_b.procedures[0].name
		staff = make_user_with_roles("Audit Staff")
		frappe.set_user(staff.name)
		payload = frappe.get_doc("Audit Program", program_a.name).as_dict()
		payload["procedures"].append(
			{"doctype": "Audit Procedure", "name": borrowed_name, "status": "Completed",
			 "reviewed_by": "Administrator", "reviewed_on": "2026-01-02"}
		)
		with self.assertRaisesRegex(frappe.ValidationError, "not part of this program"):
			frappe.get_doc(payload).save()
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Audit Procedure", borrowed_name, ["parent", "reviewed_by"]), (program_b.name, None))

	def test_audit_staff_cannot_change_audit_program_header_fields(self):
		# Header fields sit on permlevel 1; Frappe silently drops a level-1 change from a user without
		# level-1 write, so the check is the reloaded value.
		program = make_audit_program_with_one_procedure()
		other_engagement = frappe.get_doc(
			{"doctype": "Audit Engagement", "audit_plan": frappe.db.get_value("Audit Engagement", program.audit_engagement, "audit_plan"),
			 "engagement_title": "AM roles other engagement"}
		).insert()
		staff = make_user_with_roles("Audit Staff")
		frappe.set_user(staff.name)
		doc = frappe.get_doc("Audit Program", program.name)
		doc.audit_engagement = other_engagement.name
		doc.status = "Finalized"
		doc.title = "Staff retitled"
		doc.save()
		saved = frappe.db.get_value("Audit Program", program.name, ["audit_engagement", "status", "title"], as_dict=True)
		self.assertEqual(saved.audit_engagement, program.audit_engagement)
		self.assertEqual(saved.status, program.status)
		self.assertEqual(saved.title, program.title)

	def test_audit_staff_cannot_forge_the_reviewer_sign_off_fields(self):
		program = make_audit_program_with_one_procedure()
		staff = make_user_with_roles("Audit Staff")
		frappe.set_user(staff.name)
		doc = frappe.get_doc("Audit Program", program.name)
		doc.procedures[0].update({"reviewed_by": "Administrator", "reviewed_on": "2026-01-02"})
		doc.save()
		row = frappe.get_doc("Audit Program", program.name).procedures[0]
		self.assertEqual((row.reviewed_by, row.reviewed_on), (None, None))

	def test_engagement_manager_can_change_audit_program_header_fields(self):
		program = make_audit_program_with_one_procedure()
		manager = make_user_with_roles("Engagement Manager")
		frappe.set_user(manager.name)
		doc = frappe.get_doc("Audit Program", program.name)
		doc.status = "Issued"
		doc.save()
		self.assertEqual(frappe.db.get_value("Audit Program", program.name, "status"), "Issued")

	def test_system_manager_still_holds_its_rights_on_audit_doctypes(self):
		for doctype in ("Audit Plan", "Audit Finding", "CAPA"):
			rows = frappe.get_all("DocPerm", filters={"parent": doctype, "role": "System Manager"}, pluck="name")
			self.assertEqual(len(rows), 1, doctype)
