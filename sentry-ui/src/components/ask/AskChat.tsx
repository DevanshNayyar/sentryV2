"use client";

import { useEffect, useRef, useState, useTransition } from "react";
import { Send, Sparkles } from "lucide-react";
import { askSentry } from "@/app/ask/actions";
import type { AskCitation } from "@/lib/narrator";
import { CitationChip } from "@/components/ui/chips";
import { LaneLabel } from "@/components/ui/LaneLabel";

interface Turn {
  role: "user" | "narrator";
  text: string;
  citations?: AskCitation[];
  mode?: "scripted" | "live";
}

const SUGGESTIONS = [
  "Why is the SQLi provisional and not strict?",
  "Show the path from the entry point to the sink.",
  "What did we suppress, and why?",
  "Why did the SQLi fire but requests stay silent?",
];

export function AskChat({
  initialQuestion,
  scanId,
}: {
  initialQuestion?: string;
  scanId?: string;
}) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState(initialQuestion ?? "");
  const [pending, startTransition] = useTransition();
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [turns.length, pending]);

  const send = (q: string) => {
    const question = q.trim();
    if (!question || pending) return;
    setInput("");
    setTurns((t) => [...t, { role: "user", text: question }]);
    startTransition(async () => {
      try {
        const answer = await askSentry(question, scanId);
        setTurns((t) => [
          ...t,
          {
            role: "narrator",
            text: answer.prose,
            citations: answer.citations,
            mode: answer.mode,
          },
        ]);
      } catch {
        setTurns((t) => [
          ...t,
          {
            role: "narrator",
            text: "The narrator couldn't be reached. The verdicts are unaffected — they were decided before this chat existed. Try again.",
            citations: [],
          },
        ]);
      }
    });
  };

  return (
    <div className="ask">
      <div className="ask-head">
        <h1 className="ask-title">Ask Sentry</h1>
        <span className="ask-contract">
          reads verdicts under narrator_role · cannot change any verdict
        </span>
      </div>

      <div className="ask-thread" aria-live="polite">
        {turns.length === 0 && (
          <div className="ask-empty">
            <Sparkles
              size={22}
              strokeWidth={1.5}
              aria-hidden
              style={{ color: "var(--narrated)" }}
            />
            <div className="ask-empty-title">
              Ask about a verdict. The query already decided it.
            </div>
            <p>
              The narrator reads the graph and the findings and explains what
              the deterministic queries decided — why something fired, why
              something stayed silent, why a confidence is what it is. It
              cannot change any of it.
            </p>
            <div className="ask-suggestions">
              {SUGGESTIONS.map((s) => (
                <button
                  type="button"
                  key={s}
                  className="ask-suggestion"
                  onClick={() => send(s)}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {turns.map((t, i) =>
          t.role === "user" ? (
            <div key={i} className="ask-msg-user">
              {t.text}
            </div>
          ) : (
            <div key={i} className="ask-msg-narrator">
              <LaneLabel
                lane="narrated"
                sub={t.mode === "live" ? "live narration" : "scripted narration"}
              >
                ✦ Narrated
              </LaneLabel>
              <p className="n-prose">{t.text}</p>
              {t.citations && t.citations.length > 0 && (
                <div className="n-cites">
                  {t.citations.map((c, j) => (
                    <CitationChip key={j} href={c.href}>
                      🔗 {c.label}
                    </CitationChip>
                  ))}
                </div>
              )}
              <div className="n-note">
                ⓘ this answer reads the graph &amp; findings · it cannot change
                any verdict
              </div>
            </div>
          ),
        )}

        {pending && <div className="ask-thinking">reading the verdicts…</div>}
        <div ref={endRef} />
      </div>

      <form
        className="ask-composer"
        onSubmit={(e) => {
          e.preventDefault();
          send(input);
        }}
      >
        <div className="ask-composer-row">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about a finding, a path, or a package…"
            aria-label="Ask Sentry a question"
          />
          <button type="submit" className="btn btn-primary" disabled={pending}>
            <Send size={14} strokeWidth={1.5} aria-hidden />
            Send
          </button>
        </div>
        <div className="ask-permanote">
          narrator_role · read-only — narration never crosses the Wall
        </div>
      </form>
    </div>
  );
}
