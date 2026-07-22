"use client";

import { useEffect, useRef, useState } from "react";

/**
 * Count-up for the convergence set piece (§4.4). SSR renders the final value
 * (legible with zero JS / zero motion); after mount, if motion is allowed,
 * one eased pass ≤ duration ms. Plays once.
 */
export function useCountUp(target: number, duration = 1100): number {
  const [value, setValue] = useState(target);
  const played = useRef(false);
  useEffect(() => {
    if (played.current) return;
    played.current = true;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let raf = 0;
    let t0 = 0;
    const tick = (t: number) => {
      if (!t0) t0 = t;
      const p = Math.min(1, (t - t0) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      setValue(Math.round(target * eased));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, duration]);
  return value;
}
