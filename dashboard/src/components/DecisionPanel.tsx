import { useState } from "react";
import { getHandlers, signOff, type ClaimDetail, type Handler } from "../api";
import { DECISION_LABELS, money, when } from "../format";
import { usePoll } from "../usePoll";

function SignOffPanel({
  claim,
  handlers,
  onDone,
}: Readonly<{
  claim: ClaimDetail;
  handlers: Handler[] | undefined;
  onDone: () => void;
}>) {
  const [handlerId, setHandlerId] = useState("");
  const [failed, setFailed] = useState(false);
  const payout = claim.decision?.payout ?? 0;

  const submit = () => {
    signOff(claim.claim_id, handlerId)
      .then(onDone)
      .catch(() => {
        setFailed(true);
      });
  };

  return (
    <div className="signoff">
      <p>Payment is on hold until a handler signs off.</p>
      <label>
        Handler{" "}
        <select
          value={handlerId}
          onChange={(event) => {
            setHandlerId(event.target.value);
          }}
        >
          <option value="">Choose a handler</option>
          {handlers
            ?.filter((handler) => handler.can_approve_over_limit)
            .map((handler) => (
              <option key={handler.handler_id} value={handler.handler_id}>
                {handler.name}
              </option>
            ))}
        </select>
      </label>{" "}
      <button type="button" disabled={!handlerId} onClick={submit}>
        Sign off and pay {money(payout)}
      </button>
      {failed ? (
        <p className="alert">The sign-off did not go through.</p>
      ) : null}
    </div>
  );
}

export function DecisionPanel({
  claim,
  onDone,
}: Readonly<{ claim: ClaimDetail; onDone: () => void }>) {
  const { data: handlers } = usePoll(getHandlers, null);
  const { decision, payment } = claim;
  if (!decision) return null;
  const signer = handlers?.find((h) => h.handler_id === decision.signed_off_by);

  return (
    <section className="panel">
      <h2>Decision</h2>
      <p>
        <strong>{DECISION_LABELS[decision.decision]}</strong>
        {decision.decision === "approve" ? (
          <>
            {" "}
            with a payout of{" "}
            <span className="mono">{money(decision.payout)}</span>
          </>
        ) : null}
      </p>
      <p>{decision.reason}</p>
      <p className="muted">
        Policy: {decision.policy_section}. Decided {when(decision.decided_at)}.
      </p>
      {decision.signed_off_by && decision.signed_off_at ? (
        <p className="muted">
          Signed off by {signer?.name ?? decision.signed_off_by},{" "}
          {when(decision.signed_off_at)}.
        </p>
      ) : null}
      {payment ? (
        <p>
          Paid <span className="mono">{money(payment.amount)}</span>,{" "}
          {when(payment.paid_at)}.
        </p>
      ) : null}
      {claim.status === "awaiting_sign_off" ? (
        <SignOffPanel claim={claim} handlers={handlers} onDone={onDone} />
      ) : null}
    </section>
  );
}
