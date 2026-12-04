import { useEffect, useMemo, useState } from "react";

import { AlertTriangle, ListChecks, Search } from "lucide-react";

import { apiRequest, errorMessage, type Finding, type Scan } from "../api";
import { FindingCard } from "../FindingCard";
import { GlassCard } from "../components/GlassCard";
import { EmptyState, PageHeader } from "../components/Primitives";
import { Stagger, StaggerItem } from "../components/Reveal";
import { SkeletonRows } from "../components/Skeleton";
import { countBySeverity, findingTitle } from "../lib/analytics";
import { scanLabel, useScanList } from "../lib/useScanList";
import { riskTone, shortId, toneLabel, type Tone } from "../theme";

type Loaded = { id: string; scan: Scan | null; findings: Finding[]; error: string };

const FILTERS: (Tone | "all")[] = ["all", "high", "medium", "low", "info"];

type Props = {
  token: string | null;
  scanId: string;
  onScanChange: (value: string) => void;
  onOpenScan: (id: number | string) => void;
};

export function FindingsPage({ token, scanId, onScanChange, onOpenScan }: Props) {
  const { scans, error: listError, loading: listLoading } = useScanList(token);
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [filter, setFilter] = useState<Tone | "all">("all");
  const [query, setQuery] = useState("");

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
            error: errorMessage(err, "Could not load findings."),
          });
        }
      }
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [token, scanId]);

  const loading = scanId !== "" && loaded?.id !== scanId;
  const scan = loading ? null : loaded?.scan ?? null;
  const findings = useMemo(() => (loading ? [] : loaded?.findings ?? []), [loading, loaded]);
  const error = loading ? "" : loaded?.error ?? "";
  const counts = useMemo(() => countBySeverity(findings), [findings]);

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return findings.filter((finding) => {
      if (filter !== "all" && riskTone(finding.risk_level) !== filter) return false;
      if (!needle) return true;
      return findingTitle(finding).toLowerCase().includes(needle);
    });
  }, [findings, filter, query]);

  return (
    <div className="page">
      <PageHeader
        eyebrow="Triage"
        icon={<ListChecks aria-hidden="true" />}
        title="Findings"
        subtitle="Risk scores, explanations and remediation guidance for one assessment."
      />

      <GlassCard className="card-pad" spotlight={false}>
        <div className="toolbar">
          <div className="toolbar__group">
            <label className="field">
              <span className="label">Assessment</span>
              <select
                className="select"
                value={scanId}
                onChange={(event) => onScanChange(event.target.value)}
                aria-label="Scan"
              >
                <option value="">Select a scan</option>
                {scans.map((item) => (
                  <option key={String(item.id)} value={String(item.id)}>
                    {scanLabel(item)}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="label">Search</span>
              <span className="input-with-icon">
                <Search aria-hidden="true" />
                <input
                  className="input"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  placeholder="Service or port"
                  aria-label="Search findings by service or port"
                />
              </span>
            </label>
          </div>
          {scan ? (
            <button type="button" className="btn" onClick={() => onOpenScan(scan.id)}>
              Open assessment
            </button>
          ) : null}
        </div>

        {scan ? (
          <div className="chips chips--spaced" role="group" aria-label="Filter by severity">
            {FILTERS.map((item) => (
              <button
                key={item}
                type="button"
                className="chip"
                aria-pressed={filter === item}
                onClick={() => setFilter(item)}
              >
                {item === "all" ? "All" : toneLabel[item]}
                <span className="chip__count">{item === "all" ? counts.total : counts[item]}</span>
              </button>
            ))}
          </div>
        ) : null}
      </GlassCard>

      {error || listError ? (
        <div className="alert alert--error" role="alert">
          <AlertTriangle aria-hidden="true" />
          <span>{error || listError}</span>
        </div>
      ) : null}

      {!scanId ? (
        <EmptyState
          icon={<ListChecks />}
          title="Select an assessment"
          text={
            listLoading
              ? "Loading your assessments…"
              : "Choose a scan to see its findings, risk scores and remediation guidance."
          }
        />
      ) : loading ? (
        <SkeletonRows rows={3} label="Loading findings" />
      ) : !scan ? (
        <EmptyState
          icon={<AlertTriangle />}
          title="No findings to display"
          text="The assessment could not be loaded."
        />
      ) : (
        <>
          <p className="hint">
            Assessment #{shortId(scan.id)} · Target: {scan.target} · {counts.total} findings (
            {counts.high} high, {counts.medium} medium, {counts.low} low)
            {visible.length !== findings.length ? ` · showing ${visible.length}` : ""}
          </p>
          {findings.length === 0 ? (
            <EmptyState
              icon={<ListChecks />}
              title="This assessment has no findings"
              text="Nothing was detected by the rules for this target."
            />
          ) : visible.length === 0 ? (
            <EmptyState
              icon={<Search />}
              title="No finding matches the filter"
              text="Clear the severity filter or the search text to see every finding."
              action={
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => {
                    setFilter("all");
                    setQuery("");
                  }}
                >
                  Clear filters
                </button>
              }
            />
          ) : (
            <Stagger className="finding-stack">
              {visible.map((finding, index) => (
                <StaggerItem key={`${finding.port ?? "port"}-${finding.service ?? "service"}-${index}`}>
                  <FindingCard finding={finding} />
                </StaggerItem>
              ))}
            </Stagger>
          )}
        </>
      )}
    </div>
  );
}
