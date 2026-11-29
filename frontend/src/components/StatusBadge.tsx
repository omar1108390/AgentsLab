import type { SourceStatus } from "../api/client";

const STYLE: Record<SourceStatus, { label: string; tone: string }> = {
  UPLOADED: { label: "Uploaded", tone: "" },
  QUEUED: { label: "Queued", tone: "info live" },
  ANALYZING: { label: "Analyzing", tone: "accent live" },
  AWAITING_REVIEW: { label: "Awaiting review", tone: "warn" },
  FAILED: { label: "Failed", tone: "bad" },
  APPROVED: { label: "Approved", tone: "ok" },
  REJECTED: { label: "Rejected", tone: "bad" },
};

export default function StatusBadge({ status }: { status: SourceStatus }) {
  const s = STYLE[status] ?? { label: status, tone: "" };
  return <span className={`badge ${s.tone}`}>{s.label}</span>;
}

const READINESS: Record<string, { label: string; tone: string }> = {
  ready: { label: "Ready", tone: "ok" },
  conditionally_ready: { label: "Conditionally ready", tone: "warn" },
  not_ready: { label: "Not ready", tone: "bad" },
};

export function ReadinessBadge({ status }: { status: string | null | undefined }) {
  if (!status) return null;
  const s = READINESS[status] ?? { label: status, tone: "" };
  return <span className={`badge ${s.tone}`}>{s.label}</span>;
}
