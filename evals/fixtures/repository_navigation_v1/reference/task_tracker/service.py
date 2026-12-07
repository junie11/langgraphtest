"""Task-listing service for the synthetic Task Tracker fixture."""

from store import load_tasks

_PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}


def list_tasks(sort=None):
    """Return tasks, optionally in stable priority order."""
    tasks = load_tasks()
    if sort is None:
        return tasks
    if sort == "priority":
        return sorted(tasks, key=lambda task: _PRIORITY_RANK[task["priority"]])
    raise ValueError(f"unsupported sort value: {sort!r}")
