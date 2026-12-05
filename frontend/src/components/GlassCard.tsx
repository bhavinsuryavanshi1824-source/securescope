import { useRef, type HTMLAttributes, type PointerEvent, type ReactNode } from "react";

type Props = HTMLAttributes<HTMLDivElement> & {
  // The cursor spotlight is on by default; dense lists should switch it off.
  spotlight?: boolean;
  children?: ReactNode;
};

// Frosted card. The surface recipe (blur, saturation, border alpha, opacity
// floor) follows GLINCKER/glinui (MIT): packages/tokens/theme.css and
// packages/ui/src/lib/surface.ts. The cursor spotlight follows glinui's
// SpotlightCard: the pointer position is written to two CSS variables and the
// gradients live in App.css (.glass--spot).

export function GlassCard({
  spotlight = true,
  className = "",
  children,
  onPointerMove,
  ...rest
}: Props) {
  const ref = useRef<HTMLDivElement>(null);

  const handlePointerMove = (event: PointerEvent<HTMLDivElement>) => {
    onPointerMove?.(event);
    const element = ref.current;
    if (!spotlight || !element || event.pointerType === "touch") return;
    const rect = element.getBoundingClientRect();
    element.style.setProperty("--spot-x", `${event.clientX - rect.left}px`);
    element.style.setProperty("--spot-y", `${event.clientY - rect.top}px`);
  };

  const classes = ["glass", spotlight ? "glass--spot" : "", className].filter(Boolean).join(" ");

  return (
    <div ref={ref} className={classes} onPointerMove={handlePointerMove} {...rest}>
      {children}
    </div>
  );
}
