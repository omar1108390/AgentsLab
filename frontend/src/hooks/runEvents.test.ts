import { applyEvent, initialLive } from "./runEvents";

const run = (events: [string, object][]) => events.reduce((s, [n, d]) => applyEvent(s, n, d), initialLive());

describe("live progress state", () => {
  it("follows a successful run", () => {
    const s = run([
      ["RUN_QUEUED", { run_id: "7" }],
      ["RUN_STARTED", { run_id: "7", attempt: 1 }],
      ["AGENT_STARTED", { run_id: "7", agent: "schema" }],
      ["AGENT_FINISHED", { run_id: "7", agent: "schema", duration_ms: 420 }],
      ["AGENT_STARTED", { run_id: "7", agent: "quality" }],
    ]);
    expect(s.runId).toBe(7);
    expect(s.sourceStatus).toBe("ANALYZING");
    expect(s.steps.schema).toEqual({ state: "done", durationMs: 420 });
    expect(s.steps.quality.state).toBe("running");
    expect(s.steps.readiness.state).toBe("pending");

    const done = applyEvent(s, "RUN_COMPLETED", { run_id: "7", readiness_score: 89 });
    expect(done.runStatus).toBe("DONE");
    expect(done.sourceStatus).toBe("AWAITING_REVIEW");
    expect(Object.values(done.steps).every((x) => x.state === "done")).toBe(true);
    expect(done.readinessScore).toBe(89);
    expect(done.finished).toBe(1);
  });

  it("rebuilds the steps from a status snapshot after a reconnect", () => {
    const s = applyEvent(initialLive(), "status", {
      sourceId: 1, sourceStatus: "ANALYZING", runId: 3, runStatus: "ANALYZING", currentAgent: "readiness",
      step: 3, totalSteps: 4, readinessScore: null, traceUrl: null, errorMessage: null,
    });
    expect([s.steps.schema.state, s.steps.quality.state, s.steps.readiness.state, s.steps.preparation.state])
      .toEqual(["done", "done", "running", "pending"]);
  });

  it("shows retries and failures", () => {
    let s = run([["RUN_STARTED", { run_id: "2", attempt: 1 }], ["AGENT_STARTED", { agent: "schema" }],
                 ["AGENT_FAILED", { agent: "schema", error: "MCP down", retryable: true }],
                 ["RUN_RETRYING", { error: "MCP down", retry_in_s: 5 }]]);
    expect(s.sourceStatus).toBe("QUEUED");
    expect(s.message).toContain("retry in 5 s");
    s = applyEvent(s, "RUN_STARTED", { attempt: 2 });
    expect(s.steps.schema.state).toBe("pending");
    expect(s.message).toBe("Retry: attempt 2");
    s = applyEvent(s, "RUN_FAILED", { error: "Gave up after 3 attempts" });
    expect(s.runStatus).toBe("FAILED");
    expect(s.message).toBe("Gave up after 3 attempts");
    expect(s.finished).toBe(1);
  });

  it("ignores unknown agents and events", () => {
    const s = initialLive();
    expect(applyEvent(s, "AGENT_STARTED", { agent: "hacker" })).toBe(s);
    expect(applyEvent(s, "SOMETHING", {})).toBe(s);
  });
});
