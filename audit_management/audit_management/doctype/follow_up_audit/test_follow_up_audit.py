# Copyright (c) 2025, Your Company and contributors
# See license.txt

import frappe
import unittest
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

# The tests build their own records; the generated dependency records pull in unrelated ERPNext data.
IGNORE_TEST_RECORD_DEPENDENCIES = ["Audit Engagement", "CAPA", "User"]

class TestFollowUpAudit(unittest.TestCase):
    def test_dummy(self):
        self.assertTrue(True)


class TestFollowUpAuditStatus(IntegrationTestCase):
    def setUp(self):
        # The Audit Plan name is a fixed string, so each test must undo its records.
        self.addCleanup(frappe.db.rollback)
        plan = frappe.get_doc({"doctype": "Audit Plan", "audit_title": "FUA plan"}).insert()
        self.engagement = frappe.get_doc(
            {"doctype": "Audit Engagement", "audit_plan": plan.name, "engagement_title": "FUA engagement"}
        ).insert()
        program = frappe.get_doc(
            {"doctype": "Audit Program", "title": "FUA program", "audit_engagement": self.engagement.name}
        ).insert()
        self.finding = frappe.get_doc(
            {"doctype": "Audit Finding", "title": "FUA finding", "audit_program": program.name}
        ).insert()

    def make_capa(self, **values):
        return frappe.get_doc(
            {
                "doctype": "CAPA",
                "reference_finding": self.finding.name,
                "description": "Fix the control",
                **values,
            }
        ).insert()

    def close_capa(self, capa):
        capa.update(
            {
                "status": "Closed",
                "evidence_of_closure": "Reperformed the control",
                "closure_validated_by": "Administrator",
                "closure_validated_on": today(),
            }
        )
        capa.save()

    def follow_up_status(self, capa=None):
        follow_up = frappe.get_doc(
            {
                "doctype": "Follow-Up Audit",
                "title": "FUA follow-up",
                "audit_engagement": self.engagement.name,
                "capa": capa.name if capa else None,
            }
        ).insert()
        return follow_up.status

    def test_follow_up_can_be_saved_and_closed_end_to_end(self):
        capa = self.make_capa()
        follow_up = frappe.get_doc(
            {"doctype": "Follow-Up Audit", "title": "FUA follow-up", "audit_engagement": self.engagement.name, "capa": capa.name}
        ).insert()
        self.assertEqual(follow_up.status, "Unresolved")

        self.close_capa(capa)
        capa.submit()
        follow_up.reload()
        follow_up.save()
        self.assertEqual(follow_up.status, "Resolved")

    def test_nothing_linked_is_not_resolved(self):
        self.assertEqual(self.follow_up_status(None), "Not Started")

    def test_zero_open_items_is_resolved(self):
        capa = self.make_capa()
        self.close_capa(capa)
        capa.submit()
        self.assertEqual(frappe.db.get_value("Audit Finding", self.finding.name, "status"), "Closed")
        self.assertEqual(self.follow_up_status(capa), "Resolved")

    def test_one_open_item_is_not_resolved(self):
        # A second, open CAPA on the same finding keeps the finding "Under Review" through the real CAPA save path,
        # so exactly one open item is left: the first CAPA is closed and submitted.
        capa = self.make_capa()
        self.make_capa(description="Second action")
        self.close_capa(capa)
        capa.submit()
        self.assertEqual(frappe.db.get_value("Audit Finding", self.finding.name, "status"), "Under Review")
        self.assertEqual(self.follow_up_status(capa), "In Progress")

    def test_closed_draft_capa_is_not_resolved(self):
        capa = self.make_capa()
        self.close_capa(capa)
        self.assertEqual(capa.docstatus, 0)
        self.assertEqual(self.follow_up_status(capa), "In Progress")

    def test_cancelled_capa_is_not_resolved(self):
        capa = self.make_capa()
        self.close_capa(capa)
        capa.submit()
        capa.cancel()
        self.assertEqual(self.follow_up_status(capa), "In Progress")

    def test_several_open_items_is_unresolved(self):
        capa = self.make_capa()
        self.assertEqual(frappe.db.get_value("Audit Finding", self.finding.name, "status"), "Under Review")
        self.assertEqual(self.follow_up_status(capa), "Unresolved")

    def test_in_progress_capa_is_in_progress(self):
        capa = self.make_capa(status="In Progress")
        self.assertEqual(self.follow_up_status(capa), "In Progress")

    def test_pending_verification_capa_is_in_progress(self):
        capa = self.make_capa(status="Pending Verification")
        self.assertEqual(self.follow_up_status(capa), "In Progress")

    def test_overdue_capa_is_unresolved(self):
        capa = self.make_capa(status="In Progress", target_date=add_days(today(), -3))
        self.assertEqual(capa.is_overdue, 1)
        self.assertEqual(self.follow_up_status(capa), "Unresolved")
