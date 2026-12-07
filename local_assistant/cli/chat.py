"""CLI entry point for the interactive receipt chatbot.

Run with: ``python -m local_assistant.cli.chat`` or the preserved
``.venv/bin/python langgraphBasicChatBot.py`` shim.
"""

from ..receipts.chatbot import main


if __name__ == "__main__":
    main()
