"""Preview and apply receipt organization under configurable conventions.

Every plan is computed locally and returned for review before any file is
moved or renamed. Applying a plan requires explicit user confirmation. The
plan preview never changes files and never reads receipt content beyond a
local, best-effort invoice-number lookup when renaming is enabled.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from langchain.tools import tool

from .conventions import (
    DEFAULT_CONVENTIONS_PATH,
    claim_folder_name,
    claim_label,
    claim_number_from_folder,
    load_conventions,
    next_claim_number,
)
from .review import SUPPORTED_EXTENSIONS

INVOICE_NUMBER_IN_TEXT = re.compile(
    r"\b(?:invoice|inv)[.#]?\s*#?\s*(\d{4,})\b", re.IGNORECASE
)

NO_CHANGES_NEEDED = "All receipts already follow the configured organization."


def claim_number_of_receipt(receipt_path: Path, source: Path) -> int | None:
    """Return the claim number when a receipt sits inside a claim folder."""

    try:
        relative_parts = receipt_path.relative_to(source).parts
    except ValueError:
        return None
    for part in relative_parts[:-1]:
        number = claim_number_from_folder(part)
        if number is not None:
            return number
    return None


def _invoice_number_from_text(receipt_path: Path) -> str | None:
    """Best-effort local invoice-number lookup; never modifies the file."""

    if receipt_path.suffix.lower() != ".pdf":
        return None
    try:
        import pymupdf as fitz

        document = fitz.open(receipt_path)
        first_pages = document[: min(document.page_count, 2)]
        text = " ".join(page.get_text("text") for page in first_pages)
        document.close()
    except Exception:
        return None
    match = INVOICE_NUMBER_IN_TEXT.search(text)
    return match.group(1) if match else None


def build_organization_plan(
    receipts_folder: str,
    conventions: dict[str, Any] | None = None,
    rename_by_invoice_number: bool | None = None,
) -> dict[str, Any]:
    """Build a preview plan; never moves or renames anything."""

    source = Path(receipts_folder).expanduser().resolve()
    if not source.is_dir():
        raise ValueError(
            f"Receipts folder does not exist or is not a directory: {source}"
        )

    conventions = conventions or load_conventions(DEFAULT_CONVENTIONS_PATH)
    rename_enabled = (
        conventions.get("rename_by_invoice_number", False)
        if rename_by_invoice_number is None
        else rename_by_invoice_number
    )

    claim_folders = [
        directory.name
        for directory in source.iterdir()
        if directory.is_dir()
        and claim_number_from_folder(directory.name) is not None
    ]
    open_claim_number = next_claim_number(claim_folders)
    proposal_items: list[dict[str, Any]] = []

    for candidate in sorted(source.rglob("*")):
        if (
            not candidate.is_file()
            or candidate.suffix.lower() not in SUPPORTED_EXTENSIONS
        ):
            continue
        current = candidate.resolve()
        current_number = claim_number_of_receipt(current, source)
        if current_number is not None:
            destination = current.parent
            proposed_name = current.name
            action = "keep"
            reason = f"Already inside {destination.name}."
        else:
            destination = source / claim_folder_name(
                open_claim_number, conventions
            )
            proposed_name = current.name
            action = "move"
            reason = (
                f"Not inside a claim folder; propose moving into "
                f"{destination.name}."
            )

        if action == "move" and rename_enabled:
            invoice_number = _invoice_number_from_text(current)
            if invoice_number:
                proposed_name = f"invoice_{invoice_number}{current.suffix.lower()}"
                if proposed_name != current.name:
                    action = "move_and_rename"
                    reason += f" Rename to {proposed_name}."

        destination_path = destination / proposed_name
        collision = (
            destination_path.exists()
            and destination_path.resolve() != current
        )
        if collision:
            action = "move_and_rename" if action != "keep" else "rename"
            reason += " A file with the proposed name already exists; review before applying."

        proposal_items.append(
            {
                "current_path": str(current),
                "current_filename": current.name,
                "proposed_path": str(destination_path),
                "proposed_filename": proposed_name,
                "claim_label": (
                    claim_label(current_number, conventions)
                    if current_number is not None
                    else claim_label(open_claim_number, conventions)
                ),
                "action": action,
                "reason": reason,
            }
        )

    summary = {
        "total": len(proposal_items),
        "keep": sum(item["action"] == "keep" for item in proposal_items),
        "move": sum(
            item["action"] in {"move", "move_and_rename"} for item in proposal_items
        ),
        "rename": sum(
            item["action"] in {"move_and_rename", "rename"} for item in proposal_items
        ),
    }
    return {
        "receipts_folder": str(source),
        "conventions": conventions,
        "open_claim_number": open_claim_number,
        "proposals": proposal_items,
        "summary": summary,
    }


def apply_organization_plan(
    receipts_folder: str,
    confirmed: bool = False,
    rename_by_invoice_number: bool | None = None,
) -> dict[str, Any]:
    """Apply the preview plan only after explicit confirmation."""

    if not confirmed:
        raise ValueError(
            "Applying receipt organization requires explicit confirmation. "
            "Review the preview plan first."
        )

    plan = build_organization_plan(
        receipts_folder,
        rename_by_invoice_number=rename_by_invoice_number,
    )
    moved: list[dict[str, Any]] = []
    for item in plan["proposals"]:
        if item["action"] == "keep":
            continue
        current = Path(item["current_path"])
        destination = Path(item["proposed_path"])
        if current == destination:
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            raise FileExistsError(
                f"Cannot move {current.name}: {destination} already exists."
            )
        shutil.move(str(current), str(destination))
        moved.append(
            {
                "current_path": item["current_path"],
                "proposed_path": str(destination),
                "proposed_filename": destination.name,
                "claim_label": item["claim_label"],
            }
        )
    return {
        "applied": len(moved),
        "moved": moved,
        "remaining": plan["summary"]["keep"],
    }


@tool
def propose_receipt_organization(receipts_folder: str) -> str:
    """Preview how receipts would be organized; changes nothing on disk.

    Scans the receipts folder locally and proposes destinations and filenames
    for every PDF/PNG receipt using the configured conventions (claim folders,
    renaming rules). Returns a JSON plan without moving or renaming anything.
    """

    plan = build_organization_plan(receipts_folder)
    return json.dumps(plan, indent=2)


@tool
def apply_receipt_organization(receipts_folder: str, confirmed: bool) -> str:
    """Apply the proposed receipt organization after explicit confirmation.

    Moves receipts into the proposed claim folders (and renames them when the
    configured conventions allow) using the same local plan as the preview.
    Requires confirmed=true; nothing is changed on disk otherwise.
    """

    try:
        result = apply_organization_plan(receipts_folder, confirmed=confirmed)
    except ValueError as error:
        return json.dumps({"applied": 0, "error": str(error)})
    return json.dumps(result, indent=2)
