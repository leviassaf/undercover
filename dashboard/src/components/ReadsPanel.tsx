import type { Read } from "../api";
import { when } from "../format";

export function ReadsPanel({ reads }: Readonly<{ reads: Read[] }>) {
  return (
    <section className="panel">
      <h2>What the agent read</h2>
      {reads.length === 0 ? (
        <p className="muted">The agent has not read any sections.</p>
      ) : (
        <ol className="reads">
          {reads.map((read, index) => (
            <li
              key={`${String(index)}-${read.document}-${String(read.number)}`}
            >
              {read.document === "policy-wording"
                ? "Policy wording"
                : "Claims manual"}
              , section <span className="mono">{read.number}</span>,{" "}
              {read.title} <span className="muted">{when(read.at)}</span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
