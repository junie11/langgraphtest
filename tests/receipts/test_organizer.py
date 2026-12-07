"""Deterministic tests for the receipt organizer (preview and apply)."""

from pathlib import Path

import pytest

from conftest import SYNTHETIC_RECEIPT, make_text_pdf

from local_assistant.receipts.conventions import load_conventions
from local_assistant.receipts.organizer import (
    apply_organization_plan,
    build_organization_plan,
)

def test_preview_plan_proposes_claim_folder_without_changes(tmp_path: Path) -> None:
    receipts_folder = tmp_path / "receipts"
    (receipts_folder / "Claim_1").mkdir(parents=True)
    make_text_pdf(receipts_folder / "Claim_1" / "old.pdf", SYNTHETIC_RECEIPT)
    make_text_pdf(receipts_folder / "new.pdf", SYNTHETIC_RECEIPT)
    make_text_pdf(receipts_folder / "new2.pdf", SYNTHETIC_RECEIPT)

    plan = build_organization_plan(str(receipts_folder))

    assert plan["summary"] == {"total": 3, "keep": 1, "move": 2, "rename": 0}
    assert plan["open_claim_number"] == 2
    actions = {item["current_filename"]: item["action"] for item in plan["proposals"]}
    assert actions["old.pdf"] == "keep"
    assert actions["new.pdf"] == "move"
    assert actions["new2.pdf"] == "move"
    assert not (receipts_folder / "Claim_2").exists()
    assert (receipts_folder / "new.pdf").exists()


def test_apply_requires_confirmation_then_moves_files(tmp_path: Path) -> None:
    receipts_folder = tmp_path / "receipts"
    (receipts_folder / "Claim_1").mkdir(parents=True)
    make_text_pdf(receipts_folder / "Claim_1" / "old.pdf", SYNTHETIC_RECEIPT)
    make_text_pdf(receipts_folder / "new.pdf", SYNTHETIC_RECEIPT)

    with pytest.raises(ValueError, match="confirmation"):
        apply_organization_plan(str(receipts_folder), confirmed=False)

    result = apply_organization_plan(str(receipts_folder), confirmed=True)

    assert result["applied"] == 1
    assert (receipts_folder / "Claim_2" / "new.pdf").exists()
    assert not (receipts_folder / "new.pdf").exists()
    assert result["moved"][0]["claim_label"] == "claim2"


def test_apply_refuses_name_collision(tmp_path: Path) -> None:
    receipts_folder = tmp_path / "receipts"
    claim_two = receipts_folder / "Claim_2"
    claim_two.mkdir(parents=True)
    make_text_pdf(claim_two / "new.pdf", SYNTHETIC_RECEIPT)
    make_text_pdf(receipts_folder / "new.pdf", SYNTHETIC_RECEIPT)

    with pytest.raises(FileExistsError):
        apply_organization_plan(str(receipts_folder), confirmed=True)


def test_rename_rule_is_optional_and_off_by_default(tmp_path: Path) -> None:
    receipts_folder = tmp_path / "receipts"
    receipts_folder.mkdir()
    make_text_pdf(
        receipts_folder / "scan.pdf",
        "Invoice # 1234567\nPatient: Biscuit\nExam $50.00\n",
    )

    default_plan = build_organization_plan(str(receipts_folder))
    assert default_plan["proposals"][0]["action"] == "move"
    assert default_plan["proposals"][0]["proposed_filename"] == "scan.pdf"

    rename_plan = build_organization_plan(
        str(receipts_folder),
        conventions={**load_conventions(), "rename_by_invoice_number": True},
    )
    assert rename_plan["proposals"][0]["action"] == "move_and_rename"
    assert rename_plan["proposals"][0]["proposed_filename"] == "invoice_1234567.pdf"
