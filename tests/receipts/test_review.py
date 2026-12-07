"""Deterministic tests for veterinary receipt parsing, review, and rollups.

All receipts are synthetic and all pets are fictional.
"""

from pathlib import Path
import json

import pymupdf as fitz
from PIL import Image

from conftest import MIXED_RECEIPT, make_text_pdf

from local_assistant.receipts.review import (
    PROVISIONAL_POLICY,
    extract_text,
    mark_duplicates,
    mark_duplicate_charges,
    parse_receipt,
    review_receipts,
    classify_charge,
    apply_review_overrides,
    calculate_amount_rollup,
    recalculate_charge_subtotals,
    file_unclaimed_receipts,
)

def test_amount_rollup_keeps_categories_separate_and_adds_overall_total() -> None:
    receipts = [
        {
            "year_status": "included",
            "duplicate_of": None,
            "pet_name_mismatch": False,
            "currency": "USD",
            "review_flags": [],
            "charges": [
                {"amount": "100.00", "classification": "potentially_non_routine"},
                {"amount": "25.00", "classification": "uncertain"},
                {"amount": "10.00", "classification": "routine"},
                {
                    "amount": "90.00",
                    "classification": "potentially_non_routine",
                    "duplicate_of": "earlier-receipt.pdf",
                },
            ],
        },
        {
            "year_status": "included",
            "duplicate_of": None,
            "pet_name_mismatch": False,
            "currency": "USD",
            "review_flags": ["ambiguous_date"],
            "charges": [
                {"amount": "40.00", "classification": "potentially_non_routine"}
            ],
        },
    ]

    rollup = calculate_amount_rollup(receipts)

    assert rollup["confirmed_candidate_total"] == "100.00"
    assert rollup["manual_review_candidate_total"] == "40.00"
    assert rollup["potentially_non_routine_total"] == "140.00"
    assert rollup["uncertain_total"] == "25.00"
    assert rollup["overall_candidate_and_uncertain_total"] == "165.00"
    assert rollup["all_active_charges_total"] == "175.00"


def test_embedded_pdf_extraction_and_mixed_charge_classification(tmp_path: Path) -> None:
    receipt_path = tmp_path / "mixed.pdf"
    make_text_pdf(receipt_path, MIXED_RECEIPT)

    text, flags, method = extract_text(receipt_path)
    receipt = parse_receipt(
        receipt_path,
        text,
        flags,
        method,
        PROVISIONAL_POLICY,
        expected_pet_name="Biscuit",
    )

    assert method == "embedded_text"
    assert receipt["service_or_transaction_date"] == "2025-01-15"
    assert receipt["receipt_total"] == "175.00"
    assert receipt["potentially_non_routine_subtotal"] == "120.00"
    assert receipt["uncertain_charge_subtotal"] == "0.00"
    assert [charge["classification"] for charge in receipt["charges"]] == [
        "routine",
        "potentially_non_routine",
    ]
    assert receipt["payments"][0]["amount"] == "175.00"
    assert receipt["charges"][1]["supporting_text"] == "X-Ray - injured leg $120.00"


def test_png_and_scanned_pdf_use_injected_ocr(tmp_path: Path) -> None:
    png_path = tmp_path / "scan.png"
    Image.new("RGB", (100, 100), "white").save(png_path)

    pdf_path = tmp_path / "scan.pdf"
    document = fitz.open()
    document.new_page()
    document.save(pdf_path)
    document.close()

    for path in (png_path, pdf_path):
        text, flags, method = extract_text(path, ocr=lambda _image: MIXED_RECEIPT)
        assert "Happy Paws" in text
        assert flags == []
        assert method == "ocr"


def test_duplicates_are_marked_and_not_double_counted(tmp_path: Path) -> None:
    first_path = tmp_path / "first.pdf"
    second_path = tmp_path / "second.pdf"
    make_text_pdf(first_path, MIXED_RECEIPT)
    make_text_pdf(second_path, MIXED_RECEIPT)

    receipts = []
    for path in (first_path, second_path):
        text, flags, method = extract_text(path)
        receipts.append(parse_receipt(path, text, flags, method, PROVISIONAL_POLICY))
    mark_duplicates(receipts)

    assert receipts[0]["duplicate_of"] is None
    assert receipts[1]["duplicate_of"] == str(first_path.resolve())
    assert any("duplicate_receipt" in flag for flag in receipts[1]["review_flags"])


def test_year_filter_uses_receipt_date_not_file_mtime(tmp_path: Path) -> None:
    receipts_folder = tmp_path / "receipts"
    output_folder = tmp_path / "reports"
    receipts_folder.mkdir()
    make_text_pdf(receipts_folder / "target.pdf", MIXED_RECEIPT)
    make_text_pdf(
        receipts_folder / "other_year.pdf",
        MIXED_RECEIPT.replace("January 15, 2025", "January 15, 2024"),
    )

    result = review_receipts(
        str(receipts_folder),
        2025,
        pet_name="Biscuit",
        output_folder=str(output_folder),
    )

    statuses = {receipt["filename"]: receipt["year_status"] for receipt in result["receipts"]}
    assert statuses == {"other_year.pdf": "excluded", "target.pdf": "included"}
    assert Path(result["reports"]["csv"]).exists()
    assert Path(result["reports"]["json"]).exists()
    assert Path(result["reports"]["summary"]).exists()


