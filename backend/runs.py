"""Runs of the queue agent: its to-do list, its cap and the handling of failures."""

import sqlite3

from fastapi import APIRouter

from backend.common import Db, claim_row, conflict, not_found, now, set_status
from backend.models import (
    ClaimStatus,
    FailureIn,
    FinishIn,
    Missed,
    Run,
    RunClaimIn,
    RunFailureIn,
    RunIn,
    Status,
    TodoItem,
    TodosIn,
)

router = APIRouter()

ATTEMPTS = 2
STOPPED_REASON = "The run was stopped before the claim was decided."


def run_of(db: sqlite3.Connection, run_id: int) -> Run:
    row = db.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        raise not_found("Run")
    todos = db.execute(
        "SELECT content, status FROM todos WHERE run_id = ? ORDER BY position",
        (run_id,),
    ).fetchall()
    return Run(**row, todos=[TodoItem(**todo) for todo in todos])


def running_run(db: sqlite3.Connection, run_id: int) -> Run:
    run = run_of(db, run_id)
    if run.status != "running":
        raise conflict("Run is not running")
    return run


def missed_ids(db: sqlite3.Connection, run: Run) -> list[str]:
    """The claims of a run sent back to waiting, then waiting claims within its cap."""
    retries = db.execute(
        "SELECT c.claim_id FROM claims c JOIN run_claims r"
        " ON r.claim_id = c.claim_id WHERE r.run_id = ? AND c.status = 'waiting'"
        " ORDER BY c.position",
        (run.id,),
    ).fetchall()
    started = db.execute(
        "SELECT COUNT(*) FROM run_claims WHERE run_id = ?", (run.id,)
    ).fetchone()[0]
    fresh = db.execute(
        "SELECT claim_id FROM claims WHERE status = 'waiting' AND claim_id NOT IN"
        " (SELECT claim_id FROM run_claims WHERE run_id = ?)"
        " ORDER BY position LIMIT ?",
        (run.id, max(run.cap - started, 0)),
    ).fetchall()
    return [row["claim_id"] for row in [*retries, *fresh]]


def record_failure(
    db: sqlite3.Connection, claim_id: str, thread_id: str, reason: str
) -> Status:
    """Put an in-progress claim back to waiting, or leave it for a handler."""
    if claim_row(db, claim_id)["status"] != "in_progress":
        raise conflict("Claim is not in progress")
    at = now()
    db.execute(
        "INSERT INTO failures (claim_id, thread_id, reason, at) VALUES (?, ?, ?, ?)",
        (claim_id, thread_id, reason, at),
    )
    db.execute(
        "INSERT INTO steps (claim_id, thread_id, kind, text, at)"
        " VALUES (?, ?, 'error', ?, ?)",
        (claim_id, thread_id, reason, at),
    )
    failures = db.execute(
        "SELECT COUNT(*) FROM failures WHERE claim_id = ?", (claim_id,)
    ).fetchone()[0]
    status: Status = "waiting" if failures < ATTEMPTS else "left_for_handler"
    set_status(db, claim_id, status)
    return status


@router.post("/api/runs", operation_id="start_run")
def start_run(body: RunIn, db: Db) -> Run:
    """Stop any earlier run, fail its in-progress claims and start a new run."""
    db.execute(
        "UPDATE runs SET status = 'stopped', finished_at = ? WHERE status = 'running'",
        (now(),),
    )
    stuck = db.execute("SELECT claim_id FROM claims WHERE status = 'in_progress'")
    for row in stuck.fetchall():
        record_failure(db, row["claim_id"], "system", STOPPED_REASON)
    cursor = db.execute(
        "INSERT INTO runs (cap, status, started_at) VALUES (?, 'running', ?)",
        (body.cap, now()),
    )
    db.commit()
    return run_of(db, cursor.lastrowid or 0)


