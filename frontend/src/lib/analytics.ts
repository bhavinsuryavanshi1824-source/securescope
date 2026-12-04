// Derived figures for the dashboard and the scan pages. Everything here is
// computed from the rows the API returns; nothing is stored or invented.

import type { Finding, Scan } from "../api";
import { riskTone, type Tone } from "../theme";

export type SeverityCounts = Record<Tone, number> & { total: number };

// The largest score the rule engine in backend/risk_engine/engine.py can
// assign to a finding: +2 for a port that needs careful access controls (21,
// 23, 445, 3389) and +2 for an unencrypted telnet or ftp service. The third
// rule (+1 for an unencrypted web port, 80 or 8080) cannot add to the first,
// because the two port sets do not overlap.
export const MAX_RISK_SCORE = 4;

export function findingsOf(scan: Scan): Finding[] {
  return Array.isArray(scan.findings) ? scan.findings : [];
}

export function countBySeverity(findings: Finding[]): SeverityCounts {
  const counts: SeverityCounts = { high: 0, medium: 0, low: 0, info: 0, total: findings.length };
  for (const finding of findings) counts[riskTone(finding.risk_level)] += 1;
  return counts;
}

export function riskScoreOf(finding: Finding): number {
  const score = Number(finding.risk_score);
  return Number.isFinite(score) ? Math.max(0, score) : 0;
}

// The scale scores are drawn against: the engine's maximum, or a larger score
// if the engine ever returns one, so that nothing is silently capped.
export function scoreCeiling(findings: Finding[]): number {
  return findings.reduce((top, finding) => Math.max(top, riskScoreOf(finding)), MAX_RISK_SCORE);
}

// The average rule score of the findings, as a percentage of the maximum.
// 0 means no rule matched anywhere; 100 means every finding scored the maximum.
export function riskIndex(findings: Finding[]): number {
  if (findings.length === 0) return 0;
  const sum = findings.reduce((total, finding) => total + riskScoreOf(finding), 0);
  return Math.round((100 * sum) / (scoreCeiling(findings) * findings.length));
}

export type RiskBand = "minimal" | "low" | "moderate" | "high";

export function riskBand(index: number): RiskBand {
  if (index >= 75) return "high";
  if (index >= 50) return "moderate";
  if (index >= 25) return "low";
  return "minimal";
}

export const riskBandLabel: Record<RiskBand, string> = {
  minimal: "Minimal",
  low: "Low",
  moderate: "Moderate",
  high: "High",
};

export function findingTitle(finding: Finding): string {
  const service = String(finding.service || "unknown service");
  return `${service.toUpperCase()} · port ${finding.port ?? "unknown"}`;
}

export function scanTitle(scan: Scan, shortId: (id: unknown) => string): string {
  return `Assessment #${shortId(scan.id)}`;
}

export function timeOf(value?: string): number {
  const time = value ? new Date(value).getTime() : Number.NaN;
  return Number.isNaN(time) ? 0 : time;
}
