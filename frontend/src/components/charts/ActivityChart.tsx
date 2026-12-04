import { useMemo, useState } from "react";

import { motion, useReducedMotion } from "motion/react";

import type { Scan } from "../../api";
import { countBySeverity, findingsOf, type SeverityCounts } from "../../lib/analytics";
import { useElementWidth } from "../../lib/useElementWidth";
import { shortId, toneColor, toneLabel, type Tone } from "../../theme";

const HEIGHT = 220;
const PAD = { top: 12, right: 8, bottom: 30, left: 34 };
const STACK: Tone[] = ["high", "medium", "low", "info"];
const EASE_OUT: [number, number, number, number] = [0.16, 1, 0.3, 1];
const MAX_BARS = 12;

type Bar = {
  scan: Scan;
  counts: SeverityCounts;
  label: string;
  fullLabel: string;
};

function dateOf(scan: Scan) {
  const date = scan.created_at ? new Date(scan.created_at) : null;
  return date && !Number.isNaN(date.getTime()) ? date : null;
}

// Recent scan activity: one stacked bar per saved assessment, oldest on the
// left, each segment a severity band. A bar can be selected to open its scan.
export function ActivityChart({
  scans,
  onSelect,
}: {
  scans: Scan[];
  onSelect: (scan: Scan) => void;
}) {
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const reduceMotion = useReducedMotion();
  const [active, setActive] = useState<number | null>(null);

  const bars = useMemo<Bar[]>(() => {
    // The API returns the newest assessment first.
    const recent = scans.slice(0, MAX_BARS).reverse();
    const dates = recent.map(dateOf);
    const sameDay = dates.every(
      (date) => date && dates[0] && date.toDateString() === dates[0].toDateString(),
    );
    return recent.map((scan, index) => {
      const date = dates[index];
      const label = !date
        ? `#${shortId(scan.id)}`
        : sameDay
          ? date.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })
          : date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
      return {
        scan,
        counts: countBySeverity(findingsOf(scan)),
        label,
        fullLabel: date ? date.toLocaleString() : "Date unavailable",
      };
    });
  }, [scans]);

  const max = Math.max(1, ...bars.map((bar) => bar.counts.total));
  const plotWidth = Math.max(120, width - PAD.left - PAD.right);
  const plotHeight = HEIGHT - PAD.top - PAD.bottom;
  const step = plotWidth / Math.max(1, bars.length);
  const barWidth = Math.min(34, step * 0.6);
  const ticks = max <= 1 ? [0, 1] : [0, Math.ceil(max / 2), max];
  const labelEvery = Math.max(1, Math.ceil((bars.length * 64) / plotWidth));
  const activeBar = active === null ? null : bars[active];
  const tipLeft = active === null ? 0 : PAD.left + step * (active + 0.5);

  return (
    <div ref={ref} className="chart activity-chart">
      <svg
        className="activity-chart__svg"
        viewBox={`0 0 ${width} ${HEIGHT}`}
        role="group"
        aria-label="Findings per assessment, most recent last"
      >
        {ticks.map((tick) => {
          const y = PAD.top + plotHeight - (tick / max) * plotHeight;
          return (
            <g key={tick}>
              <line className="activity-chart__grid" x1={PAD.left} x2={width - PAD.right} y1={y} y2={y} />
              <text className="activity-chart__axis" x={PAD.left - 8} y={y + 4} textAnchor="end">
                {tick}
              </text>
            </g>
          );
        })}

        {bars.map((bar, index) => {
          const x = PAD.left + step * index + (step - barWidth) / 2;
          let y = PAD.top + plotHeight;
          const description = STACK.filter((tone) => bar.counts[tone] > 0)
            .map((tone) => `${bar.counts[tone]} ${toneLabel[tone].toLowerCase()}`)
            .join(", ");
          return (
            <motion.g
              key={String(bar.scan.id)}
              className="activity-chart__bar"
              data-active={active === index}
              role="button"
              tabIndex={0}
              aria-label={`${bar.fullLabel}: ${bar.counts.total} findings${description ? ` (${description})` : ""}`}
              initial={reduceMotion ? false : { scaleY: 0, opacity: 0 }}
              animate={{ scaleY: 1, opacity: 1 }}
              transition={{ duration: 0.5, delay: index * 0.04, ease: EASE_OUT }}
              onPointerEnter={() => setActive(index)}
              onPointerLeave={() => setActive(null)}
              onFocus={() => setActive(index)}
              onBlur={() => setActive(null)}
              onClick={() => onSelect(bar.scan)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  onSelect(bar.scan);
                }
              }}
            >
              {/* An invisible hit area keeps short bars easy to point at. */}
              <rect
                x={PAD.left + step * index}
                y={PAD.top}
                width={step}
                height={plotHeight}
                fill="transparent"
              />
              {STACK.map((tone) => {
                const value = bar.counts[tone];
                if (!value) return null;
                const height = (value / max) * plotHeight;
                y -= height;
                return (
                  <rect
                    key={tone}
                    x={x}
                    y={y}
                    width={barWidth}
                    height={Math.max(1, height - 1.5)}
                    rx={3}
                    fill={toneColor[tone]}
                  />
                );
              })}
            </motion.g>
          );
        })}

        {bars.map((bar, index) =>
          index % labelEvery === 0 ? (
            <text
              key={`label-${String(bar.scan.id)}`}
              className="activity-chart__axis"
              x={PAD.left + step * (index + 0.5)}
              y={HEIGHT - 10}
              textAnchor="middle"
            >
              {bar.label}
            </text>
          ) : null,
        )}
      </svg>

      {activeBar ? (
        <div
          className="activity-chart__tip"
          style={{ left: Math.min(Math.max(tipLeft, 84), Math.max(84, width - 84)) }}
          aria-hidden="true"
        >
          <div className="activity-chart__tip-title">{activeBar.fullLabel}</div>
          <div className="activity-chart__tip-row">
            <i style={{ background: "var(--text-2)" }} />
            Findings <b>{activeBar.counts.total}</b>
          </div>
          {STACK.map((tone) =>
            activeBar.counts[tone] > 0 ? (
              <div className="activity-chart__tip-row" key={tone}>
                <i style={{ background: toneColor[tone] }} />
                {toneLabel[tone]} <b>{activeBar.counts[tone]}</b>
              </div>
            ) : null,
          )}
        </div>
      ) : null}
    </div>
  );
}