def test_unreadable_file_is_flagged_for_manual_review(tmp_path: Path) -> None:
    unreadable = tmp_path / "broken.pdf"
    unreadable.write_bytes(b"not a real PDF")

    result = review_receipts(
        str(tmp_path),
        2025,
        output_folder=str(tmp_path / "reports"),
    )
    receipt = result["receipts"][0]

    assert receipt["year_status"] == "uncertain"
    assert any(flag.startswith("unreadable_file") for flag in receipt["review_flags"])
    assert "missing_date" in receipt["review_flags"]
    assert "missing_receipt_total" in receipt["review_flags"]


def test_policy_exclusion_takes_precedence_over_candidate_term() -> None:
    policy = {
        **PROVISIONAL_POLICY,
        "potentially_non_routine_keywords": ["emergency"],
        "excluded_keywords": ["examination fee"],
    }

    classification, reason = classify_charge("Emergency examination fee", policy)

    assert classification == "routine"
    assert "exclusion/non-candidate" in reason


def test_multiple_dates_keep_first_document_date_and_flag_review() -> None:
    from local_assistant.receipts.review import extract_date

    date, year, flags, _evidence = extract_date(
        "Invoice Date: 07-03-2026\nMedication reminder: 02-25-2027"
    )

    assert date == "2026-07-03"
    assert year == 2026
    assert "ambiguous_date_format: 07-03-2026" in flags


def test_duplicate_charge_across_files_is_excluded_from_subtotal(tmp_path: Path) -> None:
    first_path = tmp_path / "first.pdf"
    second_path = tmp_path / "second.pdf"
    first_path.write_bytes(b"first")
    second_path.write_bytes(b"second")
    text = "Service Date: January 15, 2025\nPatient: Biscuit\nX-Ray $120.00\nTotal $120.00"
    receipts = [
        parse_receipt(first_path, text, [], "embedded_text", PROVISIONAL_POLICY),
        parse_receipt(second_path, text + "\nCopy", [], "embedded_text", PROVISIONAL_POLICY),
    ]

    mark_duplicates(receipts)
    mark_duplicate_charges(receipts)
    recalculate_charge_subtotals(receipts)

    assert receipts[0]["potentially_non_routine_subtotal"] == "120.00"
    assert receipts[1]["potentially_non_routine_subtotal"] == "0.00"
    assert receipts[1]["charges"][0]["duplicate_of"] == str(first_path.resolve())


def test_manual_override_excludes_charge_but_preserves_audit_record(tmp_path: Path) -> None:
    receipt_path = tmp_path / "receipt.pdf"
    receipt_path.write_bytes(b"receipt")
    receipt = parse_receipt(
        receipt_path,
        "Service Date: January 15, 2025\nPatient: Biscuit\nX-Ray $120.00\nTotal $120.00",
        [],
        "embedded_text",
        PROVISIONAL_POLICY,
    )
    charge = receipt["charges"][0]
    override_data = {
        "version": 1,
        "exclusions": [
            {
                "charge_id": charge["charge_id"],
                "reason": "Rejected during manual review.",
            }
        ],
    }

    summary = apply_review_overrides([receipt], override_data)
    recalculate_charge_subtotals([receipt])

    assert summary["applied_exclusions"] == 1
    assert charge["review_status"] == "excluded_by_user"
    assert charge["override_reason"] == "Rejected during manual review."
    assert receipt["potentially_non_routine_subtotal"] == "0.00"


def test_file_unclaimed_receipts_creates_next_claim_folder_and_moves_files(
    tmp_path: Path,
) -> None:
    receipts_folder = tmp_path / "receipts"
    claim_one = receipts_folder / "Claim_1"
    claim_one.mkdir(parents=True)
    make_text_pdf(claim_one / "old1.pdf", MIXED_RECEIPT)
    make_text_pdf(receipts_folder / "new1.pdf", MIXED_RECEIPT)
    make_text_pdf(receipts_folder / "new2.pdf", MIXED_RECEIPT)

    result = json.loads(file_unclaimed_receipts.invoke(str(receipts_folder)))

    claim_two = receipts_folder / "Claim_2"
    assert result["created_claim_folder"] == str(claim_two)
    assert result["claim_label"] == "claim2"
    assert sorted(Path(path).name for path in result["moved_files"]) == [
        "new1.pdf",
        "new2.pdf",
    ]
    assert (claim_two / "new1.pdf").exists()
    assert (claim_two / "new2.pdf").exists()
    assert not (receipts_folder / "new1.pdf").exists()

    second = json.loads(file_unclaimed_receipts.invoke(str(receipts_folder)))
    assert second["moved_files"] == []
    assert second["created_claim_folder"] is None


def test_file_unclaimed_receipts_numbers_claim_folders_continuously(
    tmp_path: Path,
) -> None:
    receipts_folder = tmp_path / "receipts"
    (receipts_folder / "Claim_1").mkdir(parents=True)
    (receipts_folder / "claim 3").mkdir()
    make_text_pdf(receipts_folder / "new.pdf", MIXED_RECEIPT)

    result = json.loads(file_unclaimed_receipts.invoke(str(receipts_folder)))

    assert result["claim_label"] == "claim4"
    assert (receipts_folder / "Claim_4" / "new.pdf").exists()
