// Loading placeholders. After shadcn-ui/ui Skeleton (MIT License, Copyright (c)
// 2023 shadcn): a muted block with a moving sheen.

export function Skeleton({
  height = 16,
  width = "100%",
  className = "",
}: {
  height?: number | string;
  width?: number | string;
  className?: string;
}) {
  return (
    <div
      className={`skeleton ${className}`.trim()}
      style={{ height, width }}
      aria-hidden="true"
    />
  );
}

// A stack of row-sized placeholders that announces itself to screen readers.
export function SkeletonRows({ rows = 3, label = "Loading" }: { rows?: number; label?: string }) {
  return (
    <div className="stack" role="status" aria-live="polite">
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }, (_, index) => (
        <Skeleton key={index} height={70} />
      ))}
    </div>
  );
}
