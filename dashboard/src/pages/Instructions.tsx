import { getInstructions, getPolicyWording } from "../api";
import { usePoll } from "../usePoll";

export function Instructions() {
  const { data: instructions } = usePoll(getInstructions, null);
  const { data: wording } = usePoll(getPolicyWording, null);

  return (
    <>
      <h1>Agent instructions</h1>
      <p className="muted">
        Read only. The agent works from these instructions and the policy
        wording below.
      </p>
      <section className="panel">
        <h2>Instructions</h2>
        <pre className="doc">{instructions ?? "Loading..."}</pre>
      </section>
      <section className="panel">
        <h2>Policy wording</h2>
        <pre className="doc">{wording ?? "Loading..."}</pre>
      </section>
    </>
  );
}
