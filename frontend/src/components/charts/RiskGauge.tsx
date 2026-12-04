import { useEffect, useId, useRef, useState } from "react";

import { arc as d3Arc } from "d3-shape";
import { animate, useInView, useReducedMotion } from "motion/react";

import { riskBand, riskBandLabel } from "../../lib/analytics";

const WIDTH = 260;
const HEIGHT = 150;
const CENTER_X = WIDTH / 2;
const CENTER_Y = 134;
const RADIUS = 112;
const THICKNESS = 12;
const EASE_OUT: [number, number, number, number] = [0.16, 1, 0.3, 1];
const TICKS = [0, 25, 50, 75, 100];

// The gauge spans a half circle: angle PI is 0, angle 2*PI is 100.
const angleOf = (value: number) => Math.PI + Math.PI * (value / 100);

// Risk index on a half-circle gauge. The value is the average rule score of
// the findings; the band and the number both come from that value.
export function RiskGauge({ index, caption }: { index: number; caption?: string }) {
  const gradientId = useId();
  const ref = useRef<SVGSVGElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.3 });
  const reduceMotion = useReducedMotion();
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    if (!inView || reduceMotion) return;
    const controls = animate(0, 1, { duration: 1.1, ease: EASE_OUT, onUpdate: setProgress });
    return () => controls.stop();
  }, [inView, reduceMotion]);

  const shown = reduceMotion ? 1 : progress;
  const value = Math.round(index * shown);
  const band = riskBand(index);
  const arc = d3Arc<{ startAngle: number; endAngle: number }>()
    .innerRadius(RADIUS - THICKNESS)
    .outerRadius(RADIUS)
    .cornerRadius(THICKNESS / 2);
  const markerAngle = angleOf(index * shown);
  const markerRadius = RADIUS - THICKNESS / 2;

  return (
    <div className="gauge">
      <svg
        ref={ref}
        className="gauge__svg"
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-label={`Risk index ${index} of 100, ${riskBandLabel[band].toLowerCase()}`}
      >
        <defs>
          <linearGradient
            id={gradientId}
            gradientUnits="userSpaceOnUse"
            x1={CENTER_X - RADIUS}
            x2={CENTER_X + RADIUS}
            y1={0}
            y2={0}
          >
            <stop offset="0" stopColor="#22d3ee" />
            <stop offset="0.5" stopColor="#4f8cff" />
            <stop offset="1" stopColor="#8b5cf6" />
          </linearGradient>
        </defs>
        <g transform={`translate(${CENTER_X} ${CENTER_Y})`}>
          <path d={arc({ startAngle: Math.PI, endAngle: 2 * Math.PI }) ?? ""} fill="rgba(148,179,255,0.12)" />
          {index > 0 && shown > 0 ? (
            <path
              d={arc({ startAngle: Math.PI, endAngle: angleOf(index * shown) }) ?? ""}
              fill={`url(#${gradientId})`}
            />
          ) : null}
          {TICKS.map((tick) => {
            const angle = angleOf(tick);
            const inner = RADIUS - THICKNESS - 5;
            const outer = RADIUS - THICKNESS - 11;
            return (
              <line
                key={tick}
                x1={Math.cos(angle) * inner}
                y1={Math.sin(angle) * inner}
                x2={Math.cos(angle) * outer}
                y2={Math.sin(angle) * outer}
                stroke="rgba(148,179,255,0.4)"
                strokeWidth={1.5}
                strokeLinecap="round"
              />
            );
          })}
          <circle
            cx={Math.cos(markerAngle) * markerRadius}
            cy={Math.sin(markerAngle) * markerRadius}
            r={THICKNESS / 2 + 3}
            fill="#fff"
            stroke="rgba(79,140,255,0.9)"
            strokeWidth={2}
          />
        </g>
      </svg>
      <div className="gauge__value">{value}</div>
      <div className="gauge__unit">Risk index</div>
      <div className="gauge__band" data-band={band}>
        {riskBandLabel[band]}
      </div>
      <div className="gauge__scale" aria-hidden="true">
        <span>0</span>
        <span>100</span>
      </div>
      {caption ? <p className="chart-caption">{caption}</p> : null}
    </div>
  );
}
