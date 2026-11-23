import { getCurrentRun } from "../api";
import { RUN_LABELS, TODO_LABELS } from "../format";
import { usePoll } from "../usePoll";

const REFRESH_MS = 3000;

export function RunPanel() {
  const { data: run } = usePoll(getCurrentRun, REFRESH_MS);
  if (!run) return null;

  return (
    <section className="panel" aria-label="Current run">
      <h2>
        Current run{" "}
        <span className={`chip chip-run-${run.status}`}>
          {RUN_LABELS[run.status]}
        </span>
      </h2>
      <p className="muted">
        Up to <span className="mono">{run.cap}</span>{" "}
        {run.cap === 1 ? "claim" : "claims"}.
      </p>
      {run.todos.length === 0 ? (
        <p className="muted">The agent has not written its to-do list yet.</p>
      ) : (
        <ul className="todos">
          {run.todos.map((todo) => (
            <li key={todo.content}>
              <span className={`chip chip-todo-${todo.status}`}>
                {TODO_LABELS[todo.status]}
              </span>{" "}
              {todo.content}
            </li>
          ))}
        </ul>
      )}
      {run.status === "finished" && run.summary ? (
        <>
          <h2 className="spaced">Summary</h2>
          <p className="summary">{run.summary}</p>
        </>
      ) : null}
      {run.status === "failed" && run.summary ? (
        <>
          <h2 className="spaced">Problem</h2>
          <p className="summary">{run.summary}</p>
        </>
      ) : null}
    </section>
  );
}
