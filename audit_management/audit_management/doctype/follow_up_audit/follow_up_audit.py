import frappe
from frappe.model.document import Document

class FollowUpAudit(Document):
    def validate(self):
        self.status = self.get_status_from_linked_records()

    def get_status_from_linked_records(self) -> str:
        # Nothing linked is "Not Started", never "Resolved": there is no work to have closed.
        if not self.capa:
            return "Not Started"

        capa = frappe.db.get_value("CAPA", self.capa, ["status", "is_overdue", "reference_finding", "docstatus"], as_dict=True)
        finding_status = frappe.db.get_value("Audit Finding", capa.reference_finding, "status")

        # Only a submitted CAPA counts: a draft (0) or cancelled (2) CAPA is not a committed record, so it cannot resolve anything.
        if capa.docstatus == 1 and capa.status == "Closed" and finding_status == "Closed":
            return "Resolved"
        if capa.status == "Open" or capa.is_overdue:
            return "Unresolved"
        # In Progress, Pending Verification, or a closed CAPA that is unsubmitted or whose finding is still open.
        return "In Progress"
