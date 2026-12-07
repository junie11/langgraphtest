"""Deterministic tests for typed specialist routing.

No real Ollama inference, no network, and no receipt data is used. The
classifier and specialist models are stubbed, so the tests are exact and
repeatable.
"""

import httpx
import pytest
from langchain_core.exceptions import OutputParserException
from langchain_core.messages import AIMessage, HumanMessage

from local_assistant.core.models import (
    ConfigError,
    IncompleteResultError,
    InferenceError,
    validate_role_config,
)
from local_assistant.core.routing import (
    CLARIFY_MESSAGE,
    RECEIPT_HANDOFF_MESSAGE,
    ROUTES,
    SPECIALIST_MODEL_ROLE,
    LocalClassifier,
    LocalSpecialistResponder,
    RoutingDecision,
    SpecialistState,
    _route_selector,
    build_specialist_graph,
)


@pytest.fixture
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


class StubClassifier:
    def __init__(self, decision):
        self.decision = decision
        self.calls = []

    def classify(self, user_text, messages=None):
        self.calls.append(user_text)
        if isinstance(self.decision, Exception):
            raise self.decision
        return self.decision


class RecordingResponder:
    def __init__(self, reply="A specialist answered."):
        self.reply = reply
        self.calls = []

    def respond(self, route, messages):
        self.calls.append(route)
        return AIMessage(content=f"{self.reply} [{route}]")


@pytest.mark.parametrize("route", ROUTES)
def test_each_route_reaches_its_specialist(route: str) -> None:
    graph = build_specialist_graph(
        StubClassifier(RoutingDecision(route=route)),  # type: ignore[arg-type]
        RecordingResponder(),
    )
    result = graph.invoke({"messages": [HumanMessage(content="hello")]})
    assert result["route"] == route
    assert result["messages"][-1].content.endswith(f"[{route}]")


def test_multi_turn_conversation_keeps_history_and_reroutes() -> None:
    recorder = RecordingResponder()
    graph = build_specialist_graph(
        StubClassifier(RoutingDecision(route="assistant")),
        recorder,
    )
    first = graph.invoke({"messages": [HumanMessage(content="hello")]})
    routing = StubClassifier(RoutingDecision(route="coding"))
    graph = build_specialist_graph(routing, recorder)
    second = graph.invoke({"messages": first["messages"] + [HumanMessage(content="add a test")]})
    assert second["route"] == "coding"
    assert second["messages"][0].content == "hello"
    assert recorder.calls == ["assistant", "coding"]


def test_classifier_exception_requests_clarification() -> None:
    graph = build_specialist_graph(
        StubClassifier(RuntimeError("malformed model output")),
        RecordingResponder(),
    )
    result = graph.invoke({"messages": [HumanMessage(content="please rewrite main.py")]})
    assert result["route"] == "clarify"
    assert result["messages"][-1].content.endswith("[clarify]")


def test_non_typed_classifier_result_requests_clarification() -> None:
    class RawReturningClassifier:
        def classify(self, user_text, messages=None):
            return "coding"  # type: ignore[return-value]

    graph = build_specialist_graph(RawReturningClassifier(), RecordingResponder())
    result = graph.invoke({"messages": [HumanMessage(content="write code")]})
    assert result["route"] == "clarify"


def test_unknown_route_in_state_falls_back_to_clarify() -> None:
    state: SpecialistState = {"messages": [], "route": "deploy"}  # type: ignore[typeddict-item]
    assert _route_selector(state) == "clarify"
    assert _route_selector({"messages": [], "route": "coding"}) == "coding"


def test_ambiguous_request_asks_question_without_editing() -> None:
    recorder = RecordingResponder()
    graph = build_specialist_graph(
        StubClassifier(RoutingDecision(route="clarify")),
        recorder,
    )
    result = graph.invoke({"messages": [HumanMessage(content="fix things")]})
    assert result["route"] == "clarify"
    assert recorder.calls == ["clarify"]
    assert "coding_specialist" not in {n for n in recorder.calls}


def test_graph_contains_no_tool_nodes() -> None:
    graph = build_specialist_graph(
        StubClassifier(RoutingDecision(route="assistant")),
        RecordingResponder(),
    )
    nodes = set(graph.get_graph().nodes) - {"__start__", "__end__"}
    assert nodes == {
        "classify",
        "assistant_specialist",
        "coding_specialist",
        "receipt_specialist",
        "clarify_specialist",
    }


