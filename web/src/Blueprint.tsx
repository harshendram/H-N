import { count, type System } from "./api";
import { useEffect, useRef, useState } from "react";
import adaption from "./logos/adaption.svg";
import { crewPulses, pulses, type Paying, type Way } from "./SystemMap";
import type { Team } from "./useCrew";
import type { Live } from "./useRecall";
import type { Point } from "./world/tubes";

/** The parts of the real system, on the things in the house that stand for them. Every number comes from the running system. */
export type PartName = "ledger" | "answers" | "queue" | "workers" | "limit" | "model" | "compare" | "approve" | "bank" | "crew" | "second";
type Part = { name: PartName; at: Point; title: string; now: string; on: boolean; text: string };

export function partsOf(now: System | null, live: Live, paying: Paying, team: Team | null): Part[] {
  const n = (v: number | null | undefined) => (v === null || v === undefined ? "…" : v.toLocaleString("en-US")), going = Boolean(live.recall) && !live.done, asks = going && live.asked > 0 && live.recall?.status === "running";
  return [
    { name: "crew", at: [5.35, 1.75, 5], title: "Recall crew", now: now?.crews ? `${n(now.crews)} at work now` : "five agents", on: Boolean(team && !team.done), text: "Five agents turn a complaint into a proven correction. They think with GPT-5.4 and can search, read and test. Code checks every proof, and no agent has a tool that pays or approves. Every step is a line in Postgres, so another worker can go on after a crash." },
    { name: "second", at: [10.6, 7.3, -0.6], title: "Adaption Labs", now: now?.adaption ? "second opinion" : "ready, no key yet", on: false, text: now?.adaption ? "The Challenger and the Proofreader ask a model of another family, hosted by Adaption Labs. If it does not answer, they ask Azure." : "With a key, the Challenger and the Proofreader ask a model of another family, hosted by Adaption Labs, because models of one family share blind spots. The connection is built and tested, but this copy has no key yet, so Azure answers." },
    { name: "workers", at: [0, 10.35, 0], title: "Workers", now: live.dead ? "one has stopped" : now ? `${count(now.running, "recall")} running, 4 places` : "…", on: going && !live.dead, text: "A Python program on AWS Fargate with four places. A place claims a job for 12 seconds and keeps renewing the claim. If it dies, the claim runs out and another place starts again from the stored answers." },
    { name: "limit", at: [4.45, 9.75, 1], title: "Rate limit", now: now?.per_minute ? `${n(now.last_minute)} of ${n(now.per_minute)} in the last minute` : "…", on: asks, text: "All workers share one limit, kept in Postgres. It follows the limit that Azure reports, with a margin of 7%. If Azure says “too many”, everybody pauses together." },
    { name: "model", at: [6.9, 10.75, -0.6], title: "AI model", now: now ? `gpt-5.4-mini, ${n(now.calls_today)} questions today` : "gpt-5.4-mini", on: asks, text: "GPT-5.4 mini on Azure answers for the agents. It is asked only if the same question was never asked before. A daily budget stops it when too much is spent." },
    { name: "compare", at: [0, 6.0, 0], title: "Compare", now: live.settled.size ? `${n(live.settled.size)} steps settled` : "exact test", on: going && live.settled.size > 0, text: "Agents do not always give the same answer. So each question is asked several times with both texts. An exact test decides whether a difference is real, and keeps false alarms to about 5% at most." },
    { name: "ledger", at: [-5.4, 2.5, -2.3], title: "Ledger", now: now ? `${n(now.steps)} agent steps, never changed` : "…", on: going && !live.settled.size, text: "Postgres keeps every step: what the agent read, which version, the exact request and the answer. From it we find everyone who read the wrong text, directly or through an earlier step." },
    { name: "answers", at: [-6.6, 0.95, 1.6], title: "Stored answers", now: n(now?.answers), on: going && live.reused > 0, text: "Every answer is stored under the fingerprint of its exact question. That is why a crash costs nothing, and why a recall can be repeated." },
    { name: "queue", at: [0.2, 0.02, 3.3], title: "Queue", now: now ? `${n(now.queued)} waiting` : "…", on: live.recall?.status === "queued", text: "Recalls wait in a Postgres table until a worker is free. The website and the API never do the slow work themselves." },
    { name: "approve", at: [0.35, 1.55, 0.3], title: "Your approval", now: paying.waiting ? `${n(paying.waiting)} approved` : paying.paid ? `${n(paying.paid)} approved` : "sealed until then", on: paying.waiting > 0, text: "What you approve is sealed with a fingerprint of the list you saw. If anything in it changed since, the approval is refused." },
    { name: "bank", at: [5.4, 2.0, -1.2], title: "Payments", now: now ? `${n(now.paid)} paid, ${n(now.twice)} twice` : "…", on: paying.waiting > 0, text: "Approvals and payment orders are saved together. Each order has its own key, and the simulated bank accepts each key once. So a crash in the middle never pays anyone twice." },
  ];
}

