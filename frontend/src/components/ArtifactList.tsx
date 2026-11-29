import { formatBytes, type Artifact } from "../api/client";

const DESCRIPTION: Record<string, string> = {
  SCHEMA: "Schema definition",
  SQL: "PostgreSQL DDL + cleaning load",
  CONFIG: "Ingestion configuration",
  DICTIONARY: "Data dictionary",
  REPORT: "Quality and readiness report",
  OTHER: "Generated file",
};

export default function ArtifactList({ artifacts }: { artifacts: Artifact[] }) {
  return (
    <div className="stack">
      <h2>Generated artifacts</h2>
      <div className="card">
        {artifacts.length === 0 ? <div className="empty">No artifacts.</div> : (
          <table>
            <thead><tr><th>File</th><th>Content</th><th className="num">Size</th><th /></tr></thead>
            <tbody>
              {artifacts.map((a) => (
                <tr key={a.id}>
                  <td className="mono"><strong>{a.fileName}</strong></td>
                  <td className="muted">{DESCRIPTION[a.type] ?? a.type}</td>
                  <td className="num">{formatBytes(a.sizeBytes)}</td>
                  <td className="num"><a className="btn small" href={a.downloadUrl} download={a.fileName}>Download</a></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
