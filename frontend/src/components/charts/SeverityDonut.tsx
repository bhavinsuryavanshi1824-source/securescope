import { useEffect, useMemo, useRef, useState } from "react";

import { arc as d3Arc, pie as d3Pie } from "d3-shape";
import { animate, useInView, useReducedMotion } from "motion/react";

import type { SeverityCounts } from "../../lib/analytics";
import { toneColor, toneLabel, type Tone } from "../../theme";

const ORDER: Tone[] = ["high", "medium", "low", "info"];
const SIZE = 184;
const OUTER = SIZE / 2 - 4;
const INNER = OUTER * 0.68;
const EASE_OUT: [number, number, number, number] = [0.16, 1, 0.3, 1];

type Slice = { tone: Tone; value: number; startAngle: number; endAngle: number };

// Vulnerability severity distribution: one ring segment per severity band,
// sized by the number of findings the API returned.
export function SeverityDonut({ counts }: { counts: SeverityCounts }) {
  const ref = useRef<SVGSVGElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.3 });
  const reduceMotion = useReducedMotion();
  const [progress, setProgress] = useState(0);
  const [active, setActive] = useState<Tone | null>(null);

  useEffect(() => {
    if (!inView || reduceMotion) return;
    const controls = animate(0, 1, {
      duration: 0.9,
      ease: EASE_OUT,
      onUpdate: setProgress,
    });
    return () => controls.stop();
  }, [inView, reduceMotion]);

  const slices = useMemo<Slice[]>(() => {
    const pie = d3Pie<Tone>()
      .sort(null)
      .value((tone) => counts[tone]);
    return pie(ORDER).map((slice) => ({
      tone: slice.data,
      value: counts[slice.data],
      startAngle: slice.startAngle,
      endAngle: slice.endAngle,
    }));
  }, [counts]);

  const shown = reduceMotion ? 1 : progress;
  const arc = d3Arc<{ startAngle: number; endAngle: number }>()
    .innerRadius(INNER)
    .outerRadius(OUTER)
    .cornerRadius(4)
    .padAngle(0.03 * shown);

  const visible = slices.filter((slice) => slice.value > 0);
  const percent = (value: number) =>
    counts.total > 0 ? `${Math.round((100 * value) / counts.total)}%` : "0%";
  const activeSlice = active ? slices.find((slice) => slice.tone === active) : null;

  return (
    <div className="donut">
      <svg
        ref={ref}
        className="donut__svg"
        viewBox={`0 0 ${SIZE} ${SIZE}`}
        role="group"
        aria-label="Vulnerability severity distribution"
      >
        <g transform={`translate(${SIZE / 2} ${SIZE / 2})`}>
          <circle className="donut__track" r={(OUTER + INNER) / 2} strokeWidth={OUTER - INNER} />
          {visible.map((slice) => (
            <path
              key={slice.tone}
              className="donut__segment"
              d={
                arc({
                  startAngle: slice.startAngle,
                  endAngle: slice.startAngle + (slice.endAngle - slice.startAngle) * shown,
                }) ?? ""
              }
              fill={toneColor[slice.tone]}
              data-dimmed={active !== null && active !== slice.tone}
              role="img"
              aria-label={`${toneLabel[slice.tone]}: ${slice.value} findings (${percent(slice.value)})`}
              tabIndex={0}
              onPointerEnter={() => setActive(slice.tone)}
              onPointerLeave={() => setActive(null)}
              onFocus={() => setActive(slice.tone)}
              onBlur={() => setActive(null)}
            />
          ))}
        </g>
        <g aria-hidden="true" textAnchor="middle">
          <text className="donut__total" x={SIZE / 2} y={SIZE / 2 + 4}>
            {activeSlice ? activeSlice.value : counts.total}
          </text>
          <text className="donut__label" x={SIZE / 2} y={SIZE / 2 + 26}>
            {activeSlice ? toneLabel[activeSlice.tone] : "findings"}
          </text>
        </g>
      </svg>

      <ul className="legend">
        {ORDER.map((tone) => (
          <li
            key={tone}
            className="legend__item"
            onPointerEnter={() => setActive(tone)}
            onPointerLeave={() => setActive(null)}
          >
            <span className="legend__swatch" style={{ background: toneColor[tone] }} />
            <span className="legend__name">{toneLabel[tone]}</span>
            <span className="legend__value">{counts[tone]}</span>
            <span className="legend__pct">{percent(counts[tone])}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
