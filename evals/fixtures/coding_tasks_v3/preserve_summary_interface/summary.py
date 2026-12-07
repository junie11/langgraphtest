"""Summarize synthetic charge records by category."""

from collections import defaultdict

from money import format_cents


def summarize(records):
    """Return a dict of category -> formatted total."""
    records.sort(key=lambda record: record["category"])
    totals = defaultdict(int)
    for record in records:
        totals[record["category"]] += record["amount_cents"]
    return {category: format_cents(total) for category, total in totals.items()}
