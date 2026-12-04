import { Radar } from "lucide-react";

import type { Job } from "../api";
import { shortId } from "../theme";
import { Ripple } from "./Ripple";

// Live state of a scan job. The API only knows queued, running, completed and
// failed, so this shows those steps and an indeterminate bar; it never shows
// a made-up percentage.

const STEPS = ["queued", "running", "completed"] as const;
const LABELS: Record<(typeof STEPS)[number], string> = {
  queued: "Queued",
  running: "Running",
  completed: "Completed",
};

function stepState(step: (typeof STEPS)[number], status: string) {
  if (status === "queued") return step === "queued" ? "active" : "pending";
  if (status === "running") return step === "running" ? "active" : step === "queued" ? "done" : "pending";
  // Any other status (completed or failed) ends the sequence.
  return "done";
}

export function ScanProgress({ job }: { job: Job }) {
  const demo = job.scan_type === "demo";
  return (
    <div className="scan-progress" role="status" aria-live="polite">
      <div className="scan-progress__radar" aria-hidden="true">
        <Ripple size={54} count={4} />
        <div className="scan-progress__core">
          <Radar className="spin" />
        </div>
      </div>
      <div className="scan-progress__body">
        <div className="scan-progress__title">
          {demo ? "Demo assessment" : "Local scan"} in progress
        </div>
        <div className="scan-progress__meta">
          Job #{shortId(job.id)}
          {job.target ? ` · ${job.target}` : ""} ·{" "}
          {job.status === "queued" ? "waiting for the worker" : "the worker is scanning"}
        </div>
        <div className="progress" aria-hidden="true">
          <div className="progress__bar" />
        </div>
        <div className="scan-progress__steps" aria-hidden="true">
          {STEPS.map((step) => (
            <span className="scan-progress__step" key={step} data-state={stepState(step, job.status)}>
              {LABELS[step]}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
