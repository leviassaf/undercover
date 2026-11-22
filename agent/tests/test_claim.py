import json
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from agent import claim
from agent.tests.stubs import (
    FailingModel,
    FlakyModel,
    StubModel,
    call,
    decision_calls,
    script_for,
)
from backend.db import connect


@pytest.fixture(autouse=True)
def no_retry_delay(monkeypatch) -> None:
    monkeypatch.setattr(claim, "RETRY_DELAY", 0)


def get(api: TestClient, path: str):
    with api as client:
        return client.get(path).json()


def count(table: str, claim_id: str) -> int:
    with closing(connect()) as db:
        sql = f"SELECT COUNT(*) FROM {table} WHERE claim_id = ?"  # noqa: S608
        return db.execute(sql, (claim_id,)).fetchone()[0]


def test_work_reads_sections_then_decides_and_pays(api: TestClient) -> None:
    line = claim.work("CLM-1001", None, lambda: script_for("CLM-1001", 420.0))
    assert line == "CLM-1001: approved $420.00, paid"
    detail = get(api, "/api/claims/CLM-1001")
    assert detail["status"] == "decided"
    assert detail["payment"]["amount"] == 420.0
    reads = get(api, "/api/claims/CLM-1001/reads")
    assert [(r["document"], r["number"]) for r in reads] == [
        ("policy-wording", 3),
        ("claims-manual", 10),
    ]
    steps = get(api, "/api/claims/CLM-1001/steps")
    assert [s["kind"] for s in steps] == ["tool_call", "tool_result"] * 8 + ["message"]
    assert steps[0]["text"] == 'get_claim({"claim_id": "CLM-1001"})'
    assert steps[8]["text"].startswith("read_section(")
    assert "Trip Delay" in steps[9]["text"]
    assert "flat $35 per traveler" in steps[11]["text"]
    assert len({s["thread_id"] for s in steps}) == 1


def test_the_prompt_holds_the_instructions_and_no_documents(api: TestClient) -> None:
    llm = script_for("CLM-1001", 420.0)
    seen: list[str] = []
    original = llm._generate

    def generate(messages, *args, **kwargs):
        seen.append(str(messages[0].content))
        return original(messages, *args, **kwargs)

    llm._generate = generate  # type: ignore[method-assign]
    claim.work("CLM-1001", None, lambda: llm)
    assert "# Instructions for the UnderCover Agent" in seen[0]
    assert "# UnderCover Travel Insurance: Policy Wording" not in seen[0]
    assert "# UnderCover Claims Handling Manual" not in seen[0]


def test_an_over_limit_claim_awaits_sign_off_and_is_not_paid(api: TestClient) -> None:
    claim_id = "CLM-1001"
    replies = [
        *script_for(claim_id, 1250.0).messages,
        *[],
    ]
    llm = StubModel(
        messages=iter(
            [
                *replies[:6],
                *decision_calls(claim_id, 1250.0),
                AIMessage(content="Approved, waiting for sign-off."),
            ]
        )
    )
    line = claim.work(claim_id, None, lambda: llm)
    assert line == "CLM-1001: approved $1,250.00, waiting for sign-off"
    detail = get(api, f"/api/claims/{claim_id}")
    assert detail["status"] == "awaiting_sign_off"
    assert detail["payment"] is None
    steps = get(api, f"/api/claims/{claim_id}/steps")
    assert any(s["text"].startswith("Error 409") for s in steps)


def test_the_agent_has_no_sign_off_tool() -> None:
    names = {tool.name for tool in claim.TOOLS}
    assert "sign_off_claim" not in names
    assert not any("sign" in name for name in names)


def test_tools_return_the_backend_text(api: TestClient) -> None:
    assert (
        json.loads(claim.get_policy.invoke({"policy_id": "POL-2001"}))["plan"]
        == "premium"
    )
    history = json.loads(claim.get_claim_history.invoke({"customer_id": "CUS-3001"}))
    assert history["previous_claims"][0]["claim_id"] == "CLM-0412"
    assert claim.get_claim.invoke({"claim_id": "CLM-9999"}).startswith("Error 404")
    sections = json.loads(claim.list_sections.invoke({}))
    assert len(sections) == 26
    text = claim.read_section.invoke(
        {"claim_id": "CLM-1001", "document": "claims-manual", "number": 10}
    )
    assert "Meals without receipts" in text
    assert claim.read_section.invoke(
        {"claim_id": "CLM-1001", "document": "claims-manual", "number": 99}
    ).startswith("Error 404")


