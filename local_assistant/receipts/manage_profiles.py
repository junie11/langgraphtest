"""Command-line manager for pet receipt profiles."""

from __future__ import annotations

import argparse
from pathlib import Path

from .profiles import (
    DEFAULT_REGISTRY_PATH,
    add_or_update_profile,
    load_profiles,
)


def _required_value(value: str | None, prompt: str) -> str:
    """Use a supplied CLI value or ask interactively."""

    return value if value else input(prompt).strip()


def add_profile(arguments: argparse.Namespace) -> None:
    pet_name = _required_value(arguments.name, "Pet name: ")
    receipts_folder = _required_value(
        arguments.receipts_folder,
        "Receipts folder (Windows or WSL path): ",
    )
    saved_key, profile = add_or_update_profile(
        pet_name,
        receipts_folder,
        default_year=arguments.default_year,
        policy_config_path=arguments.policy,
        output_folder=arguments.output_folder,
        reviewed_csv_path=arguments.reviewed_csv,
        aliases=arguments.alias,
        registry_path=arguments.registry,
    )
    print(f"Saved profile '{saved_key}' for {profile['pet_name']}.")


def list_profiles(arguments: argparse.Namespace) -> None:
    registry = load_profiles(arguments.registry)
    if not registry["profiles"]:
        print("No receipt profiles are configured.")
        return
    for saved_key, profile in sorted(registry["profiles"].items()):
        print(
            f"{saved_key}: pet={profile.get('pet_name')} "
            f"year={profile.get('default_year', 'ask each time')} "
            f"receipts={profile.get('receipts_folder')}"
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage pet receipt profiles.")
    parser.add_argument(
        "--registry",
        type=Path,
        default=DEFAULT_REGISTRY_PATH,
        help="Alternate receipt_profiles.json path.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    add_command = commands.add_parser("add", help="Add or update a pet profile.")
    add_command.add_argument("--name")
    add_command.add_argument("--receipts-folder")
    add_command.add_argument("--default-year", type=int)
    add_command.add_argument("--policy")
    add_command.add_argument("--output-folder")
    add_command.add_argument("--reviewed-csv")
    add_command.add_argument("--alias", action="append", default=[])
    add_command.set_defaults(handler=add_profile)

    list_command = commands.add_parser("list", help="List configured profiles.")
    list_command.set_defaults(handler=list_profiles)
    return parser


def main() -> None:
    arguments = build_parser().parse_args()
    arguments.handler(arguments)
