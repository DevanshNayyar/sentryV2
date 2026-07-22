import Link from "next/link";
import { Sparkles } from "lucide-react";
import { LaneLabel } from "@/components/ui/LaneLabel";

/**
 * The narrator's voice — serif, violet, above the Wall. It fills the summary
 * and never affects the verdict; the lane label says so on every instance.
 */
export function NarratorBlock({
  children,
  askHref,
  cite,
}: {
  children: React.ReactNode;
  askHref?: string;
  cite?: React.ReactNode;
}) {
  return (
    <section className="narrator-block" aria-label="LLM narration">
      <LaneLabel lane="narrated" sub="LLM summary · fills the summary, never affects the verdict">
        Narrated
      </LaneLabel>
      <p className="narrator-prose">{children}</p>
      {(askHref || cite) && (
        <div className="narrator-actions">
          {cite}
          {askHref && (
            <Link href={askHref} className="btn">
              <Sparkles size={14} strokeWidth={1.5} aria-hidden />
              Ask about this finding
            </Link>
          )}
        </div>
      )}
    </section>
  );
}
