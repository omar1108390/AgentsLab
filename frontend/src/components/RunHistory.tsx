import { formatDate, formatMs, type Review, type Run } from "../api/client";
import { ReadinessBadge } from "./StatusBadge";

const RUN_TONE: Record<string, string> = { QUEUED: "info", ANALYZING: "accent", DONE: "ok", FAILED: "bad" };

export default function RunHistory({ runs, reviews }: { runs: Run[]; reviews: Review[] }) {
  return (
    <div className="stack">
      <h2>Run history</h2>
      <div className="card">
        <table>
          <thead>
            <tr><th>Run</th><th>Status</th><th className="num">Score</th><th className="num">Duration</th><th>Queued</th><th>Trace</th></tr>
          </thead>
          <tbody>
            {runs.map((r) => (
              <tr key={r.id}>
                <td>#{r.id}{r.attempt > 1 && <div className="faint">attempt {r.attempt}</div>}</td>
                <td>
                  <span className={`badge ${RUN_TONE[r.status] ?? ""}`}>{r.status}</span>
                  {r.errorMessage && r.status === "FAILED" && <div className="faint" style={{ maxWidth: 380 }}>{r.errorMessage}</div>}
                </td>
                <td className="num">
                  {r.readinessScore != null ? <div className="row" style={{ justifyContent: "flex-end" }}>
                    <strong>{r.readinessScore}</strong><ReadinessBadge status={r.readinessStatus} /></div> : <span className="faint">–</span>}
                </td>
                <td className="num">{formatMs(r.durationMs)}</td>
                <td className="muted">{formatDate(r.queuedAt)}</td>
                <td>
                  {r.traceUrl ? <a href={r.traceUrl} target="_blank" rel="noreferrer">Open trace ↗</a>
                    : <span className="faint" title="Set LANGFUSE_* keys to record traces">not traced</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {reviews.length > 0 && (
        <>
          <h3>Reviews</h3>
          <div className="card">
            <table>
              <thead><tr><th>Decision</th><th>Run</th><th>Comment</th><th>Date</th></tr></thead>
              <tbody>
                {reviews.map((v) => (
                  <tr key={v.id}>
                    <td><span className={`badge ${v.decision === "APPROVED" ? "ok" : "bad"}`}>{v.decision}</span></td>
                    <td>{v.runId ? `#${v.runId}` : "–"}</td>
                    <td>{v.comment || <span className="faint">–</span>}</td>
                    <td className="muted">{formatDate(v.reviewedAt)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
