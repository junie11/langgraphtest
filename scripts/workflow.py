"""Backward-compatible launcher for workflow validation and status.

The implementation moved to ``local_assistant.cli.workflow``; this thin
scripts shim keeps the documented ``.venv/bin/python scripts/workflow.py
validate|status`` commands working unchanged.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from local_assistant.cli.workflow import main  # noqa: E402


if __name__ == "__main__":
    main()
