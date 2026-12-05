import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Calendar,
  CheckCircle2,
  Download,
  FileSearch,
  FolderKanban,
  Gauge,
  History,
  ListChecks,
  Radar,
  RefreshCw,
  Shield,
  Target,
  Trash2,
} from "lucide-react";

import {
  apiRequest,
  downloadScanReport,
  errorMessage,
  isBackendUnavailable,
  WAIT_FOR_BACKEND,
  type Finding,
  type Job,
  type Project,
  type Scan,
} from "../api";
import { BorderBeam } from "../components/BorderBeam";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { CountUp } from "../components/CountUp";
import { FindingCard } from "../FindingCard";
import { GlassCard } from "../components/GlassCard";
import { EmptyState, PageHeader } from "../components/Primitives";
import { Reveal, Stagger, StaggerItem } from "../components/Reveal";
import { ScanProgress } from "../components/ScanProgress";
import { SkeletonRows } from "../components/Skeleton";
import { ActivityChart } from "../components/charts/ActivityChart";
import { RiskGauge } from "../components/charts/RiskGauge";
import { SeverityDonut } from "../components/charts/SeverityDonut";
import {
  countBySeverity,
  findingsOf,
  findingTitle,
  MAX_RISK_SCORE,
  riskBand,
  riskBandLabel,
  riskIndex,
} from "../lib/analytics";
import { displayDate, relativeTime, riskTone, shortId } from "../theme";

// How often a queued or running job is checked.
const POLL_INTERVAL_MS = 2000;
const RECENT_SCANS = 6;
const RECENT_FINDINGS = 5;

type Props = {
  token: string | null;
  /** True while the backend answers its health check. */
  backendOnline: boolean;
  onOpenScan: (id: number | string) => void;
  onOpenFindings: (id: number | string) => void;
  onViewAllScans: () => void;
};

type Stat = {
  label: string;
  value: number;
  hint: string;
  icon: ReactNode;
  tone: string;
  suffix?: string;
};

