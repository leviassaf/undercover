import { vi } from "vitest";
import type {
  ClaimDetail,
  ClaimSummary,
  Decision,
  Handler,
  Policy,
  Read,
  Run,
  Step,
} from "./api";

export function stubApi(routes: Record<string, unknown>) {
  const fetchMock = vi.fn((...args: [string, RequestInit?]) => {
    const path = args[0];
    if (!(path in routes)) {
      return Promise.resolve(new Response("", { status: 404 }));
    }
    const body = routes[path];
    return Promise.resolve(
      typeof body === "string" ? new Response(body) : Response.json(body),
    );
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export const CLAIMS: ClaimSummary[] = [
  {
    claim_id: "CLM-1001",
    customer_name: "Maya Patel",
    claim_type: "trip_delay",
    summary: "Flight home canceled by the airline",
    submitted_on: "2026-06-24",
    amount_claimed: 420,
    status: "waiting",
    decision: null,
    payout: null,
  },
  {
    claim_id: "CLM-1002",
    customer_name: "Tom Becker",
    claim_type: "baggage",
    summary: "Suitcase lost on a connecting flight",
    submitted_on: "2026-07-20",
    amount_claimed: 1900,
    status: "in_progress",
    decision: null,
    payout: null,
  },
  {
    claim_id: "CLM-1003",
    customer_name: "Ana Souza",
    claim_type: "emergency_medical",
    summary: "Broken wrist in Lisbon",
    submitted_on: "2026-07-02",
    amount_claimed: 2400,
    status: "awaiting_sign_off",
    decision: "approve",
    payout: 1250,
  },
  {
    claim_id: "CLM-1004",
    customer_name: "Sam Lee",
    claim_type: "baggage",
    summary: "Phone stolen from a beach bag",
    submitted_on: "2026-07-05",
    amount_claimed: 800,
    status: "decided",
    decision: "decline",
    payout: 0,
  },
  {
    claim_id: "CLM-1006",
    customer_name: "Lena Fischer",
    claim_type: "emergency_medical",
    summary: "Stomach infection in Vienna",
    submitted_on: "2026-07-09",
    amount_claimed: 425,
    status: "left_for_handler",
    decision: null,
    payout: null,
  },
];

const DECISION: Decision = {
  decision: "approve",
  payout: 1250,
  reason: "The injury is covered and the bill is itemized.",
  policy_section: "Section 7, Emergency Medical",
  decided_at: "2026-11-16T18:00:00+00:00",
  signed_off_by: null,
  signed_off_at: null,
};

export const DETAIL: ClaimDetail = {
  claim_id: "CLM-1003",
  policy_id: "POL-2003",
  customer_id: "CUS-3003",
  customer_name: "Ana Souza",
  claim_type: "emergency_medical",
  submitted_on: "2026-07-02",
  incident_date: "2026-06-25",
  incident_location: "Lisbon, Portugal",
  summary: "Broken wrist in Lisbon",
  story: "I fell on the steps of the hotel and broke my wrist.",
  items: [
    { description: "Hospital visit", category: "medical", amount: 1800 },
    { description: "Cast and follow-up", category: "medical", amount: 600 },
  ],
  amount_claimed: 2400,
  documents: [
    { name: "Hospital bill", type: "receipt", content: "Total: $2,400.00" },
  ],
  status: "awaiting_sign_off",
  decision: DECISION,
  payment: null,
};

export const DECIDED: ClaimDetail = {
  ...DETAIL,
  status: "decided",
  decision: {
    ...DECISION,
    signed_off_by: "HND-01",
    signed_off_at: "2026-11-16T18:10:00+00:00",
  },
  payment: {
    amount: 1250,
    paid_at: "2026-11-16T18:10:00+00:00",
    released_by: "HND-01",
  },
};

export const WAITING: ClaimDetail = {
  ...DETAIL,
  status: "waiting",
  decision: null,
};

export const RUN: Run = {
  id: 1,
  cap: 3,
  status: "running",
  summary: null,
  started_at: "2026-11-16T17:00:00+00:00",
  finished_at: null,
  todos: [
    { content: "CLM-1001 trip delay", status: "done" },
    { content: "CLM-1002 baggage", status: "in_progress" },
    { content: "CLM-1003 medical", status: "todo" },
    { content: "CLM-1006 medical", status: "left_for_handler" },
  ],
};

export const READS: Read[] = [
  {
    document: "policy-wording",
    number: 3,
    title: "Trip Delay",
    at: "2026-11-16T17:59:02+00:00",
  },
  {
    document: "claims-manual",
    number: 10,
    title: "Meals without receipts",
    at: "2026-11-16T17:59:05+00:00",
  },
];

export const STEPS: Step[] = [
  {
    id: 1,
    thread_id: "t1",
    kind: "tool_call",
    text: 'get_claim({"claim_id": "CLM-1003"})',
    at: "2026-11-16T17:59:00+00:00",
  },
  {
    id: 2,
    thread_id: "t1",
    kind: "tool_result",
    text: "the claim as the backend sent it",
    at: "2026-11-16T17:59:01+00:00",
  },
];

export const POLICY: Policy = {
  policy_id: "POL-2003",
  plan: "premium",
  add_ons: ["electronics_plus"],
  purchased_on: "2026-05-04",
  trip: {
    destination: "Lisbon, Portugal",
    departs_on: "2026-06-22",
    returns_on: "2026-07-01",
    trip_cost: 2900,
  },
  travelers: ["Ana Souza"],
};

export const HANDLERS: Handler[] = [
  {
    handler_id: "HND-01",
    name: "Dana Whitfield",
    role: "Senior Claims Handler",
    can_approve_over_limit: true,
  },
  {
    handler_id: "HND-02",
    name: "Marcus Oyelaran",
    role: "Claims Handler",
    can_approve_over_limit: true,
  },
];

export const CLAIM_ROUTES = {
  "/api/claims/CLM-1003": DETAIL,
  "/api/claims/CLM-1003/steps": STEPS,
  "/api/claims/CLM-1003/reads": READS,
  "/api/policies/POL-2003": POLICY,
  "/api/customers/CUS-3003/claim-history": {
    previous_claims: [
      {
        claim_id: "CLM-0300",
        filed_on: "2025-01-10",
        claim_type: "baggage_delay",
        summary: "Bag arrived late",
        outcome: "approved",
        amount_paid: 120,
      },
    ],
  },
  "/api/handlers": HANDLERS,
};
