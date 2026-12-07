from money import parse_amount
from report import build_report

charges = [
    {"claim": "C-1001", "amount": parse_amount("42.50")},
    {"claim": "C-1002", "amount": parse_amount("7.25")},
]

print(build_report(charges))