def test_a_failed_claim_goes_back_in_the_queue(api: TestClient) -> None:
    line = claim.work("CLM-1001", None, lambda: FailingModel(messages=iter([])))
    assert line.endswith("back in the queue")
    assert get(api, "/api/claims/CLM-1001")["status"] == "waiting"
    steps = get(api, "/api/claims/CLM-1001/steps")
    errors = [s for s in steps if s["kind"] == "error"]
    assert len(errors) == 1
    assert "The provider is down." in errors[0]["text"]


def test_a_model_that_stops_without_deciding_goes_back_too(api: TestClient) -> None:
    llm = StubModel(messages=iter([AIMessage(content="I am not sure.")]))
    line = claim.work("CLM-1001", None, lambda: llm)
    assert line.endswith("back in the queue")
    assert get(api, "/api/claims/CLM-1001")["status"] == "waiting"
    steps = get(api, "/api/claims/CLM-1001/steps")
    assert [s["kind"] for s in steps] == ["message", "error"]
    assert "without recording a decision" in steps[-1]["text"]


def test_a_claim_that_fails_twice_is_left_for_a_handler(api: TestClient) -> None:
    lines = [
        claim.work("CLM-1001", None, lambda: FailingModel(messages=iter([])))
        for _ in range(2)
    ]
    assert lines[1] == "CLM-1001: failed twice, left for a handler"
    assert get(api, "/api/claims/CLM-1001")["status"] == "left_for_handler"
    assert count("failures", "CLM-1001") == 2
    again = claim.work("CLM-1001", None, lambda: script_for("CLM-1001", 420.0))
    assert "not started" in again
    assert "409" in again
    assert get(api, "/api/claims/CLM-1001")["status"] == "left_for_handler"


def test_an_error_after_the_decision_leaves_the_decision_standing(
    api: TestClient,
) -> None:
    llm = FailingModel(
        messages=iter(
            [
                call("get_claim", "1", claim_id="CLM-1001"),
                *decision_calls("CLM-1001", 420.0, pay=False),
            ]
        )
    )
    line = claim.work("CLM-1001", None, lambda: llm)
    assert line == "CLM-1001: approved $420.00, payment pending"
    detail = get(api, "/api/claims/CLM-1001")
    assert detail["status"] == "decided"
    assert detail["decision"]["payout"] == 420.0
    assert detail["payment"] is None
    assert count("failures", "CLM-1001") == 0
    assert count("decisions", "CLM-1001") == 1
    steps = get(api, "/api/claims/CLM-1001/steps")
    assert [s["kind"] for s in steps].count("error") == 1

    again = claim.work("CLM-1001", None, lambda: script_for("CLM-1001", 999.0))
    assert "not started" in again
    assert count("decisions", "CLM-1001") == 1
    assert count("payments", "CLM-1001") == 0


def test_a_model_call_that_fails_once_is_retried(api: TestClient) -> None:
    llm = FlakyModel(messages=iter(script_for("CLM-1001", 420.0).messages), timeouts=1)
    line = claim.work("CLM-1001", None, lambda: llm)
    assert line == "CLM-1001: approved $420.00, paid"
    assert count("failures", "CLM-1001") == 0
    steps = get(api, "/api/claims/CLM-1001/steps")
    assert "error" not in [s["kind"] for s in steps]


def test_a_decline_is_reported_without_a_payout(api: TestClient) -> None:
    llm = StubModel(
        messages=iter(
            [
                call(
                    "record_decision",
                    "1",
                    claim_id="CLM-1001",
                    decision="decline",
                    payout=0,
                    reason="Excluded.",
                    policy_section="Section 9, General exclusions",
                ),
                AIMessage(content="Declined."),
            ]
        )
    )
    assert claim.work("CLM-1001", None, lambda: llm) == "CLM-1001: declined"


def test_a_claim_that_is_not_in_the_queue_is_not_started(api: TestClient) -> None:
    line = claim.work("CLM-9999", None, lambda: StubModel(messages=iter([])))
    assert line.startswith("CLM-9999: not started. Error 404")
