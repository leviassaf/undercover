import json
from contextlib import closing

from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage

from agent import queue_agent
from agent.tests.stubs import FailingModel, StubModel, call, claim_script
from backend.db import connect

Todos = tuple[tuple[str, str], ...]
ITEM = "CLM-1001 trip delay"


def todo_call(call_id: str, *items: tuple[str, str]) -> AIMessage:
    return call(
        "write_todos",
        call_id,
        todos=[{"content": c, "status": s} for c, s in items],
    )


def good(claim_id: str, payout: float = 420.0) -> StubModel:
    return StubModel(messages=iter(claim_script(claim_id, payout)))


def bad() -> FailingModel:
    return FailingModel(messages=iter([]))


def record(llm: StubModel) -> list[list[AnyMessage]]:
    """Keep the messages a stub model is sent on each call."""
    seen: list[list[AnyMessage]] = []
    original = llm._generate

    def generate(messages, *args, **kwargs):
        seen.append(list(messages))
        return original(messages, *args, **kwargs)

    llm._generate = generate  # type: ignore[method-assign]
    return seen


def run(
    cap: int, queue: list[AIMessage], claims: list[BaseChatModel]
) -> tuple[str, list[list[AnyMessage]]]:
    """Run the queue agent with scripted models and return its summary and calls."""
    llm = StubModel(messages=iter([*queue, AIMessage(content="Finished.")]))
    seen = record(llm)
    stubs = iter(claims)
    summary = queue_agent.run_queue(cap, llm, lambda: next(stubs))
    return summary, seen


def tool_texts(seen: list[list[AnyMessage]], name: str) -> list[str]:
    """What a queue tool gave back to the queue model, as of its last call."""
    return [str(m.content) for m in seen[-1] if m.type == "tool" and m.name == name]


def get(api: TestClient, path: str):
    with api as client:
        return client.get(path).json()


def statuses(api: TestClient) -> dict[str, str]:
    return {c["claim_id"]: c["status"] for c in get(api, "/api/claims")}


def assert_never_twice() -> None:
    with closing(connect()) as db:
        for table in ("decisions", "payments"):
            sql = f"SELECT COUNT(*) FROM {table} GROUP BY claim_id"  # noqa: S608
            assert all(row[0] == 1 for row in db.execute(sql).fetchall())


def test_the_to_do_list_is_stored_and_ticked_off(api: TestClient) -> None:
    summary, _ = run(
        1,
        [
            call("list_waiting_claims", "l"),
            todo_call("t1", (ITEM, "todo")),
            todo_call("t2", (ITEM, "in_progress")),
            call("work_claim", "w", claim_id="CLM-1001"),
            todo_call("t3", (ITEM, "done")),
            call("check_queue", "c"),
            call("finish_run", "f", summary="CLM-1001 approved $420.00, paid."),
        ],
        [good("CLM-1001")],
    )
    assert summary == "CLM-1001 approved $420.00, paid."
    run_ = get(api, "/api/runs/current")
    assert run_["todos"] == [{"content": ITEM, "status": "done"}]
    assert (run_["status"], run_["cap"]) == ("finished", 1)
    assert statuses(api)["CLM-1001"] == "decided"
    assert_never_twice()


def test_the_queue_agent_sees_the_waiting_claims(api: TestClient) -> None:
    _, seen = run(
        1,
        [
            call("list_waiting_claims", "l"),
            call("work_claim", "w", claim_id="CLM-1001"),
            call("finish_run", "f", summary="One claim."),
        ],
        [good("CLM-1001")],
    )
    listed = json.loads(tool_texts(seen, "list_waiting_claims")[0])
    assert len(listed) == 25
    assert set(listed[0]) == {"claim_id", "claim_type", "summary", "amount_claimed"}


def test_a_cap_of_two_leaves_the_rest_waiting(api: TestClient) -> None:
    _, seen = run(
        2,
        [
            call("work_claim", "w1", claim_id="CLM-1001"),
            call("work_claim", "w2", claim_id="CLM-1002"),
            call("work_claim", "w3", claim_id="CLM-1003"),
            call("check_queue", "c"),
            call("finish_run", "f", summary="Two claims."),
        ],
        [good("CLM-1001"), good("CLM-1002")],
    )
    third = tool_texts(seen, "work_claim")[2]
    assert third.startswith("CLM-1003: not started. Error 409")
    assert json.loads(tool_texts(seen, "check_queue")[0]) == {"claim_ids": []}
    states = statuses(api)
    assert list(states.values()).count("waiting") == 23
    assert states["CLM-1003"] == "waiting"
    assert get(api, "/api/runs/current")["status"] == "finished"
    assert_never_twice()


