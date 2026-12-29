import { memo, useMemo, useState, useSyncExternalStore } from "react";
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
  knock_on: "Changed by an earlier decision",
  person: "Unclear, a person decides",
};

const STEP = 10, R = 3.9, GAP = 7;
type Dot = { d: Decision; x: number; y: number };

/** On a wide screen each day is a column, four dots wide. On a phone each day is a row, two dots high. */
function layout(decisions: Decision[], phone: boolean) {
  const days = new Map<string, Decision[]>();
  for (const d of decisions) days.set(d[3], [...(days.get(d[3]) ?? []), d]);
  const names = [...days.keys()].sort();
  const thick = phone ? 2 : 4;
  const longest = Math.max(1, ...[...days.values()].map((v) => Math.ceil(v.length / thick)));
  const across = names.length * (thick * STEP + GAP) - GAP + 2;
  const along = Math.max(longest, phone ? 34 : 1) * STEP + 4;
  const label = phone ? 22 : 18;
  const dots: Dot[] = [];
  const ticks: { x: number; y: number; label: string }[] = [];
  names.forEach((day, i) => {
    const start = i * (thick * STEP + GAP) + R + 1, middle = start + ((thick - 1) * STEP) / 2;
    ticks.push({ label: String(Number(day.slice(8))), ...(phone ? { x: 8, y: middle + 4 } : { x: middle, y: along + 13 }) });
    days.get(day)!.forEach((d, j) => {
      const side = start + (j % thick) * STEP, up = Math.floor(j / thick) * STEP + R + 1;
      dots.push({ d, ...(phone ? { x: label + up, y: side } : { x: side, y: along - up }) });
    });
  });
  const month = names[0] ? new Date(`${names[0]}T00:00Z`).toLocaleString("en-US", { month: "long", year: "numeric", timeZone: "UTC" }) : "";
  return { dots, ticks, month, width: phone ? along + label : across, height: phone ? across : along + label };
}

function usePhone(): boolean {
  const [query] = useState(() => matchMedia("(max-width: 640px)"));
  return useSyncExternalStore((f) => { query.addEventListener("change", f); return () => query.removeEventListener("change", f); }, () => query.matches);
}

/** A curve that leaves the dots: above them on a wide screen, to their right on a phone. */
function arc(a: Dot, b: Dot, phone: boolean): string {
  const bend = phone ? `${Math.max(a.x, b.x) + 34} ${(a.y + b.y) / 2}` : `${(a.x + b.x) / 2} ${Math.min(a.y, b.y) - 34}`;
  return `M${a.x} ${a.y} Q${bend} ${b.x} ${b.y}`;
}

type Props = {
  decisions: Decision[];
  settled: Map<string, { verdict: Verdict; via: Via }>;
  inScope: boolean; // a recall has started
  chosen: string | null;
  onPick: (person: string) => void;
};

/** Every decision is a dot, placed on the day it was made. Changes can only spread forward in time. */
export const Field = memo(function Field({ decisions, settled, inScope, chosen, onPick }: Props) {
  const phone = usePhone();
  const { dots, ticks, month, width, height } = useMemo(() => layout(decisions, phone), [decisions, phone]);
  const [over, setOver] = useState<Dot | null>(null);
  const person = over?.d[2] ?? chosen;
  const path = useMemo(() => (person ? dots.filter((p) => p.d[2] === person).sort((a, b) => (phone ? a.y - b.y : a.x - b.x)) : []), [dots, person, phone]);
  return (
    <figure className="field">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" onPointerLeave={() => setOver(null)}
        aria-label={`${decisions.length} decisions by day. The list of affected people below holds the same information.`}>
        {dots.map((p) => {
          const mark = markOf(settled.get(p.d[0]));
          return <circle key={p.d[0]} cx={p.x} cy={p.y} r={mark === "person" ? R - 0.6 : R} className={`dot ${mark}`} />;
        })}
        {path.slice(1).map((p, i) => <path key={p.d[0]} className="link" d={arc(path[i]!, p, phone)} />)}
        {path.map((p) => <circle key={p.d[0]} cx={p.x} cy={p.y} r={R + 2.2} className="ring" />)}
        {ticks.map((t) => <text key={t.label} x={t.x} y={t.y} className="tick">{t.label}</text>)}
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

export function Legend({ counts, straps = false }: { counts: Record<Mark, number>; straps?: boolean }) {
  return (
    <ul className={`legend ${straps ? "straps" : ""}`}>
      {(["direct", "knock_on", "person", "same"] as Mark[]).map((m) => (
        <li key={m}>
          {straps ? <i className={`strap ${m}`} aria-hidden="true" /> : <svg viewBox="0 0 12 12" aria-hidden="true"><circle cx="6" cy="6" r={m === "person" ? 4 : 5} className={`dot ${m}`} /></svg>}
          <b>{counts[m]}</b> {MARK_TEXT[m].toLowerCase()}
        </li>
      ))}
    </ul>
  );
}
