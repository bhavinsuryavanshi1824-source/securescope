import { useCallback, useEffect, useMemo, useState } from "react";

import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  FolderKanban,
  ListChecks,
  Pencil,
  Plus,
  Radar,
  Trash2,
} from "lucide-react";

import { apiRequest, errorMessage, type Project, type Scan } from "../api";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { GlassCard } from "../components/GlassCard";
import { EmptyState, PageHeader } from "../components/Primitives";
import { Stagger, StaggerItem } from "../components/Reveal";
import { SkeletonRows } from "../components/Skeleton";
import { countBySeverity, findingsOf } from "../lib/analytics";
import { displayDate, relativeTime } from "../theme";

type Props = {
  token: string | null;
  onViewScans: (id: number | string) => void;
};

type ProjectStats = { scans: number; findings: number; high: number };

export function ProjectsPage({ token, onViewScans }: Props) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [scans, setScans] = useState<Scan[]>([]);
  const [name, setName] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingName, setEditingName] = useState("");
  const [confirmDelete, setConfirmDelete] = useState<Project | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [creating, setCreating] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  // State is only written from promise callbacks, so calling this from an
  // effect never causes an extra render before the requests have answered.
  const load = useCallback(
    () =>
      Promise.all([
        apiRequest<Project[]>(token, "/api/projects/"),
        apiRequest<Scan[]>(token, "/scans/"),
      ])
        .then(([projectRows, scanRows]) => {
          setProjects(projectRows);
          setScans(scanRows);
          setError("");
        })
        .catch((err: unknown) => {
          setError(errorMessage(err, "Could not load projects."));
        })
        .finally(() => {
          setLoading(false);
        }),
    [token],
  );

  useEffect(() => {
    void load();
  }, [load]);

  const stats = useMemo(() => {
    const map = new Map<string, ProjectStats>();
    for (const scan of scans) {
      if (!scan.project_id) continue;
      const key = String(scan.project_id);
      const counts = countBySeverity(findingsOf(scan));
      const current = map.get(key) ?? { scans: 0, findings: 0, high: 0 };
      current.scans += 1;
      current.findings += counts.total;
      current.high += counts.high;
      map.set(key, current);
    }
    return map;
  }, [scans]);

  const create = async () => {
    if (!name.trim()) return;
    setCreating(true);
    try {
      await apiRequest<Project>(token, "/api/projects/", {
        method: "POST",
        body: JSON.stringify({ name }),
      });
      setName("");
      setError("");
      setMessage("Project created.");
      await load();
    } catch (err) {
      setError(errorMessage(err, "Could not create the project."));
    } finally {
      setCreating(false);
    }
  };

  const rename = async (id: string) => {
    if (!editingName.trim()) return;
    try {
      await apiRequest(token, `/api/projects/${encodeURIComponent(id)}`, {
        method: "PATCH",
        body: JSON.stringify({ name: editingName }),
      });
      setEditingId(null);
      setError("");
      setMessage("Project renamed.");
      await load();
    } catch (err) {
      setError(errorMessage(err, "Could not rename the project."));
    }
  };

  const remove = async (project: Project) => {
    setDeleting(true);
    try {
      await apiRequest(token, `/api/projects/${encodeURIComponent(String(project.id))}`, {
        method: "DELETE",
      });
      setConfirmDelete(null);
      setError("");
      setMessage("Project deleted.");
      await load();
    } catch (err) {
      setError(errorMessage(err, "Could not delete the project."));
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="page">
      <PageHeader
        eyebrow="Organisation"
        icon={<FolderKanban aria-hidden="true" />}
        title="Projects"
        subtitle="Group assessments by project. A scan can be attached to a project when it is started, or later from the Scans page."
      />

      <GlassCard className="card-pad" spotlight={false}>
        <form
          className="toolbar"
          onSubmit={(event) => {
            event.preventDefault();
            void create();
          }}
        >
          <div className="toolbar__group toolbar__group--grow">
            <label className="field field--grow">
              <span className="label">New project</span>
              <input
                className="input"
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="Project name"
                aria-label="Project name"
              />
            </label>
          </div>
          <button type="submit" className="btn btn-primary" disabled={!name.trim() || creating}>
            <Plus aria-hidden="true" />
            {creating ? "Creating…" : "Create project"}
          </button>
        </form>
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

      {loading ? (
        <SkeletonRows rows={3} label="Loading projects" />
      ) : projects.length === 0 ? (
        <EmptyState
          icon={<FolderKanban />}
          title="No projects yet"
          text="Create a project to group the assessments of one system or client."
        />
      ) : (
        <Stagger className="grid-cards">
          {projects.map((project) => {
            const id = String(project.id);
            const projectStats = stats.get(id) ?? { scans: 0, findings: 0, high: 0 };
            const editing = editingId === id;
            return (
              <StaggerItem key={id}>
                <GlassCard className="project">
                  <div className="project__head">
                    {editing ? (
                      <label className="field field--grow">
                        <span className="label">Project name</span>
                        <input
                          className="input"
                          value={editingName}
                          onChange={(event) => setEditingName(event.target.value)}
                          aria-label="New project name"
                          autoFocus
                        />
                      </label>
                    ) : (
                      <div>
                        <h2 className="project__name">{project.name}</h2>
                        <p className="project__meta" title={displayDate(project.created_at)}>
                          Created {relativeTime(project.created_at)}
                        </p>
                      </div>
                    )}
                    <span className="icon-chip" aria-hidden="true">
                      <FolderKanban />
                    </span>
                  </div>

                  <div className="project__stats">
                    <span>
                      <Radar aria-hidden="true" />
                      {projectStats.scans} assessment{projectStats.scans === 1 ? "" : "s"}
                    </span>
                    <span>
                      <ListChecks aria-hidden="true" />
                      {projectStats.findings} findings
                    </span>
                    {projectStats.high > 0 ? (
                      <span className="project__stats--high">
                        <AlertTriangle aria-hidden="true" />
                        {projectStats.high} high
                      </span>
                    ) : null}
                  </div>

                  <div className="project__actions">
                    {editing ? (
                      <>
                        <button
                          type="button"
                          className="btn btn-sm btn-primary"
                          disabled={!editingName.trim()}
                          onClick={() => void rename(id)}
                        >
                          Save
                        </button>
                        <button type="button" className="btn btn-sm" onClick={() => setEditingId(null)}>
                          Cancel
                        </button>
                      </>
                    ) : (
                      <>
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => onViewScans(project.id)}
                        >
                          <Radar aria-hidden="true" />
                          View scans
                        </button>
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => {
                            setEditingId(id);
                            setEditingName(project.name);
                          }}
                        >
                          <Pencil aria-hidden="true" />
                          Rename
                        </button>
                        <button
                          type="button"
                          className="btn btn-sm btn-danger"
                          aria-label={`Delete project ${project.name}`}
                          onClick={() => setConfirmDelete(project)}
                        >
                          <Trash2 aria-hidden="true" />
                        </button>
                      </>
                    )}
                  </div>
                </GlassCard>
              </StaggerItem>
            );
          })}
        </Stagger>
      )}

      <p className="page-footnote">
        <Calendar aria-hidden="true" />
        Deleting a project does not delete its assessments; they stay in the Scans list without a
        project.
      </p>

      <ConfirmDialog
        open={confirmDelete !== null}
        title="Delete this project?"
        description={
          confirmDelete
            ? `“${confirmDelete.name}” will be removed. Its assessments are kept and become available under “No project”.`
            : ""
        }
        confirmLabel="Delete project"
        busy={deleting}
        onConfirm={() => {
          if (confirmDelete) void remove(confirmDelete);
        }}
        onCancel={() => setConfirmDelete(null)}
      />
    </div>
  );
}
