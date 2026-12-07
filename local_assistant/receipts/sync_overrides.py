"""Create persistent receipt exclusions from a manually reviewed CSV.

Rows removed from the CSV become exclusions in the override JSON. The source
report JSON remains the audit record containing every originally extracted row.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


def _row_identity(record: dict[str, Any]) -> tuple[str, str, str, str]:
    """Build a compatibility key for older CSV files without charge IDs."""

    receipt_path = str(record.get("receipt_path") or record.get("path") or "")
    description = str(record.get("description") or "")
    raw_amount = str(record.get("amount") or "")
    try:
        normalized_amount = f"{Decimal(raw_amount.replace(',', '').replace('$', '').strip()):.2f}"
    except InvalidOperation:
        normalized_amount = raw_amount.strip()

    return (
        Path(receipt_path).name.casefold(),
        re.sub(r"\W+", "", description.casefold()),
        normalized_amount,
        str(record.get("classification") or "").casefold(),
    )


def find_removed_charges(
    report_data: dict[str, Any],
    reviewed_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Return JSON charges that are absent from the reviewed CSV."""

    reviewed_charge_ids = {
        row["charge_id"] for row in reviewed_rows if row.get("charge_id")
    }
    reviewed_legacy_rows = Counter(_row_identity(row) for row in reviewed_rows)
    removed_charges = []

    for receipt in report_data.get("receipts", []):
        for charge in receipt.get("charges", []):
            charge_id = charge.get("charge_id")
            if reviewed_charge_ids:
                charge_is_present = charge_id in reviewed_charge_ids
            else:
                identity = _row_identity(
                    {
                        "receipt_path": receipt.get("path"),
                        **charge,
                    }
                )
                charge_is_present = reviewed_legacy_rows[identity] > 0
                if charge_is_present:
                    reviewed_legacy_rows[identity] -= 1

            if not charge_is_present:
                removed_charges.append(
                    {
                        "charge_id": charge_id,
                        "reason": "Row removed during manual CSV review.",
                        "receipt_path": receipt.get("path"),
                        "description": charge.get("description"),
                        "amount": charge.get("amount"),
                    }
                )

    return removed_charges


def sync_overrides(
    report_json_path: Path,
    reviewed_csv_path: Path,
    overrides_path: Path,
) -> dict[str, Any]:
    """Merge CSV deletions into a persistent override file."""

    with report_json_path.open(encoding="utf-8") as report_file:
        report_data = json.load(report_file)
    with reviewed_csv_path.open(encoding="utf-8-sig", newline="") as csv_file:
        reviewed_rows = list(csv.DictReader(csv_file))

    removed_charges = find_removed_charges(report_data, reviewed_rows)
    existing_data = {"version": 1, "exclusions": []}
    if overrides_path.exists():
        with overrides_path.open(encoding="utf-8") as override_file:
            existing_data = json.load(override_file)

    existing_exclusions_by_id = {
        exclusion["charge_id"]: exclusion
        for exclusion in existing_data.get("exclusions", [])
        if exclusion.get("charge_id")
    }
    exclusions_by_id = {}
    for removed_charge in removed_charges:
        if removed_charge.get("charge_id"):
            existing_exclusion = existing_exclusions_by_id.get(
                removed_charge["charge_id"]
            )
            if existing_exclusion:
                removed_charge["reason"] = existing_exclusion.get(
                    "reason", removed_charge["reason"]
                )
            exclusions_by_id[removed_charge["charge_id"]] = removed_charge

    override_data = {
        "version": 1,
        "description": (
            "Persistent user exclusions derived from the manually reviewed CSV."
        ),
        "exclusions": sorted(
            exclusions_by_id.values(),
            key=lambda exclusion: exclusion["charge_id"],
        ),
        "last_sync": {
            "synced_at_utc": datetime.now(timezone.utc).isoformat(),
            "reviewed_csv_path": str(reviewed_csv_path),
            "reviewed_csv_sha256": hashlib.sha256(
                reviewed_csv_path.read_bytes()
            ).hexdigest(),
            "baseline_report_json": str(report_json_path),
            "reviewed_csv_rows": len(reviewed_rows),
        },
    }
    overrides_path.parent.mkdir(parents=True, exist_ok=True)
    overrides_path.write_text(json.dumps(override_data, indent=2), encoding="utf-8")
    return override_data


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert rows deleted from a receipt CSV into durable exclusions."
    )
    parser.add_argument("--report-json", required=True, type=Path)
    parser.add_argument("--reviewed-csv", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args()

    override_data = sync_overrides(
        arguments.report_json.expanduser().resolve(),
        arguments.reviewed_csv.expanduser().resolve(),
        arguments.output.expanduser().resolve(),
    )
    print(
        f"Saved {len(override_data['exclusions'])} persistent exclusion(s) "
        f"to {arguments.output}."
    )
