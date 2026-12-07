"""Pet receipt-profile storage and lookup helpers."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pymupdf
from langchain.tools import tool

from .conventions import (
    DEFAULT_CONVENTIONS_PATH,
    load_conventions,
    pattern_to_regex,
    receipts_root_name,
    reviewed_csv_name,
)


from ..core.paths import data_path

DEFAULT_REGISTRY_PATH = data_path("receipt_profiles.json")


def windows_path_to_wsl(path_value: str) -> str:
    """Convert a Windows drive path to its conventional WSL mount path."""

    cleaned_path = path_value.strip().strip('"').strip("'")
    windows_match = re.fullmatch(r"([A-Za-z]):[\\/](.*)", cleaned_path)
    if not windows_match:
        return cleaned_path

    drive_letter = windows_match.group(1).lower()
    path_after_drive = windows_match.group(2).replace("\\", "/")
    return f"/mnt/{drive_letter}/{path_after_drive}"


def load_profiles(registry_path: Path = DEFAULT_REGISTRY_PATH) -> dict[str, Any]:
    """Load the registry, returning an empty versioned structure if absent."""

    if not registry_path.exists():
        return {"version": 1, "profiles": {}}
    with registry_path.open(encoding="utf-8") as registry_file:
        registry = json.load(registry_file)
    if not isinstance(registry, dict) or not isinstance(registry.get("profiles"), dict):
        raise ValueError("Receipt profile registry must contain a 'profiles' object.")
    return registry


def save_profiles(
    registry: dict[str, Any],
    registry_path: Path = DEFAULT_REGISTRY_PATH,
) -> None:
    """Save a registry using stable, readable JSON formatting."""

    registry_path.parent.mkdir(parents=True, exist_ok=True)
    registry_path.write_text(json.dumps(registry, indent=2) + "\n", encoding="utf-8")


def profile_key(pet_name: str) -> str:
    """Create a stable registry key from a pet name."""

    key = re.sub(r"[^a-z0-9]+", "_", pet_name.casefold()).strip("_")
    if not key:
        raise ValueError("Pet name must contain at least one letter or number.")
    return key


def find_matching_profile(
    user_text: str,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
) -> tuple[str | None, dict[str, Any] | None]:
    """Find one explicitly named profile; reject ambiguous alias matches."""

    registry = load_profiles(registry_path)
    matches: list[tuple[str, dict[str, Any]]] = []

    for saved_key, saved_profile in registry["profiles"].items():
        aliases = {
            saved_key,
            str(saved_profile.get("pet_name", "")),
            *(str(alias) for alias in saved_profile.get("aliases", [])),
        }
        named_profile = any(
            alias
            and re.search(rf"\b{re.escape(alias)}(?:'s)?\b", user_text, re.IGNORECASE)
            for alias in aliases
        )
        if named_profile:
            matches.append((saved_key, saved_profile))

    if len(matches) > 1:
        matched_names = ", ".join(
            profile.get("pet_name", key) for key, profile in matches
        )
        raise ValueError(f"Receipt request matches multiple pet profiles: {matched_names}")
    return matches[0] if matches else (None, None)


def discover_receipt_folders(
    pet_name: str,
    year: int | None = None,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
) -> list[dict[str, Any]]:
    """Find likely receipt folders under configured roots using local evidence."""

    registry = load_profiles(registry_path)
    search_roots = [
        Path(windows_path_to_wsl(str(root))).expanduser().resolve()
        for root in registry.get("search_roots", [])
    ]
    pet_term = pet_name.casefold()
    supported_files = {".pdf", ".png"}
    folder_evidence: dict[Path, dict[str, Any]] = {}

    for search_root in search_roots:
        if not search_root.is_dir():
            continue
        for receipt_file in search_root.rglob("*"):
            if not receipt_file.is_file() or receipt_file.suffix.lower() not in supported_files:
                continue

            receipt_folder = receipt_file.parent.resolve()
            evidence = folder_evidence.setdefault(
                receipt_folder,
                {"path": str(receipt_folder), "score": 0, "evidence": [], "files": 0},
            )
            evidence["files"] += 1
            searchable_path = f"{receipt_folder} {receipt_file.name}".casefold()
            if pet_term in searchable_path and "pet name in path or filename" not in evidence["evidence"]:
                evidence["score"] += 6
                evidence["evidence"].append("pet name in path or filename")
            if year and str(year) in searchable_path and "year in path or filename" not in evidence["evidence"]:
                evidence["score"] += 2
                evidence["evidence"].append("year in path or filename")
            if re.search(r"\b(?:claim|claims|receipt|receipts|invoice|invoices)\b", searchable_path):
                if "receipt-related path" not in evidence["evidence"]:
                    evidence["score"] += 1
                    evidence["evidence"].append("receipt-related path")

            if receipt_file.suffix.lower() == ".pdf" and pet_term not in searchable_path:
                try:
                    document = pymupdf.open(receipt_file)
                    first_pages = document[: min(document.page_count, 2)]
                    embedded_text = " ".join(
                        page.get_text("text") for page in first_pages
                    ).casefold()
                    document.close()
                    if pet_term in embedded_text and "pet name in PDF text" not in evidence["evidence"]:
                        evidence["score"] += 8
                        evidence["evidence"].append("pet name in PDF text")
                except Exception:
                    pass

    candidates = [
        evidence
        for evidence in folder_evidence.values()
        if evidence["score"] >= 6
    ]
    return sorted(candidates, key=lambda item: (-item["score"], item["path"]))


def add_or_update_profile(
    pet_name: str,
    receipts_folder: str,
    *,
    default_year: int | None = None,
    policy_config_path: str | None = None,
    output_folder: str | None = None,
    reviewed_csv_path: str | None = None,
    aliases: list[str] | None = None,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
) -> tuple[str, dict[str, Any]]:
    """Add or update one pet profile and return its key and saved values."""

    normalized_name = pet_name.strip()
    if not normalized_name:
        raise ValueError("Pet name is required.")
    if default_year is not None and not 1900 <= default_year <= 2100:
        raise ValueError("Default year must be between 1900 and 2100.")

    saved_key = profile_key(normalized_name)
    registry = load_profiles(registry_path)
    existing_profile = registry["profiles"].get(saved_key, {})
    normalized_receipts_folder = windows_path_to_wsl(receipts_folder)
    if not normalized_receipts_folder:
        normalized_receipts_folder = existing_profile.get("receipts_folder", "")
    if not normalized_receipts_folder:
        raise ValueError("Receipts folder is required for a new pet profile.")

    saved_aliases = existing_profile.get("aliases", [])
    profile = {
        **existing_profile,
        "pet_name": normalized_name,
        "receipts_folder": normalized_receipts_folder,
        "aliases": sorted(
            {
                normalized_name,
                *(str(alias).strip() for alias in saved_aliases if str(alias).strip()),
                *(alias.strip() for alias in (aliases or []) if alias.strip()),
            },
            key=str.casefold,
        ),
    }

    optional_values = {
        "default_year": default_year,
        "policy_config_path": policy_config_path,
        "output_folder": output_folder,
        "reviewed_csv_path": reviewed_csv_path,
    }
    for field_name, supplied_value in optional_values.items():
        if supplied_value is not None and supplied_value != "":
            if field_name.endswith("_path") or field_name.endswith("_folder"):
                profile[field_name] = windows_path_to_wsl(str(supplied_value))
            else:
                profile[field_name] = supplied_value

    registry["profiles"][saved_key] = profile
    save_profiles(registry, registry_path)
    return saved_key, profile


def remove_profile(
    pet_name_or_alias: str,
    *,
    confirmed: bool,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
) -> tuple[str, dict[str, Any]]:
    """Remove one unambiguous profile after explicit confirmation."""

    if not confirmed:
        raise ValueError("Profile removal requires explicit confirmation.")

    registry = load_profiles(registry_path)
    requested_name = pet_name_or_alias.strip().casefold()
    matches = []
    for saved_key, saved_profile in registry["profiles"].items():
        profile_names = {
            saved_key.casefold(),
            str(saved_profile.get("pet_name", "")).casefold(),
            *(str(alias).casefold() for alias in saved_profile.get("aliases", [])),
        }
        if requested_name in profile_names:
            matches.append((saved_key, saved_profile))

    if not matches:
        raise ValueError(f"No receipt profile found for '{pet_name_or_alias}'.")
    if len(matches) > 1:
        raise ValueError(f"'{pet_name_or_alias}' matches multiple receipt profiles.")

    saved_key, removed_profile = matches[0]
    del registry["profiles"][saved_key]
    save_profiles(registry, registry_path)
    return saved_key, removed_profile


@tool
def add_pet_receipt_profile(
    pet_name: str,
    receipts_folder: str,
    default_year: int | None = None,
    policy_config_path: str | None = None,
    output_folder: str | None = None,
    reviewed_csv_path: str | None = None,
    aliases: list[str] | None = None,
) -> str:
    """Add or update a pet receipt profile from explicit user-provided values."""

    saved_key, saved_profile = add_or_update_profile(
        pet_name,
        receipts_folder,
        default_year=default_year,
        policy_config_path=policy_config_path,
        output_folder=output_folder,
        reviewed_csv_path=reviewed_csv_path,
        aliases=aliases,
    )
    return json.dumps(
        {
            "action": "profile_saved",
            "profile_key": saved_key,
            "profile": saved_profile,
        },
        indent=2,
    )


@tool
def remove_pet_receipt_profile(
    pet_name_or_alias: str,
    confirmed: bool,
) -> str:
    """Remove a pet receipt profile only after explicit user confirmation."""

    saved_key, removed_profile = remove_profile(
        pet_name_or_alias,
        confirmed=confirmed,
    )
    return json.dumps(
        {
            "action": "profile_removed",
            "profile_key": saved_key,
            "pet_name": removed_profile.get("pet_name", saved_key),
        },
        indent=2,
    )



def _suggested_profile_key(pet_name: str) -> str:
    """Stable key for grouping suggestions; falls back to profile_key."""

    try:
        return profile_key(pet_name)
    except ValueError:
        return pet_name.casefold()


def suggest_profiles_from_folders(
    registry_path: Path = DEFAULT_REGISTRY_PATH,
    conventions: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Suggest pet profiles from local folder structure under search roots.

    Everything is derived from local folder names and the search roots in the
    registry. No receipt contents are read and nothing is saved. Proposed
    profiles are marked ``status=new`` or ``status=existing``, and a proposal
    is marked ``ambiguous=true`` when the receipts folder cannot be decided
    locally.
    """

    conventions = conventions or load_conventions(DEFAULT_CONVENTIONS_PATH)
    registry = load_profiles(registry_path)
    search_roots = [
        Path(windows_path_to_wsl(str(root))).expanduser().resolve()
        for root in registry.get("search_roots", [])
    ]

    output_re = pattern_to_regex(conventions["output_folder_pattern"])
    receipts_root_re = pattern_to_regex(conventions["receipts_root_pattern"])
    pet_receipts_re = pattern_to_regex(
        "{pet}_" + conventions["receipts_root_pattern"]
    )

    proposals: dict[str, dict[str, Any]] = {}
    receipt_roots_by_pet_year: dict[tuple[str, int], list[Path]] = {}
    generic_roots_by_year: dict[tuple[Path, int], Path] = {}

    for search_root in search_roots:
        if not search_root.is_dir():
            continue
        candidate_dirs = {folder.resolve() for folder in search_root.iterdir() if folder.is_dir()}
        for folder in search_root.iterdir():
            if folder.is_dir():
                for child in folder.iterdir():
                    if child.is_dir():
                        candidate_dirs.add(child.resolve())
        for folder_path in sorted(candidate_dirs, key=lambda path: str(path)):
            folder_name = folder_path.name
            output_match = output_re.match(folder_name)
            if output_match:
                pet_name = output_match.group("pet").strip()
                year = int(output_match.group("year"))
                pet_key = _suggested_profile_key(pet_name)
                proposal = proposals.setdefault(
                    pet_key,
                    {
                        "pet_name": pet_name,
                        "pet_key": pet_key,
                        "default_year": year,
                        "receipts_folder": None,
                        "output_folder": str(folder_path),
                        "reviewed_csv_path": None,
                        "policy_config_path": None,
                        "status": (
                            "existing" if pet_key in registry["profiles"] else "new"
                        ),
                        "ambiguous": False,
                        "evidence": [],
                    },
                )
                proposal["default_year"] = max(proposal["default_year"], year)
                proposal["output_folder"] = str(folder_path)
                proposal["status"] = (
                    "existing" if pet_key in registry["profiles"] else proposal["status"]
                )
                evidence = f"{folder_name} matches output_folder_pattern"
                if evidence not in proposal["evidence"]:
                    proposal["evidence"].append(evidence)
                continue

            pet_root_match = pet_receipts_re.match(folder_name)
            if pet_root_match:
                pet_name = pet_root_match.group("pet").strip()
                year = int(pet_root_match.group("year"))
                pet_key = _suggested_profile_key(pet_name)
                proposal = proposals.setdefault(
                    pet_key,
                    {
                        "pet_name": pet_name,
                        "pet_key": pet_key,
                        "default_year": year,
                        "receipts_folder": None,
                        "output_folder": None,
                        "reviewed_csv_path": None,
                        "policy_config_path": None,
                        "status": (
                            "existing" if pet_key in registry["profiles"] else "new"
                        ),
                        "ambiguous": False,
                        "evidence": [],
                    },
                )
                proposal["default_year"] = max(proposal["default_year"], year)
                proposal["status"] = (
                    "existing" if pet_key in registry["profiles"] else proposal["status"]
                )
                evidence = f"{folder_name} matches pet receipts root"
                if evidence not in proposal["evidence"]:
                    proposal["evidence"].append(evidence)
                receipt_roots_by_pet_year.setdefault(
                    (pet_key, year), []
                ).append(folder_path.resolve())
                continue

            root_match = receipts_root_re.match(folder_name)
            if root_match:
                year = int(root_match.group("year"))
                generic_roots_by_year[(search_root, year)] = folder_path.resolve()

    for pet_key, proposal in proposals.items():
        year = proposal["default_year"]
        receipts_candidates = set(receipt_roots_by_pet_year.get((pet_key, year), []))
        output_folder = (
            Path(proposal["output_folder"]) if proposal["output_folder"] else None
        )
        if output_folder:
            expected_root = (
                output_folder.parent / receipts_root_name(year, conventions)
            )
            if expected_root.is_dir():
                receipts_candidates.add(expected_root.resolve())
            generic_root = generic_roots_by_year.get(
                (output_folder.parent.resolve(), year)
            )
            if generic_root:
                receipts_candidates.add(generic_root)

        if len(receipts_candidates) == 1:
            proposal["receipts_folder"] = str(sorted(receipts_candidates)[0])
        elif len(receipts_candidates) > 1:
            proposal["ambiguous"] = True
        else:
            discovered = discover_receipt_folders(
                proposal["pet_name"], year, registry_path
            )
            if (
                len(discovered) == 1
                or (
                    len(discovered) > 1
                    and discovered[0]["score"] > discovered[1]["score"]
                )
            ):
                proposal["receipts_folder"] = discovered[0]["path"]
            elif len(discovered) > 1:
                proposal["ambiguous"] = True
        if proposal["output_folder"] and proposal["receipts_folder"]:
            proposal["reviewed_csv_path"] = str(
                Path(proposal["output_folder"])
                / reviewed_csv_name(pet_key, year, conventions)
            )
            proposal["evidence"].append("reviewed CSV derived from conventions")

    return [
        proposal
        for proposal in proposals.values()
        if (
            proposal["receipts_folder"]
            or proposal["output_folder"]
            or proposal["ambiguous"]
        )
    ]


