import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { count, type System } from "./api";
import adaption from "./logos/adaption.svg";
import { CREW, isCrew, type CrewName, type Team } from "./useCrew";
import type { Live } from "./useRecall";

type Box = [x: number, y: number, w: number, h: number];
type Point = [number, number];
type Plan = { size: Point; you: Box; gate: Box; api: Box; worker: Box; store: Box; model: Box; bank: Box; crew: Box; second: Box; rows: number[]; row: number; ways: Record<Way, Point[]> };
const STORE = ["queue", "ledger", "answers", "limit", "results", "orders"] as const;
const WORK = ["find", "ask", "compare", "pay"] as const;
type Shelf = (typeof STORE)[number];
type Task = (typeof WORK)[number];
export type Way = "enter" | "inside" | "write" | "claim" | "read" | "reuse" | "allow" | "question" | "save" | "order" | "transfer" | "think" | "check" | "hand";

// The rows of the worker lie next to the parts of the database that they use, so that no two lines cross.
const WIDE: Plan = (() => {
  const rows = [36, 150, 226, 302, 378, 454], row = 60, mid = (i: number) => rows[i]! + row / 2;
  return {
    size: [1120, 534], you: [0, 30, 156, 72], gate: [212, 30, 202, 72], api: [470, 30, 200, 72], worker: [470, 146, 200, 372], store: [820, 0, 300, 534], model: [0, 218, 270, 152], bank: [0, 444, 270, 76], crew: [0, 126, 414, 68], second: [292, 216, 156, 60],
    rows, row,
    ways: {
      enter: [[156, 66], [212, 66]], inside: [[414, 66], [470, 66]], write: [[670, 56], [836, 56]], claim: [[836, 80], [745, 80], [745, 168], [670, 168]],
      read: [[836, mid(1)], [670, mid(1)]].map(([x, y]) => [x!, y! + 12]) as Point[], reuse: [[836, mid(2)], [670, mid(2)]], allow: [[836, mid(3)], [670, mid(3)]],
      question: [[470, 294], [270, 294]], save: [[670, mid(4)], [836, mid(4)]], order: [[836, mid(5)], [670, mid(5)]], transfer: [[470, mid(5)], [270, mid(5)]],
      think: [[135, 194], [135, 218]], check: [[370, 194], [370, 216]], hand: [[414, 178], [470, 178]],
    },
  };
})();
const TALL: Plan = (() => {
  const rows = [118, 226, 292, 358, 424, 490], row = 54, mid = (i: number) => rows[i]! + row / 2;
  return {
    size: [380, 880], you: [0, 0, 84, 62], gate: [112, 0, 118, 62], api: [258, 0, 122, 62], worker: [22, 200, 142, 356], store: [196, 88, 184, 468], model: [22, 586, 170, 140], bank: [210, 586, 170, 140], crew: [22, 748, 358, 70], second: [22, 834, 358, 46],
    rows, row,
    ways: {
      enter: [[84, 31], [112, 31]], inside: [[230, 31], [258, 31]], write: [[319, 62], [319, 118]], claim: [[204, mid(0)], [93, mid(0)], [93, 200]],
      read: [[204, mid(1)], [164, mid(1)]], reuse: [[204, mid(2)], [164, mid(2)]], allow: [[204, mid(3)], [164, mid(3)]],
      question: [[22, 352], [8, 352], [8, 640], [22, 640]], save: [[164, mid(4)], [204, mid(4)]], order: [[204, mid(5)], [164, mid(5)]], transfer: [[93, 556], [93, 571], [295, 571], [295, 586]],
      think: [[107, 748], [107, 726]], check: [[201, 818], [201, 834]], hand: [[22, 783], [0, 783], [0, 400], [22, 400]],
    },
  };
})();

/** A line with round corners. */
function line(points: Point[], r = 14): string {
  return points.map(([x, y], i) => {
    const a = points[i - 1], b = points[i + 1];
    if (!a) return `M${x} ${y}`;
    if (!b) return `L${x} ${y}`;
    const to = (p: Point) => { const d = Math.hypot(p[0] - x, p[1] - y), k = Math.min(r, d / 2) / d; return `${x + (p[0] - x) * k} ${y + (p[1] - y) * k}`; };
    return `L${to(a)} Q${x} ${y} ${to(b)}`;
  }).join(" ");
}

const small = matchMedia("(max-width: 760px)");
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const useSmall = () => useSyncExternalStore((f) => { small.addEventListener("change", f); return () => small.removeEventListener("change", f); }, () => small.matches);

