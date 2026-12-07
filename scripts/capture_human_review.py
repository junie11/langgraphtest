"""Backward-compatible launcher for the synthetic human-review capture.

The implementation lives in ``local_assistant.cli.capture_human_review``; this
thin scripts shim mirrors the other evaluation entry points.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from local_assistant.cli.capture_human_review import main  # noqa: E402


if __name__ == "__main__":
    main()
