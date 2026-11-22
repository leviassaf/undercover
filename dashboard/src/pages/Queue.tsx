import { useState } from "react";
import { getClaims, type Status } from "../api";
import { RunPanel } from "../components/RunPanel";
import { StatusChip } from "../components/StatusChip";
import {
  claimType,
  DECISION_LABELS,
  money,
  STATUS_LABELS,
  STATUSES,
} from "../format";
import { usePoll } from "../usePoll";

const REFRESH_MS = 3000;

export function Queue() {
  const { data: claims, failed } = usePoll(getClaims, REFRESH_MS);
  const [filter, setFilter] = useState<Status | null>(null);

  if (!claims) {
    return <p>{failed ? "The queue could not be loaded." : "Loading..."}</p>;
  }

  const count = (status: Status) =>
    claims.filter((claim) => claim.status === status).length;
  const shown = filter
    ? claims.filter((claim) => claim.status === filter)
    : claims;

  return (
    <>
      <h1>Claims queue</h1>
      <RunPanel />
      <div className="tiles">
        {STATUSES.map((status) => (
          <button
            key={status}
            type="button"
            className="tile panel"
            aria-pressed={filter === status}
            onClick={() => {
              setFilter(filter === status ? null : status);
            }}
          >
            <span className={`dot chip-${status}`} />
            <span className="tile-count mono">{count(status)}</span>
            <span>{STATUS_LABELS[status]}</span>
          </button>
        ))}
      </div>
      <div className="panel">
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Customer</th>
              <th>Type</th>
              <th>Summary</th>
              <th className="num">Claimed</th>
              <th>Status</th>
              <th>Decision</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((claim) => (
              <tr key={claim.claim_id}>
                <td>
                  <a className="mono" href={`#/claims/${claim.claim_id}`}>
                    {claim.claim_id}
                  </a>
                </td>
                <td>{claim.customer_name}</td>
                <td>{claimType(claim.claim_type)}</td>
                <td>{claim.summary}</td>
                <td className="num mono">{money(claim.amount_claimed)}</td>
                <td>
                  <StatusChip status={claim.status} />
                </td>
                <td>
                  {claim.decision ? (
                    <>
                      {DECISION_LABELS[claim.decision]}
                      {claim.decision === "approve" && claim.payout !== null ? (
                        <span className="mono"> {money(claim.payout)}</span>
                      ) : null}
                    </>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
