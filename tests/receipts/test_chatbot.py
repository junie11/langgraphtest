"""Deterministic tests for the interactive receipt chatbot agent and tools.

All receipts are synthetic and all pets are fictional.
"""

from pathlib import Path
import json

from conftest import MIXED_RECEIPT, SYNTHETIC_RECEIPT, make_text_pdf

from local_assistant.receipts.chatbot import (
    agent,
    call_model,
    display_tool_activity,
    receipt_review_arguments,
    requests_receipt_review,
    tools,
)


def synthetic_profiles(monkeypatch, tmp_path) -> None:
    """Point the chatbot at a fictional saved profile instead of the private registry."""
    from local_assistant.receipts import chatbot

    registry = tmp_path / "receipt_profiles.json"
    registry.write_text(json.dumps({"profiles": {"pepper": {
        "pet_name": "Pepper", "aliases": ["Pep"], "default_year": 2026,
        "receipts_folder": "/synthetic/records/2026_Claims",
        "policy_config_path": "/synthetic/policy.example.json",
        "output_folder": "/synthetic/records/Pepper_2026_Receipt_Review",
    }}}), encoding="utf-8")
    monkeypatch.setattr(chatbot, "RECEIPT_PROFILES_PATH", registry)
    lookup = chatbot.find_matching_profile
    monkeypatch.setattr(chatbot, "find_matching_profile", lambda text: lookup(text, registry))


def test_receipt_tool_is_registered_with_langgraph_agent() -> None:
    from langchain.messages import HumanMessage

    from local_assistant.receipts.chatbot import agent, call_model, tools

    assert "review_veterinary_receipts" in {registered.name for registered in tools}
    assert "tools" in agent.get_graph().nodes

    missing = call_model(
        {"messages": [HumanMessage(content="Review my veterinary receipts.")]}
    )["messages"][0]
    assert "[Receipt review setup]" in missing.content
    assert not missing.tool_calls

    ready = call_model(
        {
            "messages": [
                HumanMessage(
                    content=(
                        'Review my veterinary receipts. folder="/tmp/receipts" '
                        'year=2025 pet="Biscuit"'
                    )
                )
            ]
        }
    )["messages"][0]
    assert ready.tool_calls[0]["name"] == "review_veterinary_receipts"
    assert ready.tool_calls[0]["args"]["receipts_folder"] == "/tmp/receipts"
    assert ready.tool_calls[0]["args"]["year"] == 2025


def test_langgraph_executes_receipt_tool_end_to_end(tmp_path: Path) -> None:
    from langchain.messages import ToolMessage

    from local_assistant.receipts.chatbot import agent

    receipts_folder = tmp_path / "receipts"
    reports_folder = tmp_path / "reports"
    receipts_folder.mkdir()
    make_text_pdf(receipts_folder / "visit.pdf", MIXED_RECEIPT)

    result = agent.invoke(
        {
            "messages": [
                (
                    "user",
                    "Review my veterinary receipts for pet insurance. "
                    f'folder="{receipts_folder}" year=2025 pet="Biscuit" '
                    f'output="{reports_folder}"',
                )
            ]
        }
    )

    assert any(isinstance(message, ToolMessage) for message in result["messages"])
    assert "completed locally" in result["messages"][-1].content
    assert (reports_folder / "vet_receipt_review.json").exists()
    assert (reports_folder / "vet_receipt_charges.csv").exists()
    assert (reports_folder / "vet_receipt_summary.md").exists()


def test_natural_prompt_resolves_saved_profile(monkeypatch, tmp_path) -> None:
    from local_assistant.receipts.chatbot import receipt_review_arguments, requests_receipt_review

    synthetic_profiles(monkeypatch, tmp_path)
    prompt = "Hi, can you give me a rundown of Pepper's 2026 receipts?"
    arguments, missing = receipt_review_arguments(prompt)

    assert requests_receipt_review(prompt)
    assert missing == []
    assert arguments["pet_name"] == "Pepper"
    assert arguments["year"] == 2026
    assert arguments["receipts_folder"].endswith("/records/2026_Claims")
    assert arguments["output_folder"].endswith("/Pepper_2026_Receipt_Review")


def test_agent_routes_explicit_profile_addition_to_real_tool_call() -> None:
    from langchain.messages import HumanMessage

    from local_assistant.receipts.chatbot import call_model

    response = call_model(
        {
            "messages": [
                HumanMessage(
                    content=(
                        'Add a pet profile name="Luna" '
                        'folder="C:\\Users\\Example\\Luna Claims" year=2026'
                    )
                )
            ]
        }
    )["messages"][0]

    assert response.tool_calls[0]["name"] == "add_pet_receipt_profile"
    assert response.tool_calls[0]["args"]["pet_name"] == "Luna"


