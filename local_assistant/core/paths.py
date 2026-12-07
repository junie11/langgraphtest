"""Repository-root path resolution for the local assistant package.

Data files (``receipt_profiles.json``, ``receipt_conventions.json``) and the
``config/`` directory stay at the repository root so existing stored
locations, including private records, are never relocated by the package
move. ``PROJECT_ROOT`` is always the repository root regardless of the depth
of the module that imports this module.
"""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def data_path(name: str) -> Path:
    """Return a repository-root data file path (never touched, only read)."""

    return PROJECT_ROOT / name
