import type { Step, StepKind } from "../api";
import { when } from "../format";

const KIND_LABELS: Record<StepKind, string> = {
  tool_call: "Tool call",
  tool_result: "Result",
  message: "Message",
  error: "Problem",
};

export function StepsPanel({ steps }: Readonly<{ steps: Step[] }>) {
  return (
    <section className="panel">
      <h2>What the agent did</h2>
      {steps.length === 0 ? (
        <p className="muted">The agent has not started on this claim.</p>
      ) : null}
      <ol className="steps">
        {steps.map((step) => (
          <li key={step.id}>
            <span className={`step-kind step-${step.kind}`}>
              {KIND_LABELS[step.kind]}
            </span>{" "}
            <span className="muted">{when(step.at)}</span>
            <pre className="mono">{step.text}</pre>
          </li>
        ))}
      </ol>
    </section>
  );
}
