import threading

import pytest
from fastapi.testclient import TestClient

from backend.tests.test_workflow import decide, pay, sign_off, status_of


def start_run(client: TestClient, cap: int = 3):
    return client.post("/api/runs", json={"cap": cap})


def start(client: TestClient, run_id: int, claim_id: str):
    return client.post(f"/api/runs/{run_id}/claims", json={"claim_id": claim_id})


def fail(client: TestClient, claim_id: str, reason: str = "The model timed out."):
    return client.post(
        f"/api/claims/{claim_id}/failure", json={"thread_id": "t1", "reason": reason}
    )


def missed(client: TestClient, run_id: int) -> list[str]:
    return client.get(f"/api/runs/{run_id}/missed").json()["claim_ids"]


def todos(*items: tuple[str, str]) -> dict:
    return {"todos": [{"content": c, "status": s} for c, s in items]}


def test_there_is_no_current_run_before_the_first(client: TestClient) -> None:
    assert client.get("/api/runs/current").json() is None


def test_start_run(client: TestClient) -> None:
    run = start_run(client, 5).json()
    assert (run["id"], run["cap"], run["status"]) == (1, 5, "running")
    assert run["todos"] == []
    assert run["summary"] is None
    assert client.get("/api/runs/current").json() == run
    assert start_run(client, 0).status_code == 422


def test_write_todos_replaces_the_list(client: TestClient) -> None:
    run_id = start_run(client).json()["id"]
    first = todos(("CLM-1001", "todo"), ("CLM-1002", "todo"), ("CLM-1003", "todo"))
    response = client.put(f"/api/runs/{run_id}/todos", json=first)
    assert [t["content"] for t in response.json()["todos"]] == [
        "CLM-1001",
        "CLM-1002",
        "CLM-1003",
    ]
    client.put(
        f"/api/runs/{run_id}/todos",
        json=todos(("CLM-1002", "in_progress"), ("CLM-1001", "done")),
    )
    current = client.get("/api/runs/current").json()
    assert current["todos"] == [
        {"content": "CLM-1002", "status": "in_progress"},
        {"content": "CLM-1001", "status": "done"},
    ]


def test_write_todos_refuses_a_bad_status_and_an_unknown_run(
    client: TestClient,
) -> None:
    run_id = start_run(client).json()["id"]
    bad = client.put(f"/api/runs/{run_id}/todos", json=todos(("CLM-1001", "maybe")))
    assert bad.status_code == 422
    assert client.put("/api/runs/99/todos", json=todos()).status_code == 404
    assert client.get("/api/runs/99/missed").status_code == 404


def test_the_cap(client: TestClient) -> None:
    run_id = start_run(client, 2).json()["id"]
    assert start(client, run_id, "CLM-1001").json()["status"] == "in_progress"
    assert start(client, run_id, "CLM-1002").status_code == 200
    assert start(client, run_id, "CLM-1003").status_code == 409
    assert status_of(client, "CLM-1003") == "waiting"


def test_simultaneous_starts_cannot_pass_the_cap(client: TestClient) -> None:
    run_id = start_run(client, 2).json()["id"]
    claims = [f"CLM-{1001 + i}" for i in range(6)]
    barrier = threading.Barrier(len(claims), timeout=10)
    codes: dict[str, int] = {}

    def go(claim_id: str) -> None:
        barrier.wait()
        codes[claim_id] = start(client, run_id, claim_id).status_code

    threads = [threading.Thread(target=go, args=(c,)) for c in claims]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(codes.values()) == [200, 200, 409, 409, 409, 409]


def test_a_claim_that_is_not_waiting_cannot_be_started_in_a_run(
    client: TestClient,
) -> None:
    run_id = start_run(client).json()["id"]
    start(client, run_id, "CLM-1001")
    assert start(client, run_id, "CLM-1001").status_code == 409
    assert start(client, run_id, "CLM-9999").status_code == 404
    assert start(client, 99, "CLM-1002").status_code == 404


def test_a_failure_sends_the_claim_back_and_it_is_started_again_for_free(
    client: TestClient,
) -> None:
    run_id = start_run(client, 1).json()["id"]
    start(client, run_id, "CLM-1001")
    response = fail(client, "CLM-1001", "Provider error.")
    assert response.json() == {"claim_id": "CLM-1001", "status": "waiting"}
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert [(s["kind"], s["text"], s["thread_id"]) for s in steps] == [
        ("error", "Provider error.", "t1")
    ]
    assert start(client, run_id, "CLM-1001").status_code == 200
    assert start(client, run_id, "CLM-1002").status_code == 409


def test_a_second_failure_leaves_the_claim_for_a_handler(client: TestClient) -> None:
    run_id = start_run(client).json()["id"]
    start(client, run_id, "CLM-1001")
    fail(client, "CLM-1001")
    start(client, run_id, "CLM-1001")
    assert fail(client, "CLM-1001").json()["status"] == "left_for_handler"
    assert start(client, run_id, "CLM-1001").status_code == 409
    assert client.post("/api/claims/CLM-1001/start").status_code == 409
    claim = client.get("/api/claims/CLM-1001").json()
    assert (claim["status"], claim["decision"], claim["payment"]) == (
        "left_for_handler",
        None,
        None,
    )
    summary = client.get("/api/claims").json()[0]
    assert (summary["status"], summary["decision"], summary["payout"]) == (
        "left_for_handler",
        None,
        None,
    )


