"use client";

import { useState } from "react";
import type { Disposition } from "@/lib/types";
import { DISPOSITION_LABEL, DISPOSITION_SUB } from "@/lib/findingDisplay";
import { LaneLabel } from "@/components/ui/LaneLabel";

type Proposal = "confirm_assign" | "false_positive" | "accept_risk";

const PROPOSAL_LABEL: Record<Proposal, string> = {
  confirm_assign: "confirm & assign",
  false_positive: "false positive",
  accept_risk: "accept risk",
};

/**
 * The human lane (§7 S3, §9.2). Clicking records a PROPOSAL and shows a
 * pending state. It visibly does not touch the verdict, confidence, or
 * severity — that restraint is the demonstration of "proposal-in".
 */
export function DispositionBar({ current }: { current: Disposition }) {
  const [proposal, setProposal] = useState<Proposal | null>(null);

  return (
    <section
      className="dispo"
      aria-label="Human disposition — a proposal, inert until a gate accepts"
    >
      <LaneLabel
        lane="human"
        sub="writes provenance:human · a proposal, inert until a gate accepts · applies next scan"
      >
        Human disposes
      </LaneLabel>

      <div className="dispo-controls">
        <button
          type="button"
          className="btn btn-human"
          onClick={() => setProposal("confirm_assign")}
          aria-pressed={proposal === "confirm_assign"}
        >
          Confirm &amp; assign
        </button>
        <button
          type="button"
          className="btn btn-human"
          onClick={() => setProposal("false_positive")}
          aria-pressed={proposal === "false_positive"}
        >
          False positive
        </button>
        <button
          type="button"
          className="btn btn-human"
          onClick={() => setProposal("accept_risk")}
          aria-pressed={proposal === "accept_risk"}
        >
          Accept risk
        </button>
        <span className="dispo-current">
          current: <b>{DISPOSITION_LABEL[current]}</b> ·{" "}
          {DISPOSITION_SUB[current]}
        </span>
      </div>

      {proposal && (
        <div className="dispo-pending" role="status">
          <span>
            Proposed: <b>{PROPOSAL_LABEL[proposal]}</b> — recorded as{" "}
            provenance:human. Inert until a deterministic gate accepts it; the
            verdict above is unchanged.
          </span>
          <button
            type="button"
            className="dispo-withdraw"
            onClick={() => setProposal(null)}
          >
            Withdraw proposal
          </button>
        </div>
      )}
    </section>
  );
}
