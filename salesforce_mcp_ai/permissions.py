from __future__ import annotations

import frappe


def _manager(user: str) -> bool:
    return "Salesforce MCP Manager" in frappe.get_roles(user)


def connection_query(user: str | None = None) -> str:
    user = user or frappe.session.user
    if _manager(user):
        return ""
    return f"`tabSalesforce Connection`.`frappe_user`={frappe.db.escape(user)}"


def log_query(user: str | None = None) -> str:
    user = user or frappe.session.user
    if _manager(user):
        return ""
    return f"`tabSalesforce MCP Log`.`user`={frappe.db.escape(user)}"


def connection_permission(doc, user: str | None = None, permission_type: str | None = None) -> bool:
    user = user or frappe.session.user
    return _manager(user) or doc.frappe_user == user


def log_permission(doc, user: str | None = None, permission_type: str | None = None) -> bool:
    user = user or frappe.session.user
    return _manager(user) or doc.user == user

