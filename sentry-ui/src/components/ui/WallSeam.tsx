/**
 * THE WALL — the signature seam (§3.1). A 1px line with a faint luminous glow
 * and a centered micro-label. Everything below it on a screen is
 * machine-authored and immutable; everything above is narration or human.
 */
export function WallSeam({ label }: { label: string }) {
  return (
    <div
      className="wall-seam"
      role="separator"
      aria-label={`The Wall — ${label}`}
    >
      <span className="wall-seam-line" aria-hidden />
      <span className="wall-seam-label">
        <span className="wall-word">The Wall</span> · {label}
      </span>
      <span className="wall-seam-line" aria-hidden />
    </div>
  );
}
