# Product intent

Build a personal local assistant with a conversational coordinator, a coding specialist, and existing receipt tools. LangGraph will automate a bounded software-development loop through local Ollama. Persist task state so work can resume without earlier chat history.

The repository stores sanitized product knowledge, designs, decisions, and handoffs. Sensitive state belongs in ignored local storage. Cloud coding assistants may develop this repository when authorized; they are not runtime dependencies.

## Success criteria
- Qwen3 4B coordinates; Qwen2.5-Coder 7B handles coding initially.
- Role configuration and synthetic evaluations support evidence-based model retention.
- Existing receipt behavior remains separately tested.
- Tools enforce permissions in Python; model output cannot grant access.
- Resume validates repository state and avoids repeating completed side effects.
- No cloud inference, silent fallback, automatic downloads, or private data in shared artifacts.

Initial scope excludes autonomous deployment, unrestricted shell access, simultaneous large-model GPU residency, browsing, automatic commits/pushes, and model deletion.

Inspired by the [AI-native SDLC playbook](https://claude.com/resources/articles/the-ai-native-sdlc-playbook): retain artifacts across planning, design, implementation, verification, release, and maintenance. Artifacts are evidence, not permission to perform subsequent actions.
