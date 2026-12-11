// Owner: Shared | Module: Frontend Components
import React, { useEffect, useRef, useState } from "react";
import { useReducedMotion } from "../hooks/useReducedMotion";
import { formatCount } from "../utils/formatters";

interface CountUpValueProps {
  value: number;
  formatter?: (n: number) => string;
}

export const CountUpValue: React.FC<CountUpValueProps> = ({
  value,
  formatter = formatCount,
}) => {
  const reducedMotion = useReducedMotion();
  const [display, setDisplay] = useState<number>(() => (reducedMotion ? value : 0));
  const animatedRef = useRef<boolean>(false);

  useEffect(() => {
    if (reducedMotion || value === 0) {
      setDisplay(value);
      return;
    }
    if (animatedRef.current) {
      setDisplay(value);
      return;
    }
    animatedRef.current = true;
    const duration = 600;
    const start = performance.now();
    let frameId = 0;

    const tick = (now: number) => {
      const elapsed = now - start;
      const progress = Math.min(1, elapsed / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      setDisplay(Math.round(value * eased));
      if (progress < 1) {
        frameId = requestAnimationFrame(tick);
      } else {
        setDisplay(value);
      }
    };

    frameId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frameId);
  }, [value, reducedMotion]);

  return <span className="tabular-nums">{formatter(display)}</span>;
};
