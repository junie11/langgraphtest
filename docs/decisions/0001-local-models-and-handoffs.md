# Decision 0001: local models and portable handoffs

Status: accepted direction; automated runtime pending.

The owner requires local inference. Use Ollama role aliases: Qwen3 4B for coordination and Qwen2.5-Coder 7B for coding. Retain Qwen3 8B and Qwen2.5-Coder 3B for comparison, and Llama 3.2 until the existing chatbot is migrated. Scores never authorize model deletion.

AGENTS.md provides shared instructions, docs/ stores design knowledge, and work/tasks/ holds sanitized handoffs. Sensitive checkpoints belong in ignored work/local/. Different development assistants verify Git state and continue from those artifacts. They need not be runtime participants.

Start with sequential inference and bounded tasks. Keep the receipt path intact. A graph with model/tools nodes is the current baseline, not an implemented multiagent SDLC.
