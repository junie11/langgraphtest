"""Command-line entry point for the synthetic Task Tracker fixture."""

import argparse

import formatting
import service


def build_parser():
    parser = argparse.ArgumentParser(description="List the tracked tasks.")
    parser.add_argument(
        "--sort",
        choices=["priority"],
        default=None,
        help="Sort tasks by priority (high, medium, low).",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    for task in service.list_tasks(sort=args.sort):
        print(formatting.format_task(task))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
