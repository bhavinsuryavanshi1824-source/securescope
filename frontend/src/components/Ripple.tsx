// Adapted from magicuidesign/magicui Ripple (MIT License, Copyright (c) Magic
// UI): concentric rings that expand and fade. The animation itself is in
// App.css (.ripple__circle) and stops under reduced motion.

type Props = {
  // Diameter of the innermost ring in pixels.
  size?: number;
  count?: number;
  className?: string;
};

export function Ripple({ size = 56, count = 5, className = "" }: Props) {
  return (
    <div className={`ripple ${className}`.trim()} aria-hidden="true">
      {Array.from({ length: count }, (_, index) => {
        const diameter = size + index * 22;
        return (
          <span
            key={index}
            className="ripple__circle"
            style={
              {
                width: diameter,
                height: diameter,
                "--i": index,
              } as React.CSSProperties
            }
          />
        );
      })}
    </div>
  );
}
