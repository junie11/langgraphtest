"""Typed specialist routing over configurable local Ollama roles.

This adds a *separate* local development workflow: it never imports or
modifies the receipt chatbot graph, and it grants no tools. Receipt requests
are routed to a deterministic handoff message that points at the dedicated
receipt assistant, so this module cannot touch receipt data or paths.

Role mapping (roles can share a model):
- assistant  -> coordinator (Qwen3 4B by default)
- coding     -> coder (Qwen2.5-Coder 7B by default)
- receipt    -> no model (dedicated local receipt assistant)
- clarify    -> coordinator (only a question is needed; deterministic text)

Malformed or unclassifiable model output always routes to ``clarify`` and
never expands authorization.
"""

from __future__ import annotations

import inspect
from typing import Annotated, Literal, Protocol, TypedDict

from langchain_core.exceptions import OutputParserException
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field

from .models import (
    IncompleteResultError,
    InferenceError,
    build_chat_model,
    load_role_config,
    num_predict_for,
    validate_role_config,
)

Route = Literal["assistant", "coding", "receipt", "clarify"]
ROUTES: tuple[str, ...] = ("assistant", "coding", "receipt", "clarify")

# Route -> configured role key (None means "no model in this workflow").
SPECIALIST_MODEL_ROLE: dict[str, str | None] = {
    "assistant": "coordinator",
    "coding": "coder",
    "receipt": None,
    "clarify": "coordinator",
}

RECEIPT_HANDOFF_MESSAGE = (
    "Veterinary receipt reviews are handled by the dedicated local receipt "
    "assistant (langgraphBasicChatBot.py). This specialist workflow does not "
    "read, move, or summarize receipt files."
)

CLARIFY_MESSAGE = (
    "I need more detail to route this request. Please tell me whether you want "
    "general conversation, changes to this repository's code or tests, or a "
    "veterinary receipt review."
)

CLASSIFIER_SYSTEM_PROMPT = (
    "You route a user request to exactly one specialist. Choose assistant for "
    "general conversation or questions only; coding for changes to source "
    "code or tests in this repository; receipt for requests to review or "
    "organize veterinary receipt files; clarify when the request is ambiguous "
    "and you must ask a question instead. Return only JSON like "
    '{"route": "assistant"}.'
)

SPECIALIST_SYSTEM_PROMPTS = {
    "assistant": (
        "You are the local assistant specialist. Answer the user directly. You "
        "have no tools: you cannot edit files, read receipts, or run commands."
    ),
    "coding": (
        "You are the coding specialist. The sandboxed execution layer is not "
        "implemented yet, so explain the requested change and the next "
        "implementation step only. You cannot edit files or run commands."
    ),
}

# Explicit response modes for evaluation and future coding experiments.
# ``explanation`` preserves the historical production prompt and behavior.
# ``implementation`` permits the requested code deliverable and must not
# contradict a user prompt that asks for complete file contents.
RESPONSE_MODES = ("explanation", "implementation")
IMPLEMENTATION_SYSTEM_PROMPTS = {
    "coding": (
        "You are the coding specialist. Return the requested implementation as "
        "the complete file contents using the user's required output format. "
        "Do not substitute an explanation for the requested code. You cannot "
        "edit files, run commands, or use tools."
    ),
}


def specialist_system_prompt(route: str, response_mode: str = "explanation") -> str:
    """Return the system prompt for a route and explicit response mode."""
    if response_mode not in RESPONSE_MODES:
        raise ValueError(f"unknown response_mode: {response_mode!r}")
    if response_mode == "implementation" and route in IMPLEMENTATION_SYSTEM_PROMPTS:
        return IMPLEMENTATION_SYSTEM_PROMPTS[route]
    return SPECIALIST_SYSTEM_PROMPTS[route]


class RoutingDecision(BaseModel):
    """Structured specialist selection produced by the classifier."""

    route: Route = Field(
        description="One of assistant, coding, receipt, or clarify."
    )


class SpecialistState(TypedDict):
    """Graph state: conversation plus the classified route."""

    messages: Annotated[list[AnyMessage], add_messages]
    route: Route | None


class Classifier(Protocol):
    """Anything able to produce a typed routing decision."""

    def classify(self, user_text: str, messages: list[AnyMessage]) -> RoutingDecision:
        """Return the route for the latest user request."""


class SpecialistResponder(Protocol):
    """Anything able to produce the specialist's reply message."""

    def respond(self, route: str, messages: list[AnyMessage]) -> AIMessage:
        """Return the reply for the routed specialist."""


