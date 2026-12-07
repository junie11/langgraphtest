"""Summary service for synthetic claims."""

from store import list_claims


def summarize_claims():
    claims = list_claims()
    return {
        "count": len(claims),
        "total_cents": sum(claim["amount_cents"] for claim in claims),
    }
