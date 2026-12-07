"""Backward-compatible launcher for the interactive receipt chatbot.

The implementation moved to ``local_assistant.cli.chat``; this thin root shim
keeps the documented ``.venv/bin/python langgraphBasicChatBot.py`` command
working unchanged.
"""

from local_assistant.cli.chat import main


if __name__ == "__main__":
    main()
