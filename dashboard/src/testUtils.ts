import { vi } from "vitest";
import type { ClaimSummary } from "./api";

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
];
