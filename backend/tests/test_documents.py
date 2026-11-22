import pytest
from fastapi.testclient import TestClient

from backend import documents


def read(client: TestClient, document: str, number: int, claim_id: str = "CLM-1001"):
    return client.post(
        f"/api/claims/{claim_id}/reads", json={"document": document, "number": number}
    )


def test_list_sections(client: TestClient) -> None:
    sections = client.get("/api/documents").json()
    wording = [s for s in sections if s["document"] == "policy-wording"]
    manual = [s for s in sections if s["document"] == "claims-manual"]
    assert (len(wording), len(manual)) == (12, 14)
    assert sections[0] == {
        "document": "policy-wording",
        "number": 1,
        "title": "Your plan",
    }
    assert [s["number"] for s in manual] == list(range(1, 15))
    assert all(set(s) == {"document", "number", "title"} for s in sections)


def test_read_a_section_and_list_the_reads_in_order(client: TestClient) -> None:
    assert client.get("/api/claims/CLM-1001/reads").json() == []
    trip_delay = read(client, "policy-wording", 3)
    assert trip_delay.status_code == 200
    assert trip_delay.json()["text"].startswith("## 3. Trip Delay")
    assert "## 4." not in trip_delay.json()["text"]
    meals = read(client, "claims-manual", 10)
    assert "flat $35 per traveler" in meals.json()["text"]
    reads = client.get("/api/claims/CLM-1001/reads").json()
    assert [(r["document"], r["number"], r["title"]) for r in reads] == [
        ("policy-wording", 3, "Trip Delay"),
        ("claims-manual", 10, "Meals without receipts"),
    ]
    assert client.get("/api/claims/CLM-1002/reads").json() == []


def test_the_last_section_of_a_document_is_complete(client: TestClient) -> None:
    text = read(client, "claims-manual", 14).json()["text"]
    assert text.endswith("is treated as not yet made.")


@pytest.mark.parametrize(
    ("document", "number"),
    [
        ("evals", 1),
        ("claims_manual.md", 1),
        ("policy_wording.md", 1),
        ("../data/claims_manual.md", 1),
        ("policy-wording", 99),
        ("claims-manual", 0),
    ],
)
def test_an_unknown_document_or_section_is_not_found(
    client: TestClient, document: str, number: int
) -> None:
    assert read(client, document, number).status_code == 404
    assert client.get("/api/claims/CLM-1001/reads").json() == []


def test_reads_need_a_known_claim(client: TestClient) -> None:
    assert read(client, "policy-wording", 3, "CLM-9999").status_code == 404
    assert client.get("/api/claims/CLM-9999/reads").status_code == 404


def test_only_the_two_documents_can_be_served() -> None:
    assert set(documents.DOCUMENTS) == {"policy-wording", "claims-manual"}
    assert {path.name for path in documents.DOCUMENTS.values()} == {
        "policy_wording.md",
        "claims_manual.md",
    }
