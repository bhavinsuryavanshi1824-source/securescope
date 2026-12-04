import { useMemo, useState } from "react";

import {
  AlertTriangle,
  Calendar,
  Download,
  FileSpreadsheet,
  FileText,
  ListChecks,
} from "lucide-react";

import { downloadScanReport, errorMessage } from "../api";
import { GlassCard } from "../components/GlassCard";
import { EmptyState, PageHeader } from "../components/Primitives";
import { Reveal } from "../components/Reveal";
import { countBySeverity, findingsOf, riskIndex } from "../lib/analytics";
import { scanLabel, useScanList } from "../lib/useScanList";
import { displayDate, shortId } from "../theme";

type Props = {
  token: string | null;
  scanId: string;
  onScanChange: (value: string) => void;
};

export function ReportsPage({ token, scanId, onScanChange }: Props) {
  const { scans, error: listError, loading } = useScanList(token);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<"csv" | "pdf" | null>(null);

  const selected = useMemo(
    () => scans.find((scan) => String(scan.id) === scanId) ?? null,
    [scans, scanId],
  );
  const counts = useMemo(() => (selected ? countBySeverity(findingsOf(selected)) : null), [selected]);
  const index = useMemo(() => (selected ? riskIndex(findingsOf(selected)) : 0), [selected]);

  const download = async (type: "csv" | "pdf") => {
    if (!scanId) {
      setError("Select a scan first.");
      return;
    }
    setBusy(type);
    try {
      await downloadScanReport(token, scanId, type);
      setError("");
    } catch (err) {
      setError(errorMessage(err, "Download failed."));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="page">
      <PageHeader
        eyebrow="Deliverables"
        icon={<FileText aria-hidden="true" />}
        title="Reports"
        subtitle="Reports are generated from your saved scan on the server and are only available for scans you own."
      />

      {error || listError ? (
        <div className="alert alert--error" role="alert">
          <AlertTriangle aria-hidden="true" />
          <span>{error || listError}</span>
        </div>
      ) : null}

      <Reveal>
        <GlassCard className="card-pad">
          <div className="card-head">
            <div>
              <h2 className="card-title">
                <Download aria-hidden="true" />
                Download a report
              </h2>
              <p className="card-sub">Choose an assessment, then a format.</p>
            </div>
          </div>

          <div className="report-pick">
            <label className="field">
              <span className="label">Assessment</span>
              <select
                className="select"
                value={scanId}
                onChange={(event) => onScanChange(event.target.value)}
                aria-label="Scan"
              >
                <option value="">Select a scan</option>
                {scans.map((scan) => (
                  <option key={String(scan.id)} value={String(scan.id)}>
                    {scanLabel(scan)}
                  </option>
                ))}
              </select>
            </label>
            <div className="inline">
              <button
                type="button"
                className="btn btn-primary"
                disabled={busy !== null || !scanId}
                onClick={() => void download("csv")}
              >
                <FileSpreadsheet aria-hidden="true" />
                {busy === "csv" ? "Preparing…" : "CSV"}
              </button>
              <button
                type="button"
                className="btn btn-primary"
                disabled={busy !== null || !scanId}
                onClick={() => void download("pdf")}
              >
                <FileText aria-hidden="true" />
                {busy === "pdf" ? "Preparing…" : "PDF"}
              </button>
            </div>
          </div>

          {selected && counts ? (
            <div className="report-preview">
              <div className="report-preview__item">
                <div className="report-preview__label">Target</div>
                <div className="report-preview__value report-preview__value--target mono">
                  {selected.target}
                </div>
              </div>
              <div className="report-preview__item">
                <div className="report-preview__label">Findings</div>
                <div className="report-preview__value">{counts.total}</div>
              </div>
              <div className="report-preview__item">
                <div className="report-preview__label">High / Critical</div>
                <div className="report-preview__value report-preview__value--high">
                  {counts.high}
                </div>
              </div>
              <div className="report-preview__item">
                <div className="report-preview__label">Medium</div>
                <div className="report-preview__value report-preview__value--medium">
                  {counts.medium}
                </div>
              </div>
              <div className="report-preview__item">
                <div className="report-preview__label">Risk index</div>
                <div className="report-preview__value">{index}</div>
              </div>
            </div>
          ) : null}

          {selected ? (
            <p className="hint report-preview__date">
              <Calendar aria-hidden="true" />
              Assessment #{shortId(selected.id)} · {displayDate(selected.created_at)}
            </p>
          ) : null}
        </GlassCard>
      </Reveal>

      {!scanId ? (
        <EmptyState
          icon={<FileText />}
          title="Select an assessment"
          text={
            loading
              ? "Loading your assessments…"
              : "Choose a scan above to download its CSV or PDF report."
          }
        />
      ) : null}

      <div className="grid-split grid-split--even">
        <Reveal>
          <GlassCard className="card-pad">
            <h2 className="card-title">
              <FileSpreadsheet aria-hidden="true" />
              CSV report
            </h2>
            <p className="card-sub card-sub--spaced">
              One row per finding with the target, port, service, risk level, risk score and the
              rules that matched. Suitable for spreadsheets and further analysis.
            </p>
          </GlassCard>
        </Reveal>
        <Reveal delay={0.06}>
          <GlassCard className="card-pad">
            <h2 className="card-title">
              <FileText aria-hidden="true" />
              PDF report
            </h2>
            <p className="card-sub card-sub--spaced">
              A formatted A4 document with the assessment metadata, an executive summary, the risk
              summary and the details of every finding.
            </p>
          </GlassCard>
        </Reveal>
      </div>

      <p className="page-footnote">
        <ListChecks aria-hidden="true" />
        Reports are generated on demand from the stored assessment, so they always match what the
        Findings page shows.
      </p>
    </div>
  );
}