class FakeModel:
    def __init__(self, reply="from stub model", metadata=None, error=None):
        self.reply = reply
        self.metadata = metadata or {}
        self.error = error
        self.calls = []

    def invoke(self, messages):
        self.calls.append(messages)
        if self.error is not None:
            raise self.error
        return AIMessage(content=self.reply, response_metadata=dict(self.metadata))


def test_specialist_role_mapping() -> None:
    assert SPECIALIST_MODEL_ROLE == {
        "assistant": "coordinator",
        "coding": "coder",
        "receipt": None,
        "clarify": "coordinator",
    }


def test_local_responder_uses_configured_role_model(config: dict) -> None:
    built = {}

    def model_builder(cfg, model_name, num_predict=None):
        built[model_name] = FakeModel()
        return built[model_name]

    responder = LocalSpecialistResponder(config, model_builder=model_builder)
    assistant_reply = responder.respond("assistant", [HumanMessage(content="hi")])
    assert assistant_reply.content == "from stub model"
    assert set(built) == {"qwen3:4b"}

    built.clear()
    coding_reply = responder.respond("coding", [HumanMessage(content="refactor")])
    assert coding_reply.content == "from stub model"
    assert set(built) == {"qwen2.5-coder:7b"}


def test_responder_uses_per_role_output_limits(config: dict) -> None:
    built = {}

    def model_builder(cfg, model_name, num_predict=None):
        built[model_name] = num_predict
        return FakeModel()

    responder = LocalSpecialistResponder(config, model_builder=model_builder)
    responder.respond("assistant", [HumanMessage(content="hi")])
    responder.respond("coding", [HumanMessage(content="refactor")])
    assert built == {"qwen3:4b": 512, "qwen2.5-coder:7b": 1024}


def test_classifier_uses_short_classify_limit(config: dict) -> None:
    seen = {}

    def chat_builder(cfg, model_name, num_predict=None):
        seen["num_predict"] = num_predict
        class FakeStructured:
            def invoke(self, messages):
                return RoutingDecision(route="assistant")

        class FakeChat:
            def with_structured_output(self, schema):
                return FakeStructured()

        return FakeChat()

    classifier = LocalClassifier(config, chat_builder=chat_builder)
    classifier.classify("hi", [HumanMessage(content="hi")])
    assert seen["num_predict"] == 64


def test_receipt_route_is_deterministic_and_never_uses_a_model(config: dict) -> None:
    def model_builder(cfg, model_name, num_predict=None):
        raise AssertionError("receipt route must not build a model")

    responder = LocalSpecialistResponder(config, model_builder=model_builder)
    reply = responder.respond("receipt", [HumanMessage(content="review my receipts")])
    assert reply.content == RECEIPT_HANDOFF_MESSAGE
    assert getattr(reply, "tool_calls", None) in (None, [])


def test_clarify_route_asks_question_without_a_model(config: dict) -> None:
    def model_builder(cfg, model_name, num_predict=None):
        raise AssertionError("clarify route must not build a model")

    responder = LocalSpecialistResponder(config, model_builder=model_builder)
    reply = responder.respond("clarify", [HumanMessage(content="do stuff")])
    assert reply.content == CLARIFY_MESSAGE


class FakeStructured:
    def __init__(self, outcome):
        self.outcome = outcome

    def invoke(self, messages):
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


class FakeChat:
    def __init__(self, outcome):
        self.outcome = outcome

    def with_structured_output(self, schema):
        return FakeStructured(self.outcome)


def test_classifier_parse_error_requests_clarification(config: dict) -> None:
    classifier = LocalClassifier(
        config,
        chat_builder=lambda cfg, name, num_predict=None: FakeChat(
            OutputParserException("unparseable model output")
        ),
    )
    decision = classifier.classify("add a test", [HumanMessage(content="add a test")])
    assert decision.route == "clarify"


def test_classifier_transport_error_raises_inference_error(config: dict) -> None:
    classifier = LocalClassifier(
        config,
        chat_builder=lambda cfg, name, num_predict=None: FakeChat(
            httpx.ReadTimeout("no response")
        ),
    )
    with pytest.raises(InferenceError):
        classifier.classify("add a test", [HumanMessage(content="add a test")])


