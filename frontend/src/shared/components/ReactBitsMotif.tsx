// Owner: Shared | Module: Frontend Components
import React from "react";

interface ReactBitsMotifProps {
  label?: string;
}

/**
 * React Bits-style minimal geometric dot-grid motif kept strictly in --paper and --ink.
 * Maximum one animated motif per page; animation pauses under prefers-reduced-motion.
 */
export const ReactBitsMotif: React.FC<ReactBitsMotifProps> = ({ label }) => {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none select-none flex items-center gap-3 text-ink"
    >
      <svg
        width="96"
        height="36"
        viewBox="0 0 96 36"
        fill="none"
        className="tg-motif-drift"
      >
        {Array.from({ length: 8 }).map((_, col) =>
          Array.from({ length: 3 }).map((__, row) => (
            <circle
              key={`${col}-${row}`}
              cx={6 + col * 12}
              cy={6 + row * 12}
              r={(col + row) % 3 === 0 ? 1.8 : 1.1}
              fill="currentColor"
              opacity={(col + row) % 2 === 0 ? 0.45 : 0.2}
            />
          ))
        )}
      </svg>
      {label && <span className="text-xs text-slate">{label}</span>}
    </div>
  );
};
