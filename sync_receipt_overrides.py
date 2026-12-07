"""Backward-compatible launcher for syncing receipt override exclusions.

The implementation moved to ``local_assistant.cli.sync_overrides``; this thin
root shim keeps the documented ``python sync_receipt_overrides.py`` command
working unchanged.
"""

from local_assistant.cli.sync_overrides import main


if __name__ == "__main__":
    main()
