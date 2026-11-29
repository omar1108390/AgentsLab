import type { ReadinessResult } from "../api/client";
import { ReadinessBadge } from "./StatusBadge";

const COMPONENT_HELP: Record<string, string> = {
  completeness: "1 − missing cells / total cells",
  uniqueness: "1 − duplicate rows / total rows",
  validity: "1 − invalid values / values checked",
  consistency: "share of columns without invalid or inconsistent values",
};

/** Headline readiness score + the four weighted components (one magnitude series, one hue). */
export default function ScoreCard({ readiness }: { readiness: ReadinessResult }) {
  const tone = readiness.status === "ready" ? "ok" : readiness.status === "conditionally_ready" ? "warn" : "bad";
  return (
    <div className="card">
      <div className="card-head">
        <h2>Readiness score</h2>
        <span className="hint">rule-based formula · the LLM only explains it</span>
      </div>
      <div className="card-body score-layout">
        <div className={`score-hero ${tone}`}>
          <div className="score-value">{readiness.readiness_score}<span>/100</span></div>
          <ReadinessBadge status={readiness.status} />
        </div>
        <div className="score-components">
          {/* jsonb does not keep key order: show the formula's order (largest weight first) */}
          {Object.entries(readiness.components).sort((x, y) => y[1].weight - x[1].weight).map(([name, c]) => {
            const pct = c.score * 100;
            return (
              <div className="meter-row" key={name} title={`${name}: ${pct.toFixed(1)}% · weight ${Math.round(c.weight * 100)}% · ${COMPONENT_HELP[name] ?? ""}`}>
                <div className="meter-label">
                  <span>{name[0].toUpperCase() + name.slice(1)}</span>
                  <span className="faint">weight {Math.round(c.weight * 100)}%</span>
                </div>
                <div className="meter-track" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(pct)} aria-label={name}>
                  <div className="meter-fill" style={{ width: `${Math.max(pct, 1)}%` }} />
                </div>
                <div className="meter-value">{pct.toFixed(1)}%</div>
              </div>
            );
          })}
        </div>
      </div>
      {readiness.explanation && <div className="card-body explain">{readiness.explanation}</div>}
    </div>
  );
}