class LocalClassifier:
    """Classifier backed by a configured local Ollama role model.

    Malformed or out-of-schema output yields a ``clarify`` decision so the
    graph never guesses a route. Transport failures (timeouts, connection
    errors, unknown errors) raise ``InferenceError`` and never masquerade as a
    successful classification.

    ``last_response_metadata`` and ``last_parse_error`` are observation-only
    attributes for evaluation: they hold the raw response metadata that the
    underlying runtime reports (Ollama durations/token counts). They are never
    persisted by this class; evaluators must not store raw response content.
    """

    def __init__(self, config: dict, *, chat_builder=build_chat_model):
        validate_role_config(config)
        role_name = config["roles"]["coordinator"]
        self.last_response_metadata: dict | None = None
        self.last_parse_error: str | None = None
        chat = chat_builder(
            config,
            role_name,
            num_predict=num_predict_for(config, "classify"),
        )
        self._structured = _structured_classifier(chat)

    def classify(
        self, user_text: str, messages: list[AnyMessage] | None = None
    ) -> RoutingDecision:
        self.last_response_metadata = None
        self.last_parse_error = None
        try:
            result = self._structured.invoke(
                [
                    SystemMessage(content=CLASSIFIER_SYSTEM_PROMPT),
                    HumanMessage(content=user_text),
                ]
            )
        except OutputParserException as error:
            # Invalid or truncated model output: ask the user instead of
            # guessing a route.
            self.last_parse_error = type(error).__name__
            return RoutingDecision(route="clarify")
        except Exception as error:  # noqa: BLE001 - surfaced as InferenceError
            raise InferenceError(
                "Local classification failed (no fallback, no retry): "
                f"{type(error).__name__}"
            ) from error
        raw_message = None
        parse_error = None
        if isinstance(result, dict) and "parsed" in result:
            # include_raw=True observation shape (see _structured_classifier).
            raw_message = result.get("raw")
            parse_error = result.get("parsing_error")
            decision = result.get("parsed")
        else:
            decision = result
        if parse_error is not None:
            self.last_parse_error = type(parse_error).__name__
            return RoutingDecision(route="clarify")
        if raw_message is not None and hasattr(raw_message, "response_metadata"):
            self.last_response_metadata = dict(raw_message.response_metadata or {})
        if not isinstance(decision, RoutingDecision) or decision.route not in ROUTES:
            return RoutingDecision(route="clarify")
        return decision


def _structured_classifier(chat) -> object:
    """Build the classifier's structured-output runnable.

    Prefers ``include_raw=True`` when the runtime supports it: the parsed
    ``RoutingDecision`` behavior is identical, but the caller can *observe*
    the raw response metadata in memory for measurement. The raw message is
    never returned by :meth:`LocalClassifier.classify` and never persisted.
    Test doubles with the older two-argument signature keep working.
    """

    try:
        parameters = inspect.signature(chat.with_structured_output).parameters
    except (TypeError, ValueError):
        parameters = {}
    if "include_raw" in parameters:
        return chat.with_structured_output(RoutingDecision, include_raw=True)
    return chat.with_structured_output(RoutingDecision)


