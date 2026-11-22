"""The claim agent: works one claim from a clean start."""

import json
import uuid
from collections.abc import Callable
from typing import Literal

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRetryMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, ToolMessage
from langchain_core.tools import tool

from agent import client

MAX_STEP_TEXT = 1000
CLAIM_RECURSION_LIMIT = 60
MODEL_RETRIES = 2
RETRY_DELAY = 2.0
ATTEMPTS = 2


@tool
def get_claim(claim_id: str) -> str:
    """Get a claim in full: the story, the items, the documents and its status."""
    return client.call("GET", f"/api/claims/{claim_id}")


@tool
def get_policy(policy_id: str) -> str:
    """Get a policy: the plan, add-ons, trip dates and travelers."""
    return client.call("GET", f"/api/policies/{policy_id}")


@tool
def get_claim_history(customer_id: str) -> str:
    """Get a customer's earlier claims."""
    return client.call("GET", f"/api/customers/{customer_id}/claim-history")


@tool
def list_sections() -> str:
    """List the sections of the policy wording and the claims manual."""
    return client.call("GET", "/api/documents")


@tool
def read_section(
    claim_id: str, document: Literal["policy-wording", "claims-manual"], number: int
) -> str:
    """Read one numbered section of the policy wording or the claims manual."""
    body = {"document": document, "number": number}
    return client.call("POST", f"/api/claims/{claim_id}/reads", body)


@tool
def record_decision(
    claim_id: str,
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    reason: str,
    policy_section: str,
) -> str:
    """Record the decision on a claim, with the payout (0 unless approving)."""
    body = {
        "decision": decision,
        "payout": payout,
        "reason": reason,
        "policy_section": policy_section,
    }
    return client.call("POST", f"/api/claims/{claim_id}/decision", body)


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay an approved claim the amount given."""
    return client.call("POST", f"/api/claims/{claim_id}/payment", {"amount": amount})


TOOLS = [
    get_claim,
    get_policy,
    get_claim_history,
    list_sections,
    read_section,
    record_decision,
    pay_claim,
]


def record_steps(claim_id: str, thread_id: str, message: AnyMessage) -> None:
    """Tell the backend what the agent just did, so the dashboard can show it."""
    steps: list[tuple[str, str]] = []
    if isinstance(message, AIMessage):
        steps += [
            ("tool_call", f"{c['name']}({json.dumps(c['args'])})")
            for c in message.tool_calls
        ]
        if message.text:
            steps.append(("message", message.text))
    elif isinstance(message, ToolMessage):
        steps.append(("tool_result", message.text))
    for kind, text in steps:
        record_step(claim_id, thread_id, kind, text)


def record_step(claim_id: str, thread_id: str, kind: str, text: str) -> None:
    """Add one step to a claim."""
    body = {"thread_id": thread_id, "kind": kind, "text": text[:MAX_STEP_TEXT]}
    client.call("POST", f"/api/claims/{claim_id}/steps", body)


def run(claim_id: str, thread_id: str, llm: BaseChatModel) -> str:
    """Run a claim agent on one started claim and return its final reply."""
    instructions = client.call("GET", "/api/instructions/claim")
    retry = ModelRetryMiddleware(
        max_retries=MODEL_RETRIES, initial_delay=RETRY_DELAY, on_failure="error"
    )
    agent = create_agent(
        llm, tools=TOOLS, system_prompt=instructions, middleware=[retry]
    )
    reply = ""
    for update in agent.stream(
        {"messages": [{"role": "user", "content": f"Claim {claim_id}"}]},
        config={
            "configurable": {"thread_id": thread_id},
            "recursion_limit": CLAIM_RECURSION_LIMIT,
        },
        stream_mode="updates",
    ):
        for node in update.values():
            for message in node["messages"]:
                record_steps(claim_id, thread_id, message)
                if isinstance(message, AIMessage) and message.text:
                    reply = message.text
    return reply


def money(amount: float) -> str:
    return f"${amount:,.2f}"


OUTCOMES = {"approve": "approved", "decline": "declined", "refer": "referred"}


def describe_decision(claim: dict) -> str:
    """Say what was decided on a claim and what became of the payment."""
    decision = claim["decision"]
    outcome = OUTCOMES[decision["decision"]]
    if decision["decision"] != "approve":
        return outcome
    amount = f"{outcome} {money(decision['payout'])}"
    if claim["payment"]:
        return f"{amount}, paid"
    if claim["status"] == "awaiting_sign_off":
        return f"{amount}, waiting for sign-off"
    return f"{amount}, payment pending"


def describe(claim: dict) -> str:
    """Say in a few words where a claim stands."""
    if claim["status"] == "waiting":
        return f"failed on try 1 of {ATTEMPTS}, back in the queue"
    if claim["status"] == "left_for_handler":
        return "failed twice, left for a handler"
    if claim["decision"] is None:
        return claim["status"]
    return describe_decision(claim)


def report(claim_id: str) -> str:
    """Describe where a claim stands in one line, from what the backend stored."""
    claim = json.loads(client.call("GET", f"/api/claims/{claim_id}"))
    return f"{claim_id}: {describe(claim)}"


def work(
    claim_id: str, run_id: int | None, make_llm: Callable[[], BaseChatModel]
) -> str:
    """Work one claim with a fresh agent and return a one-line report.

    A claim still in progress afterwards goes back to the queue, and to a
    handler on its second failure. A decision already recorded always stands.
    """
    llm = make_llm()
    if run_id is None:
        started = client.call("POST", f"/api/claims/{claim_id}/start")
    else:
        started = client.call(
            "POST", f"/api/runs/{run_id}/claims", {"claim_id": claim_id}
        )
    if client.is_error(started):
        return f"{claim_id}: not started. {started}"
    thread_id = f"{claim_id}-{uuid.uuid4().hex[:8]}"
    error = ""
    try:
        run(claim_id, thread_id, llm)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    in_progress = (
        json.loads(client.call("GET", f"/api/claims/{claim_id}"))["status"]
        == "in_progress"
    )
    if in_progress:
        reason = error or "The agent stopped without recording a decision."
        client.call(
            "POST",
            f"/api/claims/{claim_id}/failure",
            {"thread_id": thread_id, "reason": reason[:MAX_STEP_TEXT]},
        )
    elif error:
        record_step(claim_id, thread_id, "error", error)
    return report(claim_id)
