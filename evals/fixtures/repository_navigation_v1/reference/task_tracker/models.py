"""Small record types for the synthetic Task Tracker fixture."""

from typing import TypedDict


class TaskRecord(TypedDict):
    id: int
    title: str
    priority: str
