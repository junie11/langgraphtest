"""Command-line entry point for synthetic claim summaries."""

import json

from service import summarize_claims


def main():
    print(json.dumps(summarize_claims(), sort_keys=True))


if __name__ == "__main__":
    main()
