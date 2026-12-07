"""Task-listing service for the synthetic Task Tracker fixture."""

from store import load_tasks


def list_tasks():
    """Return tasks in their stored order."""
    return load_tasks()