def test_agent_requires_confirmation_before_profile_removal(monkeypatch, tmp_path) -> None:
    from langchain.messages import HumanMessage

    from local_assistant.receipts.chatbot import call_model

    synthetic_profiles(monkeypatch, tmp_path)
    initial_messages = [HumanMessage(content="Remove Pepper's pet profile.")]
    confirmation_request = call_model({"messages": initial_messages})["messages"][0]

    assert "removal confirmation: pepper" in confirmation_request.content
    assert not confirmation_request.tool_calls

    confirmed_messages = [
        *initial_messages,
        confirmation_request,
        HumanMessage(content="Confirm remove."),
    ]
    removal_call = call_model({"messages": confirmed_messages})["messages"][0]

    assert removal_call.tool_calls[0]["name"] == "remove_pet_receipt_profile"
    assert removal_call.tool_calls[0]["args"] == {
        "pet_name_or_alias": "pepper",
        "confirmed": True,
    }


def test_receipt_tool_result_is_presented_as_a_readable_rollup() -> None:
    from langchain.messages import ToolMessage

    from local_assistant.receipts.chatbot import call_model

    payload = {
        "pet_name": "Pepper",
        "requested_year": 2026,
        "amount_rollup": {
            "currency": "USD",
            "confirmed_candidate_total": 202.20,
            "manual_review_candidate_total": 399.62,
            "potentially_non_routine_total": 601.82,
            "uncertain_total": 202.38,
            "overall_candidate_and_uncertain_total": 804.20,
        },
        "reports": {"csv": "/tmp/vet_receipt_charges.csv"},
    }
    tool_result = ToolMessage(
        content=json.dumps(payload),
        tool_call_id="receipt-test",
        name="review_veterinary_receipts",
    )

    response = call_model({"messages": [tool_result]})["messages"][0].content

    assert "Pepper's 2026 receipt roll-up" in response
    assert "$601.82" in response
    assert "$202.38" in response
    assert "$804.20" in response
    assert "Tool summary" not in response


def test_rollup_charges_prompt_routes_to_receipt_review(monkeypatch, tmp_path) -> None:
    from langchain.messages import HumanMessage

    from local_assistant.receipts.chatbot import call_model

    synthetic_profiles(monkeypatch, tmp_path)
    response = call_model(
        {
            "messages": [
                HumanMessage(
                    content=(
                        "Can you do a roll-up of the charges so far for Pepper "
                        "in 2026?"
                    )
                )
            ]
        }
    )["messages"][0]

    assert response.tool_calls[0]["name"] == "review_veterinary_receipts"
    assert response.tool_calls[0]["args"]["pet_name"] == "Pepper"
    assert response.tool_calls[0]["args"]["year"] == 2026
    assert response.tool_calls[0]["args"]["receipts_folder"].endswith("/2026_Claims")


def test_tool_activity_is_quiet_unless_verbose(capsys) -> None:
    from langchain.messages import AIMessage, ToolMessage

    from local_assistant.receipts.chatbot import display_tool_activity

    messages = [
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "review_veterinary_receipts",
                    "args": {"year": 2026},
                    "id": "receipt-display-test",
                    "type": "tool_call",
                }
            ],
        ),
        ToolMessage(
            content='{"amount_rollup": {"potentially_non_routine_total": "1.00"}}',
            tool_call_id="receipt-display-test",
            name="review_veterinary_receipts",
        ),
    ]

    display_tool_activity(messages, verbose=False)
    assert capsys.readouterr().out == ""

    display_tool_activity(messages, verbose=True)
    verbose_output = capsys.readouterr().out
    assert "[Tool call]" in verbose_output
    assert "[Tool result]" in verbose_output


