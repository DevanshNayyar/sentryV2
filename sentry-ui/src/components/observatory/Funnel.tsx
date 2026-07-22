"use client";

import { fmt, scan } from "@/lib/data";
import { useCountUp } from "@/lib/motion";

/**
 * The hero funnel — a literal narrowing (§7 S1), not a big-number card.
 * Full height = every candidate sink; the sliver that survives reachability
 * is teal; the suppressed mass is dimmed. All figures mono, from the contract.
 */
export function Funnel() {
  const { candidate_sinks, reachable_or_decidable, no_finding, noise_removed_pct } =
    scan.funnel;
  const candidates = useCountUp(candidate_sinks);
  const fired = useCountUp(reachable_or_decidable, 900);
  const suppressed = useCountUp(no_finding);

  // Geometry: left edge = full candidate mass, right edge = the fired sliver
  // (floored at 8px so it stays visible — the honest number is the label).
  const W = 720;
  const H = 120;
  const left = 108;
  const sliver = Math.max((reachable_or_decidable / candidate_sinks) * left, 8);
  const midY = H / 2;

  return (
    <div className="funnel-card" aria-label="Reachability funnel">
      <div className="funnel-heads">
        <span className="funnel-fig">
          <span className="f-num">{fmt(candidates)}</span>
          <span className="f-label">candidate sinks</span>
        </span>
        <span className="funnel-fig" data-kind="suppressed">
          <span className="f-num">{fmt(suppressed)}</span>
          <span className="f-label">suppressed · no Finding written</span>
        </span>
        <span className="funnel-fig" data-kind="fired">
          <span className="f-num">{fired}</span>
          <span className="f-label">findings written</span>
        </span>
      </div>

      <svg
        className="funnel-svg"
        viewBox={`0 0 ${W} ${H}`}
        preserveAspectRatio="none"
        role="img"
        aria-label={`${fmt(candidate_sinks)} candidate sinks narrow to ${reachable_or_decidable} findings; ${fmt(no_finding)} suppressed`}
      >
        {/* suppressed mass — dimmed, collapsing */}
        <path
          d={`M 0 ${midY - left / 2}
              C ${W * 0.55} ${midY - left / 2}, ${W * 0.7} ${midY - sliver / 2}, ${W} ${midY - sliver / 2}
              L ${W} ${midY + sliver / 2}
              C ${W * 0.7} ${midY + sliver / 2}, ${W * 0.55} ${midY + left / 2}, 0 ${midY + left / 2}
              Z`}
          fill="color-mix(in srgb, var(--sev-suppressed) 22%, transparent)"
          stroke="var(--line-strong)"
          strokeWidth="1"
        />
        {/* the sliver that actually fired */}
        <path
          d={`M ${W * 0.62} ${midY - sliver / 2}
              C ${W * 0.75} ${midY - sliver / 2}, ${W * 0.8} ${midY - sliver / 2}, ${W} ${midY - sliver / 2}
              L ${W} ${midY + sliver / 2}
              C ${W * 0.8} ${midY + sliver / 2}, ${W * 0.75} ${midY + sliver / 2}, ${W * 0.62} ${midY + sliver / 2}
              Z`}
          fill="color-mix(in srgb, var(--machine) 70%, transparent)"
        />
      </svg>

      <div className="funnel-meter">
        <div className="funnel-meter-track">
          <div
            className="funnel-meter-fill"
            style={{ width: `${noise_removed_pct}%` }}
          />
        </div>
        <span className="funnel-meter-label">
          {noise_removed_pct}% noise removed by reachability
        </span>
      </div>
    </div>
  );
}
