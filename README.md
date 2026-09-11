# langgraphtest
Testing langgraph

## Linux/WSL setup

This project expects its Python virtual environment to be named `.venv` and
located in the project root. The `.venv` directory is local-only and should not
be committed to Git.

Create the environment if it does not already exist:

```bash
python3 -m venv .venv
```

Activate it with the included helper script:

```bash
source ./activate.sh
```

# Notes:
- Added in two forms of chatbot creation: stategraph and create_agent function. Create_agent function has chatbot functionality pre-packaged while stategraph is more of a manual method step-by-step. 
- To use with stategraph, Ollama_LLM had to be swapped out with ChatOllama. This allows the bind_tools function to be used with Llama 3.2

