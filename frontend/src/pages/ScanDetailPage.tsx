import { useEffect, useMemo, useState } from "react";

import {
  AlertTriangle,
  ArrowLeft,
  Calendar,
  Download,
  FolderKanban,
  ListChecks,
  Radar,
  Target,
  Trash2,
} from "lucide-react";

import {
  apiRequest,
  downloadScanReport,
  errorMessage,
  type Finding,
  type Project,
  type Scan,
} from "../api";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { FindingCard } from "../FindingCard";
import { GlassCard } from "../components/GlassCard";
import { EmptyState, PageHeader } from "../components/Primitives";
import { Reveal } from "../components/Reveal";
import { SkeletonRows } from "../components/Skeleton";
import { RiskGauge } from "../components/charts/RiskGauge";
import { ScoreBars } from "../components/charts/ScoreBars";
import { SeverityDonut } from "../components/charts/SeverityDonut";
import { countBySeverity, MAX_RISK_SCORE, riskIndex } from "../lib/analytics";
import { displayDate, shortId } from "../theme";

type Loaded = { id: string; scan: Scan | null; findings: Finding[]; error: string };

type Props = {
  token: string | null;
  scanId: string;
  onBack: () => void;
  onOpenFindings: (id: number | string) => void;
  onDeleted: () => void;
};

