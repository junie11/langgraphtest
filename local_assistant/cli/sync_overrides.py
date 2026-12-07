"""CLI entry point for syncing receipt override exclusions.

Run with: ``python -m local_assistant.cli.sync_overrides``.
"""

from ..receipts.sync_overrides import main


if __name__ == "__main__":
    main()
