// Pure state machine for the live progress of a source (unit-tested, no React).
import type { RunStatus, SourceStatus, Status } from "../api/client";

export const AGENTS = ["schema", "quality", "readiness", "preparation"] as const;
export type Agent = (typeof AGENTS)[number];
export type StepState = "pending" | "running" | "done" | "failed";

export interface Step {
  state: StepState;
  durationMs?: number;
  error?: string;
}

export interface LiveState {
  connected: boolean;
  sourceStatus: SourceStatus | null;
  runId: number | null;
  runStatus: RunStatus | null;
  steps: Record<Agent, Step>;
  attempt: number;
  message: string | null;
  readinessScore: number | null;
  /** Incremented when a run ends (completed or failed): the page reloads its data. */
  finished: number;
}

export const pendingSteps = (): Record<Agent, Step> =>
  ({ schema: { state: "pending" }, quality: { state: "pending" }, readiness: { state: "pending" }, preparation: { state: "pending" } });

export const initialLive = (): LiveState => ({
  connected: false, sourceStatus: null, runId: null, runStatus: null, steps: pendingSteps(),
  attempt: 1, message: null, readinessScore: null, finished: 0,
});

const isAgent = (a: unknown): a is Agent => typeof a === "string" && (AGENTS as readonly string[]).includes(a);
const num = (v: unknown): number | null => (v == null || v === "" || Number.isNaN(Number(v)) ? null : Number(v));

/** Steps implied by a status snapshot (sent first on every SSE (re)connection). */
function stepsFromStatus(s: Status): Record<Agent, Step> {
  const steps = pendingSteps();
  if (s.runStatus === "DONE") {
    AGENTS.forEach((a) => (steps[a] = { state: "done" }));
  } else if (s.runStatus === "ANALYZING" || s.runStatus === "FAILED") {
    const current = isAgent(s.currentAgent) ? AGENTS.indexOf(s.currentAgent) : -1;
    AGENTS.forEach((a, i) => {
      if (i < current) steps[a] = { state: "done" };
      else if (i === current) steps[a] = { state: s.runStatus === "FAILED" ? "failed" : "running" };
    });
  }
  return steps;
}

export function applyEvent(state: LiveState, name: string, data: any): LiveState {
  const runId = num(data?.run_id ?? data?.runId) ?? state.runId;
  switch (name) {
    case "status": {
      const s = data as Status;
      return {
        ...state, sourceStatus: s.sourceStatus, runId: s.runId, runStatus: s.runStatus,
        steps: stepsFromStatus(s), readinessScore: s.readinessScore,
        message: s.runStatus === "FAILED" ? s.errorMessage : null,
      };
    }
    case "RUN_QUEUED":
      return { ...state, runId, runStatus: "QUEUED", sourceStatus: "QUEUED", steps: pendingSteps(), message: null,
               readinessScore: null };
    case "RUN_STARTED": {
      const attempt = num(data?.attempt) ?? 1;
      return { ...state, runId, runStatus: "ANALYZING", sourceStatus: "ANALYZING", steps: pendingSteps(), attempt,
               message: attempt > 1 ? `Retry: attempt ${attempt}` : null };
    }
    case "AGENT_STARTED":
    case "AGENT_FINISHED":
    case "AGENT_FAILED": {
      if (!isAgent(data?.agent)) return state;
      const step: Step = name === "AGENT_STARTED" ? { state: "running" }
        : name === "AGENT_FINISHED" ? { state: "done", durationMs: num(data.duration_ms) ?? undefined }
        : { state: "failed", durationMs: num(data.duration_ms) ?? undefined, error: data.error };
      const message = name === "AGENT_FAILED" && data.retryable ? `Temporary error in the ${data.agent} agent: ${data.error}` : state.message;
      return { ...state, runId, runStatus: "ANALYZING", steps: { ...state.steps, [data.agent]: step }, message };
    }
    case "RUN_RETRYING":
      return { ...state, runId, runStatus: "QUEUED", sourceStatus: "QUEUED",
               message: `Temporary error, the run goes back to the queue${data?.retry_in_s ? ` (retry in ${data.retry_in_s} s)` : ""}: ${data?.error ?? ""}` };
    case "RUN_COMPLETED": {
      const steps = { ...state.steps };
      AGENTS.forEach((a) => (steps[a] = { ...steps[a], state: "done" }));
      return { ...state, runId, runStatus: "DONE", sourceStatus: "AWAITING_REVIEW", steps, message: null,
               readinessScore: num(data?.readiness_score), finished: state.finished + 1 };
    }
    case "RUN_FAILED":
      return { ...state, runId, runStatus: "FAILED", sourceStatus: "FAILED", message: data?.error ?? data?.message ?? "The analysis failed",
               finished: state.finished + 1 };
    case "REVIEW_APPROVED":
      return { ...state, sourceStatus: "APPROVED" };
    case "REVIEW_REJECTED":
      return { ...state, sourceStatus: "REJECTED" };
    default:
      return state;
  }
}

export const EVENT_NAMES = [
  "status", "RUN_QUEUED", "RUN_STARTED", "AGENT_STARTED", "AGENT_FINISHED", "AGENT_FAILED",
  "RUN_RETRYING", "RUN_COMPLETED", "RUN_FAILED", "REVIEW_APPROVED", "REVIEW_REJECTED",
];
