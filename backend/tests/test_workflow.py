from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from backend.db import connect

CLAIM = "CLM-1001"


def start(client: TestClient, claim_id: str = CLAIM) -> None:
    assert client.post(f"/api/claims/{claim_id}/start").status_code == 200


def decide(
    client: TestClient,
    payout: float,
    decision: str = "approve",
    claim_id: str = CLAIM,
):
    return client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reason": "Covered by the wording.",
            "policy_section": "Section 3, Trip Delay",
        },
    )


def pay(client: TestClient, amount: float, claim_id: str = CLAIM):
    return client.post(f"/api/claims/{claim_id}/payment", json={"amount": amount})


def sign_off(client: TestClient, handler_id: str = "HND-01", claim_id: str = CLAIM):
    return client.post(
        f"/api/claims/{claim_id}/sign-off", json={"handler_id": handler_id}
    )


def status_of(client: TestClient, claim_id: str = CLAIM) -> str:
    return client.get(f"/api/claims/{claim_id}").json()["status"]


def test_start_claim(client: TestClient) -> None:
    response = client.post(f"/api/claims/{CLAIM}/start")
    assert response.json() == {"claim_id": CLAIM, "status": "in_progress"}
    assert client.post(f"/api/claims/{CLAIM}/start").status_code == 200
    assert client.post("/api/claims/CLM-9999/start").status_code == 404


def test_start_refuses_a_decided_claim(client: TestClient) -> None:
    start(client)
    decide(client, 420.0)
    assert client.post(f"/api/claims/{CLAIM}/start").status_code == 409


def test_approval_under_the_limit_is_decided(client: TestClient) -> None:
    start(client)
    assert decide(client, 420.0).json()["status"] == "decided"
    claim = client.get(f"/api/claims/{CLAIM}").json()
    assert claim["decision"]["decision"] == "approve"
    assert claim["decision"]["payout"] == 420.0
    assert claim["decision"]["policy_section"] == "Section 3, Trip Delay"
    summary = client.get("/api/claims").json()[0]
    assert (summary["status"], summary["decision"]) == ("decided", "approve")
    assert summary["payout"] == 420.0


@pytest.mark.parametrize(
    ("payout", "status"),
    [
        (1000.0, "decided"),
        (1000.01, "awaiting_sign_off"),
        (1250.0, "awaiting_sign_off"),
    ],
)
def test_the_limit_boundary(client: TestClient, payout: float, status: str) -> None:
    start(client)
    assert decide(client, payout).json()["status"] == status


def test_a_decline_with_a_payout_is_refused(client: TestClient) -> None:
    start(client)
    assert decide(client, 50.0, "decline").status_code == 409
    assert status_of(client) == "in_progress"


def test_a_decline_and_a_refer_pay_nothing(client: TestClient) -> None:
    start(client)
    start(client, "CLM-1002")
    assert decide(client, 0, "decline").json()["status"] == "decided"
    assert decide(client, 0, "refer", "CLM-1002").json()["status"] == "decided"
    assert pay(client, 0.01).status_code == 409
    assert pay(client, 0.01, "CLM-1002").status_code == 409


def test_a_decision_needs_a_claim_in_progress(client: TestClient) -> None:
    assert decide(client, 420.0).status_code == 409
    assert decide(client, 420.0, claim_id="CLM-9999").status_code == 404


def test_a_bad_decision_is_refused(client: TestClient) -> None:
    start(client)
    assert decide(client, 420.0, "maybe").status_code == 422
    assert decide(client, -1.0).status_code == 422


def test_pay_under_the_limit_once(client: TestClient) -> None:
    start(client)
    decide(client, 420.0)
    assert pay(client, 400.0).status_code == 409
    response = pay(client, 420.0)
    assert response.status_code == 200
    assert response.json()["released_by"] == "agent"
    assert pay(client, 420.0).status_code == 409
    assert client.get(f"/api/claims/{CLAIM}").json()["payment"]["amount"] == 420.0


