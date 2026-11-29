import type { QualityResult, ReadinessResult } from "../api/client";

const QUALITY_LABEL = { good: ["Good", "ok"], needs_attention: ["Needs attention", "warn"], poor: ["Poor", "bad"] } as const;

/** KPI tiles, then the detailed findings per column. */
export default function QualityPanel({ quality, readiness }: { quality: QualityResult; readiness: ReadinessResult | null }) {
  const [label, tone] = QUALITY_LABEL[quality.quality_status] ?? ["Unknown", ""];
  const tiles = [
    { label: "Missing cells", value: quality.nulls.missing_cells, sub: `${quality.nulls.missing_pct}% of ${quality.nulls.total_cells.toLocaleString()} cells` },
    { label: "Duplicate rows", value: quality.duplicates.duplicate_rows, sub: `${quality.duplicates.duplicate_pct}% of ${quality.duplicates.total_rows.toLocaleString()} rows` },
    { label: "Invalid values", value: quality.invalid.invalid_values, sub: `incl. ${quality.invalid.invalid_dates} invalid dates` },
    { label: "Outliers", value: quality.outliers.total_outliers, sub: "extreme numeric values" },
    { label: "Spelling variants", value: quality.categories.affected_values, sub: "e.g. USD / usd" },
  ];
  const nullCols = Object.entries(quality.nulls.columns);
  const invalidCols = Object.entries(quality.invalid.columns);
  const outlierCols = Object.entries(quality.outliers.columns);
  const categoryCols = Object.entries(quality.categories.columns);

  return (
    <div className="stack">
      <div className="row">
        <h2>Data quality</h2>
        <span className={`badge ${tone}`}>{label}</span>
      </div>
      <div className="tiles">
        {tiles.map((t) => (
          <div className={`tile ${t.value > 0 ? "has-issue" : ""}`} key={t.label}>
            <div className="tile-label">{t.label}</div>
            <div className="tile-value">{t.value.toLocaleString()}</div>
            <div className="tile-sub">{t.sub}</div>
          </div>
        ))}
      </div>
      {quality.summary && <p className="explain-box">{quality.summary}</p>}

      {readiness && (readiness.issues.length > 0 || readiness.recommendations.length > 0) && (
        <div className="grid-2">
          <div className="card">
            <div className="card-head"><h3>Issues</h3><span className="hint">{readiness.issues.length}</span></div>
            <ul className="list">
              {readiness.issues.length ? readiness.issues.map((i) => <li key={i}>{i}</li>) : <li className="muted">No issue found.</li>}
            </ul>
          </div>
          <div className="card">
            <div className="card-head"><h3>Recommendations</h3></div>
            <ul className="list">
              {readiness.recommendations.map((r) => <li key={r}>{r}</li>)}
              {(readiness.risks ?? []).map((r) => <li key={r} className="risk">Risk: {r}</li>)}
            </ul>
          </div>
        </div>
      )}

      {(nullCols.length > 0 || invalidCols.length > 0 || outlierCols.length > 0 || categoryCols.length > 0) && (
        <div className="card">
          <div className="card-head"><h3>Findings by column</h3></div>
          <table>
            <thead><tr><th>Column</th><th>Problem</th><th className="num">Count</th><th>Details</th></tr></thead>
            <tbody>
              {nullCols.map(([c, v]) => (
                <tr key={`n-${c}`}><td className="mono">{c}</td><td>Missing values</td><td className="num">{v.missing}</td><td className="muted">{v.pct}% of rows</td></tr>
              ))}
              {invalidCols.map(([c, v]) => (
                <tr key={`i-${c}`}>
                  <td className="mono">{c}</td>
                  <td>Invalid {v.rule === "email_format" ? "email" : v.type}</td>
                  <td className="num">{v.invalid}</td>
                  <td>{v.examples.slice(0, 4).map((e) => <code className="chip" key={e}>{e}</code>)}</td>
                </tr>
              ))}
              {outlierCols.map(([c, v]) => (
                <tr key={`o-${c}`}>
                  <td className="mono">{c}</td><td>Outliers</td><td className="num">{v.count}</td>
                  <td className="muted">outside {v.lower_bound.toLocaleString()} – {v.upper_bound.toLocaleString()}, max {v.examples[0]?.toLocaleString()}</td>
                </tr>
              ))}
              {categoryCols.map(([c, v]) => (
                <tr key={`c-${c}`}>
                  <td className="mono">{c}</td><td>Spelling variants</td><td className="num">{v.affected_rows}</td>
                  <td>{Object.values(v.variants).slice(0, 4).map((s) => <code className="chip" key={s.join()}>{s.join(" / ")}</code>)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
