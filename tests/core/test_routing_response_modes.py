"""Deterministic tests for explicit specialist response modes.

No model inference, network, or filesystem access is used. A recording stub
captures the complete assembled message list for explanation and implementation
modes.
"""

from __future__ import annotations

import hashlib

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from local_assistant.core.routing import (
    IMPLEMENTATION_SYSTEM_PROMPTS,
    RESPONSE_MODES,
    SPECIALIST_SYSTEM_PROMPTS,
    LocalSpecialistResponder,
    specialist_system_prompt,
)


def config() -> dict:
    return {
        "schema_version": 1,
        "provider": "ollama",
        "base_url": "http://127.0.0.1:11434",
        "cloud_fallback": False,
        "execution": {
            "parallel_model_calls": 1,
            "num_ctx": 4096,
            "temperature": 0,
            "keep_alive": 0,
            "num_predict": 256,
            "connect_timeout_seconds": 10,
            "read_timeout_seconds": 300,
            "role_num_predict": {"classify": 64, "assistant": 512, "coding": 1024},
        },
        "roles": {
            "coordinator": "qwen3:4b",
            "coder": "qwen2.5-coder:7b",
            "reviewer": "qwen3:4b",
        },
        "evaluation_models": ["qwen3:4b", "qwen2.5-coder:7b"],
    }


class RecordingChat:
    def __init__(self, sink):
        self.sink = sink

    def invoke(self, messages):
        self.sink.append(list(messages))
        return AIMessage(
            content="stub reply",
            response_metadata={"done_reason": "stop"},
        )


def responder_for(mode, sink):
    return LocalSpecialistResponder(
        config(),
        model_builder=lambda *args, **kwargs: RecordingChat(sink),
        response_mode=mode,
    )


@pytest.mark.parametrize("route", ["assistant", "coding"])
def test_explanation_mode_preserves_historical_prompt(route):
    sink = []
    responder = responder_for("explanation", sink)
    responder.respond(route, [HumanMessage(content="prompt")])
    assert sink
    assert isinstance(sink[0][0], SystemMessage)
    assert sink[0][0].content == SPECIALIST_SYSTEM_PROMPTS[route]


def test_implementation_mode_changes_only_coding_system_prompt():
    sink = []
    responder = responder_for("implementation", sink)
    responder.respond("coding", [HumanMessage(content="return code")])
    system = sink[0][0]
    assert isinstance(system, SystemMessage)
    assert system.content == IMPLEMENTATION_SYSTEM_PROMPTS["coding"]
    assert "complete file contents" in system.content
    assert "explain the requested change" not in system.content
    assert sink[0][1].content == "return code"


def test_implementation_mode_falls_back_for_assistant():
    assert (
        specialist_system_prompt("assistant", "implementation")
        == SPECIALIST_SYSTEM_PROMPTS["assistant"]
    )


def test_unknown_mode_is_rejected():
    with pytest.raises(ValueError):
        responder_for("unknown", [])


def test_complete_message_order_and_hash_are_identical_across_modes():
    prompt = "Implement the feature and output complete files."
    captured = {}
    for mode in RESPONSE_MODES:
        sink = []
        responder = responder_for(mode, sink)
        responder.respond("coding", [HumanMessage(content=prompt)])
        captured[mode] = sink[0]

    for messages in captured.values():
        assert [type(message).__name__ for message in messages] == [
            "SystemMessage",
            "HumanMessage",
        ]
        assert messages[1].content == prompt
    assert (
        hashlib.sha256(captured["explanation"][1].content.encode()).hexdigest()
        == hashlib.sha256(captured["implementation"][1].content.encode()).hexdigest()
    )
    assert captured["explanation"][0].content != captured["implementation"][0].content
