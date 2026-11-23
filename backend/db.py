"""SQLite storage, seeded from the data folder."""

import json
import os
import sqlite3
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"
DEFAULT_DB = Path(__file__).parent / "undercover.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS claims (
    claim_id TEXT PRIMARY KEY,
    position INTEGER NOT NULL,
    status TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS policies (
    policy_id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS handlers (
    handler_id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decisions (
    claim_id TEXT PRIMARY KEY,
    decision TEXT NOT NULL,
    payout_cents INTEGER NOT NULL,
    reason TEXT NOT NULL,
    policy_section TEXT NOT NULL,
    decided_at TEXT NOT NULL,
    signed_off_by TEXT,
    signed_off_at TEXT
);
CREATE TABLE IF NOT EXISTS payments (
    claim_id TEXT PRIMARY KEY,
    amount_cents INTEGER NOT NULL,
    paid_at TEXT NOT NULL,
    released_by TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS steps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    text TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cap INTEGER NOT NULL,
    status TEXT NOT NULL,
    summary TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT
);
CREATE TABLE IF NOT EXISTS todos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    position INTEGER NOT NULL,
    content TEXT NOT NULL,
    status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_claims (
    run_id INTEGER NOT NULL,
    claim_id TEXT NOT NULL,
    PRIMARY KEY (run_id, claim_id)
);
CREATE TABLE IF NOT EXISTS failures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL,
    document TEXT NOT NULL,
    number INTEGER NOT NULL,
    title TEXT NOT NULL,
    at TEXT NOT NULL
);
"""

STATUS_ON_SEED = "waiting"


def read_json(name: str) -> list[dict]:
    """Read one of the JSON files in the data folder."""
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def payout_approval_limit() -> Decimal:
    """Return the payout above which a handler must sign off."""
    text = (DATA_DIR / "company.json").read_text(encoding="utf-8")
    return json.loads(text, parse_float=Decimal)["payout_approval_limit"]


def connect() -> sqlite3.Connection:
    """Open the database named by UNDERCOVER_DB, or the default file."""
    conn = sqlite3.connect(
        os.getenv("UNDERCOVER_DB") or DEFAULT_DB, check_same_thread=False
    )
    conn.row_factory = sqlite3.Row
    return conn


def get_db() -> Iterator[sqlite3.Connection]:
    """Give a request its own connection."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


def seed(conn: sqlite3.Connection) -> None:
    """Fill an empty database from the data folder."""
    if conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0]:
        return
    for position, claim in enumerate(read_json("claims.json")):
        claim.pop("status")
        conn.execute(
            "INSERT INTO claims VALUES (?, ?, ?, ?)",
            (claim["claim_id"], position, STATUS_ON_SEED, json.dumps(claim)),
        )
    for policy in read_json("policies.json"):
        conn.execute(
            "INSERT INTO policies VALUES (?, ?)",
            (policy["policy_id"], json.dumps(policy)),
        )
    for customer in read_json("customers.json"):
        conn.execute(
            "INSERT INTO customers VALUES (?, ?, ?)",
            (customer["customer_id"], customer["name"], json.dumps(customer)),
        )
    for handler in read_json("handlers.json"):
        conn.execute(
            "INSERT INTO handlers VALUES (?, ?)",
            (handler["handler_id"], json.dumps(handler)),
        )
    conn.commit()


def init_db() -> None:
    """Create the tables and seed them on first start."""
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        seed(conn)
    finally:
        conn.close()
