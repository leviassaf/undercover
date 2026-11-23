"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse

from backend import documents, runs
from backend.common import Db, claim_row, conflict, not_found, now, set_status
from backend.db import init_db, payout_approval_limit
from backend.models import (
    ClaimDetail,
    ClaimHistory,
    ClaimStatus,
    ClaimSummary,
    Decision,
    DecisionIn,
    Handler,
    Payment,
    PaymentIn,
    Policy,
    SignOffIn,
    Status,
    Step,
    StepIn,
)
from backend.money import from_cents, to_cents

CLAIM_INSTRUCTIONS = Path(__file__).parent / "instructions_claim.md"
QUEUE_INSTRUCTIONS = Path(__file__).parent / "instructions_queue.md"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)
app.include_router(documents.router)
app.include_router(runs.router)


def decision_of(db: sqlite3.Connection, claim_id: str) -> Decision | None:
    row = db.execute(
        "SELECT * FROM decisions WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        return None
    return Decision(**{**row, "payout": from_cents(row["payout_cents"])})


def payment_of(db: sqlite3.Connection, claim_id: str) -> Payment | None:
    row = db.execute(
        "SELECT * FROM payments WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        return None
    return Payment(**{**row, "amount": from_cents(row["amount_cents"])})


def summary_of(row: sqlite3.Row) -> ClaimSummary:
    """Build a queue entry from a claim row joined with its decision."""
    payout = row["payout_cents"]
    return ClaimSummary(
        **{
            **json.loads(row["data"]),
            **row,
            "payout": None if payout is None else from_cents(payout),
        }
    )


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims(db: Db) -> list[ClaimSummary]:
    """List the claims queue with where each claim stands."""
    rows = db.execute(
        "SELECT c.claim_id, c.status, c.data, u.name AS customer_name,"
        " d.decision, d.payout_cents FROM claims c"
        " JOIN customers u ON u.customer_id = json_extract(c.data, '$.customer_id')"
        " LEFT JOIN decisions d ON d.claim_id = c.claim_id ORDER BY c.position"
    ).fetchall()
    return [summary_of(row) for row in rows]


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str, db: Db) -> ClaimDetail:
    """Get one claim in full, with its decision and payment."""
    row = claim_row(db, claim_id)
    claim = json.loads(row["data"])
    customer = db.execute(
        "SELECT name FROM customers WHERE customer_id = ?", (claim["customer_id"],)
    ).fetchone()
    return ClaimDetail(
        **claim,
        customer_name=customer["name"],
        status=row["status"],
        decision=decision_of(db, claim_id),
        payment=payment_of(db, claim_id),
    )


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str, db: Db) -> Policy:
    """Get a policy with its plan, add-ons, trip and travelers."""
    row = db.execute(
        "SELECT data FROM policies WHERE policy_id = ?", (policy_id,)
    ).fetchone()
    if row is None:
        raise not_found("Policy")
    return Policy(**json.loads(row["data"]))


@app.get("/api/customers/{customer_id}/claim-history", operation_id="get_claim_history")
def get_claim_history(customer_id: str, db: Db) -> ClaimHistory:
    """Get a customer's earlier claims, without their contact details."""
    row = db.execute(
        "SELECT data FROM customers WHERE customer_id = ?", (customer_id,)
    ).fetchone()
    if row is None:
        raise not_found("Customer")
    return ClaimHistory(**json.loads(row["data"]))


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers(db: Db) -> list[Handler]:
    """List the claims handlers."""
    rows = db.execute("SELECT data FROM handlers ORDER BY handler_id").fetchall()
    return [Handler(**json.loads(row["data"])) for row in rows]


@app.get(
    "/api/instructions/claim",
    operation_id="get_claim_instructions",
    response_class=PlainTextResponse,
)
def get_claim_instructions() -> str:
    """Get the claim agent's instructions as text."""
    return CLAIM_INSTRUCTIONS.read_text(encoding="utf-8")


@app.get(
    "/api/instructions/queue",
    operation_id="get_queue_instructions",
    response_class=PlainTextResponse,
)
def get_queue_instructions() -> str:
    """Get the queue agent's instructions as text."""
    return QUEUE_INSTRUCTIONS.read_text(encoding="utf-8")


