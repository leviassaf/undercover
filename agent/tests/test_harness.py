import logging
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from agent import api, harness, tools
from agent.api import ApiError
from agent.tests.stubs import (
    FailingModel,
    FlakyModel,
    StubModel,
    call,
    decision_call,
    script_for,
)
from backend.db import connect


def get(backend: TestClient, path: str):
    return backend.get(path).json()


def count(table: str, claim_id: str) -> int:
    with closing(connect()) as db:
        sql = f"SELECT COUNT(*) FROM {table} WHERE claim_id = ?"  # noqa: S608
        return db.execute(sql, (claim_id,)).fetchone()[0]


def work(claim_id: str, llm) -> str:
    return harness.work_claim(claim_id, None, lambda: llm)


def test_work_reads_sections_decides_and_the_harness_pays(backend) -> None:
    line = work("CLM-1001", script_for("CLM-1001", 420.0))
    assert line == "CLM-1001: approved $420.00, paid"
    detail = get(backend, "/api/claims/CLM-1001")
    assert detail["status"] == "decided"
    assert detail["payment"]["amount"] == 420.0
    assert detail["payment"]["released_by"] == "agent"
    reads = get(backend, "/api/claims/CLM-1001/reads")
    assert [(r["document"], r["number"]) for r in reads] == [
        ("policy-wording", 3),
        ("claims-manual", 10),
    ]
    steps = get(backend, "/api/claims/CLM-1001/steps")
    assert [s["kind"] for s in steps] == ["tool_call", "tool_result"] * 7 + ["message"]
    assert steps[0]["text"] == "get_claim({})"
    assert steps[8]["text"].startswith("read_section(")
    assert "Trip Delay" in steps[9]["text"]
    assert len({s["thread_id"] for s in steps}) == 1


def test_an_approval_is_paid_without_the_model_calling_a_pay_tool(backend) -> None:
    names = {tool.name for tool in tools.CLAIM_TOOLS + tools.QUEUE_TOOLS}
    assert "pay_claim" not in names
    llm = StubModel(messages=iter([decision_call("CLM-1001", 420.0), AIMessage("Ok.")]))
    assert work("CLM-1001", llm) == "CLM-1001: approved $420.00, paid"
    assert count("payments", "CLM-1001") == 1


def test_the_harness_pays_the_recorded_payout_not_a_figure_from_the_model(
    backend,
) -> None:
    llm = StubModel(
        messages=iter([decision_call("CLM-1001", 419.995), AIMessage("Ok.")])
    )
    work("CLM-1001", llm)
    assert get(backend, "/api/claims/CLM-1001")["payment"]["amount"] == 420.0


def test_the_prompt_holds_the_instructions_and_no_documents(backend) -> None:
    llm = script_for("CLM-1001", 420.0)
    seen: list[str] = []
    original = llm._generate

    def generate(messages, *args, **kwargs):
        seen.append(str(messages[0].content))
        return original(messages, *args, **kwargs)

    llm._generate = generate  # type: ignore[method-assign]
    work("CLM-1001", llm)
    assert "# Instructions for the UnderCover Agent" in seen[0]
    assert "# UnderCover Travel Insurance: Policy Wording" not in seen[0]
    assert "# UnderCover Claims Handling Manual" not in seen[0]


def test_an_over_limit_claim_awaits_sign_off_and_is_not_paid(backend) -> None:
    line = work("CLM-1001", script_for("CLM-1001", 1250.0))
    assert line == "CLM-1001: approved $1,250.00, waiting for sign-off"
    detail = get(backend, "/api/claims/CLM-1001")
    assert detail["status"] == "awaiting_sign_off"
    assert detail["payment"] is None


def test_the_agents_have_no_pay_or_sign_off_tool() -> None:
    names = {tool.name for tool in tools.CLAIM_TOOLS + tools.QUEUE_TOOLS}
    assert not any("sign" in name or "pay" in name for name in names)


def test_a_tool_cannot_touch_another_claim(backend) -> None:
    other = "CLM-1002"
    llm = StubModel(
        messages=iter(
            [
                call("get_claim", "1", claim_id=other),
                call("get_policy", "2", policy_id="POL-2002"),
                call("get_claim_history", "3", customer_id="CUS-3002"),
                call(
                    "read_section",
                    "4",
                    claim_id=other,
                    document="claims-manual",
                    number=1,
                ),
                call(
                    "record_decision",
                    "5",
                    claim_id=other,
                    decision="approve",
                    payout=100,
                    reason="Injected.",
                    policy_section="Section 1",
                ),
                AIMessage("Done."),
            ]
        )
    )
    work("CLM-1001", llm)
    assert get(backend, "/api/claims/CLM-1001")["decision"]["payout"] == 100.0
    assert get(backend, f"/api/claims/{other}")["status"] == "waiting"
    assert get(backend, f"/api/claims/{other}")["decision"] is None
    assert get(backend, f"/api/claims/{other}/reads") == []
    assert get(backend, f"/api/claims/{other}/steps") == []
    assert count("reads", "CLM-1001") == 1


@pytest.mark.parametrize("tool", tools.CLAIM_TOOLS)
def test_no_claim_tool_takes_an_id_from_the_model(tool) -> None:
    assert not {"claim_id", "policy_id", "customer_id"} & set(tool.args)