def test_one_bad_claim_does_not_stop_the_run(api: TestClient) -> None:
    summary, seen = run(
        2,
        [
            call("work_claim", "w1", claim_id="CLM-1001"),
            call("work_claim", "w2", claim_id="CLM-1002"),
        ],
        [bad(), good("CLM-1002")],
    )
    first, second = tool_texts(seen, "work_claim")
    assert first == "CLM-1001: failed on try 1 of 2, back in the queue"
    assert second == "CLM-1002: approved $420.00, paid"
    states = statuses(api)
    assert (states["CLM-1001"], states["CLM-1002"]) == ("waiting", "decided")
    steps = get(api, "/api/claims/CLM-1001/steps")
    assert [s["kind"] for s in steps] == ["error"]
    assert summary == "The queue agent stopped without finishing the run."
    assert get(api, "/api/runs/current")["status"] == "running"


def test_a_failed_claim_goes_back_in_the_queue_and_is_tried_again(
    api: TestClient,
) -> None:
    _, seen = run(
        1,
        [
            call("work_claim", "w1", claim_id="CLM-1001"),
            call("check_queue", "c"),
            call("work_claim", "w2", claim_id="CLM-1001"),
            call("finish_run", "f", summary="CLM-1001 approved on the second try."),
        ],
        [bad(), good("CLM-1001")],
    )
    assert json.loads(tool_texts(seen, "check_queue")[0]) == {"claim_ids": ["CLM-1001"]}
    assert tool_texts(seen, "work_claim")[1] == "CLM-1001: approved $420.00, paid"
    assert statuses(api)["CLM-1001"] == "decided"
    assert get(api, "/api/runs/current")["status"] == "finished"
    assert_never_twice()


def test_a_claim_that_fails_twice_is_left_for_a_handler(api: TestClient) -> None:
    summary, seen = run(
        1,
        [
            call("work_claim", "w1", claim_id="CLM-1001"),
            call("work_claim", "w2", claim_id="CLM-1001"),
            todo_call("t", (ITEM, "left_for_handler")),
            call("check_queue", "c"),
            call("finish_run", "f", summary="CLM-1001 was left for a handler."),
        ],
        [bad(), bad()],
    )
    assert tool_texts(seen, "work_claim")[1] == (
        "CLM-1001: failed twice, left for a handler"
    )
    assert statuses(api)["CLM-1001"] == "left_for_handler"
    assert summary == "CLM-1001 was left for a handler."
    assert get(api, "/api/runs/current")["todos"][0]["status"] == "left_for_handler"
    assert_never_twice()


def test_the_run_cannot_finish_with_a_claim_missed(api: TestClient) -> None:
    _, seen = run(
        1,
        [
            call("finish_run", "f1", summary="Nothing worked."),
            call("work_claim", "w", claim_id="CLM-1001"),
            call("finish_run", "f2", summary="CLM-1001 approved."),
        ],
        [good("CLM-1001")],
    )
    refused, accepted = tool_texts(seen, "finish_run")
    assert refused.startswith("Error 409")
    assert "CLM-1001" in refused
    assert accepted == "The run is finished."
    assert get(api, "/api/runs/current")["summary"] == "CLM-1001 approved."


def test_each_claim_gets_a_fresh_agent(api: TestClient) -> None:
    first, second = good("CLM-1001"), good("CLM-1002")
    first_seen, second_seen = record(first), record(second)
    _, seen = run(
        2,
        [
            call("work_claim", "w1", claim_id="CLM-1001"),
            call("work_claim", "w2", claim_id="CLM-1002"),
            call("finish_run", "f", summary="Two claims."),
        ],
        [first, second],
    )
    for claim_seen in (first_seen, second_seen):
        text = " ".join(str(m.content) for m in claim_seen[-1])
        assert "Work the queue" not in text
        assert "work_claim" not in text
    second_text = " ".join(str(m.content) for m in second_seen[-1])
    assert "CLM-1001" not in second_text
    assert "CLM-1002" in second_text
    reports = tool_texts(seen, "work_claim")
    assert reports == [
        "CLM-1001: approved $420.00, paid",
        "CLM-1002: approved $420.00, paid",
    ]
    queue_text = " ".join(str(m.content) for m in seen[-1])
    assert "get_claim(" not in queue_text
    assert "read_section" not in queue_text


def test_the_queue_agent_cannot_decide_pay_or_sign_off() -> None:
    names = {tool.name for tool in queue_agent.queue_tools(1, bad)}
    assert names == {
        "write_todos",
        "list_waiting_claims",
        "work_claim",
        "check_queue",
        "finish_run",
    }
    assert not names & {"record_decision", "pay_claim", "sign_off_claim"}


def test_a_bad_to_do_list_is_refused_by_the_backend(api: TestClient) -> None:
    run(
        1,
        [
            todo_call("t", (ITEM, "maybe")),
            call("work_claim", "w", claim_id="CLM-1001"),
            call("finish_run", "f", summary="One claim."),
        ],
        [good("CLM-1001")],
    )
    assert get(api, "/api/runs/current")["status"] == "finished"
