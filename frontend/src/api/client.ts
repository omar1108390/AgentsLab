// Typed client of the Spring Boot REST API (same origin: /api is proxied by Vite in dev, nginx in Docker).

export type SourceStatus =
  | "UPLOADED" | "QUEUED" | "ANALYZING" | "AWAITING_REVIEW" | "FAILED" | "APPROVED" | "REJECTED";
export type RunStatus = "QUEUED" | "ANALYZING" | "DONE" | "FAILED";
export type ReviewDecision = "APPROVED" | "REJECTED";
export type ArtifactType = "SCHEMA" | "SQL" | "CONFIG" | "DICTIONARY" | "REPORT" | "OTHER";

export interface Run {
  id: number;
  status: RunStatus;
  attempt: number;
  currentAgent: string | null;
  readinessScore: number | null;
  readinessStatus: string | null;
  traceId: string | null;
  traceUrl: string | null;
  errorMessage: string | null;
  queuedAt: string;
  startedAt: string | null;
  finishedAt: string | null;
  durationMs: number | null;
}

export interface Source {
  id: number;
  name: string;
  sourceType: "FILE" | "API";
  originalUrl: string | null;
  fileName: string;
  format: "CSV" | "JSON";
  sizeBytes: number;
  status: SourceStatus;
  createdAt: string;
  updatedAt: string;
  latestRun: Run | null;
}

export interface Status {
  sourceId: number;
  sourceStatus: SourceStatus;
  runId: number | null;
  runStatus: RunStatus | null;
  currentAgent: string | null;
  step: number;
  totalSteps: number;
  readinessScore: number | null;
  traceUrl: string | null;
  errorMessage: string | null;
}

export interface Artifact {
  id: number;
  runId: number;
  type: ArtifactType;
  fileName: string;
  contentType: string;
  sizeBytes: number;
  downloadUrl: string;
}

export interface Review {
  id: number;
  sourceId: number;
  runId: number | null;
  decision: ReviewDecision;
  comment: string | null;
  reviewedAt: string;
}

// ---- agent outputs (JSON produced by the Python agents, stored as jsonb)

export interface SchemaColumn {
  name: string;
  sql_name: string;
  type: string;
  nullable: boolean;
  null_count: number;
  invalid_count: number;
  consistent: boolean;
  unique_ratio: number;
  max_length: number;
  candidate_key: boolean;
}

export interface SchemaResult {
  file_name: string;
  format: string;
  row_count: number;
  column_count: number;
  primary_key: string | null;
  description?: string;
  column_descriptions?: Record<string, string>;
  columns: SchemaColumn[];
}

export interface QualityResult {
  quality_status: "good" | "needs_attention" | "poor";
  summary?: string;
  issues: string[];
  nulls: { total_cells: number; missing_cells: number; missing_pct: number; columns: Record<string, { missing: number; pct: number }> };
  duplicates: { total_rows: number; duplicate_rows: number; duplicate_pct: number };
  invalid: {
    total_values_checked: number;
    invalid_values: number;
    invalid_dates: number;
    columns: Record<string, { type: string; rule: string; invalid: number; pct: number; examples: string[] }>;
  };
  outliers: {
    total_outliers: number;
    columns: Record<string, { count: number; lower_bound: number; upper_bound: number; examples: number[] }>;
  };
  categories: { affected_values: number; columns: Record<string, { variants: Record<string, string[]>; affected_rows: number }> };
}

export interface ReadinessResult {
  readiness_score: number;
  status: "ready" | "conditionally_ready" | "not_ready";
  components: Record<string, { score: number; weight: number }>;
  issues: string[];
  recommendations: string[];
  explanation?: string;
  risks?: string[];
}

export interface Report {
  source: Source;
  run: Run;
  schema: SchemaResult | null;
  quality: QualityResult | null;
  readiness: ReadinessResult | null;
  agents: { agent: string; status: string; durationMs: number | null; error: string | null }[];
  artifacts: Artifact[];
  lastReview: Review | null;
}

// ---- HTTP

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(path, init);
  } catch {
    throw new ApiError(0, "Cannot reach the server. Is the backend running?");
  }
  if (!resp.ok) {
    let message = `${resp.status} ${resp.statusText}`;
    try {
      const body = await resp.json();
      message = body.detail ?? body.title ?? message;
    } catch {
      /* not JSON */
    }
    throw new ApiError(resp.status, message);
  }
  return resp.status === 204 ? (undefined as T) : resp.json();
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  listSources: () => request<Source[]>("/api/sources"),
  getSource: (id: number) => request<Source>(`/api/sources/${id}`),
  upload: (file: File, name?: string) => {
    const form = new FormData();
    form.append("file", file);
    if (name) form.append("name", name);
    return request<Source>("/api/sources/upload", { method: "POST", body: form });
  },
  importFromApi: (url: string, name?: string) => request<Source>("/api/sources/from-api", json({ url, name })),
  analyze: (id: number) => request<{ runId: number; sourceId: number; status: RunStatus }>(
    `/api/sources/${id}/analyze`, { method: "POST" }),
  status: (id: number) => request<Status>(`/api/sources/${id}/status`),
  report: (id: number) => request<Report>(`/api/sources/${id}/report`),
  runs: (id: number) => request<Run[]>(`/api/sources/${id}/runs`),
  reviews: (id: number) => request<Review[]>(`/api/sources/${id}/reviews`),
  review: (id: number, decision: ReviewDecision, comment: string) =>
    request<Review>(`/api/sources/${id}/review`, json({ decision, comment })),
  eventsUrl: (id: number) => `/api/sources/${id}/events`,
};

// ---- formatting helpers

export function formatBytes(n: number | null | undefined): string {
  if (n == null) return "–";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "–";
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function formatMs(ms: number | null | undefined): string {
  if (ms == null) return "–";
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}
