import { useEffect, useState } from "react";

type TaskRun = {
  id: string;
  task_name: string;
  handler: string;
  status: string;
  attempt_count: number;
  max_retries: number;
  duration_ms: number | null;
  error: string | null;
  started_at: string | null;
  finished_at: string | null;
};

type Run = {
  id: string;
  workflow_id: string;
  workflow_name?: string;
  status: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  error: string | null;
  task_runs?: TaskRun[];
};

const API = import.meta.env.VITE_API_URL || "";

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed: ${res.status}`);
  }
  return res.json() as Promise<T>;
}

function badge(status: string) {
  return <span className={`badge badge-${status}`}>{status}</span>;
}

export function App() {
  const [runs, setRuns] = useState<Run[]>([]);
  const [selected, setSelected] = useState<Run | null>(null);
  const [error, setError] = useState<string>("");
  const [loading, setLoading] = useState(false);

  async function loadRuns() {
    try {
      setLoading(true);
      const data = await api<Run[]>("/runs");
      setRuns(data);
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }

  async function loadRun(id: string) {
    try {
      const data = await api<Run>(`/runs/${id}`);
      setSelected(data);
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  async function resumeRun(id: string) {
    await api(`/runs/${id}/resume`, { method: "POST" });
    await loadRuns();
    await loadRun(id);
  }

  useEffect(() => {
    loadRuns();
    const t = setInterval(loadRuns, 3000);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    if (!selected) return;
    const t = setInterval(() => loadRun(selected.id), 2000);
    return () => clearInterval(t);
  }, [selected?.id]);

  return (
    <div className="container">
      <header className="header">
        <div>
          <p className="eyebrow">Control panel</p>
          <h1>Workflow Engine</h1>
          <p className="muted">Runs, task timelines, retries, and worker status.</p>
        </div>
        <button className="btn" onClick={loadRuns} disabled={loading}>
          {loading ? "Refreshing..." : "Refresh"}
        </button>
      </header>

      {error && <div className="error">{error}</div>}

      <div className="grid">
        <section className="card">
          <div className="card-header">
            <h2>Runs</h2>
            <span className="muted">{runs.length} total</span>
          </div>
          <table className="table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Status</th>
                <th>Created</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id} className={selected?.id === r.id ? "selected" : ""}>
                  <td className="mono">{r.id.slice(0, 8)}</td>
                  <td>{badge(r.status)}</td>
                  <td>{new Date(r.created_at).toLocaleString()}</td>
                  <td>
                    <button className="btn small" onClick={() => loadRun(r.id)}>
                      View
                    </button>
                  </td>
                </tr>
              ))}
              {runs.length === 0 && (
                <tr>
                  <td colSpan={4} className="muted">No runs yet. Create one via the API.</td>
                </tr>
              )}
            </tbody>
          </table>
        </section>

        <section className="card">
          <div className="card-header">
            <h2>Run detail</h2>
            {selected && selected.status === "failed" && (
              <button className="btn primary" onClick={() => resumeRun(selected.id)}>
                Retry failed tasks
              </button>
            )}
          </div>
          {!selected && <p className="muted">Select a run to inspect its task timeline.</p>}
          {selected && (
            <>
              <div className="meta">
                <div><span className="label">Run</span> <span className="mono">{selected.id}</span></div>
                <div><span className="label">Workflow</span> {selected.workflow_name || selected.workflow_id}</div>
                <div><span className="label">Status</span> {badge(selected.status)}</div>
              </div>
              <table className="table">
                <thead>
                  <tr>
                    <th>Task</th>
                    <th>Status</th>
                    <th>Attempts</th>
                    <th>Duration</th>
                    <th>Error</th>
                  </tr>
                </thead>
                <tbody>
                  {(selected.task_runs || []).map((t) => (
                    <tr key={t.id}>
                      <td>
                        <div className="task-name">{t.task_name}</div>
                        <div className="muted mono small-text">{t.handler}</div>
                      </td>
                      <td>{badge(t.status)}</td>
                      <td>{t.attempt_count} / {t.max_retries + 1}</td>
                      <td>{t.duration_ms != null ? `${t.duration_ms} ms` : "-"}</td>
                      <td className="error-text">{t.error || ""}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