def test_a_tool_looks_up_the_policy_and_customer_from_its_claim(backend) -> None:
    llm = StubModel(
        messages=iter(
            [
                call("get_claim", "1"),
                call("get_policy", "2"),
                call("get_claim_history", "3"),
                AIMessage("Done."),
            ]
        )
    )
    work("CLM-1001", llm)
    results = [
        s["text"]
        for s in get(backend, "/api/claims/CLM-1001/steps")
        if s["kind"] == "tool_result"
    ]
    assert '"claim_id":"CLM-1001"' in results[0]
    assert '"policy_id":"POL-2001"' in results[1]
    assert '"customer_id":"CUS-3001"' in results[2]


def test_an_api_error_reaches_the_model_as_text_and_plain_code_as_an_exception(
    backend,
) -> None:
    llm = StubModel(
        messages=iter(
            [
                call("read_section", "1", document="claims-manual", number=99),
                decision_call("CLM-1001", 420.0),
                AIMessage("Ok."),
            ]
        )
    )
    work("CLM-1001", llm)
    steps = get(backend, "/api/claims/CLM-1001/steps")
    assert steps[1]["kind"] == "tool_result"
    assert steps[1]["text"].startswith("Error 404")
    assert get(backend, "/api/claims/CLM-1001")["decision"] is not None
    with pytest.raises(ApiError, match="Error 404") as raised:
        api.get_claim("CLM-9999")
    assert raised.value.status == 404


def test_a_refused_second_decision_is_text_for_the_model(backend) -> None:
    llm = StubModel(
        messages=iter(
            [decision_call("CLM-1001", 420.0), decision_call("CLM-1001", 999.0)]
        )
    )
    work("CLM-1001", llm)
    steps = get(backend, "/api/claims/CLM-1001/steps")
    assert any(s["text"].startswith("Error 409") for s in steps)
    assert count("decisions", "CLM-1001") == 1
    assert get(backend, "/api/claims/CLM-1001")["decision"]["payout"] == 420.0


def test_a_failed_claim_goes_back_in_the_queue(backend) -> None:
    line = work("CLM-1001", FailingModel(messages=iter([])))
    assert line == "CLM-1001: failed, back in the queue"
    assert get(backend, "/api/claims/CLM-1001")["status"] == "waiting"
    errors = [
        s for s in get(backend, "/api/claims/CLM-1001/steps") if s["kind"] == "error"
    ]
    assert len(errors) == 1
    assert "The provider is down." in errors[0]["text"]


def test_a_failure_is_logged_with_its_traceback(backend, caplog) -> None:
    with caplog.at_level(logging.ERROR):
        work("CLM-1001", FailingModel(messages=iter([])))
    assert any(r.exc_info for r in caplog.records)


def test_a_model_that_stops_without_deciding_goes_back_too(backend) -> None:
    line = work("CLM-1001", StubModel(messages=iter([AIMessage("I am not sure.")])))
    assert line.endswith("back in the queue")
    steps = get(backend, "/api/claims/CLM-1001/steps")
    assert [s["kind"] for s in steps] == ["message", "error"]
    assert "without recording a decision" in steps[-1]["text"]


def test_a_claim_that_fails_twice_is_left_for_a_handler(backend) -> None:
    lines = [work("CLM-1001", FailingModel(messages=iter([]))) for _ in range(2)]
    assert lines[1] == "CLM-1001: failed, left for a handler"
    assert get(backend, "/api/claims/CLM-1001")["status"] == "left_for_handler"
    assert count("failures", "CLM-1001") == 2
    again = work("CLM-1001", script_for("CLM-1001", 420.0))
    assert "not started" in again
    assert "409" in again


def test_an_error_after_the_decision_leaves_the_decision_standing(backend) -> None:
    llm = FailingModel(messages=iter([decision_call("CLM-1001", 420.0)]))
    assert work("CLM-1001", llm) == "CLM-1001: approved $420.00, paid"
    detail = get(backend, "/api/claims/CLM-1001")
    assert detail["status"] == "decided"
    assert count("failures", "CLM-1001") == 0
    assert count("decisions", "CLM-1001") == 1
    steps = get(backend, "/api/claims/CLM-1001/steps")
    assert [s["kind"] for s in steps].count("error") == 1
    assert "not started" in work("CLM-1001", script_for("CLM-1001", 999.0))
    assert count("decisions", "CLM-1001") == 1
    assert count("payments", "CLM-1001") == 1


def test_a_model_call_that_fails_once_is_retried(backend) -> None:
    llm = FlakyModel(messages=iter(script_for("CLM-1001", 420.0).messages), timeouts=1)
    assert work("CLM-1001", llm) == "CLM-1001: approved $420.00, paid"
    assert count("failures", "CLM-1001") == 0
    steps = get(backend, "/api/claims/CLM-1001/steps")
    assert "error" not in [s["kind"] for s in steps]


def test_a_decline_is_reported_without_a_payout(backend) -> None:
    llm = StubModel(
        messages=iter(
            [
                call(
                    "record_decision",
                    "1",
                    decision="decline",
                    payout=0,
                    reason="Excluded.",
                    policy_section="Section 9, General exclusions",
                ),
                AIMessage("Declined."),
            ]
        )
    )
    assert work("CLM-1001", llm) == "CLM-1001: declined"
    assert count("payments", "CLM-1001") == 0


def test_a_claim_that_is_not_in_the_queue_is_not_started(backend) -> None:
    line = work("CLM-9999", StubModel(messages=iter([])))
    assert line.startswith("CLM-9999: not started. Error 404")


def test_a_step_is_cut_to_the_size_the_dashboard_shows(backend) -> None:
    backend.post("/api/claims/CLM-1001/start")
    harness.record_step("CLM-1001", "t", "message", "x" * 5000)
    steps = get(backend, "/api/claims/CLM-1001/steps")
    assert len(steps[0]["text"]) == harness.MAX_STEP_TEXT