type Pulse = { way: Way; at: number; text: string; gold: boolean };

/** What a change in the recall means for the parts of the system. Nothing moves here without a real event. */
export function pulses(a: Live, b: Live): [way: Way, wait: number, text: string, gold?: boolean][] {
  if (b.recall?.id !== a.recall?.id) return [];
  const out: [Way, number, string, boolean?][] = [];
  if (b.worker && b.worker !== a.worker) out.push(["claim", 0, "job"], ["read", 700, "graph"]);
  const asked = b.asked - a.asked, reused = b.reused - a.reused, settled = b.settled.size - a.settled.size;
  if (reused > 0) out.push(["reuse", 0, reused.toLocaleString("en-US")]);
  if (asked > 0) out.push(["allow", 0, asked.toLocaleString("en-US")], ["question", 250, asked.toLocaleString("en-US"), true]);
  if (settled > 0) out.push(["save", 420, settled.toLocaleString("en-US")]);
  return out;
}

/** The same for the crew: every line of its log is a question, a tool or something handed over. */
export function crewPulses(team: Team, from: number): [way: Way, wait: number, text: string, gold?: boolean][] {
  return team.lines.slice(from).flatMap((l): [Way, number, string, boolean?][] => (
    l.data.model ? [[l.data.model.startsWith("adaption/") ? "check" : "think", 0, "ask", true]] : l.data.tool === "try_edit" ? [["hand", 0, "test"]] : l.key === "hand/engine" ? [["hand", 0, "proof"]] : []));
}

export type Paying = { paid: number; waiting: number };

