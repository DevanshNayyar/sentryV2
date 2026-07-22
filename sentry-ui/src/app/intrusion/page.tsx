import type { Metadata } from "next";
import { Radar } from "lucide-react";
import { DormantPlane } from "@/components/shell/DormantPlane";

export const metadata: Metadata = { title: "Intrusion (v4) — soon" };

export default function IntrusionPage() {
  return (
    <DormantPlane
      icon={Radar}
      title="Intrusion"
      version="v4"
      description="Active intrusion tracing walks the same edges the reachability graph already renders — lateral movement is a traversal over facts that exist today. The graph canvas keeps its edges first-class and provenance-tinted so the v4 traversal-condition overlay attaches without a redesign."
      seams={[
        "reachability graph edges = the v4 traversal substrate",
        "edge provenance tint stays — traversal conditions overlay it",
        "FLOWS_TO / RESOLVES_TO / EXPORTS_MODULE — real types, ready to walk",
      ]}
    />
  );
}
