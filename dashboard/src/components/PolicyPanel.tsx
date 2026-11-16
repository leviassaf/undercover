import { useCallback } from "react";
import { getHistory, getPolicy } from "../api";
import { claimType, money } from "../format";
import { usePoll } from "../usePoll";

export function PolicyPanel({ policyId }: Readonly<{ policyId: string }>) {
  const load = useCallback(() => getPolicy(policyId), [policyId]);
  const { data: policy } = usePoll(load, null);

  return (
    <section className="panel">
      <h2>Policy</h2>
      {policy ? (
        <>
          <p>
            <span className="mono">{policy.policy_id}</span>,{" "}
            <strong>{claimType(policy.plan)}</strong> plan
            {policy.add_ons.length > 0
              ? `, with ${policy.add_ons.map(claimType).join(", ").toLowerCase()}`
              : ", no add-ons"}
          </p>
          <p>
            {policy.trip.destination}, {policy.trip.departs_on} to{" "}
            {policy.trip.returns_on}. Trip cost{" "}
            <span className="mono">{money(policy.trip.trip_cost)}</span>.
          </p>
          <p className="muted">
            Bought {policy.purchased_on}. Travelers:{" "}
            {policy.travelers.join(", ")}.
          </p>
        </>
      ) : (
        <p className="muted">Loading...</p>
      )}
    </section>
  );
}

export function HistoryPanel({ customerId }: Readonly<{ customerId: string }>) {
  const load = useCallback(() => getHistory(customerId), [customerId]);
  const { data: history } = usePoll(load, null);

  return (
    <section className="panel">
      <h2>Claim history</h2>
      {history?.previous_claims.length === 0 ? (
        <p className="muted">No earlier claims.</p>
      ) : null}
      <ul>
        {history?.previous_claims.map((claim) => (
          <li key={claim.claim_id}>
            <span className="mono">{claim.claim_id}</span>, {claim.filed_on}:{" "}
            {claim.summary} ({claim.outcome}, {money(claim.amount_paid)})
          </li>
        ))}
      </ul>
    </section>
  );
}
