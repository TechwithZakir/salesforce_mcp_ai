from __future__ import annotations

import json
from collections import Counter
from typing import Any

MAX_TABLE_ROWS = 500
MAX_COLUMNS = 20


def build_presentation(answer: str, tool_results: list[dict]) -> dict:
    """Create a bounded table/chart contract from structured MCP results."""
    candidates: list[list[dict]] = []
    for result in tool_results:
        payloads = _result_payloads(result)
        for payload in payloads:
            _find_record_lists(payload, candidates)
    record_candidates = [records for records in candidates if not _looks_like_object_definition(records)]
    # Salesforce schema responses often contain more rows than the actual query result.
    # Never let those field definitions become the source for record KPIs or charts.
    records = max(record_candidates, key=len, default=[])
    if not records:
        return {"metrics": [], "table": None, "charts": []}
    rows = records[:MAX_TABLE_ROWS]
    columns = _columns(rows)
    column_types = {column: _column_type(column, rows) for column in columns}
    normalized_rows = [
        [_display_value(row.get(column), column=column, row=row, value_type=column_types[column]) for column in columns]
        for row in rows
    ]
    metrics = [
        {"label": "Records", "value": len(records)},
        {"label": "Displayed", "value": len(rows)},
        {"label": "Fields", "value": len(columns)},
    ]
    numeric_column = next(
        (
            column
            for column in columns
            if column.lower() not in {"id", "caseNumber".lower()}
            and any(isinstance(row.get(column), (int, float)) and not isinstance(row.get(column), bool) for row in rows)
        ),
        None,
    )
    if numeric_column:
        values = [float(row[numeric_column]) for row in rows if isinstance(row.get(numeric_column), (int, float)) and not isinstance(row.get(numeric_column), bool)]
        metrics.extend(
            [
                {"label": f"Total {numeric_column}", "value": round(sum(values), 2)},
                {"label": f"Average {numeric_column}", "value": round(sum(values) / len(values), 2)},
            ]
        )
    charts = _build_charts(rows, columns)
    return {
        "metrics": metrics,
        "table": {
            "columns": columns,
            "column_types": column_types,
            "rows": normalized_rows,
            "total_rows": len(records),
        },
        "charts": charts,
    }


def _looks_like_object_definition(records: list[dict]) -> bool:
    if not records:
        return False
    sample_keys = set().union(*(set(record) for record in records[:5]))
    # SObject schema tools return several metadata arrays. Detect each known
    # shape so none of them can be mistaken for business records and used for
    # KPI cards, charts, tables, or exports while definitions are hidden.
    schema_signatures = (
        ({"label", "name", "type", "length", "required", "picklistValues", "referenceTo"}, 5),
        ({"childObject", "field", "relationshipName"}, 3),
        ({"active", "defaultValue", "label", "value"}, 4),
        ({"available", "defaultRecordTypeMapping", "master", "name", "recordTypeId"}, 4),
    )
    return any(len(keys.intersection(sample_keys)) >= threshold for keys, threshold in schema_signatures)


def _result_payloads(result: dict) -> list[Any]:
    payloads: list[Any] = []
    if result.get("structuredContent") is not None:
        payloads.append(result["structuredContent"])
    for block in result.get("content") or []:
        if block.get("type") != "text" or not block.get("text"):
            continue
        text = block["text"].strip()
        try:
            payloads.append(json.loads(text))
        except (TypeError, json.JSONDecodeError):
            continue
    return payloads


def _find_record_lists(value: Any, output: list[list[dict]]) -> None:
    if isinstance(value, list):
        if value and all(isinstance(item, dict) for item in value):
            output.append(value)
        for item in value:
            _find_record_lists(item, output)
    elif isinstance(value, dict):
        for item in value.values():
            _find_record_lists(item, output)
    elif isinstance(value, str) and value.lstrip().startswith(("{", "[")):
        try:
            _find_record_lists(json.loads(value), output)
        except json.JSONDecodeError:
            pass


def _columns(rows: list[dict]) -> list[str]:
    columns: list[str] = []
    for row in rows[:50]:
        for key in row:
            if key not in columns and not key.startswith("attributes"):
                columns.append(key)
            if len(columns) >= MAX_COLUMNS:
                return columns
    return columns


def _column_type(column: str, rows: list[dict]) -> str:
    name = column.lower().replace("_", "")
    if "email" in name:
        return "email"
    if any(token in name for token in ("website", "weburl", "homepage")) or name in {"url", "site"}:
        return "url"
    currency_names = ("amount", "revenue", "price", "cost", "balance", "currencyvalue")
    if any(token in name for token in currency_names):
        return "currency"
    if any(isinstance(row.get(column), (int, float)) and not isinstance(row.get(column), bool) for row in rows):
        return "number"
    return "text"


def _display_value(
    value: Any, *, column: str = "", row: dict | None = None, value_type: str = "text"
) -> str | int | float | bool | None:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if value_type == "currency":
            currency = str((row or {}).get("CurrencyIsoCode") or "").strip()
            formatted = f"{value:,.2f}"
            return f"{currency} {formatted}" if currency else formatted
        return f"{value:,}" if isinstance(value, int) else f"{value:,.2f}".rstrip("0").rstrip(".")
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, default=str, separators=(",", ":"))[:2000]


def _build_charts(rows: list[dict], columns: list[str]) -> list[dict]:
    label_column = next((name for name in ["Name", "CaseNumber", "Subject"] if name in columns), None)
    numeric_column = next(
        (
            name
            for name in columns
            if any(isinstance(row.get(name), (int, float)) and not isinstance(row.get(name), bool) for row in rows)
            and name.lower() != "id"
        ),
        None,
    )
    if label_column and numeric_column and len(rows) <= 20:
        chart_rows = [row for row in rows if isinstance(row.get(numeric_column), (int, float))]
        if chart_rows:
            return [
                {
                    "type": "bar",
                    "title": f"{numeric_column} by {label_column}",
                    "labels": [str(_display_value(row.get(label_column)) or "Not set") for row in chart_rows],
                    "values": [row[numeric_column] for row in chart_rows],
                }
            ]
    preferred = ["Status", "StageName", "Priority", "Type", "Industry", "LeadSource"]
    category = next((name for name in preferred if name in columns), None)
    if not category:
        category = next(
            (
                name
                for name in columns
                if 1 < len({_display_value(row.get(name)) for row in rows if row.get(name) is not None}) <= 12
            ),
            None,
        )
    if not category:
        return [
            {
                "type": "bar",
                "title": "Returned Salesforce records",
                "labels": ["Records"],
                "values": [len(rows)],
            }
        ]
    counts = Counter(str(_display_value(row.get(category)) or "Not set") for row in rows)
    labels, values = zip(*counts.most_common(12)) if counts else ([], [])
    return [
        {
            "type": "bar",
            "title": f"Records by {category}",
            "labels": list(labels),
            "values": list(values),
        }
    ]
