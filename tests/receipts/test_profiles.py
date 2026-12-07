"""Deterministic tests for pet receipt-profile storage, discovery, and suggestion."""

from pathlib import Path
import json

import pytest

from conftest import SYNTHETIC_RECEIPT, make_registry, make_text_pdf

from local_assistant.receipts.profiles import (
    add_or_update_profile,
    discover_receipt_folders,
    find_matching_profile,
    load_profiles,
    remove_profile,
    save_suggested_profile,
    suggest_profiles_from_folders,
)

def test_suggest_profiles_from_local_folder_structure(tmp_path: Path) -> None:
    root = tmp_path / "Pet Care"
    (root / "Biscuit_2025_Receipt_Review").mkdir(parents=True)
    receipts_root = root / "2025_Claims"
    receipts_root.mkdir()
    make_text_pdf(receipts_root / "visit.pdf", SYNTHETIC_RECEIPT)
    registry_path = make_registry([root])

    suggestions = suggest_profiles_from_folders(registry_path=registry_path)

    assert len(suggestions) == 1
    proposal = suggestions[0]
    assert proposal["pet_name"] == "Biscuit"
    assert proposal["pet_key"] == "biscuit"
    assert proposal["default_year"] == 2025
    assert proposal["receipts_folder"] == str(receipts_root.resolve())
    assert proposal["reviewed_csv_path"].endswith("biscuit_2025_claims.csv")
    assert proposal["status"] == "new"
    assert proposal["ambiguous"] is False


def test_suggested_existing_profile_needs_confirmation_before_save(
    tmp_path: Path,
) -> None:
    root = tmp_path / "Pet Care"
    (root / "Luna_2026_Receipt_Review").mkdir(parents=True)
    (root / "2026_Claims").mkdir()
    registry_path = make_registry([root])
    add_or_update_profile(
        "Luna",
        str(root / "2026_Claims"),
        default_year=2026,
        output_folder=str(root / "Luna_2026_Receipt_Review"),
        reviewed_csv_path=str(root / "Luna_2026_Receipt_Review" / "luna_2026_claims.csv"),
        registry_path=registry_path,
    )

    suggestions = suggest_profiles_from_folders(registry_path=registry_path)
    assert suggestions[0]["status"] == "existing"

    with pytest.raises(ValueError, match="confirmation"):
        save_suggested_profile("Luna", confirmed=False, registry_path=registry_path)

    saved_key, saved = save_suggested_profile(
        "Luna", confirmed=True, registry_path=registry_path
    )
    assert saved_key == "luna"
    assert saved["pet_name"] == "Luna"
    assert saved["receipts_folder"] == str((root / "2026_Claims").resolve())


def test_suggested_profile_with_ambiguous_receipts_folder_is_refused(
    tmp_path: Path,
) -> None:
    root_one = tmp_path / "A"
    root_two = tmp_path / "B"
    (root_one / "Pongo_2026_Claims").mkdir(parents=True)
    (root_two / "Pongo_2026_Claims").mkdir(parents=True)
    registry_path = make_registry([root_one, root_two])

    suggestions = suggest_profiles_from_folders(registry_path=registry_path)
    pongo = next(s for s in suggestions if s["pet_key"] == "pongo")
    assert pongo["ambiguous"] is True

    with pytest.raises(ValueError, match="ambiguous"):
        save_suggested_profile("Pongo", confirmed=True, registry_path=registry_path)


def test_profile_registry_supports_multiple_pets_and_windows_paths(tmp_path: Path) -> None:
    from local_assistant.receipts.profiles import add_or_update_profile, find_matching_profile

    registry_path = tmp_path / "profiles.json"
    add_or_update_profile(
        "Luna",
        r"C:\Users\Example\Pet Care\Luna Claims",
        default_year=2025,
        aliases=["Lulu"],
        registry_path=registry_path,
    )

    profile_key, profile = find_matching_profile(
        "Please review Lulu's 2025 receipts.",
        registry_path,
    )

    assert profile_key == "luna"
    assert profile["pet_name"] == "Luna"
    assert profile["receipts_folder"] == "/mnt/c/Users/Example/Pet Care/Luna Claims"


def test_profile_removal_core_requires_confirmation(tmp_path: Path) -> None:
    from local_assistant.receipts.profiles import add_or_update_profile, load_profiles, remove_profile

    registry_path = tmp_path / "profiles.json"
    add_or_update_profile(
        "Luna",
        "/tmp/luna-receipts",
        registry_path=registry_path,
    )

    with pytest.raises(ValueError, match="explicit confirmation"):
        remove_profile("Luna", confirmed=False, registry_path=registry_path)

    removed_key, _removed_profile = remove_profile(
        "Luna",
        confirmed=True,
        registry_path=registry_path,
    )

    assert removed_key == "luna"
    assert load_profiles(registry_path)["profiles"] == {}


def test_folder_discovery_is_bounded_to_configured_roots(tmp_path: Path) -> None:
    from local_assistant.receipts.profiles import discover_receipt_folders

    search_root = tmp_path / "Pet Care"
    luna_folder = search_root / "Luna_2026_Claims"
    unrelated_folder = tmp_path / "Outside" / "Luna_2026_Claims"
    luna_folder.mkdir(parents=True)
    unrelated_folder.mkdir(parents=True)
    (luna_folder / "invoice.pdf").write_bytes(b"not needed for path matching")
    (unrelated_folder / "invoice.pdf").write_bytes(b"outside configured root")
    registry_path = tmp_path / "profiles.json"
    registry_path.write_text(
        json.dumps(
            {
                "version": 1,
                "search_roots": [str(search_root)],
                "profiles": {},
            }
        ),
        encoding="utf-8",
    )

    candidates = discover_receipt_folders("Luna", 2026, registry_path)

    assert [candidate["path"] for candidate in candidates] == [str(luna_folder)]
    assert "pet name in path or filename" in candidates[0]["evidence"]


def test_empty_profile_update_preserves_existing_paths(tmp_path: Path) -> None:
    from local_assistant.receipts.profiles import add_or_update_profile

    registry_path = tmp_path / "profiles.json"
    add_or_update_profile(
        "Pepper",
        "/receipts",
        policy_config_path="/policy.json",
        reviewed_csv_path="/reviewed.csv",
        aliases=["Pep"],
        registry_path=registry_path,
    )

    _, updated_profile = add_or_update_profile(
        "Pepper",
        "",
        policy_config_path="",
        reviewed_csv_path="",
        registry_path=registry_path,
    )

    assert updated_profile["receipts_folder"] == "/receipts"
    assert updated_profile["policy_config_path"] == "/policy.json"
    assert updated_profile["reviewed_csv_path"] == "/reviewed.csv"
    assert updated_profile["aliases"] == ["Pep", "Pepper"]
