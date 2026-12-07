"""Shared synthetic fixtures for receipt tests.

Every receipt is synthetic and every pet is fictional. No private veterinary
record is ever read, imported, or referenced here.

Also hosts the in-process loopback fake Ollama used by the evaluation tests
(SERVES ONLY SYNTHETIC RESPONSES; no real Ollama, network, or model is used).
The handler records request bodies so tests can assert exactly what the
production runtime sends and how many requests were made.
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pymupdf as fitz
import pytest

SYNTHETIC_RECEIPT = """Happy Paws Animal Hospital
Service Date: January 15, 2025
Patient: Biscuit
Annual Wellness Exam $55.00
X-Ray - injured leg $120.00
Total $175.00
"""

MIXED_RECEIPT = """Happy Paws Animal Hospital
Service Date: January 15, 2025
Patient: Biscuit
Annual Wellness Exam $55.00
X-Ray - injured leg $120.00
Total $175.00
Visa Payment $175.00
"""


def make_text_pdf(path: Path, text: str) -> None:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), text, fontsize=10)
    document.save(path)
    document.close()


def make_registry(search_roots: list[Path], profiles: dict | None = None) -> Path:
    registry_path = search_roots[0].parent / "profiles.json"
    registry_path.write_text(
        json.dumps(
            {
                "version": 1,
                "search_roots": [str(root) for root in search_roots],
                "profiles": profiles or {},
            }
        ),
        encoding="utf-8",
    )
    return registry_path


FULL_METRICS = {
    "total_duration": 5_000_000_000,
    "load_duration": 2_000_000_000,
    "prompt_eval_count": 51,
    "prompt_eval_duration": 900_000_000,
    "eval_count": 42,
    "eval_duration": 1_200_000_000,
}


class FakeOllamaState:
    """Mutable per-test state: tags, show flags, chat behavior, records."""

    def __init__(self) -> None:
        self.models = [
            {
                "name": "qwen3:4b",
                "digest": "d123",
                "size": 2497293931,
                "details": {
                    "parameter_size": "4.0B",
                    "quantization_level": "Q4_K_M",
                    "context_length": 262144,
                },
            },
            {
                "name": "qwen2.5-coder:7b",
                "digest": "d456",
                "size": 4683087561,
                "details": {
                    "parameter_size": "7.6B",
                    "quantization_level": "Q4_K_M",
                    "context_length": 32768,
                },
            },
        ]
        self.show_remote = False
        self.content = '{"route": "coding"}'
        self.done_reason = "stop"
        self.stall_chat = False
        self.chat_delay_seconds = 0.0
        self.ps_models: list[dict] = []
        self.ps_404 = False
        self.metric_overrides: dict = {}
        self.requests: list[tuple[str, dict]] = []
        self.chat_requests = 0

    def add_model(self, name: str, digest: str, parameter_size: str = "3.1B") -> None:
        self.models.append(
            {
                "name": name,
                "digest": digest,
                "size": 1000,
                "details": {
                    "parameter_size": parameter_size,
                    "quantization_level": "Q4_K_M",
                    "context_length": 32768,
                },
            }
        )


def make_fake_ollama():
    state = FakeOllamaState()

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _json(self, code: int, payload: dict) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/api/tags":
                self._json(200, {"models": state.models})
            elif self.path == "/api/ps":
                self._json(404 if state.ps_404 else 200, {"models": state.ps_models})
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length)) if length else {}
            state.requests.append((self.path, body))
            if self.path == "/api/chat":
                state.chat_requests += 1
                if state.stall_chat:
                    time.sleep(10)
                    self._json(500, {"error": "stalled"})
                    return
                if state.chat_delay_seconds:
                    time.sleep(state.chat_delay_seconds)
                payload = {
                    "model": "qwen3:4b",
                    "created_at": "2026-12-01T00:00:00Z",
                    "done": True,
                    "done_reason": state.done_reason,
                    **FULL_METRICS,
                    "message": {"role": "assistant", "content": state.content},
                }
                for key, value in state.metric_overrides.items():
                    if value is None:
                        payload.pop(key, None)
                    else:
                        payload[key] = value
                self._json(200, payload)
            elif self.path == "/api/show":
                if state.show_remote:
                    self._json(
                        200,
                        {
                            "model": body.get("model", ""),
                            "remote_model": "remote-name",
                            "remote_host": "remote.example.com",
                        },
                    )
                else:
                    self._json(
                        200,
                        {
                            "model": body.get("model", ""),
                            "details": {"size": 1000},
                            "capabilities": ["completion", "tools"],
                        },
                    )
            else:
                self._json(404, {"error": "not found"})

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return state, server, f"http://127.0.0.1:{server.server_address[1]}"


@pytest.fixture
def fake_ollama():
    state, server, endpoint = make_fake_ollama()
    yield state, endpoint
    server.shutdown()
    server.server_close()
