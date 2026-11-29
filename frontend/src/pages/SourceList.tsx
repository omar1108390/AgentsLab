import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { api, formatBytes, formatDate, type Source } from "../api/client";
import StatusBadge, { ReadinessBadge } from "../components/StatusBadge";

const ACTIVE = new Set(["QUEUED", "ANALYZING"]);

export default function SourceList() {
  const [sources, setSources] = useState<Source[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    const load = () =>
      api.listSources()
        .then((s) => {
          if (cancelled) return;
          setSources(s);
          setError(null);
          // keep the list fresh while something is being analyzed
          if (s.some((x) => ACTIVE.has(x.status))) timer = setTimeout(load, 3000);
        })
        .catch((e) => !cancelled && setError(e.message));
    load();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, []);

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Data sources</h1>
          <p className="sub">Every dataset registered for onboarding, with its analysis and review status.</p>
        </div>
        <Link to="/new" className="btn primary">+ New source</Link>
      </div>

      {error && <div className="alert error">{error}</div>}

      <div className="card">
        {sources === null && !error && <div className="empty">Loading…</div>}
        {sources?.length === 0 && (
          <div className="empty">
            <h2>No data sources yet</h2>
            <p>Upload a CSV or JSON file, or import a REST API, to start an analysis.</p>
            <p style={{ marginTop: 16 }}><Link to="/new" className="btn primary">Add a data source</Link></p>
          </div>
        )}
        {sources && sources.length > 0 && (
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Type</th>
                <th>Status</th>
                <th className="num">Readiness</th>
                <th className="num">Size</th>
                <th>Added</th>
              </tr>
            </thead>
            <tbody>
              {sources.map((s) => (
                <tr key={s.id} className="clickable" onClick={() => navigate(`/sources/${s.id}`)}>
                  <td>
                    <Link to={`/sources/${s.id}`} onClick={(e) => e.stopPropagation()}><strong>{s.name}</strong></Link>
                    {s.fileName !== s.name && <div className="faint mono">{s.fileName}</div>}
                  </td>
                  <td><span className="badge plain">{s.sourceType === "API" ? "REST API" : s.format}</span></td>
                  <td><StatusBadge status={s.status} /></td>
                  <td className="num">
                    {s.latestRun?.readinessScore != null ? (
                      <div className="row" style={{ justifyContent: "flex-end" }}>
                        <strong>{s.latestRun.readinessScore}</strong>
                        <ReadinessBadge status={s.latestRun.readinessStatus} />
                      </div>
                    ) : <span className="faint">–</span>}
                  </td>
                  <td className="num">{formatBytes(s.sizeBytes)}</td>
                  <td className="muted">{formatDate(s.createdAt)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
