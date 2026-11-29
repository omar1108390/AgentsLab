import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { api, formatBytes, formatDate, formatMs, type Source, type SourceStatus } from "../api/client";
import ProgressStepper from "../components/ProgressStepper";
import StatusBadge from "../components/StatusBadge";
import { useRunEvents } from "../hooks/useRunEvents";

const CAN_ANALYZE: SourceStatus[] = ["UPLOADED", "FAILED", "REJECTED", "AWAITING_REVIEW"];

export default function SourceDetail() {
  const id = Number(useParams().id);
  const [source, setSource] = useState<Source | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const { live, local } = useRunEvents(id);

  const load = useCallback(() => {
    api.getSource(id).then(setSource).catch((e) => setError(e.message));
  }, [id]);

  useEffect(load, [load]);
  // a run just ended: reload the source (and, below, the report)
  useEffect(() => {
    if (live.finished > 0) load();
  }, [live.finished, load]);

  if (error) return <div className="alert error">{error} · <Link to="/">Back to sources</Link></div>;
  if (!source) return <div className="empty">Loading…</div>;

  const status = live.sourceStatus ?? source.status;
  const running = status === "QUEUED" || status === "ANALYZING";
  const hasRun = live.runId != null || source.latestRun != null;

  const analyze = async () => {
    setStarting(true);
    setActionError(null);
    try {
      const r = await api.analyze(id);
      local("RUN_QUEUED", { run_id: r.runId });
    } catch (e) {
      setActionError((e as Error).message);
    } finally {
      setStarting(false);
    }
  };

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <div className="faint"><Link to="/">Sources</Link> / #{source.id}</div>
          <div className="row" style={{ marginTop: 4 }}>
            <h1>{source.name}</h1>
            <StatusBadge status={status} />
          </div>
          <p className="sub">
            {source.sourceType === "API" ? <>Imported from <a href={source.originalUrl ?? "#"} target="_blank" rel="noreferrer">{source.originalUrl}</a></> : "Uploaded file"}
            {" · "}<span className="mono">{source.fileName}</span> · {formatBytes(source.sizeBytes)} · added {formatDate(source.createdAt)}
          </p>
        </div>
        <button className="btn primary" onClick={analyze} disabled={starting || running || !CAN_ANALYZE.includes(status)}>
          {running ? "Analysis running…" : starting ? "Queuing…" : hasRun ? "Re-analyze" : "Analyze"}
        </button>
      </div>

      {actionError && <div className="alert error">{actionError}</div>}

      {hasRun ? (
        <div className="card">
          <div className="card-head">
            <h2>Agent pipeline</h2>
            {live.runId && <span className="faint">run #{live.runId}{live.attempt > 1 ? ` · attempt ${live.attempt}` : ""}</span>}
            <span className="hint">
              {live.connected ? <span className="badge ok live">Live</span> : <span className="badge">Reconnecting…</span>}
            </span>
          </div>
          <div className="card-body stack">
            <ProgressStepper live={live} />
            {live.message && (
              <div className={`alert ${live.runStatus === "FAILED" ? "error" : "info"}`}>{live.message}</div>
            )}
            {live.runStatus === "DONE" && source.latestRun?.durationMs != null && (
              <p className="faint">Finished in {formatMs(source.latestRun.durationMs)}.</p>
            )}
          </div>
        </div>
      ) : (
        <div className="card">
          <div className="empty">
            <h2>Not analyzed yet</h2>
            <p>Start the analysis: four AI agents inspect the structure, check the quality,
              score the readiness and generate the integration files. Progress is shown here live.</p>
          </div>
        </div>
      )}
    </div>
  );
}
