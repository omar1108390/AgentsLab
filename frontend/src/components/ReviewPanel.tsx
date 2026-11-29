import { useState } from "react";
import { api, formatDate, type Review, type ReviewDecision, type SourceStatus } from "../api/client";

/** Human-in-the-loop decision: approve or reject the analyzed source. */
export default function ReviewPanel({ sourceId, status, lastReview, onReviewed }: {
  sourceId: number;
  status: SourceStatus;
  lastReview: Review | null;
  onReviewed: () => void;
}) {
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState<ReviewDecision | null>(null);
  const [error, setError] = useState<string | null>(null);

  const decide = async (decision: ReviewDecision) => {
    setBusy(decision);
    setError(null);
    try {
      await api.review(sourceId, decision, comment.trim());
      setComment("");
      onReviewed();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="card">
      <div className="card-head"><h2>Engineer review</h2></div>
      <div className="card-body stack">
        {status === "AWAITING_REVIEW" ? (
          <>
            <p className="muted">Check the report and the generated files, then approve the source for integration or reject it.</p>
            <label className="field">
              <span>Comment <span className="opt">(optional)</span></span>
              <textarea value={comment} onChange={(e) => setComment(e.target.value)} maxLength={2000}
                        placeholder="e.g. Fix invalid dates in the pipeline before loading." />
            </label>
            {error && <div className="alert error">{error}</div>}
            <div className="row">
              <button className="btn ok" disabled={busy != null} onClick={() => decide("APPROVED")}>
                {busy === "APPROVED" ? "Approving…" : "Approve"}
              </button>
              <button className="btn bad" disabled={busy != null} onClick={() => decide("REJECTED")}>
                {busy === "REJECTED" ? "Rejecting…" : "Reject"}
              </button>
            </div>
          </>
        ) : lastReview ? (
          <div className={`alert ${lastReview.decision === "APPROVED" ? "success" : "error"}`}>
            <strong>{lastReview.decision === "APPROVED" ? "Approved" : "Rejected"}</strong> on {formatDate(lastReview.reviewedAt)}
            {lastReview.comment && <div style={{ marginTop: 6 }}>“{lastReview.comment}”</div>}
          </div>
        ) : (
          <p className="muted">The review opens when an analysis is complete.</p>
        )}
        {status === "REJECTED" && <p className="faint">After fixing the data, upload it again or re-analyze this source.</p>}
      </div>
    </div>
  );
}
