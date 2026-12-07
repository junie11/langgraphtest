"""Command-line entry point for the synthetic Task Tracker fixture."""

import argparse

import formatting
import service


def build_parser():
    parser = argparse.ArgumentParser(description="List the tracked tasks.")
    return parser


def main(argv=None):
    parser = build_parser()
    parser.parse_args(argv)
    for task in service.list_tasks():
        print(formatting.format_task(task))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
