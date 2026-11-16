"""The UnderCover Agent."""

import argparse
import json
import os
import uuid
from typing import Literal

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, ToolMessage
from langchain_core.tools import tool
from langchain_ibm import ChatWatsonx
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://localhost:8000"
DEFAULT_MODEL = "ibm/granite-4-h-small"
WATSONX_PREFIX = "watsonx/"
WATSONX_MAX_TOKENS = 4096
MAX_STEP_TEXT = 1000


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=10)


def call(method: str, path: str, body: dict | None = None) -> str:
    """Call the backend and return what it says, errors included."""
    with backend() as client:
        response = client.request(method, path, json=body)
    if response.is_error:
        return f"Error {response.status_code}: {response.text}"
    return response.text


@tool
def get_claim(claim_id: str) -> str:
    """Get a claim in full: the story, the items, the documents and its status."""
    return call("GET", f"/api/claims/{claim_id}")


@tool
def get_policy(policy_id: str) -> str:
    """Get a policy: the plan, add-ons, trip dates and travelers."""
    return call("GET", f"/api/policies/{policy_id}")


@tool
def get_claim_history(customer_id: str) -> str:
    """Get a customer's earlier claims."""
    return call("GET", f"/api/customers/{customer_id}/claim-history")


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
    return call("POST", f"/api/claims/{claim_id}/decision", body)


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay an approved claim the amount given."""
    return call("POST", f"/api/claims/{claim_id}/payment", {"amount": amount})


TOOLS = [get_claim, get_policy, get_claim_history, record_decision, pay_claim]


def model() -> ChatWatsonx:
    """Return the watsonx.ai model in MODEL_NAME, or Granite 4 H Small by default."""
    name = os.getenv("MODEL_NAME") or DEFAULT_MODEL
    return ChatWatsonx(
        model_id=name.removeprefix(WATSONX_PREFIX),
        url=SecretStr(secret_value=os.environ["WATSONX_URL"]),
        project_id=os.environ["WATSONX_PROJECT_ID"],
        api_key=SecretStr(secret_value=os.environ["WATSONX_API_KEY"]),
        max_completion_tokens=WATSONX_MAX_TOKENS,
    )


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
        call(
            "POST",
            f"/api/claims/{claim_id}/steps",
            {"thread_id": thread_id, "kind": kind, "text": text[:MAX_STEP_TEXT]},
        )


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the agent on one claim and return its final reply."""
    with backend() as client:
        instructions = client.get("/api/instructions").text
        wording = client.get("/api/policy-wording").text
        client.post(f"/api/claims/{claim_id}/start").raise_for_status()
    agent = create_agent(
        llm or model(),
        tools=TOOLS,
        system_prompt=f"{instructions}\n\n# Policy wording\n\n{wording}",
    )
    reply = ""
    for update in agent.stream(
        {"messages": [{"role": "user", "content": f"Claim {claim_id}"}]},
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="updates",
    ):
        for node in update.values():
            for message in node["messages"]:
                record_steps(claim_id, thread_id, message)
                if isinstance(message, AIMessage) and message.text:
                    reply = message.text
    return reply


def waiting_claim_ids() -> list[str]:
    """Return the ids of the claims in the queue that are waiting."""
    claims = json.loads(call("GET", "/api/claims"))
    return [claim["claim_id"] for claim in claims if claim["status"] == "waiting"]


def main(argv: list[str] | None = None) -> None:
    """Work the claims named on the command line, or every waiting claim."""
    parser = argparse.ArgumentParser(description="Run the UnderCover Agent.")
    parser.add_argument(
        "claim_ids", nargs="*", help="claims to work, default all waiting"
    )
    args = parser.parse_args(argv)
    for claim_id in args.claim_ids or waiting_claim_ids():
        run(claim_id, f"{claim_id}-{uuid.uuid4().hex[:8]}")
        claim = json.loads(call("GET", f"/api/claims/{claim_id}"))
        decision = claim["decision"] or {}
        print(
            claim_id, claim["status"], decision.get("decision"), decision.get("payout")
        )


if __name__ == "__main__":
    main()