export function Dashboard({
  token,
  backendOnline,
  onOpenScan,
  onOpenFindings,
  onViewAllScans,
}: Props) {
  const [target, setTarget] = useState("127.0.0.1");
  const [projectId, setProjectId] = useState("");
  const [projects, setProjects] = useState<Project[]>([]);
  const [scans, setScans] = useState<Scan[]>([]);
  const [activeScan, setActiveScan] = useState<Scan | null>(null);
  const [findings, setFindings] = useState<Finding[]>([]);
  const [job, setJob] = useState<Job | null>(null);
  const [starting, setStarting] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [initialLoading, setInitialLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [expanded, setExpanded] = useState(true);
  const [confirmDelete, setConfirmDelete] = useState<Scan | null>(null);
  const [deleting, setDeleting] = useState(false);

  // The message a failed load left on screen while the backend could not be
  // reached. It is kept so the load can be retried, and the message cleared,
  // once the health check reports the backend reachable again.
  const reconnect = useRef("");

  // State is only written from promise callbacks, so calling this from an
  // effect never causes an extra render before the request has answered.
  const loadScans = useCallback(
    () =>
      apiRequest<Scan[]>(token, "/scans/")
        .then((rows) => {
          setScans(rows);
          reconnect.current = "";
        })
        .catch((err: unknown) => {
          const text = errorMessage(err, "Could not load scans.");
          // Only a failure the backend being unreachable can explain is
          // retried later. A sign-in or permission answer is not.
          reconnect.current = isBackendUnavailable(err) ? text : "";
          setError(text);
        })
        .finally(() => {
          setInitialLoading(false);
          setRefreshing(false);
        }),
    [token],
  );

  const loadProjects = useCallback(
    () =>
      apiRequest<Project[]>(token, "/api/projects/")
        .then((rows) => {
          setProjects(rows);
        })
        .catch((err: unknown) => {
          setError(errorMessage(err, "Could not load projects."));
        }),
    [token],
  );

  // Both loaders only change when the token changes, so this runs once per
  // session instead of on every render.
  useEffect(() => {
    void loadScans();
    void loadProjects();
  }, [loadScans, loadProjects]);

  // The health check has just reported the backend reachable again after a
  // load failed, so the dashboard loads once more instead of staying empty
  // until the user presses Refresh.
  useEffect(() => {
    const pending = reconnect.current;
    if (!backendOnline || !pending) return;
    reconnect.current = "";
    setRefreshing(true);
    void Promise.all([loadScans(), loadProjects()]).then(() => {
      setError((current) => (current === pending ? "" : current));
    });
  }, [backendOnline, loadScans, loadProjects]);

  const jobId = job?.id;
  const jobActive = job?.status === "queued" || job?.status === "running";

  // Follow the job the API created until the scan is stored or the job fails.
  useEffect(() => {
    if (jobId === undefined || jobId === null || !jobActive) return;
    let cancelled = false;

    const poll = async () => {
      try {
        const current = await apiRequest<Job>(
          token,
          `/jobs/${encodeURIComponent(String(jobId))}`,
        );
        if (cancelled) return;

        if (current.status === "completed") {
          if (current.scan_id === null || current.scan_id === undefined) {
            setJob(null);
            setError("The job finished without a scan.");
            return;
          }
          const scan = await apiRequest<Scan>(
            token,
            `/scans/${encodeURIComponent(String(current.scan_id))}`,
          );
          if (cancelled) return;
          setJob(null);
          setActiveScan(scan);
          setFindings(findingsOf(scan));
          setExpanded(true);
          // Refresh the history before announcing success so the totals and the
          // history list already include the new assessment. Clearing the job
          // ends this polling effect, so `cancelled` is expected to be true
          // from here on and must not stop the message from being set.
          await loadScans();
          setMessage(
            `${current.scan_type === "demo" ? "Demo assessment" : "Local scan"} completed successfully.`,
          );
        } else if (current.status === "failed") {
          setJob(null);
          setError(`The scan failed: ${current.error || "no reason was recorded."}`);
        } else {
          setJob(current);
        }
      } catch (err) {
        if (cancelled) return;
        const text = errorMessage(err, "Could not read the job status.");
        // A status check that could not reach the backend says nothing about
        // the scan, so the message must not suggest it was cancelled. The
        // next check is already scheduled.
        setError(
          isBackendUnavailable(err) ? `${text} This does not mean the scan was cancelled.` : text,
        );
      }
    };

    void poll();
    const timer = setInterval(() => {
      void poll();
    }, POLL_INTERVAL_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [jobId, jobActive, token, loadScans]);

  async function runAssessment(mode: "demo" | "real") {
    setStarting(true);
    setError("");
    setMessage("");
    try {
      const body: Record<string, unknown> = { project_id: projectId || null };
      if (mode === "real") body.target = target;
      // The backend creates the job before it answers, so this request is
      // never abandoned by the browser (see WAIT_FOR_BACKEND).
      const queued = await apiRequest<Job>(
        token,
        `/scans/${mode}`,
        { method: "POST", body: JSON.stringify(body) },
        WAIT_FOR_BACKEND,
      );
      setJob(queued);
      setMessage(
        `${mode === "demo" ? "Demo assessment" : "Local scan"} queued as job #${shortId(queued.id)}.`,
      );
    } catch (err) {
      // A start request that did not complete may still have created the job,
      // so the message must not suggest the scan was cancelled.
      setError(
        isBackendUnavailable(err)
          ? "The request to start the assessment did not complete. The scan may still have started, so check Jobs before starting another."
          : errorMessage(err, "Could not start the assessment."),
      );
    } finally {
      setStarting(false);
    }
  }

  async function download(id: number | string, type: "csv" | "pdf") {
    try {
      await downloadScanReport(token, id, type);
    } catch (err) {
      setError(errorMessage(err, "Report download failed."));
    }
  }

  async function removeScan(scan: Scan) {
    setDeleting(true);
    try {
      await apiRequest(token, `/scans/${encodeURIComponent(String(scan.id))}`, {
        method: "DELETE",
      });
      setConfirmDelete(null);
      if (activeScan && String(activeScan.id) === String(scan.id)) {
        setActiveScan(null);
        setFindings([]);
      }
      setMessage(`Assessment #${shortId(scan.id)} deleted.`);
      await loadScans();
    } catch (err) {
      setError(errorMessage(err, "Could not delete the assessment."));
    } finally {
      setDeleting(false);
    }
  }

  function showFindings(scan: Scan) {
    setActiveScan(scan);
    setFindings(findingsOf(scan));
    setError("");
    setMessage(`Viewing assessment #${shortId(scan.id)}.`);
    setExpanded(true);
  }

  const allFindings = useMemo(() => scans.flatMap(findingsOf), [scans]);
  const totals = useMemo(() => countBySeverity(allFindings), [allFindings]);
  const index = useMemo(() => riskIndex(allFindings), [allFindings]);
  const activeCounts = useMemo(() => countBySeverity(findings), [findings]);
  const latest = scans[0];
  const recentScans = scans.slice(0, RECENT_SCANS);
  const recentFindings = latest ? findingsOf(latest).slice(0, RECENT_FINDINGS) : [];
  const apiFieldsAvailable = findings.some(
    (finding) => finding.explanation || finding.remediation || finding.priority,
  );
  const projectNames = useMemo(
    () => new Map(projects.map((project) => [String(project.id), project.name])),
    [projects],
  );

  const stats: Stat[] = [
    {
      label: "Saved assessments",
      value: scans.length,
      hint: latest?.created_at
        ? `Latest ${relativeTime(latest.created_at)}`
        : "Run your first assessment below",
      icon: <History />,
      tone: "",
    },
    {
      label: "Total findings",
      value: totals.total,
      hint: `Across ${scans.length} assessment${scans.length === 1 ? "" : "s"}`,
      icon: <ListChecks />,
      tone: "",
    },
    {
      label: "High / Critical",
      value: totals.high,
      hint:
        totals.total > 0
          ? `${Math.round((100 * totals.high) / totals.total)}% of all findings`
          : "No findings recorded yet",
      icon: <AlertTriangle />,
      tone: "stat--high",
    },
    {
      label: "Risk index",
      value: index,
      suffix: " / 100",
      hint: `${riskBandLabel[riskBand(index)]} · average rule score`,
      icon: <Gauge />,
      tone: "stat--accent",
    },
  ];

  return (
    <div className="page">
      <PageHeader
        eyebrow="Security overview"
        icon={<Shield aria-hidden="true" />}
        title="Dashboard"
        subtitle="Network assessment, risk explanations and remediation guidance."
        actions={
          <button
            type="button"
            className="btn"
            onClick={() => {
              setRefreshing(true);
              void loadScans();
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
      {message ? (
        <div className="alert alert--success" role="status">
          <CheckCircle2 aria-hidden="true" />
          <span>{message}</span>
        </div>
      ) : null}

      {/* Overview */}
      {initialLoading ? (
        <SkeletonRows rows={2} label="Loading the security overview" />
      ) : (
        <Stagger className="grid-stats">
          {stats.map((stat) => (
            <StaggerItem key={stat.label}>
              <GlassCard className={`stat ${stat.tone}`.trim()}>
                <div className="stat__top">
                  <span className="stat__label">{stat.label}</span>
                  <span className="icon-chip" aria-hidden="true">
                    {stat.icon}
                  </span>
                </div>
                <div className="stat__value">
                  <CountUp value={stat.value} suffix={stat.suffix} />
                </div>
                <div className="stat__hint">{stat.hint}</div>
              </GlassCard>
            </StaggerItem>
          ))}
        </Stagger>
      )}

      {/* Quick scan and severity distribution */}
      <div className="grid-split">
        <Reveal>
          <GlassCard className="quick-scan">
            {jobActive ? <BorderBeam /> : null}
            <div>
              <h2 className="card-title">
                <Radar aria-hidden="true" />
                Quick scan
              </h2>
              <p className="card-sub">
                Use a sample assessment to explore the dashboard, or scan your own local machine.
                Real scans are restricted to loopback addresses.
              </p>
            </div>

            <div className="quick-scan__form">
              <label className="field">
                <span className="label">Local scan target</span>
                <input
                  className="input mono"
                  value={target}
                  onChange={(event) => setTarget(event.target.value)}
                  aria-label="Local scan target"
                />
              </label>
              <label className="field">
                <span className="label">Project</span>
                <select
                  className="select"
                  value={projectId}
                  onChange={(event) => setProjectId(event.target.value)}
                  aria-label="Project for this assessment"
                >
                  <option value="">No project</option>
                  {projects.map((project) => (
                    <option key={String(project.id)} value={String(project.id)}>
                      {project.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <div className="quick-scan__actions">
              <button
                type="button"
                className="btn btn-primary"
                disabled={starting || jobActive}
                onClick={() => void runAssessment("demo")}
              >
                <Radar aria-hidden="true" />
                {starting ? "Working…" : "Run Demo Scan"}
              </button>
              <button
                type="button"
                className="btn"
                disabled={starting || jobActive}
                onClick={() => void runAssessment("real")}
              >
                <Target aria-hidden="true" />
                Run Local Scan
              </button>
            </div>

            {job ? <ScanProgress job={job} /> : null}
          </GlassCard>
        </Reveal>

        <Reveal delay={0.06}>
          <GlassCard className="card-pad">
            <div className="card-head">
              <div>
                <h2 className="card-title">
                  <AlertTriangle aria-hidden="true" />
                  Severity distribution
                </h2>
                <p className="card-sub">Every finding of every saved assessment.</p>
              </div>
            </div>
            {totals.total === 0 ? (
              <EmptyState
                icon={<Shield />}
                title="No findings yet"
                text="Findings appear here as soon as an assessment has been saved."
              />
            ) : (
              <SeverityDonut counts={totals} />
            )}
          </GlassCard>
        </Reveal>
      </div>

      {/* Activity and risk */}
      <div className="grid-split">
        <Reveal>
          <GlassCard className="card-pad">
            <div className="card-head">
              <div>
                <h2 className="card-title">
                  <Activity aria-hidden="true" />
                  Recent scan activity
                </h2>
                <p className="card-sub">
                  Findings per assessment, oldest on the left. Select a bar to open the assessment.
                </p>
              </div>
            </div>
            {scans.length === 0 ? (
              <EmptyState
                icon={<Activity />}
                title="No activity yet"
                text="Each saved assessment adds a bar to this chart."
              />
            ) : (
              <ActivityChart scans={scans} onSelect={(scan) => onOpenScan(scan.id)} />
            )}
          </GlassCard>
        </Reveal>

        <Reveal delay={0.06}>
          <GlassCard className="card-pad">
            <div className="card-head">
              <div>
                <h2 className="card-title">
                  <Gauge aria-hidden="true" />
                  Risk score
                </h2>
                <p className="card-sub">Average rule score of all findings.</p>
              </div>
            </div>
            <RiskGauge
              index={index}
              caption={`0 means no rule matched any finding; 100 means every finding reached the maximum score of ${MAX_RISK_SCORE}. It is a triage indicator, not a confirmed vulnerability rating.`}
            />
          </GlassCard>
        </Reveal>
      </div>

      {/* Recent findings and recent assessments */}
      <div className="grid-split">
        <Reveal>
          <GlassCard className="card-pad">
            <div className="card-head">
              <div>
                <h2 className="card-title">
                  <ListChecks aria-hidden="true" />
                  Recent findings
                </h2>
                <p className="card-sub">
                  {latest
                    ? `From assessment #${shortId(latest.id)} · ${latest.target}`
                    : "The newest findings appear here."}
                </p>
              </div>
              {latest ? (
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => onOpenFindings(latest.id)}
                >
                  View all
                  <ArrowRight aria-hidden="true" />
                </button>
              ) : null}
            </div>
            {recentFindings.length === 0 ? (
              <EmptyState
                icon={<ListChecks />}
                title={latest ? "No findings in the latest assessment" : "No findings yet"}
                text={
                  latest
                    ? "The newest assessment did not record any finding."
                    : "Run a demo or local scan to see findings."
                }
              />
            ) : (
              <div className="activity-list">
                {recentFindings.map((finding, index) => (
                  <button
                    type="button"
                    className="activity"
                    key={`${finding.port ?? "port"}-${finding.service ?? "service"}-${index}`}
                    onClick={() => onOpenFindings(latest.id)}
                  >
                    <span className={`badge badge--${riskTone(finding.risk_level)}`}>
                      {(finding.risk_level || "INFO").toUpperCase()}
                    </span>
                    <span className="activity__body">
                      <span className="activity__title">{findingTitle(finding)}</span>
                      <span className="activity__meta">
                        {finding.encrypted === true
                          ? "Reported as encrypted"
                          : finding.encrypted === false
                            ? "Not encrypted"
                            : "Encryption unknown"}
                        {typeof finding.risk_score === "number"
                          ? ` · score ${finding.risk_score}`
                          : ""}
                      </span>
                    </span>
                  </button>
                ))}
              </div>
            )}
          </GlassCard>
        </Reveal>

        <Reveal delay={0.06}>
          <GlassCard className="card-pad">
            <div className="card-head">
              <div>
                <h2 className="card-title">
                  <History aria-hidden="true" />
                  Recent assessments
                </h2>
                <p className="card-sub">Select a saved assessment to review its findings.</p>
              </div>
              {scans.length > RECENT_SCANS ? (
                <button type="button" className="btn btn-sm" onClick={onViewAllScans}>
                  View all
                </button>
              ) : null}
            </div>
            {recentScans.length === 0 ? (
              <EmptyState
                icon={<History />}
                title="No saved assessments"
                text="Assessments you run are stored here with their reports."
              />
            ) : (
              <div className="stack">
                {recentScans.map((scan) => (
                  <div className="row" key={String(scan.id)}>
                    <div className="row__main">
                      <div className="row__title">
                        Assessment #{shortId(scan.id)}
                        <span className="mono">{scan.target}</span>
                      </div>
                      <div className="row__meta">
                        <span title={displayDate(scan.created_at)}>
                          <Calendar aria-hidden="true" />
                          {relativeTime(scan.created_at)}
                        </span>
                        <span>
                          <ListChecks aria-hidden="true" />
                          {findingsOf(scan).length} findings
                        </span>
                        {scan.project_id ? (
                          <span>
                            <FolderKanban aria-hidden="true" />
                            {projectNames.get(String(scan.project_id)) ?? "Unknown project"}
                          </span>
                        ) : null}
                      </div>
                    </div>
                    <div className="row__actions">
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={() => showFindings(scan)}
                      >
                        <FileSearch aria-hidden="true" />
                        Findings
                      </button>
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={() => void download(scan.id, "csv")}
                      >
                        <Download aria-hidden="true" />
                        CSV
                      </button>
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={() => void download(scan.id, "pdf")}
                      >
                        <Download aria-hidden="true" />
                        PDF
                      </button>
                      <button
                        type="button"
                        className="btn btn-sm btn-danger"
                        aria-label={`Delete assessment #${shortId(scan.id)}`}
                        onClick={() => setConfirmDelete(scan)}
                      >
                        <Trash2 aria-hidden="true" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </GlassCard>
        </Reveal>
      </div>

      {/* Findings of the selected assessment */}
      <Reveal>
        <GlassCard className="card-pad">
          <div className="card-head">
            <div>
              <h2 className="card-title">
                <FileSearch aria-hidden="true" />
                Security findings
              </h2>
              <p className="card-sub">
                {activeScan
                  ? `Assessment #${shortId(activeScan.id)} · Target: ${activeScan.target} · ${activeCounts.total} findings (${activeCounts.high} high, ${activeCounts.medium} medium, ${activeCounts.low} low)`
                  : "Run a demo or local scan to see findings."}
              </p>
            </div>
            {activeScan ? (
              <div className="inline">
                <button type="button" className="btn btn-sm" onClick={() => onOpenScan(activeScan.id)}>
                  Open details
                </button>
                <button type="button" className="btn btn-sm" onClick={() => setExpanded((value) => !value)}>
                  {expanded ? "Collapse" : "Show findings"}
                </button>
              </div>
            ) : null}
          </div>

          {!expanded ? null : findings.length === 0 ? (
            <EmptyState
              icon={<ListChecks />}
              title={activeScan ? "No findings for this assessment" : "Nothing selected"}
              text={
                activeScan
                  ? "This assessment did not record any finding."
                  : "Choose an assessment above or run a new scan."
              }
            />
          ) : (
            <div className="finding-stack">
              {findings.map((finding, index) => (
                <FindingCard
                  key={`${finding.port ?? "port"}-${finding.service ?? "service"}-${index}`}
                  finding={finding}
                />
              ))}
            </div>
          )}

          {findings.length > 0 && !apiFieldsAvailable ? (
            <div className="alert alert--warning finding-stack__note" role="status">
              <AlertTriangle aria-hidden="true" />
              <span>
                The API returned findings, but none contains explanation, remediation, or priority.
                Check the backend response.
              </span>
            </div>
          ) : null}
        </GlassCard>
      </Reveal>

      <p className="page-footnote">
        SecureScope AI provides rule-based assessment guidance. An open port or detected service
        does not by itself confirm a vulnerability. Review findings in context before taking
        remediation actions.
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
          if (confirmDelete) void removeScan(confirmDelete);
        }}
        onCancel={() => setConfirmDelete(null)}
      />
    </div>
  );
}
