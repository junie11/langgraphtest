"""CLI entry point for the specialist routing smoke session.

Run with: ``python -m local_assistant.cli.specialist`` or the preserved
``.venv/bin/python specialist_routing.py`` shim.
"""

from ..core.routing import main


if __name__ == "__main__":
    main()
