"""Deterministic tests for persistent override sync from reviewed CSVs."""

from pathlib import Path
import csv
import json
import shutil

from conftest import MIXED_RECEIPT, make_text_pdf

from local_assistant.receipts.review import review_receipts
from local_assistant.receipts.sync_overrides import sync_overrides

def test_sync_overrides_converts_deleted_csv_row_to_exclusion(tmp_path: Path) -> None:
    from local_assistant.receipts.sync_overrides import sync_overrides

    report_path = tmp_path / "report.json"
    csv_path = tmp_path / "reviewed.csv"
    overrides_path = tmp_path / "overrides.json"
    report_path.write_text(
        json.dumps(
            {
                "receipts": [
                    {
                        "path": "/receipts/one.pdf",
                        "charges": [
                            {
                                "charge_id": "keep-id",
                                "description": "X-Ray",
                                "amount": "120.00",
                                "supporting_text": "X-Ray $120.00",
                            },
                            {
                                "charge_id": "remove-id",
                                "description": "Incorrect row",
                                "amount": "50.00",
                                "supporting_text": "Incorrect row $50.00",
                            },
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=["charge_id"])
        writer.writeheader()
        writer.writerow({"charge_id": "keep-id"})

    result = sync_overrides(report_path, csv_path, overrides_path)

    assert [item["charge_id"] for item in result["exclusions"]] == ["remove-id"]
    assert overrides_path.exists()


def test_review_run_automatically_syncs_saved_csv_deletions(tmp_path: Path) -> None:
    receipts_folder = tmp_path / "receipts"
    reports_folder = tmp_path / "reports"
    reviewed_csv_path = reports_folder / "my_reviewed.csv"
    receipts_folder.mkdir()
    make_text_pdf(receipts_folder / "mixed.pdf", MIXED_RECEIPT)

    first_result = review_receipts(
        str(receipts_folder),
        2025,
        pet_name="Biscuit",
        output_folder=str(reports_folder),
    )
    shutil.copy2(first_result["reports"]["csv"], reviewed_csv_path)
    with reviewed_csv_path.open(encoding="utf-8", newline="") as reviewed_file:
        reviewed_rows = list(csv.DictReader(reviewed_file))
        fieldnames = reviewed_rows[0].keys()
    with reviewed_csv_path.open("w", encoding="utf-8", newline="") as reviewed_file:
        writer = csv.DictWriter(reviewed_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerow(reviewed_rows[0])

    (reports_folder / "vet_receipt_workflow.json").write_text(
        json.dumps(
            {
                "version": 1,
                "auto_sync_overrides": True,
                "reviewed_csv_path": "my_reviewed.csv",
            }
        ),
        encoding="utf-8",
    )

    second_result = review_receipts(
        str(receipts_folder),
        2025,
        pet_name="Biscuit",
        output_folder=str(reports_folder),
    )

    assert second_result["review_workflow"]["pre_run_sync"]["status"] == "synced"
    assert second_result["review_overrides"]["applied_exclusions"] == 1
    with reviewed_csv_path.open(encoding="utf-8", newline="") as reviewed_file:
        refreshed_rows = list(csv.DictReader(reviewed_file))
    assert len(refreshed_rows) == 1
