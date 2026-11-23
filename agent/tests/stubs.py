"""Stub models for the agent tests. No test calls a real model."""

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


class FailingModel(StubModel):
    """A stub that gives its scripted replies, then fails like a provider error."""

    def _generate(self, *args, **kwargs):
        try:
            return super()._generate(*args, **kwargs)
        except StopIteration:
            raise RuntimeError("The provider is down.") from None


class FlakyModel(StubModel):
    """A stub whose first calls time out before it gives its scripted replies."""

    timeouts: int = 1

    def _generate(self, *args, **kwargs):
        if self.timeouts > 0:
            self.timeouts -= 1
            raise TimeoutError("The model timed out.")
        return super()._generate(*args, **kwargs)


def call(name: str, call_id: str, **args) -> AIMessage:
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args, "id": call_id}]
    )


def decision_call(claim_id: str, payout: float) -> AIMessage:
    """The call that records an approval. The claim agent has no pay tool."""
    return call(
        "record_decision",
        f"d-{claim_id}",
        decision="approve",
        payout=payout,
        reason="The flight was canceled for crew reasons.",
        policy_section="Section 3, Trip Delay",
    )


def claim_script(claim_id: str, payout: float) -> list[AIMessage]:
    """Read the claim and two sections, then record an approval."""
    return [
        call("get_claim", f"1-{claim_id}"),
        call("get_policy", f"2-{claim_id}"),
        call("get_claim_history", f"3-{claim_id}"),
        call("list_sections", f"4-{claim_id}"),
        call("read_section", f"5-{claim_id}", document="policy-wording", number=3),
        call("read_section", f"6-{claim_id}", document="claims-manual", number=10),
        decision_call(claim_id, payout),
        AIMessage(content="Approved."),
    ]


def script_for(claim_id: str, payout: float) -> StubModel:
    return StubModel(messages=iter(claim_script(claim_id, payout)))