@router.get("/api/runs/current", operation_id="get_current_run")
def get_current_run(db: Db) -> Run | None:
    """Get the latest run with its to-do list, or null before the first run."""
    row = db.execute("SELECT id FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    return run_of(db, row["id"]) if row else None


@router.get("/api/runs/{run_id}", operation_id="get_run")
def get_run(run_id: int, db: Db) -> Run:
    """Get a run by its id, with its to-do list."""
    return run_of(db, run_id)


@router.put("/api/runs/{run_id}/todos", operation_id="write_todos")
def write_todos(run_id: int, body: TodosIn, db: Db) -> Run:
    """Replace the to-do list of a run."""
    run_of(db, run_id)
    db.execute("DELETE FROM todos WHERE run_id = ?", (run_id,))
    db.executemany(
        "INSERT INTO todos (run_id, position, content, status) VALUES (?, ?, ?, ?)",
        [(run_id, i, t.content, t.status) for i, t in enumerate(body.todos)],
    )
    db.commit()
    return run_of(db, run_id)


@router.post("/api/runs/{run_id}/claims", operation_id="start_run_claim")
def start_run_claim(run_id: int, body: RunClaimIn, db: Db) -> ClaimStatus:
    """Start a waiting claim inside the cap of a running run."""
    run = running_run(db, run_id)
    if claim_row(db, body.claim_id)["status"] != "waiting":
        raise conflict("Claim is not waiting")
    # One statement checks the cap and records the claim, so concurrent starts
    # cannot both pass the check. A claim already in the run conflicts instead.
    cursor = db.execute(
        "INSERT INTO run_claims (run_id, claim_id)"
        " SELECT ?, ? WHERE (SELECT COUNT(*) FROM run_claims WHERE run_id = ?) < ?"
        " ON CONFLICT DO NOTHING",
        (run_id, body.claim_id, run_id, run.cap),
    )
    if cursor.rowcount == 0:
        known = db.execute(
            "SELECT 1 FROM run_claims WHERE run_id = ? AND claim_id = ?",
            (run_id, body.claim_id),
        ).fetchone()
        if not known:
            raise conflict(f"The run has already started its cap of {run.cap} claims")
    set_status(db, body.claim_id, "in_progress")
    db.commit()
    return ClaimStatus(claim_id=body.claim_id, status="in_progress")


@router.get("/api/runs/{run_id}/missed", operation_id="check_run")
def check_run(run_id: int, db: Db) -> Missed:
    """List the claims a run has missed within its cap."""
    return Missed(claim_ids=missed_ids(db, run_of(db, run_id)))


@router.post("/api/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: int, body: FinishIn, db: Db) -> Run:
    """Finish a running run, unless it has missed a waiting claim."""
    run = running_run(db, run_id)
    missed = missed_ids(db, run)
    if missed:
        raise conflict(f"The run has missed {', '.join(missed)}")
    db.execute(
        "UPDATE runs SET status = 'finished', summary = ?, finished_at = ?"
        " WHERE id = ?",
        (body.summary, now(), run_id),
    )
    db.commit()
    return run_of(db, run_id)


@router.post("/api/runs/{run_id}/failure", operation_id="fail_run")
def fail_run(run_id: int, body: RunFailureIn, db: Db) -> Run:
    """End a running run as failed and keep the reason as its summary."""
    running_run(db, run_id)
    db.execute(
        "UPDATE runs SET status = 'failed', summary = ?, finished_at = ? WHERE id = ?",
        (body.reason, now(), run_id),
    )
    db.commit()
    return run_of(db, run_id)


@router.post("/api/claims/{claim_id}/failure", operation_id="fail_claim")
def fail_claim(claim_id: str, body: FailureIn, db: Db) -> ClaimStatus:
    """Record a failure on an in-progress claim and send it back to the queue."""
    status = record_failure(db, claim_id, body.thread_id, body.reason)
    db.commit()
    return ClaimStatus(claim_id=claim_id, status=status)
