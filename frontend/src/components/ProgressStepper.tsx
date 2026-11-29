import { formatMs } from "../api/client";
import { AGENTS, type Agent, type LiveState } from "../hooks/runEvents";

const INFO: Record<Agent, { title: string; text: string }> = {
  schema: { title: "Schema Agent", text: "Types, keys and structure" },
  quality: { title: "Quality Agent", text: "Missing values, duplicates, invalid values" },
  readiness: { title: "Readiness Agent", text: "Score and recommendations" },
  preparation: { title: "Preparation Agent", text: "SQL, config and documentation" },
};

export default function ProgressStepper({ live }: { live: LiveState }) {
  const queued = live.runStatus === "QUEUED";
  return (
    <div>
      <ol className="stepper" aria-label="Analysis progress">
        {AGENTS.map((a, i) => {
          const step = live.steps[a];
          return (
            <li key={a} className={`step ${step.state}`} aria-current={step.state === "running" ? "step" : undefined}>
              <div className="step-marker" aria-hidden>
                {step.state === "done" ? "✓" : step.state === "failed" ? "✕" : step.state === "running" ? <span className="spinner" /> : i + 1}
              </div>
              <div className="step-text">
                <strong>{INFO[a].title}</strong>
                <span>{INFO[a].text}</span>
                <span className="step-time">
                  {step.state === "running" ? "Running…" : step.state === "done" ? formatMs(step.durationMs) :
                    step.state === "failed" ? "Failed" : queued ? "Waiting for a worker" : "Pending"}
                </span>
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
