"""The queue agent: plans a run, keeps a to-do list and hands out claims."""

import json
from collections.abc import Callable
from typing import Literal

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRetryMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel

from agent import claim, client

STEPS_PER_CLAIM = 12
RECURSION_MARGIN = 30


class Todo(BaseModel):
    content: str
    status: Literal["todo", "in_progress", "done", "left_for_handler"]


def queue_tools(run_id: int, make_llm: Callable[[], BaseChatModel]) -> list[BaseTool]:
    """Build the queue agent's tools around one run."""

    @tool
    def write_todos(todos: list[Todo]) -> str:
        """Replace the run's to-do list. Send every item with its current status."""
        body = {"todos": [item.model_dump() for item in todos]}
        saved = client.call("PUT", f"/api/runs/{run_id}/todos", body)
        return saved if client.is_error(saved) else f"Saved {len(todos)} items."

    @tool
    def list_waiting_claims() -> str:
        """List the waiting claims: id, type, summary and amount claimed."""
        claims = json.loads(client.call("GET", "/api/claims"))
        return json.dumps(
            [
                {
                    "claim_id": c["claim_id"],
                    "claim_type": c["claim_type"],
                    "summary": c["summary"],
                    "amount_claimed": c["amount_claimed"],
                }
                for c in claims
                if c["status"] == "waiting"
            ]
        )

    @tool
    def work_claim(claim_id: str) -> str:
        """Hand a claim to a claim agent and get back one line on the result."""
        return claim.work(claim_id, run_id, make_llm)

    @tool
    def check_queue() -> str:
        """List the claim ids this run has missed and should still work."""
        return client.call("GET", f"/api/runs/{run_id}/missed")

    @tool
    def finish_run(summary: str) -> str:
        """Finish the run with a short summary for the handlers."""
        finished = client.call(
            "POST", f"/api/runs/{run_id}/finish", {"summary": summary}
        )
        return finished if client.is_error(finished) else "The run is finished."

    return [write_todos, list_waiting_claims, work_claim, check_queue, finish_run]


def run_queue(
    cap: int,
    llm: BaseChatModel,
    make_claim_llm: Callable[[], BaseChatModel],
) -> str:
    """Work the queue with a queue agent, up to the cap, and return the summary."""
    run = json.loads(client.call("POST", "/api/runs", {"cap": cap}))
    instructions = client.call("GET", "/api/instructions/queue")
    retry = ModelRetryMiddleware(
        max_retries=claim.MODEL_RETRIES,
        initial_delay=claim.RETRY_DELAY,
        on_failure="error",
    )
    agent = create_agent(
        llm,
        tools=queue_tools(run["id"], make_claim_llm),
        system_prompt=instructions,
        middleware=[retry],
    )
    agent.invoke(
        {
            "messages": [
                {
                    "role": "user",
                    "content": f"Work the queue. The cap for this run is {cap} claims.",
                }
            ]
        },
        config={"recursion_limit": STEPS_PER_CLAIM * cap + RECURSION_MARGIN},
    )
    current = json.loads(client.call("GET", "/api/runs/current"))
    return current["summary"] or "The queue agent stopped without finishing the run."