@app.get("/api/claims/{claim_id}/steps", operation_id="get_claim_steps")
def get_claim_steps(claim_id: str, db: Db) -> list[Step]:
    """List what the agent did on a claim, oldest step first."""
    claim_row(db, claim_id)
    rows = db.execute(
        "SELECT id, thread_id, kind, text, at FROM steps WHERE claim_id = ?"
        " ORDER BY id",
        (claim_id,),
    ).fetchall()
    return [Step(**row) for row in rows]


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, db: Db) -> ClaimStatus:
    """Mark a waiting claim as in progress, or an in-progress one again."""
    row = claim_row(db, claim_id)
    if row["status"] not in ("waiting", "in_progress"):
        raise conflict("Claim has already been decided")
    set_status(db, claim_id, "in_progress")
    db.commit()
    return ClaimStatus(claim_id=claim_id, status="in_progress")


@app.post("/api/claims/{claim_id}/steps", operation_id="record_step")
def record_step(claim_id: str, body: StepIn, db: Db) -> Step:
    """Record one step the agent took on a claim."""
    claim_row(db, claim_id)
    at = now()
    cursor = db.execute(
        "INSERT INTO steps (claim_id, thread_id, kind, text, at)"
        " VALUES (?, ?, ?, ?, ?)",
        (claim_id, body.thread_id, body.kind, body.text, at),
    )
    db.commit()
    return Step(id=cursor.lastrowid or 0, at=at, **body.model_dump())


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(claim_id: str, body: DecisionIn, db: Db) -> ClaimStatus:
    """Record the decision on an in-progress claim."""
    if claim_row(db, claim_id)["status"] != "in_progress":
        raise conflict("Claim is not in progress")
    payout = body.payout
    if body.decision != "approve" and payout != 0:
        raise conflict("Only an approval can have a payout")
    db.execute(
        "INSERT INTO decisions (claim_id, decision, payout_cents, reason,"
        " policy_section, decided_at) VALUES (?, ?, ?, ?, ?, ?)",
        (
            claim_id,
            body.decision,
            to_cents(payout),
            body.reason,
            body.policy_section,
            now(),
        ),
    )
    status: Status = (
        "awaiting_sign_off" if payout > payout_approval_limit() else "decided"
    )
    set_status(db, claim_id, status)
    db.commit()
    return ClaimStatus(claim_id=claim_id, status=status)


def release_payment(
    db: sqlite3.Connection, claim_id: str, amount: Decimal, released_by: str
) -> Payment:
    decision = decision_of(db, claim_id)
    if decision is None or decision.decision != "approve":
        raise conflict("Claim has not been approved")
    if decision.payout > payout_approval_limit() and decision.signed_off_by is None:
        raise conflict("Payment is blocked until a handler signs off")
    if payment_of(db, claim_id):
        raise conflict("Claim has already been paid")
    if amount != decision.payout:
        raise conflict("Amount does not match the approved payout")
    payment = Payment(amount=decision.payout, paid_at=now(), released_by=released_by)
    db.execute(
        "INSERT INTO payments VALUES (?, ?, ?, ?)",
        (claim_id, to_cents(payment.amount), payment.paid_at, payment.released_by),
    )
    return payment


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, body: PaymentIn, db: Db) -> Payment:
    """Pay an approved claim the amount given."""
    claim_row(db, claim_id)
    payment = release_payment(db, claim_id, body.amount, "agent")
    db.commit()
    return payment


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, body: SignOffIn, db: Db) -> ClaimStatus:
    """Sign off a claim over the approval limit and release its payment."""
    row = claim_row(db, claim_id)
    handler = db.execute(
        "SELECT data FROM handlers WHERE handler_id = ?", (body.handler_id,)
    ).fetchone()
    if handler is None:
        raise not_found("Handler")
    if not json.loads(handler["data"])["can_approve_over_limit"]:
        raise conflict("Handler cannot sign off payouts over the limit")
    if row["status"] != "awaiting_sign_off":
        raise conflict("Claim is not waiting for sign-off")
    cents = db.execute(
        "SELECT payout_cents FROM decisions WHERE claim_id = ?", (claim_id,)
    ).fetchone()["payout_cents"]
    payout = from_cents(cents)
    db.execute(
        "UPDATE decisions SET signed_off_by = ?, signed_off_at = ? WHERE claim_id = ?",
        (body.handler_id, now(), claim_id),
    )
    set_status(db, claim_id, "decided")
    release_payment(db, claim_id, payout, body.handler_id)
    db.commit()
    return ClaimStatus(claim_id=claim_id, status="decided")
