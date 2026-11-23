"""Every tool the agents have. What a tool may touch comes from the run's context."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated, Literal

from langchain.tools import ToolRuntime, tool
from pydantic import BaseModel, WithJsonSchema

from agent import api

Amount = Annotated[Decimal, WithJsonSchema({"type": "number"})]


@dataclass
class ClaimContext:
    """The one claim a claim agent works, and the thread of its steps."""

    claim_id: str
    thread_id: str


@dataclass
class RunContext:
    """The run a queue agent works, and how it hands a claim to a claim agent."""

    run_id: int
    work_claim: Callable[[str], str]


class Todo(BaseModel):
    content: str
    status: str


def as_text(data: object) -> str:
    """Show backend data to the model as compact JSON."""
    return json.dumps(data, default=str, ensure_ascii=False, separators=(",", ":"))


@tool
def get_claim(runtime: ToolRuntime[ClaimContext]) -> str:
    """Get your claim in full: the story, the items, the documents and its status."""
    return as_text(api.get_claim(runtime.context.claim_id))


@tool
def get_policy(runtime: ToolRuntime[ClaimContext]) -> str:
    """Get the policy of your claim: the plan, add-ons, trip dates and travelers."""
    claim = api.get_claim(runtime.context.claim_id)
    return as_text(api.get_policy(claim["policy_id"]))


@tool
def get_claim_history(runtime: ToolRuntime[ClaimContext]) -> str:
    """Get the earlier claims of the customer on your claim."""
    claim = api.get_claim(runtime.context.claim_id)
    return as_text(api.get_claim_history(claim["customer_id"]))


@tool
def list_sections() -> str:
    """List the sections of the policy wording and the claims manual."""
    return as_text(api.list_sections())


@tool
def read_section(
    document: Literal["policy-wording", "claims-manual"],
    number: int,
    runtime: ToolRuntime[ClaimContext],
) -> str:
    """Read one numbered section of the policy wording or the claims manual."""
    return as_text(api.read_section(runtime.context.claim_id, document, number))


@tool
def record_decision(
    decision: Literal["approve", "decline", "refer"],
    payout: Amount,
    reason: str,
    policy_section: str,
    runtime: ToolRuntime[ClaimContext],
) -> str:
    """Record the decision on your claim, with the payout (0 unless approving)."""
    claim_id = runtime.context.claim_id
    return as_text(
        api.record_decision(claim_id, decision, payout, reason, policy_section)
    )


@tool
def write_todos(todos: list[Todo], runtime: ToolRuntime[RunContext]) -> str:
    """Replace the run's to-do list. Send every item with its current status."""
    api.write_todos(runtime.context.run_id, [item.model_dump() for item in todos])
    return f"Saved {len(todos)} items."


@tool
def list_waiting_claims() -> str:
    """List the waiting claims: id, type, summary and amount claimed."""
    fields = ("claim_id", "claim_type", "summary", "amount_claimed")
    return as_text([{f: claim[f] for f in fields} for claim in api.waiting_claims()])


@tool
def work_claim(claim_id: str, runtime: ToolRuntime[RunContext]) -> str:
    """Hand a claim to a claim agent and get back one line on the result."""
    return runtime.context.work_claim(claim_id)


@tool
def check_queue(runtime: ToolRuntime[RunContext]) -> str:
    """List the claim ids this run has missed and should still work."""
    return as_text(api.missed_claims(runtime.context.run_id))


@tool
def finish_run(summary: str, runtime: ToolRuntime[RunContext]) -> str:
    """Finish the run with a short summary for the handlers."""
    api.finish_run(runtime.context.run_id, summary)
    return "The run is finished."


CLAIM_TOOLS = [
    get_claim,
    get_policy,
    get_claim_history,
    list_sections,
    read_section,
    record_decision,
]
QUEUE_TOOLS = [write_todos, list_waiting_claims, work_claim, check_queue, finish_run]
