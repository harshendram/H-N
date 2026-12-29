import { memo, useMemo, useState } from "react";
import type { Decision, Verdict, Via } from "./api";

export type Mark = "waiting" | "same" | "direct" | "knock_on" | "person";
export function markOf(s: { verdict: Verdict; via: Via } | undefined): Mark {
  if (!s) return "waiting";
  if (s.verdict === "changed") return s.via;
  return s.verdict === "unstable" || s.verdict === "cannot_replay" ? "person" : "same";
}
export const MARK_TEXT: Record<Mark, string> = {
  waiting: "Not affected or not checked yet",
  same: "Checked, same result",
  direct: "Would have been different",
  knock_on: "Harmed by an earlier wrong decision",
  person: "Unclear, a person decides",
};

const STEP = 10, R = 3.9, WIDE = 4, GAP = 7;
type Dot = { d: Decision; x: number; y: number };

function layout(decisions: Decision[]) {
  const days = new Map<string, Decision[]>();
  for (const d of decisions) days.set(d[3], [...(days.get(d[3]) ?? []), d]);
  const names = [...days.keys()].sort();
  const rows = Math.max(1, ...[...days.values()].map((v) => Math.ceil(v.length / WIDE)));
  const height = rows * STEP + 4;
  const dots: Dot[] = [];
  const ticks: { x: number; label: string }[] = [];
  names.forEach((day, i) => {
    const left = i * (WIDE * STEP + GAP) + R + 1;
    ticks.push({ x: left + ((WIDE - 1) * STEP) / 2, label: String(Number(day.slice(8))) });
    days.get(day)!.forEach((d, j) =>
      dots.push({ d, x: left + (j % WIDE) * STEP, y: height - R - 1 - Math.floor(j / WIDE) * STEP }));
  });
  const month = names[0] ? new Date(`${names[0]}T00:00Z`).toLocaleString("en-US", { month: "long", year: "numeric", timeZone: "UTC" }) : "";
  return { dots, ticks, month, width: names.length * (WIDE * STEP + GAP) - GAP + 2, height };
}

type Props = {
  decisions: Decision[];
  settled: Map<string, { verdict: Verdict; via: Via }>;
  inScope: boolean; // a recall has started
  chosen: string | null;
  onPick: (person: string) => void;
};

/** Every decision is a dot, placed on the day it was made. Harm travels to the right. */
export const Field = memo(function Field({ decisions, settled, inScope, chosen, onPick }: Props) {
  const { dots, ticks, month, width, height } = useMemo(() => layout(decisions), [decisions]);
  const [over, setOver] = useState<Dot | null>(null);
  const person = over?.d[2] ?? chosen;
  const path = useMemo(() => (person ? dots.filter((p) => p.d[2] === person).sort((a, b) => a.x - b.x) : []), [dots, person]);
  return (
    <figure className="field">
      <svg viewBox={`0 0 ${width} ${height + 16}`} role="img" onPointerLeave={() => setOver(null)}
        aria-label={`${decisions.length} decisions by day. The list of affected people below holds the same information.`}>
        {dots.map((p) => {
          const mark = markOf(settled.get(p.d[0]));
          return <circle key={p.d[0]} cx={p.x} cy={p.y} r={mark === "person" ? R - 0.6 : R} className={`dot ${mark}`} />;
        })}
        {path.length > 1 && path.slice(1).map((p, i) => {
          const a = path[i]!;
          return <path key={p.d[0]} className="link" d={`M${a.x} ${a.y} Q${(a.x + p.x) / 2} ${Math.min(a.y, p.y) - 34} ${p.x} ${p.y}`} />;
        })}
        {path.map((p) => <circle key={p.d[0]} cx={p.x} cy={p.y} r={R + 2.2} className="ring" />)}
        {ticks.map((t) => <text key={t.label} x={t.x} y={height + 11} className="tick">{t.label}</text>)}
        {dots.map((p) => (
          <rect key={p.d[0]} x={p.x - STEP / 2} y={p.y - STEP / 2} width={STEP} height={STEP} className="hit"
            onPointerEnter={() => setOver(p)} onClick={() => inScope && onPick(p.d[2])} />
        ))}
      </svg>
      <figcaption>
        {over
          ? <span><b>{over.d[1]}</b>, {over.d[5]}{inScope && `. ${MARK_TEXT[markOf(settled.get(over.d[0]))]}`}{path.length > 1 && ". Linked: the same person's other decisions"}</span>
          : <span>{month}. Each dot is one AI decision, on the day it was made.</span>}
      </figcaption>
    </figure>
  );
});

export function Legend({ counts }: { counts: Record<Mark, number> }) {
  return (
    <ul className="legend">
      {(["direct", "knock_on", "person", "same"] as Mark[]).map((m) => (
        <li key={m}>
          <svg viewBox="0 0 12 12" aria-hidden="true"><circle cx="6" cy="6" r={m === "person" ? 4 : 5} className={`dot ${m}`} /></svg>
          <b>{counts[m]}</b> {MARK_TEXT[m].toLowerCase()}
        </li>
      ))}
    </ul>
  );
}
