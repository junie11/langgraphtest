"""Backward-compatible launcher for production-path model evaluation.

The implementation lives in ``local_assistant.cli.evaluate_production``; this
thin scripts shim keeps the command symmetrical with ``evaluate_models.py``.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from local_assistant.cli.evaluate_production import main  # noqa: E402


if __name__ == "__main__":
    main()