// One saved assessment: its summary, the severity distribution, the rule
// score of every finding and the findings themselves.
export function ScanDetailPage({ token, scanId, onBack, onOpenFindings, onDeleted }: Props) {
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [downloadError, setDownloadError] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    if (!scanId) return;
    let cancelled = false;
    const load = async () => {
      try {
        const path = `/scans/${encodeURIComponent(scanId)}`;
        const [scan, findings] = await Promise.all([
          apiRequest<Scan>(token, path),
          apiRequest<Finding[]>(token, `${path}/findings/`),
        ]);
        if (!cancelled) setLoaded({ id: scanId, scan, findings, error: "" });
      } catch (err) {
        if (!cancelled) {
          setLoaded({
            id: scanId,
            scan: null,
            findings: [],
            error: errorMessage(err, "Could not load the assessment."),
          });
        }
      }
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [token, scanId]);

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

  // Nothing has been loaded for this assessment yet.
  const loading = loaded?.id !== scanId;
  const scan = loading ? null : loaded?.scan ?? null;
  const findings = useMemo(() => (loading ? [] : loaded?.findings ?? []), [loading, loaded]);
  const error = loading ? "" : loaded?.error ?? "";
  const counts = useMemo(() => countBySeverity(findings), [findings]);
  const index = useMemo(() => riskIndex(findings), [findings]);
  const project = scan?.project_id
    ? projects.find((item) => String(item.id) === String(scan.project_id))
    : undefined;

  const download = async (type: "csv" | "pdf") => {
    if (!scan) return;
    try {
      await downloadScanReport(token, scan.id, type);
      setDownloadError("");
    } catch (err) {
      setDownloadError(errorMessage(err, "Report download failed."));
    }
  };

  const remove = async () => {
    if (!scan) return;
    setDeleting(true);
    try {
      await apiRequest(token, `/scans/${encodeURIComponent(String(scan.id))}`, {
        method: "DELETE",
      });
      setConfirmDelete(false);
      onDeleted();
    } catch (err) {
      setDownloadError(errorMessage(err, "Could not delete the assessment."));
      setConfirmDelete(false);
    } finally {
      setDeleting(false);
    }
  };

  if (!scanId) {
    return (
      <div className="page">
        <PageHeader
          eyebrow="Assessments"
          icon={<Radar aria-hidden="true" />}
          title="Scan details"
          subtitle="Select an assessment from the Scans page to see its details."
        />
        <EmptyState
          icon={<Radar />}
          title="No assessment selected"
          text="Open the Scans page and choose an assessment."
          action={
            <button type="button" className="btn" onClick={onBack}>
              <ArrowLeft aria-hidden="true" />
              Back to scans
            </button>
          }
        />
      </div>
    );
  }

  return (
    <div className="page">
      <PageHeader
        eyebrow="Assessment"
        icon={<Radar aria-hidden="true" />}
        title={scan ? `Assessment #${shortId(scan.id)}` : "Scan details"}
        subtitle={scan ? `Target ${scan.target}` : "Loading the assessment…"}
        actions={
          <>
            <button type="button" className="btn" onClick={onBack}>
              <ArrowLeft aria-hidden="true" />
              Back to scans
            </button>
            {scan ? (
              <>
                <button type="button" className="btn" onClick={() => void download("csv")}>
                  <Download aria-hidden="true" />
                  CSV report
                </button>
                <button type="button" className="btn" onClick={() => void download("pdf")}>
                  <Download aria-hidden="true" />
                  PDF report
                </button>
                <button
                  type="button"
                  className="btn btn-danger"
                  onClick={() => setConfirmDelete(true)}
                >
                  <Trash2 aria-hidden="true" />
                  Delete
                </button>
              </>
            ) : null}
          </>
        }
      />

      {error ? (
        <div className="alert alert--error" role="alert">
          <AlertTriangle aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : null}
      {downloadError ? (
        <div className="alert alert--error" role="alert">
          <AlertTriangle aria-hidden="true" />
          <span>{downloadError}</span>
        </div>
      ) : null}

      {loading ? (
        <SkeletonRows rows={3} label="Loading the assessment" />
      ) : !scan ? (
        <EmptyState
          icon={<AlertTriangle />}
          title="Assessment not available"
          text="It may have been deleted, or it belongs to another account."
        />
      ) : (
        <>
          <Reveal>
            <GlassCard className="card-pad">
              <div className="detail-head">
                <div>
                  <h2 className="card-title">
                    <Target aria-hidden="true" />
                    <span className="mono">{scan.target}</span>
                  </h2>
                  <div className="detail-facts">
                    <span>
                      <Calendar aria-hidden="true" />
                      {displayDate(scan.created_at)}
                    </span>
                    <span>
                      <ListChecks aria-hidden="true" />
                      {counts.total} findings ({counts.high} high, {counts.medium} medium,{" "}
                      {counts.low} low, {counts.info} informational)
                    </span>
                    <span>
                      <FolderKanban aria-hidden="true" />
                      {project ? project.name : scan.project_id ? "Unknown project" : "No project"}
                    </span>
                  </div>
                </div>
                <button type="button" className="btn" onClick={() => onOpenFindings(scan.id)}>
                  <ListChecks aria-hidden="true" />
                  Open in Findings
                </button>
              </div>
            </GlassCard>
          </Reveal>

          <div className="grid-split grid-split--even">
            <Reveal>
              <GlassCard className="card-pad">
                <div className="card-head">
                  <div>
                    <h2 className="card-title">Severity distribution</h2>
                    <p className="card-sub">Findings of this assessment.</p>
                  </div>
                </div>
                {counts.total === 0 ? (
                  <EmptyState
                    icon={<ListChecks />}
                    title="No findings"
                    text="This assessment did not record any finding."
                  />
                ) : (
                  <SeverityDonut counts={counts} />
                )}
              </GlassCard>
            </Reveal>
            <Reveal delay={0.06}>
              <GlassCard className="card-pad">
                <div className="card-head">
                  <div>
                    <h2 className="card-title">Risk score</h2>
                    <p className="card-sub">
                      Rule score of every finding, 0 to {MAX_RISK_SCORE}.
                    </p>
                  </div>
                </div>
                {findings.length === 0 ? (
                  <EmptyState
                    icon={<ListChecks />}
                    title="No scores to show"
                    text="Scores appear when the assessment has findings."
                  />
                ) : (
                  <div className="detail-scores">
                    <RiskGauge index={index} />
                    <ScoreBars findings={findings} />
                  </div>
                )}
              </GlassCard>
            </Reveal>
          </div>

          <Reveal>
            <GlassCard className="card-pad">
              <div className="card-head">
                <div>
                  <h2 className="card-title">
                    <ListChecks aria-hidden="true" />
                    Findings
                  </h2>
                  <p className="card-sub">
                    Explanations and remediation guidance as returned by the API.
                  </p>
                </div>
              </div>
              {findings.length === 0 ? (
                <EmptyState
                  icon={<ListChecks />}
                  title="No findings"
                  text="This assessment did not record any finding."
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
            </GlassCard>
          </Reveal>
        </>
      )}

      <ConfirmDialog
        open={confirmDelete}
        title="Delete this assessment?"
        description={
          scan
            ? `Assessment #${shortId(scan.id)} for ${scan.target} and its reports will be removed. This cannot be undone.`
            : ""
        }
        confirmLabel="Delete assessment"
        busy={deleting}
        onConfirm={() => void remove()}
        onCancel={() => setConfirmDelete(false)}
      />
    </div>
  );
}
