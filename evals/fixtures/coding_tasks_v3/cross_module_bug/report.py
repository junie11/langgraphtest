"""Build a small synthetic claim totals report."""

from money import format_cents


def total_cents(charges: list[dict]) -> int:
    return sum(charge["amount"] for charge in charges)


def build_report(charges: list[dict]) -> dict:
    return {
        "count": len(charges),
        "total": format_cents(total_cents(charges)),
    }
