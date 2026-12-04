import { useEffect, useRef, useState } from "react";

import { animate, useInView, useReducedMotion } from "motion/react";

// A number that counts up when it comes into view. The accessible text is
// always the final value; the animated digits are hidden from assistive
// technology and use tabular numerals so the width does not jitter.
// After GLINCKER/glinui CountUp (MIT) for the accessibility pattern and
// magicuidesign/magicui NumberTicker (MIT) for the in-view trigger.

type Props = {
  value: number;
  decimals?: number;
  duration?: number;
  suffix?: string;
  className?: string;
};

const format = (value: number, decimals: number) =>
  new Intl.NumberFormat(undefined, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(value);

export function CountUp({ value, decimals = 0, duration = 1, suffix = "", className }: Props) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.3 });
  const reduceMotion = useReducedMotion();
  const [shown, setShown] = useState(0);
  const current = useRef(0);
  const started = useRef(false);

  useEffect(() => {
    if (!inView || reduceMotion) return;
    const from = started.current ? current.current : 0;
    started.current = true;
    if (from === value) return;
    const controls = animate(from, value, {
      duration,
      ease: [0.16, 1, 0.3, 1],
      onUpdate: (latest) => {
        current.current = latest;
        setShown(latest);
      },
    });
    return () => controls.stop();
  }, [value, inView, reduceMotion, duration]);

  // With reduced motion the final value is shown directly; otherwise the
  // animated value is shown, which starts at zero until the element is seen.
  const visible = reduceMotion ? value : shown;

  return (
    <span ref={ref} className={className}>
      <span className="sr-only">
        {format(value, decimals)}
        {suffix}
      </span>
      <span aria-hidden="true" className="tabular">
        {format(visible, decimals)}
        {suffix}
      </span>
    </span>
  );
}
