"""In-memory task records for the synthetic Task Tracker fixture."""

TASKS = [
    {"id": 1, "title": "Draft project plan", "priority": "medium"},
    {"id": 2, "title": "Fix login bug", "priority": "high"},
    {"id": 3, "title": "Update documentation", "priority": "low"},
    {"id": 4, "title": "Review pull request", "priority": "high"},
    {"id": 5, "title": "Archive old notes", "priority": "low"},
    {"id": 6, "title": "Prepare demo", "priority": "medium"},
]


def load_tasks():
    """Return a new list of copies of the stored task records."""
    return [dict(task) for task in TASKS]