def test_chatbot_previews_and_confirm_moves_organization(tmp_path: Path) -> None:
    from langchain.messages import ToolMessage

    from local_assistant.receipts.chatbot import agent

    receipts_folder = tmp_path / "receipts"
    (receipts_folder / "Claim_1").mkdir(parents=True)
    make_text_pdf(receipts_folder / "Claim_1" / "old.pdf", SYNTHETIC_RECEIPT)
    make_text_pdf(receipts_folder / "new.pdf", SYNTHETIC_RECEIPT)

    preview = agent.invoke(
        {
            "messages": [
                (
                    "user",
                    "Preview how my receipts would be organized "
                    f'folder="{receipts_folder}"',
                )
            ]
        }
    )
    preview_tool = [
        message
        for message in preview["messages"]
        if isinstance(message, ToolMessage)
        and getattr(message, "name", None) == "propose_receipt_organization"
    ]
    assert preview_tool, "preview tool was not called"
    assert "confirm move" in preview["messages"][-1].content
    assert not (receipts_folder / "Claim_2").exists()

    applied = agent.invoke(
        {
            "messages": [
                *preview["messages"],
                ("user", "confirm move"),
            ]
        }
    )
    apply_tool = [
        message
        for message in applied["messages"]
        if isinstance(message, ToolMessage)
        and getattr(message, "name", None) == "apply_receipt_organization"
    ]
    assert apply_tool, "apply tool was not called"
    assert (receipts_folder / "Claim_2" / "new.pdf").exists()


def test_chatbot_files_unclaimed_receipts_end_to_end(tmp_path: Path) -> None:
    from langchain.messages import ToolMessage

    from local_assistant.receipts.chatbot import agent

    receipts_folder = tmp_path / "receipts"
    (receipts_folder / "Claim_1").mkdir(parents=True)
    make_text_pdf(receipts_folder / "Claim_1" / "old.pdf", MIXED_RECEIPT)
    make_text_pdf(receipts_folder / "new.pdf", MIXED_RECEIPT)

    result = agent.invoke(
        {
            "messages": [
                (
                    "user",
                    "I filed the unclaimed receipts "
                    f'folder="{receipts_folder}"',
                )
            ]
        }
    )

    filing_messages = [
        message
        for message in result["messages"]
        if isinstance(message, ToolMessage)
        and getattr(message, "name", None) == "file_unclaimed_receipts"
    ]
    assert filing_messages, "file_unclaimed_receipts tool was not called"
    assert (receipts_folder / "Claim_2" / "new.pdf").exists()
    assert "Claim_2" in result["messages"][-1].content


def test_chatbot_files_unclaimed_receipts_after_setup_follow_up(
    tmp_path: Path,
) -> None:
    from langchain.messages import ToolMessage

    from local_assistant.receipts.chatbot import agent

    receipts_folder = tmp_path / "receipts"
    (receipts_folder / "Claim_1").mkdir(parents=True)
    make_text_pdf(receipts_folder / "Claim_1" / "old.pdf", MIXED_RECEIPT)
    make_text_pdf(receipts_folder / "new.pdf", MIXED_RECEIPT)

    first = agent.invoke(
        {"messages": [("user", "I filed the unclaimed receipts")]}
    )
    assert "[File unclaimed receipts setup]" in first["messages"][-1].content

    second = agent.invoke(
        {
            "messages": [
                *first["messages"],
                ("user", f'folder="{receipts_folder}"'),
            ]
        }
    )

    filing_messages = [
        message
        for message in second["messages"]
        if isinstance(message, ToolMessage)
        and getattr(message, "name", None) == "file_unclaimed_receipts"
    ]
    assert filing_messages, "file_unclaimed_receipts tool was not called"
    assert (receipts_folder / "Claim_2" / "new.pdf").exists()
    assert "Claim_2" in second["messages"][-1].content


def test_chatbot_auto_reviews_after_filing_unclaimed_receipts(
    tmp_path: Path,
) -> None:
    from langchain.messages import ToolMessage

    from local_assistant.receipts.chatbot import agent

    receipts_folder = tmp_path / "receipts"
    reports_folder = tmp_path / "reports"
    (receipts_folder / "Claim_1").mkdir(parents=True)
    make_text_pdf(receipts_folder / "Claim_1" / "old.pdf", MIXED_RECEIPT)
    make_text_pdf(receipts_folder / "new.pdf", MIXED_RECEIPT)

    first = agent.invoke(
        {"messages": [("user", "I filed the unclaimed receipts")]}
    )
    second = agent.invoke(
        {
            "messages": [
                *first["messages"],
                (
                    "user",
                    f'folder="{receipts_folder}" pet="Biscuit" year=2025 '
                    f'output="{reports_folder}"',
                ),
            ]
        }
    )

    review_messages = [
        message
        for message in second["messages"]
        if isinstance(message, ToolMessage)
        and getattr(message, "name", None) == "review_veterinary_receipts"
    ]
    assert review_messages, "receipt review was not triggered automatically"
    assert (reports_folder / "vet_receipt_review.json").exists()
    assert (reports_folder / "vet_receipt_charges.csv").exists()
    final_message = second["messages"][-1].content
    assert "Filed" in final_message
    assert "Biscuit" in final_message
