import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { api, ApiError, formatBytes, formatDate, formatMs, type Report, type Review, type Run, type Source, type SourceStatus } from "../api/client";
import ArtifactList from "../components/ArtifactList";
import QualityPanel from "../components/QualityPanel";
import ReviewPanel from "../components/ReviewPanel";
import RunHistory from "../components/RunHistory";
import SchemaTable from "../components/SchemaTable";
import ScoreCard from "../components/ScoreCard";
import ProgressStepper from "../components/ProgressStepper";
import StatusBadge from "../components/StatusBadge";
import { useRunEvents } from "../hooks/useRunEvents";

const CAN_ANALYZE: SourceStatus[] = ["UPLOADED", "FAILED", "REJECTED", "AWAITING_REVIEW"];
const TABS = ["Quality", "Schema", "Artifacts", "History"] as const;
type Tab = (typeof TABS)[number];

export default function SourceDetail() {
  const id = Number(useParams().id);
  const [source, setSource] = useState<Source | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [report, setReport] = useState<Report | null>(null);
  const [runs, setRuns] = useState<Run[]>([]);
  const [reviews, setReviews] = useState<Review[]>([]);
  const [tab, setTab] = useState<Tab>("Quality");
  const { live, local } = useRunEvents(id);

  const load = useCallback(() => {
    api.getSource(id).then(setSource).catch((e) => setError(e.message));
    api.report(id).then(setReport).catch((e) => {
      if (!(e instanceof ApiError && e.status === 404)) setError(e.message);  // 404 = no completed run yet
    });
    api.runs(id).then(setRuns).catch(() => undefined);
    api.reviews(id).then(setReviews).catch(() => undefined);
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
            <ProgressStepper live={live}
              durations={report && report.run.id === live.runId
                ? Object.fromEntries(report.agents.map((a) => [a.agent, a.durationMs])) : undefined} />
            {live.message && (
              <div className={`alert ${live.runStatus === "FAILED" ? "error" : "info"}`}>{live.message}</div>
            )}
            {live.runStatus === "DONE" && source.latestRun?.durationMs != null && (
              <p className="faint">Finished in {formatMs(source.latestRun.durationMs)}.</p>
            )}
          </div>
        </div>
      ) : null}

      {report ? (
        <>
          {report.run.id !== live.runId && live.runId != null && (
            <div className="alert info">Showing the report of run #{report.run.id}, the latest completed analysis.</div>
          )}
          <div className="report-top">
            {report.readiness && <ScoreCard readiness={report.readiness} />}
            <ReviewPanel sourceId={id} status={status} lastReview={report.lastReview} onReviewed={load} />
          </div>
          <div>
            <div className="tabs" role="tablist">
              {TABS.map((t) => (
                <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? "active" : ""} onClick={() => setTab(t)}>
                  {t}{t === "Artifacts" ? ` (${report.artifacts.length})` : t === "History" ? ` (${runs.length})` : ""}
                </button>
              ))}
            </div>
            <div className="tab-body">
              {tab === "Quality" && report.quality && <QualityPanel quality={report.quality} readiness={report.readiness} />}
              {tab === "Schema" && report.schema && <SchemaTable schema={report.schema} />}
              {tab === "Artifacts" && <ArtifactList artifacts={report.artifacts} />}
              {tab === "History" && <RunHistory runs={runs} reviews={reviews} />}
            </div>
          </div>
        </>
      ) : !hasRun && (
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
