"""Helpers the backend modules share."""

import sqlite3
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException

from backend.db import get_db
from backend.models import Status

Db = Annotated[sqlite3.Connection, Depends(get_db)]


def not_found(what: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{what} not found")


def conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=409, detail=detail)


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def set_status(db: sqlite3.Connection, claim_id: str, status: Status) -> None:
    db.execute("UPDATE claims SET status = ? WHERE claim_id = ?", (status, claim_id))


def claim_row(db: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    row = db.execute("SELECT * FROM claims WHERE claim_id = ?", (claim_id,)).fetchone()
    if row is None:
        raise not_found("Claim")
    return row