/** The architecture, drawn from what the system reports: every number is live, and every moving capsule is an event of this recall. */
export function SystemMap({ live, now, paying, team }: { live: Live; now: System | null; paying?: Paying; team?: Team | null }) {
  const plan = useSmall() ? TALL : WIDE, layer = useRef<SVGGElement>(null), lanes = useRef<Partial<Record<Way, SVGPathElement | null>>>({});
  const queue = useRef<Pulse[]>([]), before = useRef(live), frame = useRef(0), paidBefore = useRef(paying);
  const [hot, setHot] = useState<Partial<Record<Way, number>>>({});

  const send = (list: [Way, number, string, boolean?][]) => {
    if (!list.length) return;
    const t = performance.now();
    setHot((h) => ({ ...h, ...Object.fromEntries(list.map(([w]) => [w, t])) }));
    if (calm.matches) return;
    queue.current.push(...list.map(([way, wait, text, gold]) => ({ way, at: t + wait, text, gold: Boolean(gold) })));
    if (!frame.current) frame.current = requestAnimationFrame(draw);
  };
  useEffect(() => { send(pulses(before.current, live)); before.current = live; }, [live]);
  useEffect(() => {
    const a = paidBefore.current, b = paying;
    paidBefore.current = b;
    if (!b) return;
    if (b.waiting > (a?.waiting ?? 0)) send([["enter", 0, "yes"], ["inside", 350, "yes"], ["write", 700, `${b.waiting}`]]);
    if (b.paid > (a?.paid ?? 0)) send([["order", 0, `${b.paid - (a?.paid ?? 0)}`], ["transfer", 380, `${b.paid - (a?.paid ?? 0)}`, true]]);
  }, [paying?.paid, paying?.waiting]);
  const told = useRef(team?.lines.length ?? 0);
  useEffect(() => {
    const n = team?.lines.length ?? 0;
    if (team && n > told.current) send(crewPulses(team, told.current));
    told.current = n;
  }, [team?.lines.length]); // eslint-disable-line
  useEffect(() => () => cancelAnimationFrame(frame.current), []);

  const draw = (t: number) => {
    const g = layer.current;
    if (!g) return;
    const LAST = 900;
    queue.current = queue.current.filter((p) => t < p.at + LAST);
    while (g.childElementCount < queue.current.length) {
      const c = document.createElementNS("http://www.w3.org/2000/svg", "g");
      c.append(document.createElementNS("http://www.w3.org/2000/svg", "rect"), document.createElementNS("http://www.w3.org/2000/svg", "text"));
      g.append(c);
    }
    [...g.children].forEach((node, i) => {
      const p = queue.current[i], path = p && lanes.current[p.way], k = p ? (t - p.at) / LAST : -1, el = node as SVGGElement;
      if (!p || !path || k < 0) { el.style.display = "none"; return; }
      const e = k < 0.5 ? 2 * k * k : 1 - 2 * (1 - k) ** 2, at = path.getPointAtLength(path.getTotalLength() * e), [box, text] = el.children as unknown as [SVGRectElement, SVGTextElement];
      if (text.textContent !== p.text) text.textContent = p.text;
      const w = 16 + p.text.length * 7.2;
      box.setAttribute("x", String(-w / 2)); box.setAttribute("width", String(w)); box.setAttribute("y", "-11"); box.setAttribute("height", "22"); box.setAttribute("rx", "11");
      text.setAttribute("y", "4.2");
      el.setAttribute("class", p.gold ? "pulse gold" : "pulse");
      el.style.display = ""; el.style.opacity = String(Math.min(1, k * 8, (1 - k) * 8));
      el.setAttribute("transform", `translate(${at.x.toFixed(1)} ${at.y.toFixed(1)})`);
    });
    frame.current = queue.current.length ? requestAnimationFrame(draw) : 0;
  };

  const r = live.recall, going = Boolean(r) && !live.done, fresh = r?.status === "running" && live.asked > 0;
  const place = live.worker ? Number(live.worker.split("-")[1] ?? 0) : -1;
  const doing: Task[] = !r || !going ? (paying?.waiting ? ["pay"] : []) : live.dead || !live.worker ? [] : live.settled.size === 0 ? ["find"] : ["ask", "compare"];
  const shelves: Record<Shelf, [string, string]> = {
    queue: ["Queue", now ? `${now.queued} waiting, ${now.running} running` : "…"],
    ledger: ["Ledger", now ? `${count(now.steps, "agent step")}, never changed` : "…"],
    answers: ["Stored answers", now ? now.answers.toLocaleString("en-US") : "…"],
    limit: ["Rate limit", now?.per_minute ? `${now.per_minute} questions a minute` : "shared by all"],
    results: ["Results", now ? `${count(now.finished, "finished recall")}` : "…"],
    orders: ["Payment orders", now ? `${now.unpaid} waiting, ${now.twice} paid twice` : "…"],
  };
  const tasks: Record<Task, [string, string]> = {
    find: ["Find", "who read the wrong text"], ask: ["Ask again", "in both worlds"], compare: ["Compare", "chance or real?"], pay: ["Pay", "after your approval"],
  };
  const taskAt = useMemo(() => {
    const [, y] = plan.worker, wide = plan === WIDE;
    return wide ? { find: 190, ask: 264, compare: 374, pay: 454 } : { find: y + 50, ask: y + 122, compare: y + 210, pay: y + 290 };
  }, [plan]);
  const [W, H] = plan.size, sx = plan.store[0], wide = plan === WIDE, pad = wide ? 16 : 8;
  const way = (name: Way) => {
    const d = line(plan.ways[name]);
    return <g key={name} className={`way ${hot[name] ? "used" : ""}`}><path d={d} ref={(p) => { lanes.current[name] = p; }} />{hot[name] !== undefined && <path key={hot[name]} d={d} className="glow" />}</g>;
  };
  const box = (b: Box, name: string, on: boolean, title: string, sub: string[], icon: string) => (
    <g className={`part ${name} ${on ? "on" : ""}`}>
      <rect x={b[0]} y={b[1]} width={b[2]} height={b[3]} rx="14" />
      <path className="icon" d={ICONS[icon]} transform={`translate(${b[0] + pad} ${b[1] + (wide ? 16 : 10)}) scale(${wide ? 0.92 : 0.7})`} />
      <text className="name" x={b[0] + pad + (wide ? 32 : 0)} y={b[1] + (wide ? 32 : 40)}>{title}</text>
      {sub.map((s, i) => <text key={i} className="sub" x={b[0] + pad + (wide ? 32 : 0)} y={b[1] + (wide ? 50 : 54) + i * (wide ? 17 : 14)}>{s}</text>)}
    </g>
  );
  const speaker = team && !team.done && !team.dead ? team.lines.at(-1)?.agent ?? null : null, crewOn = Boolean(team && !team.done), names = Object.keys(CREW) as CrewName[];
  const status = team && !team.done && !team.recall ? crewSays(team) : says(live, paying);
  const [cx, cy, cw, ch] = plan.crew, [ax, ay, aw, ah] = plan.second;
  return (
    <figure className="map">
      <svg viewBox={`-2 -2 ${W + 4} ${H + 4}`} role="img" aria-label={`The architecture. ${status} ${Object.values(shelves).map((s) => s.join(": ")).join(". ")}`}>
        <g className="part store"><rect x={sx} y={plan.store[1]} width={plan.store[2]} height={plan.store[3]} rx="20" /></g>
        <text className="group" x={sx + (wide ? 16 : 10)} y={plan.store[1] + (wide ? 22 : 19)}>Postgres</text>
        {(Object.keys(plan.ways) as Way[]).map(way)}
        {box(plan.you, "you", false, "You", wide ? ["your browser"] : [], "person")}
        {box(plan.gate, "gate", false, wide ? "API Gateway" : "Gateway", [wide ? "the only public door" : "public door"], "door")}
        {box(plan.api, "api", false, "API", [wide ? "FastAPI on Fargate" : "Fargate"], "box")}
        {box(plan.model, "model", fresh, "AI model", wide ? ["gpt-5.4-mini on Azure", "", now ? `${now.last_minute} new answers in the last minute` : "", now ? `${count(now.calls_today, "question")} today` : ""] : ["gpt-5.4-mini", "on Azure", now ? `${now.calls_today} today` : ""], "spark")}
        <g className={`part crew ${crewOn ? "on" : ""} ${team?.dead ? "dead" : ""}`}>
          <rect x={cx} y={cy} width={cw} height={ch} rx="14" />
          <text className="name" x={cx + pad} y={cy + (wide ? 28 : 27)}>Recall crew</text>
          <text className="sub" x={cx + pad} y={cy + (wide ? 48 : 46)}>{speaker && isCrew(speaker) ? `${CREW[speaker].name} at work` : now?.crews ? `${now.crews} at work now` : wide ? "five agents, none may pay" : "five agents, none may pay"}</text>
          {names.map((n, i) => <g key={n} className={`member ${speaker === n ? "on" : ""}`}><circle cx={cx + cw - (wide ? 28 : 24) - (names.length - 1 - i) * (wide ? 40 : 36)} cy={cy + ch / 2} r={wide ? 15 : 14} /><text x={cx + cw - (wide ? 28 : 24) - (names.length - 1 - i) * (wide ? 40 : 36)} y={cy + ch / 2 + 4.500}>{CREW[n].name[0]}</text></g>)}
        </g>
        <g className={`part second ${now?.adaption ? "" : "off"}`}>
          <rect x={ax} y={ay} width={aw} height={ah} rx="14" />
          <image href={adaption} x={ax + 12} y={ay + (wide ? 11 : 14)} width={wide ? 92 : 98} height={wide ? 17 : 18} />
          <text className="sub" x={wide ? ax + 12 : ax + 124} y={ay + (wide ? 47 : 28)}>{now?.adaption ? "second opinion" : wide ? "ready, no key yet" : "second opinion: ready, no key yet"}</text>
        </g>
        {box(plan.bank, "bank", Boolean(paying?.waiting), "Bank", wide ? ["simulated, takes each order once"] : ["simulated, takes", "each order once"], "bank")}
        <g className={`part worker ${going && !live.dead ? "on" : ""} ${live.dead ? "dead" : ""}`}>
          <rect x={plan.worker[0]} y={plan.worker[1]} width={plan.worker[2]} height={plan.worker[3]} rx="18" />
          <text className="name" x={plan.worker[0] + (wide ? 16 : 12)} y={plan.worker[1] + 27}>Worker</text>
          {[0, 1, 2, 3].map((i) => (
            <circle key={i} className={`place ${i === place && going ? (live.dead ? "dead" : "busy") : ""}`} cx={plan.worker[0] + plan.worker[2] - (wide ? 72 : 56) + i * (wide ? 18 : 14)} cy={plan.worker[1] + 22} r={wide ? 5.5 : 4.5} />
          ))}
          {WORK.map((t) => (
            <g key={t} className={`task ${doing.includes(t) ? "on" : ""}`}>
              <rect x={plan.worker[0] + 8} y={taskAt[t]} width={plan.worker[2] - 16} height={t === "ask" ? (wide ? 98 : 76) : wide ? 60 : 54} rx="11" />
              <text className="name" x={plan.worker[0] + (wide ? 22 : 16)} y={taskAt[t] + (wide ? 26 : 23)}>{tasks[t][0]}</text>
              {t === "ask" && (going || live.reused > 0) && [`${live.reused.toLocaleString("en-US")} from storage`, `${live.asked.toLocaleString("en-US")} ${going ? "asked now" : "newly asked"}`].map((x, i) => (
                <text key={i} className={`sub ${i && live.asked ? "fresh" : ""}`} x={plan.worker[0] + (wide ? 22 : 16)} y={taskAt[t] + (wide ? 66 : 52) + i * (wide ? 18 : 15)}>{x}</text>
              ))}
              <text className="sub" x={plan.worker[0] + (wide ? 22 : 16)} y={taskAt[t] + (wide ? 44 : 38)}>{wide ? tasks[t][1] : tasks[t][1].replace("who read the wrong text", "who read it").replace("after your approval", "once approved")}</text>
            </g>
          ))}
        </g>
        {STORE.map((s, i) => (
          <g key={s} className="part shelf">
            <rect x={sx + (wide ? 16 : 8)} y={plan.rows[i]} width={plan.store[2] - (wide ? 32 : 16)} height={plan.row} rx="11" />
            <text className="name" x={sx + (wide ? 32 : 18)} y={plan.rows[i]! + (wide ? 26 : 23)}>{shelves[s][0]}</text>
            <text className="sub" x={sx + (wide ? 32 : 18)} y={plan.rows[i]! + (wide ? 44 : 39)}>{wide ? shelves[s][1] : shelves[s][1].replace(", never changed", "").replace(" questions", "").replace(" paid twice", " twice")}</text>
          </g>
        ))}
        <g ref={layer} />
      </svg>
      <figcaption role="status">{status}</figcaption>
    </figure>
  );
}

