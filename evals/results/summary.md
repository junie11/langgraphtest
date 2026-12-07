# Local synthetic evaluation results

Run: 2026-11-26T18:50:11.804823+00:00

| Model | Passed | Total seconds | Mean seconds/request |
|---|---:|---:|---:|
| qwen3:4b | 3/6 | 40.91 | 6.82 |
| qwen2.5-coder:7b | 4/6 | 41.94 | 6.99 |
| qwen3:8b | 5/6 | 51.70 | 8.62 |
| qwen2.5-coder:3b | 4/6 | 33.47 | 5.58 |
| llama3.2:latest | 2/6 | 34.51 | 5.75 |

Six synthetic label-based cases per model. These are smoke checks, not implementation benchmarks. Latency includes model loading/unloading; thinking was disabled. No private data or generated-code execution. See latest.json for case-level scores and model digests.

Keep the planned Qwen3 4B coordinator and Qwen2.5-Coder 7B coding roles provisional until realistic routing and sandboxed implementation tasks are evaluated. Retain Llama for the existing chatbot. No model deletion is authorized or supported by these small scores alone.

Next evaluation: inspect failed synthetic outputs interactively without retaining raw responses; distinguish wrong labels from formatting errors; add free-response routing, multi-turn clarification, actual tool-call arguments, and sandboxed coding tasks. Compare warm and cold latency separately.
