"""The UnderCover backend's API: the one place that knows its paths and its address."""

import os
from decimal import Decimal
from functools import cache
from typing import Any

import httpx

DEFAULT_URL = "http://localhost:8000"
TIMEOUT = 10

Json = dict[str, Any]


class ApiError(Exception):
    """The backend refused a request. The message is its status and its reason."""

    def __init__(self, response: httpx.Response) -> None:
        self.status = response.status_code
        super().__init__(f"Error {self.status}: {response.text}")


@cache
def http() -> httpx.Client:
    """Return the one client for the backend, made on first use."""
    url = os.getenv("UNDERCOVER_API_URL") or DEFAULT_URL
    return httpx.Client(base_url=url, timeout=TIMEOUT)


def request(method: str, path: str, body: Json | None = None) -> httpx.Response:
    """Call the backend and raise ApiError when it says no."""
    response = http().request(method, path, json=body)
    if response.is_error:
        raise ApiError(response)
    return response


def call(method: str, path: str, body: Json | None = None) -> Any:
    """Call the backend and return its JSON, with amounts as Decimal."""
    return request(method, path, body).json(parse_float=Decimal)


def claims() -> list[Json]:
    return call("GET", "/api/claims")


def waiting_claims() -> list[Json]:
    return [claim for claim in claims() if claim["status"] == "waiting"]


def get_claim(claim_id: str) -> Json:
    return call("GET", f"/api/claims/{claim_id}")


def get_policy(policy_id: str) -> Json:
    return call("GET", f"/api/policies/{policy_id}")


def get_claim_history(customer_id: str) -> Json:
    return call("GET", f"/api/customers/{customer_id}/claim-history")


def list_sections() -> list[Json]:
    return call("GET", "/api/documents")


def read_section(claim_id: str, document: str, number: int) -> Json:
    body = {"document": document, "number": number}
    return call("POST", f"/api/claims/{claim_id}/reads", body)


def start_claim(claim_id: str) -> Json:
    return call("POST", f"/api/claims/{claim_id}/start")


def start_run_claim(run_id: int, claim_id: str) -> Json:
    return call("POST", f"/api/runs/{run_id}/claims", {"claim_id": claim_id})


def record_step(claim_id: str, thread_id: str, kind: str, text: str) -> Json:
    body = {"thread_id": thread_id, "kind": kind, "text": text}
    return call("POST", f"/api/claims/{claim_id}/steps", body)


def record_decision(
    claim_id: str, decision: str, payout: Decimal, reason: str, policy_section: str
) -> Json:
    body = {
        "decision": decision,
        "payout": str(payout),
        "reason": reason,
        "policy_section": policy_section,
    }
    return call("POST", f"/api/claims/{claim_id}/decision", body)


def pay_claim(claim_id: str, amount: Decimal) -> Json:
    return call("POST", f"/api/claims/{claim_id}/payment", {"amount": str(amount)})


def fail_claim(claim_id: str, thread_id: str, reason: str) -> Json:
    body = {"thread_id": thread_id, "reason": reason}
    return call("POST", f"/api/claims/{claim_id}/failure", body)


def start_run(cap: int) -> Json:
    return call("POST", "/api/runs", {"cap": cap})


def get_run(run_id: int) -> Json:
    return call("GET", f"/api/runs/{run_id}")


def write_todos(run_id: int, todos: list[Json]) -> Json:
    return call("PUT", f"/api/runs/{run_id}/todos", {"todos": todos})


def missed_claims(run_id: int) -> Json:
    return call("GET", f"/api/runs/{run_id}/missed")


def finish_run(run_id: int, summary: str) -> Json:
    return call("POST", f"/api/runs/{run_id}/finish", {"summary": summary})


def fail_run(run_id: int, reason: str) -> Json:
    return call("POST", f"/api/runs/{run_id}/failure", {"reason": reason})


def claim_instructions() -> str:
    return request("GET", "/api/instructions/claim").text


def queue_instructions() -> str:
    return request("GET", "/api/instructions/queue").text