@pytest.mark.parametrize("payout", [420.0, 1250.0])
def test_a_failure_never_undoes_a_decision(client: TestClient, payout: float) -> None:
    client.post("/api/claims/CLM-1001/start")
    decide(client, payout)
    before = status_of(client)
    assert fail(client, "CLM-1001").status_code == 409
    assert status_of(client) == before
    assert client.get("/api/claims/CLM-1001/steps").json() == []
    assert client.get("/api/claims/CLM-1001").json()["decision"]["payout"] == payout


def test_a_failure_needs_an_in_progress_claim(client: TestClient) -> None:
    assert fail(client, "CLM-1001").status_code == 409
    assert status_of(client) == "waiting"
    assert fail(client, "CLM-9999").status_code == 404
    bad = client.post("/api/claims/CLM-1001/failure", json={"thread_id": "t"})
    assert bad.status_code == 422


def test_a_retried_claim_is_decided_and_paid_once(client: TestClient) -> None:
    run_id = start_run(client).json()["id"]
    start(client, run_id, "CLM-1001")
    fail(client, "CLM-1001")
    start(client, run_id, "CLM-1001")
    assert decide(client, 420.0).status_code == 200
    assert decide(client, 420.0).status_code == 409
    assert pay(client, 420.0).status_code == 200
    assert pay(client, 420.0).status_code == 409
    assert fail(client, "CLM-1001").status_code == 409


def test_a_sign_off_is_untouched_by_failures(client: TestClient) -> None:
    client.post("/api/claims/CLM-1001/start")
    decide(client, 1250.0)
    fail(client, "CLM-1001")
    assert sign_off(client).json()["status"] == "decided"


def test_missed_claims(client: TestClient) -> None:
    run_id = start_run(client, 3).json()["id"]
    assert missed(client, run_id) == ["CLM-1001", "CLM-1002", "CLM-1003"]
    start(client, run_id, "CLM-1001")
    start(client, run_id, "CLM-1002")
    assert missed(client, run_id) == ["CLM-1003"]
    fail(client, "CLM-1002")
    assert missed(client, run_id) == ["CLM-1002", "CLM-1003"]


def test_finish_run_needs_an_empty_missed_list(client: TestClient) -> None:
    run_id = start_run(client, 1).json()["id"]
    early = client.post(f"/api/runs/{run_id}/finish", json={"summary": "Done."})
    assert early.status_code == 409
    assert "CLM-1001" in early.json()["detail"]
    assert client.get("/api/runs/current").json()["status"] == "running"
    start(client, run_id, "CLM-1001")
    fail(client, "CLM-1001")
    assert (
        client.post(f"/api/runs/{run_id}/finish", json={"summary": "x"}).status_code
        == 409
    )
    start(client, run_id, "CLM-1001")
    decide(client, 420.0)
    done = client.post(f"/api/runs/{run_id}/finish", json={"summary": "One claim."})
    assert done.status_code == 200
    run = done.json()
    assert (run["status"], run["summary"]) == ("finished", "One claim.")
    assert run["finished_at"]
    again = client.post(f"/api/runs/{run_id}/finish", json={"summary": "Again."})
    assert again.status_code == 409
    assert start(client, run_id, "CLM-1002").status_code == 409
    empty = client.post(f"/api/runs/{run_id}/finish", json={"summary": ""})
    assert empty.status_code == 422


def test_finish_run_with_every_claim_left_for_a_handler(client: TestClient) -> None:
    run_id = start_run(client, 1).json()["id"]
    for _ in range(2):
        start(client, run_id, "CLM-1001")
        fail(client, "CLM-1001")
    assert missed(client, run_id) == []
    done = client.post(f"/api/runs/{run_id}/finish", json={"summary": "Left one."})
    assert done.status_code == 200


def test_a_new_run_stops_the_old_one_and_frees_its_claims(client: TestClient) -> None:
    first = start_run(client, 2).json()["id"]
    start(client, first, "CLM-1001")
    second = start_run(client, 2).json()["id"]
    assert second == first + 1
    assert status_of(client, "CLM-1001") == "waiting"
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert [s["kind"] for s in steps] == ["error"]
    assert client.get("/api/runs/current").json()["id"] == second
    assert (
        client.post(f"/api/runs/{first}/finish", json={"summary": "Late."}).status_code
        == 409
    )
    start(client, second, "CLM-1001")
    start_run(client, 2)
    assert status_of(client, "CLM-1001") == "left_for_handler"


def test_a_new_run_leaves_decided_claims_alone(client: TestClient) -> None:
    client.post("/api/claims/CLM-1001/start")
    decide(client, 420.0)
    start_run(client)
    assert status_of(client) == "decided"


def test_get_a_run_by_its_id(client: TestClient) -> None:
    first = start_run(client, 2).json()
    start_run(client, 3)
    assert client.get(f"/api/runs/{first['id']}").json()["status"] == "stopped"
    assert client.get("/api/runs/2").json()["cap"] == 3
    assert client.get("/api/runs/99").status_code == 404


def test_a_run_can_be_failed_once_with_a_reason(client: TestClient) -> None:
    run_id = start_run(client).json()["id"]
    run = client.post(f"/api/runs/{run_id}/failure", json={"reason": "Quota."}).json()
    assert (run["status"], run["summary"]) == ("failed", "Quota.")
    assert run["finished_at"]
    again = client.post(f"/api/runs/{run_id}/failure", json={"reason": "Again."})
    assert again.status_code == 409
    missing = client.post("/api/runs/99/failure", json={"reason": "x"})
    assert missing.status_code == 404
    empty = client.post(f"/api/runs/{run_id}/failure", json={"reason": ""})
    assert empty.status_code == 422
    finish = client.post(f"/api/runs/{run_id}/finish", json={"summary": "Late."})
    assert finish.status_code == 409
