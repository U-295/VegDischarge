"""Agent 1 helpers: deterministic drafts each department confirms with one tap.

No LLM decides any number here: refunds and invoices are arithmetic on the
medication administration record (MAR) and the billing ledger.
"""
from __future__ import annotations

from typing import Any


def nursing_checklist(case) -> dict[str, Any]:
    return {"checklist": [{"item": i, "done": False} for i in case.nursing_items]}


def pharmacy_refund(case) -> dict[str, Any]:
    lines, total = [], 0.0
    for m in case.medications:
        unused = max(0, m["dispensed"] - m["administered"])
        refundable = unused if m.get("returnable", True) else 0
        amount = round(refundable * m["unit_price"], 2)
        total += amount
        lines.append({
            "drug": m["drug"], "dispensed": m["dispensed"], "administered": m["administered"],
            "unused": unused, "returned": refundable, "unit_price": m["unit_price"], "credit": amount,
            "note": None if m.get("returnable", True) or not unused else "Not returnable (controlled / opened)",
        })
    return {"lines": lines, "total_credit": round(total, 2)}


def billing_draft(case) -> dict[str, Any]:
    gross = round(sum(l["amount"] for l in case.invoice_lines), 2)
    return {"lines": case.invoice_lines, "gross": gross, "line_count": len(case.invoice_lines)}


def finalize_invoice(billing: dict[str, Any], refund: dict[str, Any]) -> dict[str, Any]:
    """Merge pharmacy returns into the billing draft (runs after the barrier join)."""
    lines = list(billing["lines"])
    credit = refund["total_credit"]
    if credit:
        lines.append({"code": "PH-RET", "description": "Pharmacy return credit (unused medicines)",
                      "category": "pharmacy", "qty": 1, "unit_price": -credit, "amount": -credit})
    return {"lines": lines, "gross": billing["gross"], "pharmacy_credit": credit,
            "net": round(billing["gross"] - credit, 2)}
