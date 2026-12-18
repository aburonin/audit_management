import frappe
from frappe import _
from frappe.utils import cstr
from frappe.model.document import Document

REVIEW_ROLES = {"Audit Reviewer", "Engagement Manager", "System Manager"}


class AuditProgram(Document):
    def validate(self):
        self.validate_row_sign_off()

    def validate_row_sign_off(self):
        """Only reviewers sign off a procedure row, and a signed-off row is frozen for everyone else.

        permlevel cannot allow Completed but refuse Reviewed on one field, so the transition is checked here.
        Fail closed: a user without a review role (including Guest or an unknown user) is refused.
        """
        if REVIEW_ROLES.intersection(frappe.get_roles(frappe.session.user)):
            return
        stored = self.get_doc_before_save()
        stored_rows = {row.name: row for row in (stored.procedures if stored else [])}
        level_zero_fields = [
            df
            for df in frappe.get_meta("Audit Procedure").fields
            if not df.permlevel and df.fieldtype not in frappe.model.no_value_fields
        ]
        for row in self.procedures:
            stored_row = stored_rows.get(row.name)
            if stored and not stored_row and not row.is_new():
                # Frappe skips the permlevel reset for such a row, so reviewed_by/reviewed_on could be forged.
                frappe.throw(
                    _("Row {0} is not part of this program.").format(row.idx),
                    title=_("Not permitted"),
                )
            if row.status == "Reviewed" and (not stored_row or stored_row.status != "Reviewed"):
                frappe.throw(
                    _("Only an Audit Reviewer or Engagement Manager can set a procedure to Reviewed (row {0}).").format(
                        row.idx
                    ),
                    title=_("Not permitted"),
                )
            if stored_row and stored_row.status == "Reviewed":
                # With procedure_id set, Frappe refetches the fetch_from fields on every draft save before validate
                # (a catalog edit would otherwise look like a Staff edit), so Staff cannot alter them anyway; the
                # link itself stays frozen. Without a link nothing refetches them, so they are frozen like the rest.
                frozen_fields = [
                    df.fieldname for df in level_zero_fields if not (df.fetch_from and stored_row.procedure_id)
                ]
                if any(cstr(row.get(field)) != cstr(stored_row.get(field)) for field in frozen_fields):
                    frappe.throw(
                        _("Only an Audit Reviewer or Engagement Manager can change a reviewed procedure (row {0}).").format(
                            row.idx
                        ),
                        title=_("Not permitted"),
                    )

    def on_update(self):
        if self.audit_engagement:
            frappe.get_doc("Audit Engagement", self.audit_engagement).update_status_based_on_programs()
