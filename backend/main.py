"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

from backend.db import DATA_DIR, get_db, init_db
from backend.models import (
    ClaimDetail,
    ClaimHistory,
    ClaimSummary,
    Decision,
    Handler,
    Payment,
    Policy,
)

INSTRUCTIONS = Path(__file__).parent / "instructions.md"
POLICY_WORDING = DATA_DIR / "policy_wording.md"

Db = Annotated[sqlite3.Connection, Depends(get_db)]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


def not_found(what: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{what} not found")


def claim_row(db: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    row = db.execute("SELECT * FROM claims WHERE claim_id = ?", (claim_id,)).fetchone()
    if row is None:
        raise not_found("Claim")
    return row


def decision_of(db: sqlite3.Connection, claim_id: str) -> Decision | None:
    row = db.execute(
        "SELECT * FROM decisions WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    return Decision(**row) if row else None


def payment_of(db: sqlite3.Connection, claim_id: str) -> Payment | None:
    row = db.execute(
        "SELECT * FROM payments WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    return Payment(**row) if row else None


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims(db: Db) -> list[ClaimSummary]:
    """List the claims queue with where each claim stands."""
    rows = db.execute(
        "SELECT c.claim_id, c.status, c.data, u.name AS customer_name,"
        " d.decision, d.payout FROM claims c"
        " JOIN customers u ON u.customer_id = json_extract(c.data, '$.customer_id')"
        " LEFT JOIN decisions d ON d.claim_id = c.claim_id ORDER BY c.position"
    ).fetchall()
    return [ClaimSummary(**{**json.loads(row["data"]), **row}) for row in rows]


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
    "/api/instructions",
    operation_id="get_instructions",
    response_class=PlainTextResponse,
)
def get_instructions() -> str:
    """Get the agent's instructions as text."""
    return INSTRUCTIONS.read_text(encoding="utf-8")


@app.get(
    "/api/policy-wording",
    operation_id="get_policy_wording",
    response_class=PlainTextResponse,
)
def get_policy_wording() -> str:
    """Get the policy wording as text."""
    return POLICY_WORDING.read_text(encoding="utf-8")
