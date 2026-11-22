import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from fastapi.testclient import TestClient

from backend import db
from backend.main import app

ROOT = Path(__file__).parent.parent.parent
CONTACT_FIELDS = {"address", "phone", "email", "date_of_birth", "name"}


def test_seed_loads_the_data(client: TestClient) -> None:
    claims = client.get("/api/claims").json()
    assert len(claims) == 25
    assert [claim["claim_id"] for claim in claims] == [
        claim["claim_id"] for claim in db.read_json("claims.json")
    ]
    assert {claim["status"] for claim in claims} == {"waiting"}
    assert len(client.get("/api/handlers").json()) == 3


def test_seed_runs_once(client: TestClient) -> None:
    db.init_db()
    assert len(client.get("/api/claims").json()) == 25


def test_list_claims_summary(client: TestClient) -> None:
    first = client.get("/api/claims").json()[0]
    assert first["claim_id"] == "CLM-1001"
    assert first["customer_name"] == "Maya Patel"
    assert first["amount_claimed"] == 420.0
    assert first["decision"] is None
    assert first["payout"] is None


def test_get_claim(client: TestClient) -> None:
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["amount_claimed"] == 420.0
    assert claim["customer_name"] == "Maya Patel"
    assert claim["decision"] is None
    assert claim["payment"] is None
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert "Meridian Air" in claim["story"]


def test_get_claim_not_found(client: TestClient) -> None:
    assert client.get("/api/claims/CLM-9999").status_code == 404


def test_get_policy(client: TestClient) -> None:
    policy = client.get("/api/policies/POL-2001").json()
    assert policy["plan"] == "premium"
    assert policy["trip"]["destination"] == "Rome, Italy"
    assert client.get("/api/policies/POL-9999").status_code == 404


def test_claim_history_has_no_contact_details(client: TestClient) -> None:
    history = client.get("/api/customers/CUS-3001/claim-history").json()
    assert [claim["claim_id"] for claim in history["previous_claims"]] == ["CLM-0412"]
    assert CONTACT_FIELDS.isdisjoint(history)
    assert client.get("/api/customers/CUS-9999/claim-history").status_code == 404


def test_the_two_instruction_files(client: TestClient) -> None:
    claim = client.get("/api/instructions/claim")
    assert claim.text.startswith("# Instructions for the UnderCover Agent")
    queue = client.get("/api/instructions/queue")
    assert queue.text.startswith("# Instructions for the UnderCover Queue Agent")


def test_the_old_paths_are_gone(client: TestClient) -> None:
    assert client.get("/api/instructions").status_code == 404
    assert client.get("/api/policy-wording").status_code == 404


def test_every_operation_follows_the_api_rules() -> None:
    for path, methods in app.openapi()["paths"].items():
        for method, operation in methods.items():
            assert operation.get("operationId"), f"{method} {path}"
            assert operation.get("description"), f"{method} {path}"
            parameters = operation.get("parameters", [])
            assert all(p["required"] for p in parameters), f"{method} {path}"
            body = operation.get("requestBody")
            if body:
                ref = body["content"]["application/json"]["schema"]["$ref"]
                schema = app.openapi()["components"]["schemas"][ref.split("/")[-1]]
                assert set(schema["properties"]) == set(schema["required"]), path


def test_code_never_reads_the_held_back_files() -> None:
    forbidden = re.compile(r"evals|security|knowledge\.json")
    manual = re.compile(r"claims_manual")
    for folder in ("backend", "agent"):
        for source in (ROOT / folder).rglob("*.py"):
            if source.parent.name == "tests":
                continue
            text = source.read_text(encoding="utf-8")
            assert not forbidden.search(text), source
            if source.name != "documents.py":
                assert not manual.search(text), source


def test_a_connection_works_from_another_thread(client: TestClient) -> None:
    """A request's connection is made in one worker thread and used in another."""
    with closing(db.connect()) as conn, ThreadPoolExecutor(max_workers=1) as pool:
        count = pool.submit(
            lambda: conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
        )
        assert count.result() == 25
