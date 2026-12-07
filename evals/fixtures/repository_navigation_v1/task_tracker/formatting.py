"""Formatting helpers for the synthetic Task Tracker fixture."""


def format_task(task):
    """Return the display line for one task."""
    return f"[{task['priority']}] {task['id']}: {task['title']}"
