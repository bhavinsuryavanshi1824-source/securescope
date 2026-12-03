import { useEffect, useState } from "react";
import { API } from "./config";

export function useAuthHeaders(token: string | null): Record<string, string> {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export function ScansPage({ token }: { token: string | null }) {
  const [scans, setScans] = useState<any[]>([]);
  useEffect(() => {
    if (!token) return;
    fetch(`${API}/scans`, { headers: useAuthHeaders(token) })
      .then((r) => r.json())
      .then((d) => setScans(Array.isArray(d) ? d : d.scans ?? []))
      .catch(() => setScans([]));
  }, [token]);
  return (
    <section>
      <h2>Scans</h2>
      <ul>{scans.map((s) => <li key={s.id}>#{s.id} {s.target}</li>)}</ul>
    </section>
  );
}

export function FindingsPage({ token }: { token: string | null }) {
  const [scanId, setScanId] = useState("");
  const [findings, setFindings] = useState<any[]>([]);
  const load = async () => {
    if (!token || !scanId) return;
    const r = await fetch(`${API}/scans/${scanId}/findings`, { headers: useAuthHeaders(token) });
    setFindings(r.ok ? await r.json() : []);
  };
  return (
    <section>
      <h2>Findings</h2>
      <input value={scanId} onChange={(e) => setScanId(e.target.value)} placeholder="Scan ID" />
      <button onClick={load}>Load</button>
      <ul>{findings.map((f, i) => <li key={i}>{f.service} {f.risk_level}</li>)}</ul>
    </section>
  );
}

export function JobsPage({ token }: { token: string | null }) {
  const [jobs, setJobs] = useState<any[]>([]);
  useEffect(() => {
    if (!token) return;
    fetch(`${API}/jobs`, { headers: useAuthHeaders(token) })
      .then((r) => r.json())
      .then((d) => setJobs(Array.isArray(d) ? d : []))
      .catch(() => setJobs([]));
  }, [token]);
  return (
    <section>
      <h2>Jobs</h2>
      <ul>{jobs.map((j) => <li key={j.id}>#{j.id} {j.status}</li>)}</ul>
    </section>
  );
}

export function ReportsPage({ token }: { token: string | null }) {
  const [scanId, setScanId] = useState("");
  const [error, setError] = useState("");
  const download = async (type: "csv" | "pdf") => {
    setError("");
    if (!token || !scanId) {
      setError("Missing token or scan ID");
      return;
    }
    try {
      const r = await fetch(`${API}/scans/${scanId}/report.${type}`, { headers: useAuthHeaders(token) });
      if (!r.ok) throw new Error(`Download failed (${r.status})`);
      const blob = await r.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `scan_${scanId}_report.${type}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Download failed");
    }
  };
  return (
    <section>
      <h2>Reports</h2>
      <input value={scanId} onChange={(e) => setScanId(e.target.value)} placeholder="Scan ID" />
      <button onClick={() => download("csv")}>CSV</button>
      <button onClick={() => download("pdf")}>PDF</button>
      {error && <p style={{ color: "red" }}>{error}</p>}
    </section>
  );
}

export function ProjectsPage({ token }: { token: string | null }) {
  const [projects, setProjects] = useState<any[]>([]);
  const [name, setName] = useState("");
  const load = async () => {
    if (!token) return;
    const r = await fetch(`${API}/api/projects`, { headers: useAuthHeaders(token) });
    setProjects(r.ok ? await r.json() : []);
  };
  useEffect(() => { load(); }, [token]);
  const create = async () => {
    if (!token || !name) return;
    await fetch(`${API}/api/projects`, { method: "POST", headers: { "Content-Type": "application/json", ...useAuthHeaders(token) }, body: JSON.stringify({ name }) });
    setName("");
    load();
  };
  return (
    <section>
      <h2>Projects</h2>
      <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Project name" />
      <button onClick={create}>Create</button>
      <ul>{projects.map((p) => <li key={p.id}>{p.name}</li>)}</ul>
    </section>
  );
}
