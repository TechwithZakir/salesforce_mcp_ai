from __future__ import annotations

import csv
import html
import io
import uuid

import frappe
from frappe.utils.pdf import get_pdf

EXPORT_TTL_SECONDS = 1800


def create_export(user: str, answer: str, presentation: dict) -> str:
    export_id = str(uuid.uuid4())
    frappe.cache.set_value(
        f"salesforce_mcp_export:{export_id}",
        {"user": user, "answer": answer[:30000], "presentation": presentation},
        expires_in_sec=EXPORT_TTL_SECONDS,
    )
    return export_id


def get_export(export_id: str, user: str) -> dict:
    payload = frappe.cache.get_value(f"salesforce_mcp_export:{export_id}")
    if not payload or payload.get("user") != user:
        frappe.throw("This export expired or does not belong to you.", frappe.PermissionError)
    return payload


def render_csv(payload: dict) -> bytes:
    table = (payload.get("presentation") or {}).get("table")
    if not table:
        frappe.throw("This response does not contain tabular data for CSV export.")
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(_csv_safe(value) for value in table["columns"])
    writer.writerows([_csv_safe(value) for value in row] for row in table["rows"])
    return output.getvalue().encode("utf-8-sig")


def _csv_safe(value):
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text
    return text


def render_pdf(payload: dict) -> bytes:
    presentation = payload.get("presentation") or {}
    table = presentation.get("table")
    metrics = presentation.get("metrics") or []
    charts = presentation.get("charts") or []
    parts = [
        "<html><head><meta charset='utf-8'><style>",
        "body{font-family:Arial,sans-serif;color:#181818;font-size:10pt}h1{color:#032d60;font-size:20pt}",
        ".answer{line-height:1.5;white-space:pre-wrap}.metrics{display:flex;margin:14px 0}.metric{border:1px solid #ccd6e0;padding:10px 16px;margin-right:8px}.metric b{display:block;font-size:16pt;color:#0b5cab}",
        "table{width:100%;border-collapse:collapse;margin-top:12px;page-break-inside:auto}th{background:#032d60;color:white}th,td{border:1px solid #ccd6e0;padding:6px;text-align:left;vertical-align:top}tr{page-break-inside:avoid}",
        ".chart{margin:16px 0}.bar-row{margin:5px 0}.bar-label{display:inline-block;width:25%}.bar{display:inline-block;background:#0b5cab;color:#fff;padding:3px;min-width:18px}",
        "</style></head><body><h1>Salesforce MCP AI Analysis</h1>",
        f"<div class='answer'>{html.escape(payload.get('answer') or '')}</div>",
    ]
    if metrics:
        parts.append("<div class='metrics'>")
        for metric in metrics:
            parts.append(f"<div class='metric'><b>{html.escape(str(metric['value']))}</b>{html.escape(str(metric['label']))}</div>")
        parts.append("</div>")
    for chart in charts:
        maximum = max(chart.get("values") or [1])
        parts.append(f"<div class='chart'><h2>{html.escape(chart['title'])}</h2>")
        for label, value in zip(chart.get("labels") or [], chart.get("values") or []):
            width = max(5, int((value / maximum) * 65))
            parts.append(f"<div class='bar-row'><span class='bar-label'>{html.escape(str(label))}</span><span class='bar' style='width:{width}%'>{value}</span></div>")
        parts.append("</div>")
    if table:
        parts.append("<h2>Data</h2><table><thead><tr>")
        parts.extend(f"<th>{html.escape(str(column))}</th>" for column in table["columns"])
        parts.append("</tr></thead><tbody>")
        column_types = table.get("column_types") or {}
        for row in table["rows"]:
            cells = []
            for column, value in zip(table["columns"], row):
                text = str(value if value is not None else "")
                escaped = html.escape(text, quote=True)
                if column_types.get(column) == "email" and "@" in text:
                    escaped = f"<a href='mailto:{escaped}'>{escaped}</a>"
                elif column_types.get(column) == "url" and text:
                    href = text if text.lower().startswith(("http://", "https://")) else f"https://{text}"
                    escaped = f"<a href='{html.escape(href, quote=True)}'>{escaped}</a>"
                cells.append(f"<td>{escaped}</td>")
            parts.append("<tr>" + "".join(cells) + "</tr>")
        parts.append("</tbody></table>")
    parts.append("</body></html>")
    return get_pdf("".join(parts))