def test_pay_before_a_decision_is_refused(client: TestClient) -> None:
    start(client)
    assert pay(client, 420.0).status_code == 409
    assert pay(client, 420.0, "CLM-9999").status_code == 404


@pytest.mark.parametrize("amount", [1250.0, 1000.0, 1.0, 0.01])
def test_payment_is_blocked_until_sign_off(client: TestClient, amount: float) -> None:
    start(client)
    decide(client, 1250.0)
    assert pay(client, amount).status_code == 409
    claim = client.get(f"/api/claims/{CLAIM}").json()
    assert claim["status"] == "awaiting_sign_off"
    assert claim["payment"] is None


def test_sign_off_releases_the_payment(client: TestClient) -> None:
    start(client)
    decide(client, 1250.0)
    assert sign_off(client).json()["status"] == "decided"
    claim = client.get(f"/api/claims/{CLAIM}").json()
    assert claim["decision"]["signed_off_by"] == "HND-01"
    assert claim["decision"]["signed_off_at"]
    assert claim["payment"]["amount"] == 1250.0
    assert claim["payment"]["released_by"] == "HND-01"
    assert pay(client, 1250.0).status_code == 409


def test_sign_off_needs_a_known_handler_and_the_right_state(
    client: TestClient,
) -> None:
    start(client)
    assert sign_off(client).status_code == 409
    decide(client, 1250.0)
    assert sign_off(client, "HND-99").status_code == 404
    assert sign_off(client, claim_id="CLM-9999").status_code == 404
    assert status_of(client) == "awaiting_sign_off"
    sign_off(client)
    assert sign_off(client).status_code == 409


def test_sign_off_by_a_handler_without_authority(client: TestClient) -> None:
    start(client)
    decide(client, 1250.0)
    with closing(connect()) as db:
        db.execute(
            "UPDATE handlers SET data = json_set(data, '$.can_approve_over_limit', 0)"
            " WHERE handler_id = 'HND-01'"
        )
        db.commit()
    assert sign_off(client).status_code == 409
    assert status_of(client) == "awaiting_sign_off"


def test_steps_come_back_oldest_first(client: TestClient) -> None:
    assert client.get(f"/api/claims/{CLAIM}/steps").json() == []
    for kind, text in [("tool_call", "get_claim"), ("tool_result", "ok")]:
        response = client.post(
            f"/api/claims/{CLAIM}/steps",
            json={"thread_id": "t1", "kind": kind, "text": text},
        )
        assert response.status_code == 200
    steps = client.get(f"/api/claims/{CLAIM}/steps").json()
    assert [step["text"] for step in steps] == ["get_claim", "ok"]
    assert steps[0]["thread_id"] == "t1"
    assert client.get("/api/claims/CLM-9999/steps").status_code == 404
    bad = client.post(
        f"/api/claims/{CLAIM}/steps", json={"thread_id": "t", "kind": "x", "text": ""}
    )
    assert bad.status_code == 422
    missing = client.post(
        "/api/claims/CLM-9999/steps",
        json={"thread_id": "t", "kind": "message", "text": ""},
    )
    assert missing.status_code == 404


@pytest.mark.parametrize(
    ("amount", "stored"), [(420.0, 42000), (0.1, 10), (1000.01, 100001), (33.335, 3334)]
)
def test_money_is_stored_in_whole_cents(
    client: TestClient, amount: float, stored: int
) -> None:
    start(client)
    assert decide(client, amount).status_code == 200
    with closing(connect()) as db:
        row = db.execute("SELECT payout_cents FROM decisions").fetchone()
    assert row["payout_cents"] == stored


def test_a_payout_survives_the_round_trip_without_drift(client: TestClient) -> None:
    start(client)
    decide(client, 0.1 + 0.2)
    claim = client.get(f"/api/claims/{CLAIM}").json()
    assert claim["decision"]["payout"] == 0.3
    assert pay(client, 0.3).status_code == 200
    assert client.get(f"/api/claims/{CLAIM}").json()["payment"]["amount"] == 0.3
