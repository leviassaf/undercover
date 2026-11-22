"""The policy wording and the claims manual, served one section at a time."""

import re

from fastapi import APIRouter

from backend.common import Db, claim_row, not_found, now
from backend.db import DATA_DIR
from backend.models import Read, ReadIn, Section, SectionRef

router = APIRouter()

DOCUMENTS = {
    "policy-wording": DATA_DIR / "policy_wording.md",
    "claims-manual": DATA_DIR / "claims_manual.md",
}
HEADING = re.compile(r"^## (\d+)\. (.+)$", re.MULTILINE)


def sections_of(document: str) -> list[Section]:
    """Split a document into its numbered sections."""
    text = DOCUMENTS[document].read_text(encoding="utf-8")
    starts = list(HEADING.finditer(text))
    ends = [match.start() for match in starts[1:]] + [len(text)]
    return [
        Section(
            document=document,
            number=int(match.group(1)),
            title=match.group(2),
            text=text[match.start() : end].strip(),
        )
        for match, end in zip(starts, ends, strict=True)
    ]


@router.get("/api/documents", operation_id="list_sections")
def list_sections() -> list[SectionRef]:
    """List every section of the policy wording and the claims manual."""
    return [
        SectionRef(document=s.document, number=s.number, title=s.title)
        for document in DOCUMENTS
        for s in sections_of(document)
    ]


@router.post("/api/claims/{claim_id}/reads", operation_id="read_section")
def read_section(claim_id: str, body: ReadIn, db: Db) -> Section:
    """Record that a section was read for a claim and return its text."""
    claim_row(db, claim_id)
    if body.document not in DOCUMENTS:
        raise not_found("Document")
    section = next(
        (s for s in sections_of(body.document) if s.number == body.number), None
    )
    if section is None:
        raise not_found("Section")
    db.execute(
        "INSERT INTO reads (claim_id, document, number, title, at)"
        " VALUES (?, ?, ?, ?, ?)",
        (claim_id, section.document, section.number, section.title, now()),
    )
    db.commit()
    return section


@router.get("/api/claims/{claim_id}/reads", operation_id="get_claim_reads")
def get_claim_reads(claim_id: str, db: Db) -> list[Read]:
    """List the sections read for a claim, oldest first."""
    claim_row(db, claim_id)
    rows = db.execute(
        "SELECT document, number, title, at FROM reads WHERE claim_id = ? ORDER BY id",
        (claim_id,),
    ).fetchall()
    return [Read(**row) for row in rows]
