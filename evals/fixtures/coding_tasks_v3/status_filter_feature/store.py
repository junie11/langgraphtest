"""In-memory synthetic claim data for the local assistant demo."""

CLAIMS = [
    {"id": "C-1001", "pet": "Milo", "status": "open", "amount_cents": 4250},
    {"id": "C-1002", "pet": "Nori", "status": "paid", "amount_cents": 1200},
    {"id": "C-1003", "pet": "Milo", "status": "open", "amount_cents": 800},
    {"id": "C-1004", "pet": "Poppy", "status": "denied", "amount_cents": 6500},
]


def list_claims():
    """Return all synthetic claims in their original order."""
    return list(CLAIMS)
