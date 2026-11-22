import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import main
from backend.main import app


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


def call(name: str, call_id: str, **args) -> AIMessage:
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args, "id": call_id}]
    )


def script_for(claim_id: str, payout: float) -> StubModel:
    """A model that reads the claim, decides, pays and signs off with a reply."""
    replies = [
        call("get_claim", "1", claim_id=claim_id),
        call("get_policy", "2", policy_id="POL-2001"),
        call("get_claim_history", "3", customer_id="CUS-3001"),
        call(
            "record_decision",
            "4",
            claim_id=claim_id,
            decision="approve",
            payout=payout,
            reason="The flight was canceled for crew reasons.",
            policy_section="Section 3, Trip Delay",
        ),
        call("pay_claim", "5", claim_id=claim_id, amount=payout),
        AIMessage(content="Approved."),
    ]
    return StubModel(messages=iter(replies))


@pytest.fixture
def api(test_db, monkeypatch) -> TestClient:
    """Point the agent at a backend with a fresh database."""
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))
    return TestClient(app)


@pytest.fixture
def watsonx_settings(monkeypatch) -> dict[str, object]:
    """Replace ChatWatsonx with a fake that records the settings it gets."""
    settings: dict[str, object] = {}
    monkeypatch.setattr(main, "ChatWatsonx", lambda **kwargs: settings.update(kwargs))
    monkeypatch.setenv("WATSONX_URL", "https://eu-de.ml.cloud.ibm.com")
    monkeypatch.setenv("WATSONX_PROJECT_ID", "test-project")
    monkeypatch.setenv("WATSONX_API_KEY", "test-key")
    return settings


def test_run_decides_and_pays_a_claim(api: TestClient) -> None:
    assert (
        main.run("CLM-1001", "thread-1", script_for("CLM-1001", 420.0)) == "Approved."
    )
    with api as client:
        claim = client.get("/api/claims/CLM-1001").json()
        steps = client.get("/api/claims/CLM-1001/steps").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["payout"] == 420.0
    assert claim["payment"]["amount"] == 420.0
    assert [step["kind"] for step in steps] == [
        "tool_call",
        "tool_result",
        "tool_call",
        "tool_result",
        "tool_call",
        "tool_result",
        "tool_call",
        "tool_result",
        "tool_call",
        "tool_result",
        "message",
    ]
    assert {step["thread_id"] for step in steps} == {"thread-1"}
    assert steps[0]["text"] == 'get_claim({"claim_id": "CLM-1001"})'
    assert "Meridian Air" in steps[1]["text"]


def test_the_backend_blocks_the_agent_from_paying_over_the_limit(
    api: TestClient,
) -> None:
    assert main.run("CLM-1001", "thread-1", script_for("CLM-1001", 1250.0))
    with api as client:
        claim = client.get("/api/claims/CLM-1001").json()
        steps = client.get("/api/claims/CLM-1001/steps").json()
    assert claim["status"] == "awaiting_sign_off"
    assert claim["payment"] is None
    assert steps[-2]["text"].startswith("Error 409")


def test_the_prompt_holds_the_instructions_and_no_wording(api: TestClient) -> None:
    llm = script_for("CLM-1001", 420.0)
    seen: list[str] = []
    original = llm._generate

    def generate(messages, *args, **kwargs):
        seen.append(str(messages[0].content))
        return original(messages, *args, **kwargs)

    llm._generate = generate  # type: ignore[method-assign]
    main.run("CLM-1001", "thread-1", llm)
    assert "# Instructions for the UnderCover Agent" in seen[0]
    assert "# UnderCover Travel Insurance: Policy Wording" not in seen[0]


def test_the_agent_has_no_sign_off_tool() -> None:
    assert "sign_off_claim" not in {tool.name for tool in main.TOOLS}
    assert not any("sign" in tool.name for tool in main.TOOLS)


def test_tools_return_the_backend_text(api: TestClient) -> None:
    assert (
        json.loads(main.get_policy.invoke({"policy_id": "POL-2001"}))["plan"]
        == "premium"
    )
    history = json.loads(main.get_claim_history.invoke({"customer_id": "CUS-3001"}))
    assert history["previous_claims"][0]["claim_id"] == "CLM-0412"
    assert main.get_claim.invoke({"claim_id": "CLM-9999"}).startswith("Error 404")


def test_main_works_the_named_claims(api: TestClient, monkeypatch, capsys) -> None:
    ran: list[str] = []

    def fake_run(claim_id: str, thread_id: str) -> str:
        ran.append(claim_id)
        return ""

    monkeypatch.setattr(main, "run", fake_run)
    main.main(["CLM-1001"])
    assert ran == ["CLM-1001"]
    assert capsys.readouterr().out.split() == ["CLM-1001", "waiting", "None", "None"]


def test_main_with_no_claims_works_every_waiting_claim(
    api: TestClient, monkeypatch
) -> None:
    ran: list[str] = []
    monkeypatch.setattr(main, "run", lambda claim_id, _: ran.append(claim_id) or "")
    main.main([])
    assert len(ran) == 25
    assert ran[0] == "CLM-1001"


def test_model_default(watsonx_settings, monkeypatch) -> None:
    monkeypatch.delenv("MODEL_NAME", raising=False)
    main.model()
    assert watsonx_settings["model_id"] == "ibm/granite-4-h-small"
    assert watsonx_settings["project_id"] == "test-project"
    assert watsonx_settings["max_completion_tokens"] == main.WATSONX_MAX_TOKENS


@pytest.mark.parametrize(
    "name",
    ["watsonx/meta-llama/llama-3-3-70b-instruct", "meta-llama/llama-3-3-70b-instruct"],
)
def test_model_name(watsonx_settings, monkeypatch, name) -> None:
    monkeypatch.setenv("MODEL_NAME", name)
    main.model()
    assert watsonx_settings["model_id"] == "meta-llama/llama-3-3-70b-instruct"
