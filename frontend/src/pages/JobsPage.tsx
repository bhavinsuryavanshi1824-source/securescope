import { useCallback, useEffect, useRef, useState } from "react";

import {
  Activity,
  AlertTriangle,
  Calendar,
  FileSearch,
  Radar,
  RefreshCw,
  Trash2,
} from "lucide-react";

import { apiRequest, errorMessage, type Job } from "../api";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { EmptyState, PageHeader, StatusPill } from "../components/Primitives";
import { Stagger, StaggerItem } from "../components/Reveal";
import { SkeletonRows } from "../components/Skeleton";
import { displayDate, relativeTime, shortId } from "../theme";

// How often the job list refreshes while a job is queued or running.
const JOB_POLL_INTERVAL_MS = 3000;
// How often it refreshes while nothing is active. This is what makes a job
// started in another tab or window appear without a manual refresh; the list
// is also reloaded at once when the tab or window is brought to the front.
const JOB_IDLE_POLL_INTERVAL_MS = 10000;

type Props = {
  token: string | null;
  onOpenScan: (id: number | string) => void;
};

export function JobsPage({ token, onOpenScan }: Props) {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [confirmDelete, setConfirmDelete] = useState<Job | null>(null);
  const [deleting, setDeleting] = useState(false);
  const loadedOnce = useRef(false);
  // Identifies the newest request, so an answer that arrives after a newer
  // request has started is ignored instead of replacing fresher rows.
  const requestId = useRef(0);
  const inFlight = useRef(false);

  // State is only written from promise callbacks, so calling this from an
  // effect never causes an extra render before the request has answered. Only
  // the first load replaces the list with placeholders.
  const load = useCallback(() => {
    const id = ++requestId.current;
    inFlight.current = true;
    return apiRequest<Job[]>(token, "/jobs/")
      .then((rows) => {
        if (id !== requestId.current) return;
        setJobs(rows);
        setError("");
        loadedOnce.current = true;
      })
      .catch((err: unknown) => {
        if (id !== requestId.current) return;
        setError(errorMessage(err, "Could not load jobs."));
      })
      .finally(() => {
        if (id !== requestId.current) return;
        inFlight.current = false;
        setLoading(false);
        setRefreshing(false);
      });
  }, [token]);

  useEffect(() => {
    void load();
    // Answers that arrive after this page is gone are ignored.
    return () => {
      requestId.current += 1;
      inFlight.current = false;
    };
  }, [load]);

  // Keep refreshing: quickly while something is queued or running, slowly
  // while nothing is, and at once when the tab or window comes to the front.
  // A hidden tab does not poll; it reloads when it is shown again.
  const hasActive = jobs.some((job) => job.status === "queued" || job.status === "running");
  useEffect(() => {
    const interval = hasActive ? JOB_POLL_INTERVAL_MS : JOB_IDLE_POLL_INTERVAL_MS;
    const timer = setInterval(() => {
      if (document.hidden || inFlight.current) return;
      void load();
    }, interval);
    const reload = () => {
      if (document.hidden) return;
      void load();
    };
    document.addEventListener("visibilitychange", reload);
    window.addEventListener("focus", reload);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", reload);
      window.removeEventListener("focus", reload);
    };
  }, [hasActive, load]);

  const remove = async (job: Job) => {
    setDeleting(true);
    try {
      await apiRequest(token, `/jobs/${encodeURIComponent(String(job.id))}`, {
        method: "DELETE",
      });
      setConfirmDelete(null);
      await load();
    } catch (err) {
      setError(errorMessage(err, "Could not delete the job."));
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="page">
      <PageHeader
        eyebrow="Execution"
        icon={<Activity aria-hidden="true" />}
        title="Jobs"
        subtitle="Every scan runs as a job. The status is written by the worker: queued, running, completed or failed."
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

      {error ? (
        <div className="alert alert--error" role="alert">
          <AlertTriangle aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : null}

      {loading ? (
        <SkeletonRows rows={4} label="Loading jobs" />
      ) : jobs.length === 0 ? (
        <EmptyState
          icon={<Radar />}
          title="No jobs yet"
          text="A job is created each time a demo or local scan is started."
        />
      ) : (
        <Stagger className="stack">
          {jobs.map((job) => {
            const id = String(job.id);
            const active = job.status === "queued" || job.status === "running";
            return (
              <StaggerItem key={id}>
                <div className="row">
                  <div className="row__main">
                    <div className="row__title">
                      Job #{shortId(id)}
                      <span>{job.scan_type === "demo" ? "Demo assessment" : "Local scan"}</span>
                      {job.target ? <span className="mono">{job.target}</span> : null}
                    </div>
                    <div className="row__meta">
                      <span title={job.started_at ? displayDate(job.started_at) : undefined}>
                        <Calendar aria-hidden="true" />
                        Started: {job.started_at ? relativeTime(job.started_at) : "not started"}
                      </span>
                      <span title={job.finished_at ? displayDate(job.finished_at) : undefined}>
                        Finished: {job.finished_at ? relativeTime(job.finished_at) : "not finished"}
                      </span>
                    </div>
                    {job.error ? <div className="row__error">{job.error}</div> : null}
                    {active ? (
                      <div className="progress row__progress" aria-hidden="true">
                        <div className="progress__bar" />
                      </div>
                    ) : null}
                  </div>
                  <div className="row__actions">
                    <StatusPill status={job.status} />
                    {job.scan_id !== null && job.scan_id !== undefined ? (
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={() => onOpenScan(job.scan_id as number | string)}
                      >
                        <FileSearch aria-hidden="true" />
                        View scan
                      </button>
                    ) : null}
                    <button
                      type="button"
                      className="btn btn-sm btn-danger"
                      aria-label={`Delete job #${shortId(id)}`}
                      onClick={() => setConfirmDelete(job)}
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

      <ConfirmDialog
        open={confirmDelete !== null}
        title="Delete this job?"
        description={
          confirmDelete
            ? `Job #${shortId(confirmDelete.id)} will be removed from the list. The assessment it produced, if any, is kept.`
            : ""
        }
        confirmLabel="Delete job"
        busy={deleting}
        onConfirm={() => {
          if (confirmDelete) void remove(confirmDelete);
        }}
        onCancel={() => setConfirmDelete(null)}
      />
    </div>
  );
}
