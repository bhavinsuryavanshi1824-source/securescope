import type { CSSProperties } from "react";

import { motion, useReducedMotion, type MotionStyle } from "motion/react";

// Adapted from magicuidesign/magicui BorderBeam (MIT License, Copyright (c)
// Magic UI): a small gradient that travels along the border of its parent.
// The Tailwind classes of the original are replaced by .border-beam in
// App.css. The element is decorative and is not rendered when the user asks
// for reduced motion.

type Props = {
  // Length of the beam in pixels.
  size?: number;
  // Seconds for one lap.
  duration?: number;
  delay?: number;
  colorFrom?: string;
  colorTo?: string;
  borderWidth?: number;
};

export function BorderBeam({
  size = 140,
  duration = 5,
  delay = 0,
  colorFrom = "#22d3ee",
  colorTo = "#8b5cf6",
  borderWidth = 1,
}: Props) {
  const reduceMotion = useReducedMotion();
  if (reduceMotion) return null;

  return (
    <div
      className="border-beam"
      style={{ "--beam-width": `${borderWidth}px` } as CSSProperties}
      aria-hidden="true"
    >
      <motion.div
        className="border-beam__dot"
        style={
          {
            width: size,
            offsetPath: `rect(0 auto auto 0 round ${size}px)`,
            "--beam-from": colorFrom,
            "--beam-to": colorTo,
          } as MotionStyle
        }
        initial={{ offsetDistance: "0%" }}
        animate={{ offsetDistance: ["0%", "100%"] }}
        transition={{ repeat: Infinity, ease: "linear", duration, delay: -delay }}
      />
    </div>
  );
}
