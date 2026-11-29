import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { api, formatBytes, formatDate, type Source } from "../api/client";
import StatusBadge from "../components/StatusBadge";

export default function SourceDetail() {
  const id = Number(useParams().id);
  const [source, setSource] = useState<Source | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getSource(id).then(setSource).catch((e) => setError(e.message));
  }, [id]);

  if (error) return <div className="alert error">{error} · <Link to="/">Back to sources</Link></div>;
  if (!source) return <div className="empty">Loading…</div>;

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <div className="faint"><Link to="/">Sources</Link> / #{source.id}</div>
          <div className="row" style={{ marginTop: 4 }}>
            <h1>{source.name}</h1>
            <StatusBadge status={source.status} />
          </div>
          <p className="sub">
            {source.sourceType === "API" ? <>Imported from <a href={source.originalUrl ?? "#"}>{source.originalUrl}</a></> : "Uploaded file"}
            {" · "}<span className="mono">{source.fileName}</span> · {formatBytes(source.sizeBytes)} · added {formatDate(source.createdAt)}
          </p>
        </div>
      </div>
    </div>
  );
}
