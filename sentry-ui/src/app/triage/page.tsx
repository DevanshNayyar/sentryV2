import type { Metadata } from "next";
import { TriageTable } from "@/components/triage/TriageTable";

export const metadata: Metadata = { title: "Triage — Sentry" };

export default function TriagePage() {
  return <TriageTable />;
}