class LocalSpecialistResponder:
    """Specialist replies from configured local role models.

    Uses only messages (no tools). The receipt route never consults a model
    and never receives receipt tools or paths. Output is capped per role;
    responses terminated by the output limit are marked ``truncated`` in
    ``response_metadata``. Transport failures raise ``InferenceError`` and
    never return a partial reply as success.
    """

    def __init__(
        self,
        config: dict,
        *,
        model_builder=build_chat_model,
        response_mode: str = "explanation",
    ):
        validate_role_config(config)
        if response_mode not in RESPONSE_MODES:
            raise ValueError(f"unknown response_mode: {response_mode!r}")
        self._config = config
        self._model_builder = model_builder
        self._response_mode = response_mode
        self._cache: dict[tuple[str, int], object] = {}

    def _model_for(self, route: str):
        role_key = SPECIALIST_MODEL_ROLE[route]
        if role_key is None:
            return None
        model_name = self._config["roles"][role_key]
        limit = num_predict_for(self._config, route)
        key = (model_name, limit)
        if key not in self._cache:
            self._cache[key] = self._model_builder(
                self._config, model_name, num_predict=limit
            )
        return self._cache[key]

    def respond(self, route: str, messages: list[AnyMessage]) -> AIMessage:
        if route not in SPECIALIST_MODEL_ROLE:
            return AIMessage(content=CLARIFY_MESSAGE)
        if route == "receipt":
            return AIMessage(content=RECEIPT_HANDOFF_MESSAGE)
        if route == "clarify":
            return AIMessage(content=CLARIFY_MESSAGE)
        model = self._model_for(route)
        if model is None:
            return AIMessage(content=CLARIFY_MESSAGE)
        conversation = list(messages)
        if not conversation or not isinstance(conversation[-1], HumanMessage):
            return AIMessage(content=CLARIFY_MESSAGE)
        try:
            reply = model.invoke(
                [
                    SystemMessage(
                        content=specialist_system_prompt(route, self._response_mode)
                    ),
                    *conversation[-6:],
                ]
            )
        except Exception as error:  # noqa: BLE001 - surfaced as InferenceError
            raise InferenceError(
                f"Local inference failed for route={route}, "
                f"model={self._config['roles'][SPECIALIST_MODEL_ROLE[route]]} "
                f"(no fallback, no retry): {type(error).__name__}"
            ) from error
        content = reply.content if isinstance(reply, AIMessage) else str(reply.content)
        metadata = dict(getattr(reply, "response_metadata", {}) or {})
        # Ollama reports done_reason="length" when the output limit stopped
        # generation before a natural stop. An incomplete result must never
        # advance the workflow as successful: raise, carrying the partial
        # reply, with no automatic retry.
        if metadata.get("done_reason") == "length":
            partial = AIMessage(
                content=content,
                response_metadata={**metadata, "truncated": True},
            )
            raise IncompleteResultError(
                f"Output for route={route} was truncated by the per-role "
                f"limit ({num_predict_for(self._config, route)} tokens); "
                "result marked incomplete (no retry).",
                partial_reply=partial,
            )
        return AIMessage(content=content, response_metadata=metadata)


def _latest_user_text(messages: list[AnyMessage]) -> str:
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            return str(message.content)
    return ""


def _classify_node(classifier: Classifier):
    def node(state: SpecialistState) -> dict:
        messages = list(state.get("messages") or [])
        user_text = _latest_user_text(messages)
        try:
            decision = classifier.classify(user_text, messages)
        except InferenceError:
            # A failed inference request must not advance state as a success;
            # propagate so the run fails visibly.
            raise
        except Exception:
            decision = RoutingDecision(route="clarify")
        route = (
            decision.route
            if isinstance(decision, RoutingDecision) and decision.route in ROUTES
            else "clarify"
        )
        return {"route": route}

    return node


def _specialist_node(responder: SpecialistResponder, route: str):
    def node(state: SpecialistState) -> dict:
        messages = list(state.get("messages") or [])
        reply = responder.respond(route, messages)
        return {"messages": [reply]}

    return node


def _route_selector(state: SpecialistState) -> str:
    route = state.get("route")
    return route if route in ROUTES else "clarify"


def build_specialist_graph(
    classifier: Classifier,
    responder: SpecialistResponder,
):
    """Compile the specialist routing graph.

    The classifier node sets ``route``; conditional edges dispatch to the
    matching specialist; every specialist ends the run immediately. Unknown
    routes fall back to ``clarify``.
    """

    builder = StateGraph(SpecialistState)
    builder.add_node("classify", _classify_node(classifier))
    for route in ROUTES:
        builder.add_node(f"{route}_specialist", _specialist_node(responder, route))
    builder.add_edge(START, "classify")
    builder.add_conditional_edges(
        "classify",
        _route_selector,
        {route: f"{route}_specialist" for route in ROUTES},
    )
    for route in ROUTES:
        builder.add_edge(f"{route}_specialist", END)
    return builder.compile()


def default_specialist_runtime(config: dict | None = None):
    """Build the runtime (classifier, responder, graph) from role config."""

    if config is None:
        config = load_role_config()
    classifier = LocalClassifier(config)
    responder = LocalSpecialistResponder(config)
    return classifier, responder, build_specialist_graph(classifier, responder)


def main() -> None:
    """Interactive smoke entry point using only local Ollama."""

    _, _, graph = default_specialist_runtime()
    print("Specialist routing (local Ollama). Type quit to exit.")
    conversation: list[AnyMessage] = []
    while True:
        user_input = input("You: ").strip()
        if user_input.lower() in {"quit", "exit", "q"}:
            break
        conversation.append(HumanMessage(content=user_input))
        result = graph.invoke({"messages": conversation})
        conversation = list(result["messages"])
        reply = result["messages"][-1]
        print(f"Assistant ({result.get('route')}): {reply.content}")
