"""CLI entry point for managing pet receipt profiles.

Run with: ``python -m local_assistant.cli.manage_profiles``.
"""

from ..receipts.manage_profiles import main


if __name__ == "__main__":
    main()
