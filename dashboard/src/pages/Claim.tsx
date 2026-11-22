import { useCallback } from "react";
import {
  getClaim,
  getReads,
  getSteps,
  type ClaimDetail,
  type Read,
  type Step,
} from "../api";
import { DecisionPanel } from "../components/DecisionPanel";
import { HistoryPanel, PolicyPanel } from "../components/PolicyPanel";
import { ReadsPanel } from "../components/ReadsPanel";
import { StatusChip } from "../components/StatusChip";
import { StepsPanel } from "../components/StepsPanel";
import { claimType, money } from "../format";
import { usePoll } from "../usePoll";

const REFRESH_MS = 2000;

interface Loaded {
  claim: ClaimDetail;
  steps: Step[];
  reads: Read[];
}

const isActive = ({ claim }: Loaded) =>
  claim.status === "waiting" || claim.status === "in_progress";

function ClaimBody({ claim }: Readonly<{ claim: ClaimDetail }>) {
  return (
    <section className="panel">
      <h2>Claim</h2>
      <p>{claim.story}</p>
      <table>
        <thead>
          <tr>
            <th>Item</th>
            <th>Category</th>
            <th className="num">Amount</th>
          </tr>
        </thead>
        <tbody>
          {claim.items.map((item) => (
            <tr key={item.description}>
              <td>{item.description}</td>
              <td>{item.category}</td>
              <td className="num mono">{money(item.amount)}</td>
            </tr>
          ))}
          <tr>
            <td colSpan={2}>
              <strong>Total claimed</strong>
            </td>
            <td className="num mono">
              <strong>{money(claim.amount_claimed)}</strong>
            </td>
          </tr>
        </tbody>
      </table>
      <h2 className="spaced">Documents</h2>
      <ul>
        {claim.documents.map((document) => (
          <li key={document.name}>
            <strong>{document.name}</strong>{" "}
            <span className="muted">({document.type})</span>
            <br />
            {document.content}
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Claim({ id }: Readonly<{ id: string }>) {
  const load = useCallback(async (): Promise<Loaded> => {
    const [claim, steps, reads] = await Promise.all([
      getClaim(id),
      getSteps(id),
      getReads(id),
    ]);
    return { claim, steps, reads };
  }, [id]);
  const { data, failed, reload } = usePoll(load, REFRESH_MS, isActive);

  if (!data) {
    return <p>{failed ? "This claim could not be loaded." : "Loading..."}</p>;
  }
  const { claim, steps, reads } = data;

  return (
    <>
      <p>
        <a href="#/">Back to the queue</a>
      </p>
      <h1>
        <span className="mono">{claim.claim_id}</span>{" "}
        <StatusChip status={claim.status} />
      </h1>
      <p className="muted">
        {claim.customer_name}. {claimType(claim.claim_type)} on{" "}
        {claim.incident_date}, {claim.incident_location}.
      </p>
      <ClaimBody claim={claim} />
      {claim.status === "left_for_handler" ? (
        <section className="panel">
          <h2>Left for a handler</h2>
          <p>
            The agent could not finish this claim after two tries. A handler
            needs to decide it. The problems are listed below.
          </p>
        </section>
      ) : null}
      <DecisionPanel claim={claim} onDone={reload} />
      <StepsPanel steps={steps} />
      <ReadsPanel reads={reads} />
      <PolicyPanel policyId={claim.policy_id} />
      <HistoryPanel customerId={claim.customer_id} />
    </>
  );
}
