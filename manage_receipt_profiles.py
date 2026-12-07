"""Backward-compatible launcher for managing pet receipt profiles.

The implementation moved to ``local_assistant.cli.manage_profiles``; this
thin root shim keeps the documented ``python manage_receipt_profiles.py``
commands working unchanged.
"""

from local_assistant.cli.manage_profiles import main


if __name__ == "__main__":
    main()
