export type Status =
  | "waiting"
  | "in_progress"
  | "awaiting_sign_off"
  | "decided"
  | "left_for_handler";
export type DecisionKind = "approve" | "decline" | "refer";
export type StepKind = "tool_call" | "tool_result" | "message" | "error";
export type TodoStatus = "todo" | "in_progress" | "done" | "left_for_handler";
export type RunStatus = "running" | "finished" | "stopped";

export interface ClaimSummary {
  claim_id: string;
  customer_name: string;
  claim_type: string;
  summary: string;
  submitted_on: string;
  amount_claimed: number;
  status: Status;
  decision: DecisionKind | null;
  payout: number | null;
}

export interface Item {
  description: string;
  category: string;
  amount: number;
}

export interface Document {
  name: string;
  type: string;
  content: string;
}

export interface Decision {
  decision: DecisionKind;
  payout: number;
  reason: string;
  policy_section: string;
  decided_at: string;
  signed_off_by: string | null;
  signed_off_at: string | null;
}

export interface Payment {
  amount: number;
  paid_at: string;
  released_by: string;
}

export interface ClaimDetail {
  claim_id: string;
  policy_id: string;
  customer_id: string;
  customer_name: string;
  claim_type: string;
  submitted_on: string;
  incident_date: string;
  incident_location: string;
  summary: string;
  story: string;
  items: Item[];
  amount_claimed: number;
  documents: Document[];
  status: Status;
  decision: Decision | null;
  payment: Payment | null;
}

export interface Policy {
  policy_id: string;
  plan: string;
  add_ons: string[];
  purchased_on: string;
  trip: {
    destination: string;
    departs_on: string;
    returns_on: string;
    trip_cost: number;
  };
  travelers: string[];
}

export interface PreviousClaim {
  claim_id: string;
  filed_on: string;
  claim_type: string;
  summary: string;
  outcome: string;
  amount_paid: number;
}

export interface ClaimHistory {
  previous_claims: PreviousClaim[];
}

export interface Handler {
  handler_id: string;
  name: string;
  role: string;
  can_approve_over_limit: boolean;
}

export interface Step {
  id: number;
  thread_id: string;
  kind: StepKind;
  text: string;
  at: string;
}

export interface Read {
  document: string;
  number: number;
  title: string;
  at: string;
}

export interface Todo {
  content: string;
  status: TodoStatus;
}

export interface Run {
  id: number;
  cap: number;
  status: RunStatus;
  summary: string | null;
  started_at: string;
  finished_at: string | null;
  todos: Todo[];
}

async function request(path: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(path, init);
  if (!response.ok) {
    throw new Error(`${path} returned ${String(response.status)}`);
  }
  return response;
}

async function getJson<T>(path: string): Promise<T> {
  return (await (await request(path)).json()) as T;
}

async function getText(path: string): Promise<string> {
  return (await request(path)).text();
}

export const getClaims = () => getJson<ClaimSummary[]>("/api/claims");
export const getClaim = (id: string) =>
  getJson<ClaimDetail>(`/api/claims/${id}`);
export const getSteps = (id: string) =>
  getJson<Step[]>(`/api/claims/${id}/steps`);
export const getReads = (id: string) =>
  getJson<Read[]>(`/api/claims/${id}/reads`);
export const getCurrentRun = () => getJson<Run | null>("/api/runs/current");
export const getPolicy = (id: string) => getJson<Policy>(`/api/policies/${id}`);
export const getHistory = (customerId: string) =>
  getJson<ClaimHistory>(`/api/customers/${customerId}/claim-history`);
export const getHandlers = () => getJson<Handler[]>("/api/handlers");
export const getQueueInstructions = () => getText("/api/instructions/queue");
export const getClaimInstructions = () => getText("/api/instructions/claim");

export async function signOff(
  claimId: string,
  handlerId: string,
): Promise<void> {
  await request(`/api/claims/${claimId}/sign-off`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ handler_id: handlerId }),
  });
}