/** How the parts are connected, and which real event uses the connection. */
const LINKS: [from: PartName, to: PartName, ways: Way[], bend: number][] = [
  ["queue", "workers", ["claim"], 0.16], ["ledger", "workers", ["read"], -0.2], ["answers", "workers", ["reuse"], -0.34], ["workers", "limit", ["allow"], -0.12], ["limit", "model", ["question"], -0.2],
  ["crew", "workers", ["hand"], 0.12], ["crew", "second", ["check"], 0.14], ["crew", "model", ["think"], 0.22],
  ["model", "compare", ["question"], 0.24], ["workers", "compare", ["save"], 0], ["compare", "approve", ["save"], 0], ["approve", "bank", ["transfer"], -0.2],
];
const calm = matchMedia("(prefers-reduced-motion: reduce)");

/** The connections. They are quiet until something really passes through them. */
export function Wires({ live, paying, team, lines }: { live: Live; paying: Paying; team: Team | null; lines: { current: Map<string, SVGPathElement> } }) {
  const before = useRef(live), paid = useRef(paying.paid), told = useRef(team?.lines.length ?? 0), [hot, setHot] = useState<Partial<Record<Way, number>>>({});
  useEffect(() => {
    const ways: Way[] = pulses(before.current, live).map(([w]) => w);
    if (paying.paid > paid.current) ways.push("transfer");
    if (team && team.lines.length > told.current) ways.push(...crewPulses(team, told.current).map(([w]) => w));
    told.current = team?.lines.length ?? 0;
    before.current = live;
    paid.current = paying.paid;
    if (!ways.length) return;
    const t = performance.now();
    setHot((h) => ({ ...h, ...Object.fromEntries(ways.map((w) => [w, t])) }));
  }, [live, paying, team?.lines.length]); // eslint-disable-line
  useEffect(() => {
    const last = Math.max(0, ...Object.values(hot));
    if (!last) return;
    const t = setTimeout(() => setHot({}), 1900);
    return () => clearTimeout(t);
  }, [hot]);
  return (
    <svg className="wires" aria-hidden="true">
      {LINKS.map(([a, b, ways]) => {
        const on = ways.some((w) => hot[w]);
        return <path key={`${a}/${b}`} className={on ? (calm.matches ? "on still" : "on") : ""} ref={(e) => { if (e) lines.current.set(`${a}/${b}`, e); else lines.current.delete(`${a}/${b}`); }} />;
      })}
    </svg>
  );
}
/** Draws every connection between two labels that move with the camera. */
export function route(at: Map<string, { x: number; y: number }>, lines: Map<string, SVGPathElement>) {
  for (const [a, b, , bend] of LINKS) {
    const p = at.get(a), q = at.get(b), line = lines.get(`${a}/${b}`);
    if (!p || !q || !line) continue;
    const dx = q.x - p.x, dy = q.y - p.y;
    line.setAttribute("d", `M${p.x.toFixed(1)} ${p.y.toFixed(1)}Q${(p.x + dx / 2 - dy * bend).toFixed(1)} ${(p.y + dy / 2 + dx * bend).toFixed(1)} ${q.x.toFixed(1)} ${q.y.toFixed(1)}`);
  }
}

export function PartLabel({ part, chosen, onChoose, at }: { part: Part; chosen: boolean; onChoose: () => void; at: (e: HTMLElement | null) => void }) {
  return (
    <button className={`part-label ${part.on ? "on" : ""} ${chosen ? "chosen" : ""}`} ref={at} onClick={onChoose} aria-pressed={chosen}>
      <b>{part.name === "second" ? <img src={adaption} alt={part.title} width="87" height="16" /> : part.title}</b><span>{part.now}</span>
    </button>
  );
}