def save_suggested_profile(
    pet_name: str,
    confirmed: bool = False,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
    conventions: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Save a suggested profile after explicit confirmation.

    Recomputes the local suggestion, refuses ambiguous proposals and unknown
    pet names, and reuses add_or_update_profile so existing profiles keep
    their previously saved values.
    """

    if not confirmed:
        raise ValueError("Saving a suggested profile requires explicit confirmation.")

    wanted = pet_name.strip().casefold()
    suggestions = suggest_profiles_from_folders(registry_path, conventions)
    matches = [
        suggestion
        for suggestion in suggestions
        if wanted
        in {
            suggestion["pet_name"].casefold(),
            suggestion["pet_key"].casefold(),
        }
    ]
    if not matches:
        raise ValueError(f"No suggested profile matches '{pet_name}'.")
    if len(matches) > 1 or any(match["ambiguous"] for match in matches):
        raise ValueError(
            f"Suggested profile for '{pet_name}' is ambiguous; "
            "provide the receipts folder explicitly."
        )

    suggestion = matches[0]
    saved_key, saved_profile = add_or_update_profile(
        suggestion["pet_name"],
        suggestion["receipts_folder"],
        default_year=suggestion["default_year"],
        output_folder=suggestion["output_folder"],
        reviewed_csv_path=suggestion["reviewed_csv_path"],
        registry_path=registry_path,
    )
    return saved_key, saved_profile


@tool
def suggest_pet_profiles() -> str:
    """Suggest pet receipt profiles from the local folder structure.

    Scans the configured local search roots and derives candidate profiles
    (pet name, year, receipts folder, output folder, reviewed CSV) from folder
    names using the local conventions. Nothing is saved and no receipt
    contents are read; the result is a preview only.
    """

    suggestions = suggest_profiles_from_folders()
    return json.dumps(suggestions, indent=2)


@tool
def save_suggested_pet_profile(pet_name: str, confirmed: bool) -> str:
    """Save a suggested pet profile after explicit confirmation.

    Recomputes the local suggestion for the named pet and saves it via the
    existing profile store. Refuses unknown names and ambiguous proposals.
    """

    try:
        saved_key, saved_profile = save_suggested_profile(
            pet_name, confirmed=confirmed
        )
    except ValueError as error:
        return json.dumps({"action": "profile_not_saved", "error": str(error)})
    return json.dumps(
        {
            "action": "profile_saved_from_suggestion",
            "profile_key": saved_key,
            "profile": saved_profile,
        },
        indent=2,
    )
