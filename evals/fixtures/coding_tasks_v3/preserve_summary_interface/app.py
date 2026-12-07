from summary import summarize

records = [
    {"category": "food", "amount_cents": 1200},
    {"category": "clinic", "amount_cents": 4250},
    {"category": "clinic", "amount_cents": 800},
]

print(summarize(records))
print(records[0]["category"])
