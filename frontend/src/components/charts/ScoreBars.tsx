import type { CSSProperties } from "react";

import { motion, useReducedMotion } from "motion/react";

import type { Finding } from "../../api";
import { riskScoreOf, scoreCeiling } from "../../lib/analytics";
import { riskTone, toneColor } from "../../theme";

const EASE_OUT: [number, number, number, number] = [0.16, 1, 0.3, 1];

// One bar per finding, showing the rule score the risk engine assigned.
export function ScoreBars({ findings }: { findings: Finding[] }) {
  const reduceMotion = useReducedMotion();
  const top = scoreCeiling(findings);

  return (
    <div className="score-list">
      {findings.map((finding, index) => {
        const score = riskScoreOf(finding);
        const tone = riskTone(finding.risk_level);
        const label = `${String(finding.service || "unknown")}:${finding.port ?? "?"}`;
        return (
          <div className="score" key={`${label}-${index}`}>
            <span className="score__label" title={label}>
              {label}
            </span>
            <div
              className="score__track"
              role="img"
              aria-label={`Risk score ${score} of ${top}`}
            >
              <motion.div
                className="score__fill"
                style={{ "--score-tone": toneColor[tone] } as CSSProperties}
                initial={reduceMotion ? false : { scaleX: 0 }}
                animate={{ scaleX: score / top }}
                transition={{ duration: 0.6, delay: index * 0.05, ease: EASE_OUT }}
              />
            </div>
            <span className="score__value">
              {score} / {top}
            </span>
          </div>
        );
      })}
    </div>
  );
}
