import type { Metadata } from "next";
import { AskChat } from "@/components/ask/AskChat";
import { findingById } from "@/lib/data";

export const metadata: Metadata = { title: "Ask Sentry" };

export default async function AskPage({
  searchParams,
}: {
  searchParams: Promise<{ finding?: string }>;
}) {
  const { finding: findingId } = await searchParams;
  const finding = findingId ? findingById(findingId) : undefined;
  const initialQuestion = finding
    ? `Explain ${finding.id} (${finding.finding_type}) — why is its confidence ${finding.confidence}?`
    : undefined;

  return <AskChat initialQuestion={initialQuestion} />;
}
