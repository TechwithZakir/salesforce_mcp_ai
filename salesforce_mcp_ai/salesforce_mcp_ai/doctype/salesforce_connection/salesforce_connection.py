import frappe
from frappe.model.document import Document


class SalesforceConnection(Document):
    def validate(self):
        if not self.frappe_user:
            self.frappe_user = frappe.session.user

