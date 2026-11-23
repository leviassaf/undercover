"""The harness: builds the agents, records their steps and handles their failures."""

import json
import logging
import uuid
from collections.abc import Callable, Sequence
from typing import Any

from langchain.agents import AgentState, create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelRetryMiddleware,
    wrap_tool_call,
)
from langchain.agents.middleware.types import ToolCallRequest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import BaseTool
from langgraph.runtime import Runtime
from langgraph.types import Command

from agent import api, tools
from agent.api import ApiError, Json
from agent.report import report
from agent.tools import ClaimContext, RunContext

logger = logging.getLogger(__name__)

MAX_STEP_TEXT = 1000
CLAIM_RECURSION_LIMIT = 60
STEPS_PER_CLAIM = 12
RECURSION_MARGIN = 30
MODEL_RETRIES = 2
RETRY_DELAY = 2.0
NO_DECISION = "The agent stopped without recording a decision."
NO_FINISH = "The queue agent stopped without finishing the run."


@wrap_tool_call
def api_errors_as_text(
    request: ToolCallRequest, handler: Callable[[ToolCallRequest], Any]
) -> ToolMessage | Command[Any]:
    """Give the model a backend refusal as text. Any other error is not its to see."""
    try:
        return handler(request)
    except ApiError as exc:
        return ToolMessage(
            content=str(exc),
            name=request.tool_call["name"],
            tool_call_id=request.tool_call["id"],
            status="error",
        )


class RecordSteps(AgentMiddleware[AgentState, ClaimContext]):
    """Tell the backend what a claim agent does, so the dashboard can show it."""

    def after_model(
        self, state: AgentState, runtime: Runtime[ClaimContext]
    ) -> dict[str, Any] | None:
        message = state["messages"][-1]
        if isinstance(message, AIMessage):
            for call in message.tool_calls:
                self.record(runtime.context, "tool_call", call_text(call))
            if message.text:
                self.record(runtime.context, "message", message.text)
        return None

    def wrap_tool_call(
        self, request: ToolCallRequest, handler: Callable[[ToolCallRequest], Any]
    ) -> ToolMessage | Command[Any]:
        result = handler(request)
        context = request.runtime.context
        if isinstance(result, ToolMessage) and isinstance(context, ClaimContext):
            self.record(context, "tool_result", result.text)
        return result

    @staticmethod
    def record(context: ClaimContext, kind: str, text: str) -> None:
        record_step(context.claim_id, context.thread_id, kind, text)


def call_text(call: Any) -> str:
    return f"{call['name']}({json.dumps(call['args'])})"


def record_step(claim_id: str, thread_id: str, kind: str, text: str) -> None:
    """Add one step to a claim, cut to the size the dashboard shows."""
    api.record_step(claim_id, thread_id, kind, text[:MAX_STEP_TEXT])


def build_agent(
    llm: BaseChatModel,
    agent_tools: Sequence[BaseTool],
    instructions: str,
    context_schema: type,
    *,
    record_steps: bool = False,
) -> Any:
    """Build an agent with its model retried, its tool errors in text and its steps."""
    retry = ModelRetryMiddleware(
        max_retries=MODEL_RETRIES, initial_delay=RETRY_DELAY, on_failure="error"
    )
    middleware: list[Any] = [RecordSteps()] if record_steps else []
    return create_agent(
        llm,
        tools=list(agent_tools),
        system_prompt=instructions,
        middleware=[*middleware, api_errors_as_text, retry],
        context_schema=context_schema,
    )


def run_claim_agent(claim_id: str, thread_id: str, llm: BaseChatModel) -> None:
    """Run a fresh claim agent on one started claim."""
    agent = build_agent(
        llm,
        tools.CLAIM_TOOLS,
        api.claim_instructions(),
        ClaimContext,
        record_steps=True,
    )
    agent.invoke(
        {"messages": [{"role": "user", "content": f"Claim {claim_id}"}]},
        context=ClaimContext(claim_id, thread_id),
        config={"recursion_limit": CLAIM_RECURSION_LIMIT},
    )


def pay_approval(claim: Json) -> None:
    """Pay an approved payout that is clear to pay. Judgment stays with the agent."""
    decision = claim["decision"]
    if (
        claim["status"] == "decided"
        and decision
        and decision["decision"] == "approve"
        and claim["payment"] is None
    ):
        api.pay_claim(claim["claim_id"], decision["payout"])


def work_claim(
    claim_id: str, run_id: int | None, make_llm: Callable[[], BaseChatModel]
) -> str:
    """Work one claim with a fresh agent and return a one-line report.

    A claim still in progress afterwards goes back to the queue, and to a
    handler on its second failure. A decision already recorded always stands.
    """
    try:
        if run_id is None:
            api.start_claim(claim_id)
        else:
            api.start_run_claim(run_id, claim_id)
    except ApiError as exc:
        return f"{claim_id}: not started. {exc}"
    thread_id = f"{claim_id}-{uuid.uuid4().hex[:8]}"
    error = ""
    try:
        run_claim_agent(claim_id, thread_id, make_llm())
    except Exception as exc:
        logger.exception("Claim agent failed", extra={"claim_id": claim_id})
        error = f"{type(exc).__name__}: {exc}"
    claim = api.get_claim(claim_id)
    if claim["status"] == "in_progress":
        reason = error or NO_DECISION
        api.fail_claim(claim_id, thread_id, reason[:MAX_STEP_TEXT])
    else:
        pay_approval(claim)
        if error:
            record_step(claim_id, thread_id, "error", error)
    return report(api.get_claim(claim_id))


def run_queue(
    cap: int, llm: BaseChatModel, make_claim_llm: Callable[[], BaseChatModel]
) -> str:
    """Work the queue with a queue agent, up to the cap, and return the summary.

    A run that ends without a summary is marked failed, with the reason.
    """
    run_id = api.start_run(cap)["id"]
    context = RunContext(run_id, lambda c: work_claim(c, run_id, make_claim_llm))
    agent = build_agent(llm, tools.QUEUE_TOOLS, api.queue_instructions(), RunContext)
    try:
        agent.invoke(
            {
                "messages": [
                    {
                        "role": "user",
                        "content": f"Work the queue. The cap is {cap} claims.",
                    }
                ]
            },
            context=context,
            config={"recursion_limit": STEPS_PER_CLAIM * cap + RECURSION_MARGIN},
        )
        failure = NO_FINISH
    except Exception as exc:
        logger.exception("Queue agent failed", extra={"run_id": run_id})
        failure = f"The queue agent failed. {type(exc).__name__}: {exc}"
    run = api.get_run(run_id)
    if run["status"] == "running":
        run = api.fail_run(run_id, failure[:MAX_STEP_TEXT])
    return run["summary"]
