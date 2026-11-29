import { useRef, useState, type DragEvent, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { api, formatBytes } from "../api/client";

const ACCEPT = ".csv,.tsv,.txt,.json,.jsonl,.ndjson";
const MAX_BYTES = 50 * 1024 * 1024;

export default function NewSource() {
  const navigate = useNavigate();
  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>New data source</h1>
          <p className="sub">The file is stored, then you can start the multi-agent analysis.</p>
        </div>
      </div>
      <div className="grid-2">
        <UploadCard onDone={(id) => navigate(`/sources/${id}`)} />
        <ApiImportCard onDone={(id) => navigate(`/sources/${id}`)} />
      </div>
    </div>
  );
}

function UploadCard({ onDone }: { onDone: (id: number) => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);

  const pick = (f: File | undefined) => {
    setError(null);
    if (!f) return;
    if (f.size > MAX_BYTES) {
      setError("This file is larger than 50 MB.");
      return;
    }
    setFile(f);
  };
  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    pick(e.dataTransfer.files[0]);
  };
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const s = await api.upload(file, name.trim() || undefined);
      onDone(s.id);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <form className="card" onSubmit={submit}>
      <div className="card-head"><h2>Upload a file</h2><span className="hint">CSV or JSON, up to 50 MB</span></div>
      <div className="card-body stack">
        <div
          className={`dropzone ${over ? "over" : ""}`}
          onClick={() => input.current?.click()}
          onDragOver={(e) => { e.preventDefault(); setOver(true); }}
          onDragLeave={() => setOver(false)}
          onDrop={onDrop}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
        >
          <strong>Drop a file here or click to browse</strong>
          <span>.csv, .tsv, .json, .jsonl</span>
          {file && <div className="file">{file.name} · {formatBytes(file.size)}</div>}
          <input ref={input} type="file" accept={ACCEPT} hidden aria-label="Data file"
                 onChange={(e) => pick(e.target.files?.[0])} />
        </div>
        <label className="field">
          <span>Display name <span className="opt">(optional)</span></span>
          <input type="text" value={name} onChange={(e) => setName(e.target.value)} placeholder={file?.name ?? "transactions.csv"} />
        </label>
        {error && <div className="alert error">{error}</div>}
        <div className="row">
          <button className="btn primary" disabled={!file || busy}>{busy ? "Uploading…" : "Upload"}</button>
        </div>
      </div>
    </form>
  );
}

function ApiImportCard({ onDone }: { onDone: (id: number) => void }) {
  const [url, setUrl] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const s = await api.importFromApi(url.trim(), name.trim() || undefined);
      onDone(s.id);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <form className="card" onSubmit={submit}>
      <div className="card-head"><h2>Import from a REST API</h2><span className="hint">GET, JSON response</span></div>
      <div className="card-body stack">
        <p className="muted">
          The backend calls the URL once and stores the JSON response as a dataset.
          A list of records, or an object wrapping one (for example <code>{"{\"data\": [...]}"}</code>), works best.
        </p>
        <label className="field">
          <span>API URL</span>
          <input type="url" required value={url} onChange={(e) => setUrl(e.target.value)}
                 placeholder="https://jsonplaceholder.typicode.com/users" />
        </label>
        <label className="field">
          <span>Display name <span className="opt">(optional)</span></span>
          <input type="text" value={name} onChange={(e) => setName(e.target.value)} placeholder="Public users API" />
        </label>
        {error && <div className="alert error">{error}</div>}
        <div className="row">
          <button className="btn primary" disabled={!url.trim() || busy}>{busy ? "Importing…" : "Import"}</button>
        </div>
      </div>
    </form>
  );
}