function crewSays(team: Team): string {
  const l = team.lines.at(-1);
  if (team.dead) return "The worker of the crew stopped. Its claim runs out after 12 seconds, then another place reads the log and goes on.";
  if (!l) return "The report is in the queue. The next free place of the worker takes it.";
  return `${isCrew(l.agent) ? CREW[l.agent].name : "Code"}: ${l.say}`;
}

/** What is happening, in one or two sentences. */
export function says(live: Live, paying?: Paying): string {
  const r = live.recall, n = live.settled.size;
  if (paying?.waiting) return `You approved. The orders were saved together with your approval, and the worker sends them now. ${paying.paid} of ${paying.paid + paying.waiting} are paid.`;
  if (paying?.paid) return `The bank confirmed ${count(paying.paid, "payment")}. Every order carries its own key, so sending one twice pays only once.`;
  if (!r) return "Nothing is moving, because no recall is running.";
  if (r.status === "failed") return "This recall failed. Nothing was decided and nothing was paid.";
  if (live.dead) return "The worker stopped without cleaning up. Its claim on the job runs out after 12 seconds, then another place takes over. The stored answers are safe.";
  if (!live.worker) return "The job is in the queue. The next free place of the worker takes it.";
  if (!live.done && n === 0) return "The worker follows the ledger to every step that read the wrong text, directly or through an earlier step.";
  if (!live.done) return `Wave ${live.wave}: ${count(n, "step")} settled. ${live.asked ? `${count(live.asked, "new question")} went to the model, and ${count(live.reused, "answer")} came from storage.` : `All ${count(live.reused, "answer")} came from storage, so the model was not asked.`}`;
  const s = r.stats.seconds;
  return `Finished: ${count(n, "step")} settled with ${count(r.stats.asked ?? live.asked, "new question")} and ${count(r.stats.reused ?? live.reused, "stored answer")}.${s !== undefined && s < 100 && r.purpose === "visitor" && live.events * 0.42 > s + 1 ? ` The real run took ${s < 1 ? "less than a second" : count(Math.round(s), "second")}, and we showed it slower.` : ""}`;
}

const ICONS: Record<string, string> = {
  person: "M12 12.5a5 5 0 1 0 0-10 5 5 0 0 0 0 10Zm-9 9.2c0-4.2 4-6.6 9-6.6s9 2.4 9 6.6",
  door: "M5 21.5v-17a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v17M2.5 21.5h19M14.8 12v2",
  box: "M12 2.2 21 7v10l-9 4.8L3 17V7l9-4.8ZM3.2 7.1 12 12l8.8-4.9M12 12v9.6",
  spark: "M12 2.5c.8 5.6 3.3 8.3 9 9.5-5.7 1.2-8.2 3.9-9 9.5-.8-5.6-3.3-8.3-9-9.5 5.7-1.2 8.2-3.9 9-9.5Z",
  bank: "M3 9.5 12 3l9 6.5H3Zm2.5 3v6m4.3-6v6m4.4-6v6m4.3-6v6M3 21.5h18",
};
