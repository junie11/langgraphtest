"""Backward-compatible launcher for synthetic model evaluation.

The implementation moved to ``local_assistant.cli.evaluate``; this thin
scripts shim keeps the documented ``.venv/bin/python
scripts/evaluate_models.py`` command working unchanged.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from local_assistant.cli.evaluate import main  # noqa: E402


if __name__ == "__main__":
    main()
