"""The one-line report of where a claim stands, built from what the backend stored."""

from decimal import Decimal

from agent.api import Json

OUTCOMES = {"approve": "approved", "decline": "declined", "refer": "referred"}


def money(amount: Decimal) -> str:
    return f"${amount:,.2f}"


def describe_decision(claim: Json) -> str:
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


def describe(claim: Json) -> str:
    """Say in a few words where a claim stands."""
    if claim["status"] == "waiting":
        return "failed, back in the queue"
    if claim["status"] == "left_for_handler":
        return "failed, left for a handler"
    if claim["decision"] is None:
        return claim["status"]
    return describe_decision(claim)


def report(claim: Json) -> str:
    """Describe where a claim stands in one line."""
    return f"{claim['claim_id']}: {describe(claim)}"
