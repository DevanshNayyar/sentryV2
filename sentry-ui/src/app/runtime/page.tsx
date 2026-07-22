import type { Metadata } from "next";
import { Activity } from "lucide-react";
import { DormantPlane } from "@/components/shell/DormantPlane";

export const metadata: Metadata = { title: "Runtime (v3) — soon" };

export default function RuntimePage() {
  return (
    <DormantPlane
      icon={Activity}
      title="Runtime"
      version="v3"
      description="Live events land on the same graph the static scan built: runtime facts joined to the CPG, so a verdict can say not just reachable, but reached. The Observatory's telemetry strip is this plane's dock."
      seams={[
        "telemetry strip on the Observatory (events / facts per 24h)",
        "runtime facts join the same node identities (deterministic uid)",
        "verdict queries extend, never fork — same Wall, same gates",
      ]}
    />
  );
}
