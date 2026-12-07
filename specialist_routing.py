"""Backward-compatible launcher for the specialist routing smoke session.

The implementation moved to ``local_assistant.cli.specialist``; this thin
root shim keeps the documented ``.venv/bin/python specialist_routing.py``
command working unchanged.
"""

from local_assistant.cli.specialist import main


if __name__ == "__main__":
    main()
