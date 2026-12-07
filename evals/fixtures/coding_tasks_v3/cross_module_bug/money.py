"""Money helpers for the synthetic claim assistant."""

from decimal import Decimal


def parse_amount(text: str) -> Decimal:
    """Parse a displayed dollar amount like '42.50' into Decimal dollars."""
    return Decimal(text.strip())


def to_cents(amount: Decimal) -> int:
    """Convert Decimal dollars to integer cents."""
    return int(amount * 100)


def format_cents(cents: int) -> str:
    """Format integer cents as a display string."""
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}${cents // 100}.{cents % 100:02d}"
