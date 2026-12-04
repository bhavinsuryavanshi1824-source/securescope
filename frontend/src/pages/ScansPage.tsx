import { useCallback, useEffect, useMemo, useState } from "react";

import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Download,
  FileSearch,
  FolderKanban,
  ListChecks,
  Radar,
  RefreshCw,
  Trash2,
} from "lucide-react";

import {
  apiRequest,
  downloadScanReport,
  errorMessage,
  type Project,
  type Scan,
} from "../api";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { GlassCard } from "../components/GlassCard";
import { EmptyState, PageHeader } from "../components/Primitives";
import { Stagger, StaggerItem } from "../components/Reveal";
import { SkeletonRows } from "../components/Skeleton";
import { countBySeverity, findingsOf } from "../lib/analytics";
import { displayDate, relativeTime, shortId, toneLabel, type Tone } from "../theme";

const TONES: Tone[] = ["high", "medium", "low", "info"];

type Props = {
  token: string | null;
  projectFilter: string;
  onProjectFilterChange: (value: string) => void;
  onOpenScan: (id: number | string) => void;
  onOpenFindings: (id: number | string) => void;
};

export function ScansPage({
  token,
  projectFilter,
  onProjectFilterChange,
  onOpenScan,
  onOpenFindings,
}: Props) {
  const [scans, setScans] = useState<Scan[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [confirmDelete, setConfirmDelete] = useState<Scan | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [assigningId, setAssigningId] = useState<string | null>(null);

  // State is only written from promise callbacks, so calling this from an
  // effect never causes an extra render before the request has answered.
  const load = useCallback(() => {
    const query = projectFilter ? `?project_id=${encodeURIComponent(projectFilter)}` : "";
    return apiRequest<Scan[]>(token, `/scans/${query}`)
      .then((rows) => {
        setScans(rows);
        setError("");
      })
      .catch((err: unknown) => {
        setError(errorMessage(err, "Could not load scans."));
      })
      .finally(() => {
        setLoading(false);
        setRefreshing(false);
      });
  }, [token, projectFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    let cancelled = false;
    apiRequest<Project[]>(token, "/api/projects/")
      .then((rows) => {
        if (!cancelled) setProjects(rows);
      })
      .catch(() => {
        if (!cancelled) setProjects([]);
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  const projectNames = useMemo(
    () => new Map(projects.map((project) => [String(project.id), project.name])),
    [projects],
  );

  const download = async (id: number | string, type: "csv" | "pdf") => {
    try {
      await downloadScanReport(token, id, type);
    } catch (err) {
      setError(errorMessage(err, "Report download failed."));
    }
  };

  const remove = async (scan: Scan) => {
    setDeleting(true);
    try {
      await apiRequest(token, `/scans/${encodeURIComponent(String(scan.id))}`, {
        method: "DELETE",
      });
      setConfirmDelete(null);
      setMessage(`Assessment #${shortId(scan.id)} deleted.`);
      await load();
    } catch (err) {
      setError(errorMessage(err, "Could not delete the scan."));
    } finally {
      setDeleting(false);
    }
  };

  // Attach a saved assessment to a project, or detach it. The API accepts the
  // project on an existing scan; nothing else about the scan changes.
  const assignProject = async (scan: Scan, projectId: string) => {
    const id = String(scan.id);
    setAssigningId(id);
    setError("");
    setMessage("");
    try {
      await apiRequest(token, `/scans/${encodeURIComponent(id)}`, {
        method: "PATCH",
        body: JSON.stringify({ project_id: projectId || null }),
      });
      setMessage(
        projectId
          ? `Assessment #${shortId(id)} moved to ${projectNames.get(projectId) ?? "the project"}.`
          : `Assessment #${shortId(id)} is no longer attached to a project.`,
      );
      await load();
    } catch (err) {
      setError(errorMessage(err, "Could not change the project of the scan."));
    } finally {
      setAssigningId(null);
    }
  };

  return (
    <div className="page">
      <PageHeader
        eyebrow="Assessments"
        icon={<Radar aria-hidden="true" />}
        title="Scans"
        subtitle="Every saved assessment with its findings, reports and project."
        actions={
          <button
            type="button"
            className="btn"
            onClick={() => {
              setRefreshing(true);
              void load();
            }}
            disabled={refreshing}
          >
            <RefreshCw className={refreshing ? "spin" : undefined} aria-hidden="true" />
            {refreshing ? "Refreshing…" : "Refresh"}
          </button>
        }
      />

      <GlassCard className="card-pad" spotlight={false}>
        <div className="toolbar">
          <div className="toolbar__group">
            <label className="field">
              <span className="label">Project</span>
              <select
                className="select"
                value={projectFilter}
                onChange={(event) => onProjectFilterChange(event.target.value)}
                aria-label="Filter by project"
              >
                <option value="">All projects</option>
                {projects.map((project) => (
                  <option key={String(project.id)} value={String(project.id)}>
                    {project.name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <p className="hint">
            {loading ? "Loading scans…" : `${scans.length} assessment${scans.length === 1 ? "" : "s"}`}
          </p>
        </div>
      </GlassCard>

      {error ? (
        <div className="alert alert--error" role="alert">
          <AlertTriangle aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : null}
      {message ? (
        <div className="alert alert--success" role="status">
          <CheckCircle2 aria-hidden="true" />
          <span>{message}</span>
        </div>
      ) : null}

      {loading && scans.length === 0 ? (
        <SkeletonRows rows={4} label="Loading scans" />
      ) : scans.length === 0 ? (
        <EmptyState
          icon={<Radar />}
          title="No scans found"
          text={
            projectFilter
              ? "This project has no assessment yet. Start one from the dashboard."
              : "Start a demo or local scan from the dashboard and it will be saved here."
          }
        />
      ) : (
        <Stagger className="stack">
          {scans.map((scan) => {
            const id = String(scan.id);
            const counts = countBySeverity(findingsOf(scan));
            return (
              <StaggerItem key={id}>
                <div className="row">
                  <div className="row__main">
                    <div className="row__title">
                      <button
                        type="button"
                        className="link-button"
                        onClick={() => onOpenScan(scan.id)}
                        title={`Open assessment ${id}`}
                      >
                        Assessment #{shortId(id)}
                      </button>
                      <span className="mono">{scan.target}</span>
                    </div>
                    <div className="row__meta">
                      <span title={displayDate(scan.created_at)}>
                        <Calendar aria-hidden="true" />
                        {relativeTime(scan.created_at)}
                      </span>
                      <span>
                        <ListChecks aria-hidden="true" />
                        {counts.total} findings
                      </span>
                      {TONES.filter((tone) => counts[tone] > 0).map((tone) => (
                        <span key={tone}>
                          <span className={`badge badge--${tone}`}>
                            {counts[tone]} {toneLabel[tone]}
                          </span>
                        </span>
                      ))}
                    </div>
                  </div>
                  <div className="row__actions">
                    <label className="field field--inline">
                      <span className="sr-only">Project for assessment #{shortId(id)}</span>
                      <select
                        className="select select--sm"
                        value={scan.project_id ? String(scan.project_id) : ""}
                        disabled={assigningId === id}
                        onChange={(event) => void assignProject(scan, event.target.value)}
                        aria-label={`Project for assessment #${shortId(id)}`}
                      >
                        <option value="">No project</option>
                        {projects.map((project) => (
                          <option key={String(project.id)} value={String(project.id)}>
                            {project.name}
                          </option>
                        ))}
                      </select>
                    </label>
                    <button type="button" className="btn btn-sm" onClick={() => onOpenScan(scan.id)}>
                      <FileSearch aria-hidden="true" />
                      Details
                    </button>
                    <button type="button" className="btn btn-sm" onClick={() => onOpenFindings(scan.id)}>
                      <ListChecks aria-hidden="true" />
                      Findings
                    </button>
                    <button type="button" className="btn btn-sm" onClick={() => void download(scan.id, "csv")}>
                      <Download aria-hidden="true" />
                      CSV
                    </button>
                    <button type="button" className="btn btn-sm" onClick={() => void download(scan.id, "pdf")}>
                      <Download aria-hidden="true" />
                      PDF
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm btn-danger"
                      aria-label={`Delete assessment #${shortId(id)}`}
                      onClick={() => setConfirmDelete(scan)}
                    >
                      <Trash2 aria-hidden="true" />
                    </button>
                  </div>
                </div>
              </StaggerItem>
            );
          })}
        </Stagger>
      )}

      <p className="page-footnote">
        <FolderKanban aria-hidden="true" />
        A scan can be attached to a project when it is started, or later from this page.
      </p>

      <ConfirmDialog
        open={confirmDelete !== null}
        title="Delete this assessment?"
        description={
          confirmDelete
            ? `Assessment #${shortId(confirmDelete.id)} for ${confirmDelete.target} and its reports will be removed. This cannot be undone.`
            : ""
        }
        confirmLabel="Delete assessment"
        busy={deleting}
        onConfirm={() => {
          if (confirmDelete) void remove(confirmDelete);
        }}
        onCancel={() => setConfirmDelete(null)}
      />
    </div>
  );
}
