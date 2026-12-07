# Production-path local model evaluation

Run: 2026-12-02T15:06:53.218318+00:00

Suite: `production-path` | synthetic-only: True | generated code executed: False

| Model | Role | Passed | Cases |
|---|---|---|---|
| qwen3:4b | classifier | 3 | 9 |
| qwen3:4b | assistant | 0 | 6 |
| qwen3:4b | coding | 0 | 12 |
| qwen2.5-coder:7b | classifier | 6 | 9 |
| qwen2.5-coder:7b | assistant | 3 | 6 |
| qwen2.5-coder:7b | coding | 12 | 12 |
| qwen3:8b | classifier | 6 | 9 |
| qwen3:8b | assistant | 3 | 6 |
| qwen3:8b | coding | 12 | 12 |
| qwen2.5-coder:3b | classifier | 3 | 9 |
| qwen2.5-coder:3b | assistant | 3 | 6 |
| qwen2.5-coder:3b | coding | 9 | 12 |
| llama3.2:latest | classifier | 6 | 9 |
| llama3.2:latest | assistant | 0 | 6 |
| llama3.2:latest | coding | 6 | 12 |

Metric definitions are recorded in the JSON report (`metric_definitions`); missing metrics are marked unavailable, never estimated.

Objective automated checks only; human-reviewed rubrics are reported separately. Generated patches are not executed.

Human-review-pending records (objective checks pass/fail recorded; rubric pending): 45
