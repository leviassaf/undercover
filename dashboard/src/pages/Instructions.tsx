import { getClaimInstructions, getQueueInstructions } from "../api";
import { usePoll } from "../usePoll";

export function Instructions() {
  const { data: queue } = usePoll(getQueueInstructions, null);
  const { data: claim } = usePoll(getClaimInstructions, null);

  return (
    <>
      <h1>Agent instructions</h1>
      <p className="muted">
        Read only. The queue agent runs the queue and hands each claim to a
        claim agent. The claim agent looks up the policy wording and the claims
        manual as it works.
      </p>
      <section className="panel">
        <h2>Queue agent</h2>
        <pre className="doc">{queue ?? "Loading..."}</pre>
      </section>
      <section className="panel">
        <h2>Claim agent</h2>
        <pre className="doc">{claim ?? "Loading..."}</pre>
      </section>
    </>
  );
}
