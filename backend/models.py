"""Request and response shapes for the API."""

from typing import Literal

from pydantic import BaseModel, Field

from backend.money import Money

Status = Literal[
    "waiting", "in_progress", "awaiting_sign_off", "decided", "left_for_handler"
]
DecisionKind = Literal["approve", "decline", "refer"]
StepKind = Literal["tool_call", "tool_result", "message", "error"]
TodoStatus = Literal["todo", "in_progress", "done", "left_for_handler"]
RunStatus = Literal["running", "finished", "stopped", "failed"]


class Item(BaseModel):
    description: str
    category: str
    amount: Money


class Document(BaseModel):
    name: str
    type: str
    content: str


class Decision(BaseModel):
    decision: DecisionKind
    payout: Money
    reason: str
    policy_section: str
    decided_at: str
    signed_off_by: str | None
    signed_off_at: str | None


class Payment(BaseModel):
    amount: Money
    paid_at: str
    released_by: str


class ClaimSummary(BaseModel):
    claim_id: str
    customer_name: str
    claim_type: str
    summary: str
    submitted_on: str
    amount_claimed: Money
    status: Status
    decision: DecisionKind | None
    payout: Money | None


class ClaimStatus(BaseModel):
    claim_id: str
    status: Status


class ClaimDetail(BaseModel):
    claim_id: str
    policy_id: str
    customer_id: str
    customer_name: str
    claim_type: str
    submitted_on: str
    incident_date: str
    incident_location: str
    summary: str
    story: str
    items: list[Item]
    amount_claimed: Money
    documents: list[Document]
    status: Status
    decision: Decision | None
    payment: Payment | None


class Trip(BaseModel):
    destination: str
    departs_on: str
    returns_on: str
    trip_cost: Money


class Policy(BaseModel):
    policy_id: str
    customer_id: str
    plan: str
    add_ons: list[str]
    purchased_on: str
    sold_through: str
    trip: Trip
    travelers: list[str]
    status: str


class PreviousClaim(BaseModel):
    claim_id: str
    filed_on: str
    incident_date: str
    claim_type: str
    summary: str
    outcome: str
    amount_paid: Money


class ClaimHistory(BaseModel):
    customer_id: str
    previous_claims: list[PreviousClaim]


class Handler(BaseModel):
    handler_id: str
    name: str
    role: str
    email: str
    can_approve_over_limit: bool


class Step(BaseModel):
    id: int
    thread_id: str
    kind: StepKind
    text: str
    at: str


class StepIn(BaseModel):
    thread_id: str
    kind: StepKind
    text: str


class DecisionIn(BaseModel):
    decision: DecisionKind
    payout: Money = Field(ge=0)
    reason: str = Field(min_length=1)
    policy_section: str = Field(min_length=1)


class PaymentIn(BaseModel):
    amount: Money = Field(gt=0)


class SignOffIn(BaseModel):
    handler_id: str


class SectionRef(BaseModel):
    document: str
    number: int
    title: str


class Section(SectionRef):
    text: str


class ReadIn(BaseModel):
    document: str
    number: int


class Read(SectionRef):
    at: str


class TodoItem(BaseModel):
    content: str
    status: TodoStatus


class TodosIn(BaseModel):
    todos: list[TodoItem]


class RunIn(BaseModel):
    cap: int = Field(gt=0)


class Run(BaseModel):
    id: int
    cap: int
    status: RunStatus
    summary: str | None
    started_at: str
    finished_at: str | None
    todos: list[TodoItem]


class RunClaimIn(BaseModel):
    claim_id: str


class Missed(BaseModel):
    claim_ids: list[str]


class FinishIn(BaseModel):
    summary: str = Field(min_length=1)


class RunFailureIn(BaseModel):
    reason: str = Field(min_length=1)


class FailureIn(BaseModel):
    thread_id: str
    reason: str = Field(min_length=1)
