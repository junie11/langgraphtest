#!/usr/bin/env bash

# Source this file to activate langgraphtest's Linux virtual environment:
#   source ./activate.sh

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "Run this script with: source ./activate.sh" >&2
    exit 1
fi

PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
VENV_ACTIVATE="$PROJECT_DIR/.venv/bin/activate"

if [[ ! -f "$VENV_ACTIVATE" ]]; then
    echo "Virtual environment not found: $VENV_ACTIVATE" >&2
    return 1
fi

source "$VENV_ACTIVATE"
echo "Activated langgraphtest virtual environment: $VIRTUAL_ENV"
