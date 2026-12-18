import frappe
from frappe import _
from frappe.model.document import Document

REVIEW_ROLES = {"Audit Reviewer", "Engagement Manager", "System Manager"}


class AuditProgram(Document):
    def validate(self):
        self.validate_only_reviewers_set_rows_to_reviewed()

    def validate_only_reviewers_set_rows_to_reviewed(self):
        """permlevel cannot allow Completed but refuse Reviewed on one field, so check the transition here."""
        stored = self.get_doc_before_save()
        stored_status = {row.name: row.status for row in (stored.procedures if stored else [])}
        newly_reviewed = [
            row for row in self.procedures if row.status == "Reviewed" and stored_status.get(row.name) != "Reviewed"
        ]
        if newly_reviewed and not REVIEW_ROLES.intersection(frappe.get_roles(frappe.session.user)):
            frappe.throw(
                _("Only an Audit Reviewer or Engagement Manager can set a procedure to Reviewed (row {0}).").format(
                    newly_reviewed[0].idx
                ),
                title=_("Not permitted"),
            )

    def on_update(self):
        if self.audit_engagement:
            frappe.get_doc("Audit Engagement", self.audit_engagement).update_status_based_on_programs()