def test_classifier_accepts_each_typed_route(config: dict) -> None:
    for route in ROUTES:
        classifier = LocalClassifier(
            config,
            chat_builder=lambda cfg, name, num_predict=None, route=route: FakeChat(
                RoutingDecision(route=route)
            ),
        )
        decision = classifier.classify("some request", [HumanMessage(content="x")])
        assert decision.route == route


def test_responder_transport_error_raises_inference_error(config: dict) -> None:
    failing = FakeModel(error=httpx.ConnectError("refused"))
    responder = LocalSpecialistResponder(
        config, model_builder=lambda cfg, name, num_predict=None: failing
    )
    with pytest.raises(InferenceError) as excinfo:
        responder.respond("coding", [HumanMessage(content="refactor")])
    message = str(excinfo.value)
    assert "coding" in message
    assert "qwen2.5-coder:7b" in message
    assert "retry" in message
    # No uncontrolled retry: exactly one model invocation.
    assert len(failing.calls) == 1


def test_truncated_response_raises_incomplete_result(config: dict) -> None:
    truncated = FakeModel(metadata={"done_reason": "length", "eval_count": 512})
    responder = LocalSpecialistResponder(
        config, model_builder=lambda cfg, name, num_predict=None: truncated
    )
    with pytest.raises(IncompleteResultError) as excinfo:
        responder.respond("assistant", [HumanMessage(content="hi")])
    error = excinfo.value
    assert error.partial_reply is not None
    assert error.partial_reply.response_metadata.get("truncated") is True
    # No automatic retry: the transport saw exactly one invocation.
    assert len(truncated.calls) == 1


def test_complete_response_is_not_marked_incomplete(config: dict) -> None:
    complete = FakeModel(metadata={"done_reason": "stop", "eval_count": 96})
    responder = LocalSpecialistResponder(
        config, model_builder=lambda cfg, name, num_predict=None: complete
    )
    reply = responder.respond("assistant", [HumanMessage(content="hi")])
    assert reply.response_metadata.get("truncated") is None


def test_graph_propagates_truncated_incomplete_result(config: dict) -> None:
    truncated = FakeModel(metadata={"done_reason": "length", "eval_count": 512})
    responder = LocalSpecialistResponder(
        config, model_builder=lambda cfg, name, num_predict=None: truncated
    )
    graph = build_specialist_graph(
        StubClassifier(RoutingDecision(route="coding")),
        responder,
    )
    with pytest.raises(IncompleteResultError) as excinfo:
        graph.invoke({"messages": [HumanMessage(content="add a unit test")]})
    assert excinfo.value.partial_reply is not None


def test_malformed_classification_cannot_invoke_a_specialist(config: dict) -> None:
    recorder = RecordingResponder()
    classifier = LocalClassifier(
        config,
        chat_builder=lambda cfg, name, num_predict=None: FakeChat(
            OutputParserException("completion truncated or invalid")
        ),
    )
    graph = build_specialist_graph(classifier, recorder)
    result = graph.invoke({"messages": [HumanMessage(content="fix my code")]})
    assert result["route"] == "clarify"
    assert recorder.calls == ["clarify"]


def test_graph_propagates_inference_failure() -> None:
    class FailingClassifier:
        def classify(self, user_text, messages=None):
            raise InferenceError("local classification failed")

    graph = build_specialist_graph(FailingClassifier(), RecordingResponder())
    with pytest.raises(InferenceError):
        graph.invoke({"messages": [HumanMessage(content="please rewrite")]})


def test_responder_rejects_unknown_route_with_clarify(config: dict) -> None:
    responder = LocalSpecialistResponder(
        config, model_builder=lambda cfg, name, num_predict=None: FakeModel()
    )
    reply = responder.respond("deploy", [HumanMessage(content="go")])  # type: ignore[arg-type]
    assert reply.content == CLARIFY_MESSAGE


def test_responder_without_human_turn_asks_clarify(config: dict) -> None:
    responder = LocalSpecialistResponder(
        config, model_builder=lambda cfg, name, num_predict=None: FakeModel()
    )
    reply = responder.respond("assistant", [AIMessage(content="no user turn yet")])
    assert reply.content == CLARIFY_MESSAGE


def test_runtime_rejects_hosted_configuration(config: dict) -> None:
    config["base_url"] = "https://api.openai.com"
    with pytest.raises(ConfigError):
        validate_role_config(config)
