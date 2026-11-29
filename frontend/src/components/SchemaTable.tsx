import type { SchemaResult } from "../api/client";

export default function SchemaTable({ schema }: { schema: SchemaResult }) {
  return (
    <div className="stack">
      <div>
        <h2>Schema</h2>
        <p className="muted" style={{ marginTop: 4 }}>
          {schema.row_count.toLocaleString()} rows · {schema.column_count} columns · primary key{" "}
          {schema.primary_key ? <code>{schema.primary_key}</code> : "none detected"}
        </p>
      </div>
      {schema.description && <p className="explain-box">{schema.description}</p>}
      <div className="card">
        <table>
          <thead>
            <tr>
              <th>Column</th><th>Type</th><th>Nullable</th><th className="num">Missing</th>
              <th className="num">Invalid</th><th className="num">Unique</th><th>Description</th>
            </tr>
          </thead>
          <tbody>
            {schema.columns.map((c) => (
              <tr key={c.name}>
                <td>
                  <span className="mono">{c.name}</span>
                  {c.name === schema.primary_key && <span className="badge accent plain" style={{ marginLeft: 8 }}>PK</span>}
                  {c.sql_name !== c.name && <div className="faint mono">→ {c.sql_name}</div>}
                </td>
                <td><span className="badge plain">{c.type}</span></td>
                <td>{c.nullable ? "yes" : "no"}</td>
                <td className="num">{c.null_count || <span className="faint">0</span>}</td>
                <td className="num">{c.invalid_count ? <strong className="bad-text">{c.invalid_count}</strong> : <span className="faint">0</span>}</td>
                <td className="num">{c.unique_ratio > 0 && c.unique_ratio < 0.01 ? "<1" : (c.unique_ratio * 100).toFixed(0)}%</td>
                <td className="muted">{schema.column_descriptions?.[c.name] ?? ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
