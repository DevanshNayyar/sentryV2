export type Lane = "machine" | "narrated" | "human";

/** The uppercase eyebrow that names which side of the Wall a surface is on. */
export function LaneLabel({
  lane,
  children,
  sub,
}: {
  lane: Lane;
  children: React.ReactNode;
  sub?: string;
}) {
  return (
    <span className="lane-label" data-lane={lane}>
      {children}
      {sub ? <span className="lane-label-sub">· {sub}</span> : null}
    </span>
  );
}
