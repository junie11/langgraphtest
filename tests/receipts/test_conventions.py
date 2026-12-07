"""Deterministic tests for configurable receipt conventions."""

from local_assistant.receipts.conventions import (
    DEFAULT_CONVENTIONS,
    claim_folder_name,
    claim_label,
    format_pattern,
    load_conventions,
    next_claim_number,
    pattern_to_regex,
    reviewed_csv_name,
)

def test_conventions_defaults_and_formatting() -> None:
    conventions = load_conventions()
    assert conventions["claim_folder_pattern"] == "Claim_{n}"
    assert claim_folder_name(2, conventions) == "Claim_2"
    assert claim_label(4, conventions) == "claim4"
    assert reviewed_csv_name("pepper", 2026, conventions) == "pepper_2026_claims.csv"
    assert next_claim_number(["Claim_1", "Claim_3"]) == 4
    assert next_claim_number([]) == 1
    assert format_pattern("{pet}_{year}", {"year": 2026}) == "{pet}_2026"


def test_pattern_to_regex_matches_convention_folders() -> None:
    output_pattern = DEFAULT_CONVENTIONS["output_folder_pattern"]
    match = pattern_to_regex(output_pattern).match("Biscuit_2025_Receipt_Review")
    assert match.group("pet") == "Biscuit"
    assert match.group("year") == "2025"
    assert pattern_to_regex(output_pattern).match("Biscuit_Receipt_Review") is None
