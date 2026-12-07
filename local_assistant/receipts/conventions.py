"""Configurable naming conventions for pet receipt folders and files.

All conventions are stored in receipt_conventions.json at the repository root. Patterns use placeholders such as {pet}, {pet_key}, {year}, and {n}.
Unknown placeholders are left visible (for example {pet}) so a typo is easy to
spot instead of silently producing an empty segment.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..core.paths import data_path

DEFAULT_CONVENTIONS_PATH = data_path("receipt_conventions.json")

DEFAULT_CONVENTIONS: dict[str, Any] = {
    "version": 1,
    # Folder organization
    "claim_folder_pattern": "Claim_{n}",
    "claim_label_pattern": "claim{n}",
    "receipts_root_pattern": "{year}_Claims",
    "output_folder_pattern": "{pet}_{year}_Receipt_Review",
    "reviewed_csv_pattern": "{pet_key}_{year}_claims.csv",
    # Renaming is opt-in; receipts keep their original names by default.
    "rename_by_invoice_number": False,
}

CLAIM_FOLDER_MATCH = re.compile(r"claim[\s_-]*(\d+)", re.IGNORECASE)


class _SafeValues(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def load_conventions(path: Path = DEFAULT_CONVENTIONS_PATH) -> dict[str, Any]:
    """Load conventions, falling back to defaults when missing or invalid."""

    if not path.exists():
        return dict(DEFAULT_CONVENTIONS)
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return dict(DEFAULT_CONVENTIONS)
    if not isinstance(loaded, dict):
        return dict(DEFAULT_CONVENTIONS)
    conventions = dict(DEFAULT_CONVENTIONS)
    conventions.update(loaded)
    return conventions


def format_pattern(pattern: str, values: dict[str, Any]) -> str:
    """Fill a pattern; unknown placeholders stay literal for visibility."""

    return pattern.format_map(
        _SafeValues({str(key): value for key, value in values.items()})
    )


def claim_folder_name(claim_number: int, conventions: dict[str, Any]) -> str:
    return format_pattern(conventions["claim_folder_pattern"], {"n": claim_number})


def claim_label(claim_number: int, conventions: dict[str, Any]) -> str:
    return format_pattern(conventions["claim_label_pattern"], {"n": claim_number})


def claim_number_from_folder(folder_name: str) -> int | None:
    match = CLAIM_FOLDER_MATCH.fullmatch(folder_name)
    return int(match.group(1)) if match else None


def next_claim_number(existing_claim_folders: list[str]) -> int:
    numbers = []
    for folder_name in existing_claim_folders:
        number = claim_number_from_folder(folder_name)
        if number is not None:
            numbers.append(number)
    return max(numbers) + 1 if numbers else 1


def receipts_root_name(year: int, conventions: dict[str, Any]) -> str:
    return format_pattern(conventions["receipts_root_pattern"], {"year": year})


def output_folder_name(pet_name: str, year: int, conventions: dict[str, Any]) -> str:
    return format_pattern(
        conventions["output_folder_pattern"], {"pet": pet_name, "year": year}
    )


def reviewed_csv_name(pet_key: str, year: int, conventions: dict[str, Any]) -> str:
    return format_pattern(
        conventions["reviewed_csv_pattern"], {"pet_key": pet_key, "year": year}
    )


def pattern_to_regex(pattern: str) -> re.Pattern[str]:
    """Turn a convention pattern into a regex with pet/pet_key/year groups."""

    parts: list[str] = []
    used_names: dict[str, str] = {}
    last_index = 0
    for match in re.finditer(r"\{(\w+)\}", pattern):
        parts.append(re.escape(pattern[last_index : match.start()]))
        name = match.group(1)
        if name in used_names:
            parts.append(f"(?P={name})")
        elif name == "pet":
            parts.append(r"(?P<pet>.+?)")
            used_names[name] = name
        elif name == "year":
            parts.append(r"(?P<year>\d{4})")
            used_names[name] = name
        elif name == "pet_key":
            parts.append(r"(?P<pet_key>[a-z0-9_]+)")
            used_names[name] = name
        else:
            parts.append(rf"(?P<{name}>.+?)")
            used_names[name] = name
        last_index = match.end()
    parts.append(re.escape(pattern[last_index:]))
    return re.compile(r"^" + "".join(parts) + r"$", re.IGNORECASE)
