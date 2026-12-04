import { CircleHelp, Gauge, Lock, LockOpen, ShieldAlert, Wrench } from "lucide-react";

import type { Finding } from "./api";
import { priorityTone, riskTone } from "./theme";

// One security finding with its risk explanation and remediation guidance.
// The text is whatever the API returned; the placeholders below only appear
// when a field is missing from the response.
export function FindingCard({ finding }: { finding: Finding }) {
  const tone = riskTone(finding.risk_level);
  const priority = priorityTone(finding.priority);
  const hasScore = typeof finding.risk_score === "number";
  const reasons = Array.isArray(finding.reasons) ? finding.reasons : [];

  return (
    <article className={`finding finding--${tone}`}>
      <div className="finding__head">
        <h3 className="finding__title">
          <span className="finding__service">{String(finding.service || "Unknown service")}</span>
          <span className="finding__port">port {finding.port ?? "unknown"}</span>
        </h3>
        <div className="finding__badges">
          <span className={`badge badge--${tone}`}>
            {(finding.risk_level || "INFO").toUpperCase()}
          </span>
          <span className={`badge badge--${priority}`}>
            {finding.priority || "Priority unavailable"}
          </span>
        </div>
      </div>

      <div className="finding__facts">
        <span>
          {finding.encrypted === true ? (
            <Lock aria-hidden="true" />
          ) : finding.encrypted === false ? (
            <LockOpen aria-hidden="true" />
          ) : (
            <CircleHelp aria-hidden="true" />
          )}
          Encryption:{" "}
          <strong>
            {finding.encrypted === true
              ? "Reported as encrypted"
              : finding.encrypted === false
                ? "Not encrypted"
                : "Unknown"}
          </strong>
        </span>
        {hasScore ? (
          <span>
            <Gauge aria-hidden="true" />
            Risk score: <strong>{finding.risk_score}</strong>
          </span>
        ) : null}
      </div>

      <div className="finding__grid">
        <div className="finding__block">
          <h4>
            <ShieldAlert aria-hidden="true" />
            Risk explanation
          </h4>
          <p>{finding.explanation || "No explanation was provided by the API."}</p>
        </div>
        <div className="finding__block finding__block--remediation">
          <h4>
            <Wrench aria-hidden="true" />
            Recommended remediation
          </h4>
          <p>{finding.remediation || "No remediation guidance was provided by the API."}</p>
        </div>
      </div>

      {reasons.length > 0 ? (
        <ul className="finding__reasons" aria-label="Rules that matched this finding">
          {reasons.map((reason, index) => (
            <li className="finding__reason" key={index}>
              {String(reason)}
            </li>
          ))}
        </ul>
      ) : null}
    </article>
  );
}
