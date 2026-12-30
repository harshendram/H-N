import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { PartLabel, partsOf, route, Wires, type PartName } from "../Blueprint";
import type { Guided, Say } from "../Guide";
import type { Paying } from "../SystemMap";
import type { Live } from "../useRecall";
import type { Decision, System, World as Company } from "../api";
import { MARK_TEXT, type Mark } from "../Field";
import { ROOMS, type BoardName, type Face, type RoomName } from "./build";
import { Home, type Hit, type View } from "./home";
import { CREW, isCrew, type Team } from "../useCrew";
import { AGENTS, type Member, type Place } from "./robots";
import { CAST, roomNames } from "./words";

export type Free = { left: number; top: number; right: number; bottom: number };
type Props = {
  world: Company; decisions: Decision[]; recall: string | null; marks: Mark[]; paid: Set<string>; faces: Record<BoardName, Face>; view: View; free: Free; onBox: (height: number) => void;
  room: RoomName | null; onRoom: (r: RoomName | null) => void; walking: boolean; onWalk: (on: boolean) => void; guided: Guided; head: string | null; onStamp: (() => void) | null; moves: React.ReactNode; live: Live; team: Team | null; paying: Paying; onDiagram: () => void; onPlan: (on: boolean) => void;
  places: Record<Member, Place> | null; speaker: string | null; fainted: boolean; dead: boolean; attempt: number; busy: boolean; asking: boolean; who: string | null; skip: number; hold: number; plan: boolean; now: System | null;
  onPick: (person: string | null) => void; onMoving: (moving: boolean) => void; onFail: (why: "slow" | "broken") => void;
};
const TOTAL = 1_040_000; // bytes, only for the loading line

/** The house. Everything in it is a picture of the data in `marks` and `paid`. The same information is in the panel as text. */
export default function World(p: Props) {
  const canvas = useRef<HTMLCanvasElement>(null), tag = useRef<HTMLDivElement>(null), bar = useRef<HTMLDivElement>(null), stage = useRef<Home | null>(null);
  const [state, setState] = useState<"loading" | "ready">("loading");
  const [over, setOver] = useState<Hit>(null), { room, onRoom: setRoom, walking, guided } = p, bubbles = useRef(new Map<string, HTMLElement>()), labels = useRef<[string, [number, number, number]][]>([]), lines = useRef(new Map<string, SVGPathElement>());
  const props = useRef(p);
  props.current = p;
  const follows = useRef<() => { x: number; y: number } | null>(() => null);

  useEffect(() => {
    let stop = false, bytes = 0;
    const el = canvas.current!, reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let s: Home;
    try { s = new Home(el, reduced); } catch (e) { console.error(e); props.current.onFail("broken"); return; }
    stage.current = s;
    s.onArrived = () => props.current.onMoving(false);
    s.onRoom = (r) => props.current.onRoom(r);
    s.onSlow = () => props.current.onFail("slow");
    s.onFrame = () => {
      const t = tag.current, at = t && follows.current();
      if (t && at) {
        // The label stays inside of the free picture, also when its capsule is near the edge.
        const box = t.firstElementChild as HTMLElement | null, f = props.current.free, half = (box?.offsetWidth ?? 0) / 2 + 8, from = f.left + half, to = el.clientWidth - f.right - half;
        const x = from > to ? (from + to) / 2 : Math.max(from, Math.min(to, at.x)), y = Math.max((el.clientWidth < 700 && !f.left ? 0 : Math.min(f.top, 74)) + (box?.offsetHeight ?? 0) + 22, at.y);
        t.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
      }
      settle(s, props.current, bubbles.current, el);
      if (props.current.plan) pin(s, labels.current, bubbles.current, lines.current, props.current.free, el.clientWidth);
    };
    const size = new ResizeObserver(() => s.size(el.clientWidth, el.clientHeight, props.current.free));
    Promise.all([s.open((n) => { bytes += n; bar.current?.style.setProperty("--done", String(Math.min(1, bytes / TOTAL))); }), document.fonts.load('700 40px "Archivo Variable"')])
      .then(() => { if (!stop) { size.observe(el); setState("ready"); } }, (e) => { if (!stop) { console.error(e); props.current.onFail("broken"); } });
    if (new URLSearchParams(location.search).has("fps")) (window as unknown as { stage: Home }).stage = s;
    return () => { stop = true; size.disconnect(); s.dispose(); stage.current = null; };
  }, []);

  const ready = state === "ready", [filled, setFilled] = useState<string | null>(null), here = ready && filled === p.world.name;
  const cast = CAST[p.world.name] ?? CAST.airline!;
  useEffect(() => {
    if (!ready || !p.decisions.length) return;
    let stop = false;
    setFilled(null);
    stage.current!.setItems(p.decisions.map((d) => ({ id: d[0], person: d[2], day: d[3] })), roomNames(p.world), AGENTS.map((a) => cast[a]?.[1] ?? ""), AGENTS.map((a) => Boolean(cast[a])))
      .then(() => { if (!stop) setFilled(p.world.name); });
    return () => { stop = true; };
  }, [ready, p.world, p.decisions]);

  useLayoutEffect(() => { if (here) stage.current!.reset(); }, [here, p.recall]);
  useLayoutEffect(() => { if (here && p.hold) stage.current!.hold(p.hold); }, [here, p.hold]);
  useLayoutEffect(() => {
    if (!here) return;
    stage.current!.setMarks(p.marks);
    props.current.onMoving(stage.current!.moving);
  }, [here, p.marks]);
  useEffect(() => {
    if (!here || !p.paid.size) return;
    stage.current!.setPaid(p.decisions.flatMap((d, i) => (p.paid.has(d[2]) && (p.marks[i] === "direct" || p.marks[i] === "knock_on") ? [i] : [])));
  }, [here, p.paid, p.decisions, p.marks]);
  const load = p.now?.per_minute ? Math.min(1, p.now.last_minute / p.now.per_minute) : 0;
  useEffect(() => {
    if (here) stage.current!.workers(p.dead ? null : p.busy ? (p.attempt > 1 ? 1 : 0) : null, p.dead || (p.attempt > 1 && p.busy) ? 0 : null, p.asking ? 1 : 0, load);
  }, [here, p.dead, p.busy, p.attempt, p.asking, load]);
  useEffect(() => { if (here) stage.current!.gather(p.places, p.speaker, p.fainted); }, [here, p.places, p.speaker, p.fainted]);
  useEffect(() => { if (here && p.skip) stage.current!.skip(); }, [here, p.skip]);
  useEffect(() => {
    if (!here) return;
    for (const [name, face] of Object.entries(p.faces) as [BoardName, Face][]) stage.current!.house.boards.show(name, face);
    stage.current!.wake();
  }, [here, p.faces]);
  useEffect(() => { if (here) stage.current!.plan(p.plan); }, [here, p.plan]);

  // The glass is part of the picture, so the picture has to follow the panels.
  useEffect(() => {
    if (!here) return;
    const root = document.documentElement, desk = canvas.current!.closest(".desk")!, follow = () => stage.current?.follow();
    root.classList.add("drawn");
    const sizes = new ResizeObserver(follow), parts = new MutationObserver(() => { watch(); follow(); });
    const watch = () => { sizes.disconnect(); document.querySelectorAll("[data-glass]").forEach((e) => sizes.observe(e)); };
    watch();
    parts.observe(desk, { childList: true, subtree: true });
    addEventListener("scroll", follow, { passive: true });
    document.addEventListener("transitionrun", follow);
    return () => { root.classList.remove("drawn"); sizes.disconnect(); parts.disconnect(); removeEventListener("scroll", follow); document.removeEventListener("transitionrun", follow); };
  }, [here]);

  const f = p.free;
  useEffect(() => { const el = canvas.current!; if (ready) stage.current!.size(el.clientWidth, el.clientHeight, p.free); }, [ready, f.left, f.top, f.right, f.bottom]); // eslint-disable-line
  // The capsule that explains most: a changed one first, then an unclear one
  const best = p.who ? (["direct", "knock_on", "person", "same", "waiting"] as Mark[]).map((m) => p.decisions.findIndex((d, i) => d[2] === p.who && p.marks[i] === m)).find((i) => i >= 0) ?? -1 : -1;
  useEffect(() => {
    if (!here) return;
    if (best >= 0) stage.current!.show(best);
    else {
      stage.current!.look(p.plan ? "plan" : guided.view ?? (room ? `room:${room}` : p.view));
      if (guided.held >= 0 && !p.plan) stage.current!.show(guided.held);
    }
  }, [here, best, p.view, room, guided.view, guided.held, p.plan]);

  const walk = useCallback((on: boolean, to?: RoomName) => {
    const r = ROOMS[to ?? "original"];
    stage.current?.enter(on, { x: r.x + 0.4, z: 2.25, floor: r.floor, yaw: 0 });
    if (on) props.current.onPlan(false); // one view at a time
    props.current.onWalk(on);
  }, []);
  useEffect(() => { if (p.plan && props.current.walking) walk(false); }, [p.plan, walk]);
  useEffect(() => {
    if (!walking) return;
    const field = (e: KeyboardEvent) => (e.target as HTMLElement).closest?.("input, textarea, select, dialog") || e.ctrlKey || e.metaKey || e.altKey;
    const down = (e: KeyboardEvent) => {
      if (field(e)) return;
      if (e.code === "Escape") { walk(false); return; }
      if (stage.current?.walk.key(e.code, true)) { e.preventDefault(); stage.current.wake(true); }
    };
    const up = (e: KeyboardEvent) => { stage.current?.walk.key(e.code, false); }, off = () => stage.current?.walk.release();
    addEventListener("keydown", down);
    addEventListener("keyup", up);
    addEventListener("blur", off);
    return () => { removeEventListener("keydown", down); removeEventListener("keyup", up); removeEventListener("blur", off); };
  }, [walking, walk]);

  const shown = best >= 0 ? best : over?.kind === "capsule" ? over.i : guided.held, d = p.decisions[shown], robot = best < 0 && over?.kind === "robot" ? stage.current?.actor(over.k) : undefined;
  follows.current = () => (shown >= 0 ? stage.current!.above(shown) : robot ? stage.current!.project([robot.at[0], robot.at[1] + 1.52 * robot.size, robot.at[2]]) : null);
  useEffect(() => { if (here) stage.current!.point(d?.[2] ?? null); }, [here, d]);

  const find = (e: { clientX: number; clientY: number }) => {
    const box = canvas.current!.getBoundingClientRect(), x = e.clientX - box.left, y = e.clientY - box.top;
    return { hit: here ? stage.current!.pick(x, y) : null, x: (x / box.width) * 2 - 1, y: (y / box.height) * 2 - 1 };
  };
  const drag = useRef<{ x: number; y: number; far: number } | null>(null);
  const move = (e: React.PointerEvent) => {
    const g = drag.current, s = stage.current;
    if (!here || !s) return;
    if (g) {
      const dx = e.clientX - g.x, dy = e.clientY - g.y;
      Object.assign(g, { x: e.clientX, y: e.clientY, far: g.far + Math.abs(dx) + Math.abs(dy) });
      if (g.far > 5) { if (walking) s.walk.turn(dx * 0.0042, dy * 0.0036); else if (p.who === null) s.crane.turn(-dx * 0.16, dy * 0.12); s.wake(true); }
      return;
    }
    if (e.pointerType === "touch") return;
    const { hit, x, y } = find(e);
    setOver((o) => (JSON.stringify(o) === JSON.stringify(hit) || (o?.kind === "floor" && hit?.kind === "floor") ? o : hit));
    if (!walking) { s.crane.tilt(x, y); s.wake(); } else { s.spot(hit?.kind === "floor" ? hit : null); s.wake(); }
  };
  const click = (e: React.PointerEvent) => {
    const g = drag.current;
    drag.current = null;
    if (!g || g.far > 5 || !here) return;
    const { hit } = find(e), s = stage.current!;
    if (hit?.kind === "board" && guided.onBoard()) return;
    if (hit?.kind === "stamp" && p.onStamp) { p.onStamp(); return; }
    if (hit?.kind === "robot") { const a = s.actor(hit.k)!; guided.onRobot(a.job, a.side, a.kind); return; }
    if (hit?.kind === "capsule") { setOver(null); p.onPick(p.decisions[hit.i]![2]); }
    else if (hit?.kind === "floor") { s.spot(hit); s.walk.go(hit.x, hit.z); s.wake(true); }
    else if (hit?.kind === "room" && !p.who) { if (walking) return; setRoom(room === hit.room ? null : hit.room); }
    else if (!hit) { p.onPick(null); if (!walking) setRoom(null); }
  };
  // The guide's box is as high as its words need. The camera has to know how much of the picture is left.
  const measure = useCallback((e: HTMLElement | null) => {
    if (!e) return;
    const size = new ResizeObserver(() => props.current.onBox(Math.ceil(e.offsetHeight / 24) * 24)); // in steps, so that the camera rests while only a line is added
    size.observe(e);
    return () => size.disconnect();
  }, []);
  const names = useMemo(() => roomNames(p.world), [p.world]), [part, setPart] = useState<PartName | null>(null), parts = p.plan ? partsOf(p.now, p.live, p.paying, p.team) : [], told = parts.find((x) => x.name === part);
  labels.current = parts.map((x) => [x.name, x.at]);
  useEffect(() => setPart(null), [p.plan]);
  const more = d ? p.decisions.filter((o) => o[2] === d[2]).length - 1 : 0, mark = d ? p.marks[shown] ?? "waiting" : "waiting";
  // What the crew says is also in its log, which is read aloud there.
  return (
    <div className={`house ${here ? "ready" : ""}`}>
      <canvas ref={canvas} role="img" aria-label={`A house, cut open. Its archive holds one capsule for each of ${p.decisions.length} decisions, sorted by the result of the recall. The panel holds the same information as text.`}
        style={{ cursor: over ? "pointer" : "grab" }} onPointerMove={move} onPointerDown={(e) => { if (e.button === 0) { drag.current = { x: e.clientX, y: e.clientY, far: 0 }; e.currentTarget.setPointerCapture(e.pointerId); } }} onPointerUp={click} onPointerCancel={() => { drag.current = null; }}
        onPointerLeave={() => { setOver(null); stage.current?.crane.tilt(0, 0); stage.current?.wake(); }} />
      {!here && <div className="opening" ref={bar} style={{ left: f.left }}><p role="status">Opening the house</p><i /></div>}
      {p.head && <h1 className={`over ${guided.step === "hello" ? "" : "gone"}`}>{p.head}</h1>}
      <div className={`luggage ${mark}`} ref={tag} hidden={!(d || robot) || !here}>
        {d ? <div><b>{d[1]}</b> <time>{new Date(`${d[3]}T00:00Z`).toLocaleDateString("en-US", { day: "numeric", month: "short", timeZone: "UTC" })}</time>{guided.becomes && shown === guided.held ? <><p><del>{d[5]}</del></p><p><ins>{guided.becomes}</ins></p></> : <p>{d[5]}</p>}
          {p.recall && <p className="mark">{MARK_TEXT[mark]}</p>}{more > 0 && <p className="quiet">{`${more} more of the same ${p.world.who[0]}`}</p>}</div>
          : robot && <div><b>{isCrew(robot.kind) ? `${CREW[robot.kind].name} of the recall crew` : robot.job ? cast[robot.job]?.[1] : robot.kind === "engineer" ? "Worker" : robot.kind === "cashier" ? names.cashier : "Guide"}</b></div>}
      </div>
      {here && !p.who && p.plan && (
        <>
          <Wires live={p.live} paying={p.paying} team={p.team} lines={lines} />
          {parts.map((x) => <PartLabel key={x.name} part={x} chosen={part === x.name} onChoose={() => setPart(part === x.name ? null : x.name)} at={(e) => { if (e) bubbles.current.set(x.name, e); else bubbles.current.delete(x.name); }} />)}
          <section className="talk glass" data-glass aria-label="Guide" style={{ "--left": `${f.left}px`, "--right": `${f.right}px` } as React.CSSProperties}>
            <Remy />
            <div className="words" key={part ?? "all"}><p role="status">{told ? told.text : "The house is the real system. Every number here is live. Choose a part to see what it does."}</p></div>
            <div className="row"><button className="go" onClick={p.onDiagram}>Show it as a diagram</button><button onClick={() => p.onPlan(false)}>Back to the house</button></div>
          </section>
        </>
      )}
      {here && !p.who && !p.plan && guided.says.map((s) => (
        s.who === "guide" ? (
          <section key="guide" ref={measure} className="talk glass" data-glass aria-label="Guide" style={{ "--left": `${f.left}px`, "--right": `${f.right}px` } as React.CSSProperties}>
            <Remy />
            <div className="words" key={s.key}>
              <p role="status">{s.text}</p>
              {guided.tour && <p className="dots" aria-label={`Step ${guided.done + 1} of 7`}>{Array.from({ length: 7 }, (_, i) => <i key={i} className={i <= guided.done ? "on" : ""} />)}</p>}
            </div>
            {s.buttons && s.buttons.length > 0 && <div className="row">{s.buttons.map((b) => <button key={b.label} className={b.main ? "go" : ""} onClick={b.go}>{b.label}</button>)}</div>}
          </section>
        ) : (
          <div key={s.key} className="say glass" data-glass {...(typeof s.who === "object" && "member" in s.who && !s.key.startsWith("hello") ? { "aria-hidden": true } : { role: "status" })} ref={(e) => { if (e) bubbles.current.set(s.key, e); else bubbles.current.delete(s.key); }}>
            <p>{s.text}</p>
            {s.note && <p className="quiet">{s.note}</p>}
          </div>
        )
      ))}
      {here && !p.who && (
        <div className="moves">
          {(walking || (room && !p.plan)) && <button className="glass pill back" data-glass onClick={() => { if (walking) walk(false); setRoom(null); }}>See the whole house</button>}
          {!walking && <button className="glass pill" data-glass onClick={() => walk(true, room ?? undefined)}>Walk inside</button>}
          {p.moves}
        </div>
      )}
    </div>
  );
}

/** The face of the guide, drawn like the robot. */
export function Remy() {
  return (
    <svg className="remy" viewBox="0 0 48 48" aria-hidden="true">
      <circle cx="24" cy="29" r="16" fill="#17616f" /><rect x="13.500" y="22" width="21" height="14" rx="6" fill="#0d2a33" stroke="#d9a850" strokeWidth="1.600" />
      <rect x="18.200" y="25.500" width="4" height="7" rx="2" fill="#ffe9bd" /><rect x="25.800" y="25.500" width="4" height="7" rx="2" fill="#ffe9bd" />
      <path d="M8.500 17.500C9 10 16 6 24 6s15 4 15.500 11.500c-4-2-9.500-3-15.500-3s-11.500 1-15.500 3Z" fill="#0f4350" /><path d="M8.500 17.500c4-2 9.500-3 15.500-3s11.500 1 15.500 3v2.600c-4-2-9.500-3-15.500-3s-11.500 1-15.500 3Z" fill="#e8662a" /><circle cx="24" cy="11" r="1.900" fill="#d9a850" />
    </svg>
  );
}

/** Keeps the labels of the live architecture on their things in the house. */
function pin(s: Home, labels: [string, [number, number, number]][], elements: Map<string, HTMLElement>, lines: Map<string, SVGPathElement>, f: Free, wide: number) {
  const spots = new Map<string, { x: number; y: number }>(), boxes: { x: number; y: number; w: number; h: number }[] = [];
  for (const [name, point] of labels) {
    const e = elements.get(name), at = e && s.project(point);
    if (!e || !at) continue;
    // On a small screen two labels can meet. The later one then moves just below the other.
    const w = e.offsetWidth / 2, h = e.offsetHeight / 2;
    at.x = Math.max(f.left + w + 6, Math.min(wide - f.right - w - 6, at.x));
    for (const b of boxes) if (Math.abs(at.x - b.x) < w + b.w + 6 && Math.abs(at.y - b.y) < h + b.h + 6) at.y = b.y + b.h + h + 6;
    boxes.push({ x: at.x, y: at.y, w, h });
    e.style.transform = `translate(${at.x.toFixed(1)}px, ${at.y.toFixed(1)}px) translate(-50%, -50%)`;
    spots.set(name, at);
  }
  route(spots, lines);
}

/** Puts every bubble next to its robot, but never under a panel or outside of the picture. */
function settle(s: Home, p: Props, bubbles: Map<string, HTMLElement>, canvas: HTMLElement) {
  const wide = canvas.clientWidth, f = p.free, phone = wide < 700 && !f.left, talk = canvas.parentElement!.querySelector<HTMLElement>(".talk");
  const beside = !talk || talk.offsetLeft + talk.offsetWidth <= f.left, low = beside ? canvas.clientHeight - f.bottom : talk.offsetTop - 10; // sideways on a phone, the guide stands beside the picture
  const heads: { e: HTMLElement; x: number; y: number; w: number; h: number; top: number }[] = [], from = f.left + 10, to = wide - f.right - 10, roof = phone ? 58 : 78;
  for (const say of p.guided.says) {
    const e = bubbles.get(say.key);
    if (!e) continue;
    const w = e.offsetWidth, h = e.offsetHeight, member = (say.who as { member?: string }).member, a = member ? s.member(member) : s.agent((say.who as { job: string }).job, (say.who as { side: number }).side);
    if (!a) continue;
    if (member) { // the crew moves around, so its words are above its heads
      const top = s.project([a.at[0], a.at[1] + 1.5, a.at[2]]), hidden = !top || top.x < from - 20 || top.x > to + 20;
      e.classList.add("above");
      if (hidden) e.classList.add("away");
      else heads.push({ e, w, h, top: top.x, x: Math.max(from, Math.min(to - w, top.x - w / 2)), y: Math.max(roof, Math.min(low - h - 60, top.y - h - 12)) });
      continue;
    }
    // Agents speak below their counter, so that the text on the wall stays free.
    const at = s.project([a.at[0], a.at[1] + 0.2, 0.16]);
    e.classList.toggle("away", !at);
    if (!at) continue;
    const left = f.left + 14, right = wide - f.right - 14, x = phone ? (wide - w) / 2 : Math.max(left, Math.min(right - w, at.x - w * 0.5)), y = Math.max(phone ? 8 : f.top, Math.min(low - h, at.y + 14));
    e.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
    e.style.setProperty("--tail", `${Math.max(26, Math.min(w - 26, at.x - x)).toFixed(1)}px`);
  }
  // Two of the crew at once: both move aside, as far as they still point at their speaker. If there is no room for two, only the newest stays.
  const newest = heads.at(-1), [a, b] = heads.sort((x, y) => x.top - y.top);
  let one = false;
  if (a && b && a.x + a.w + 10 > b.x && Math.abs(a.y + a.h / 2 - b.y - b.h / 2) < (a.h + b.h) / 2 + 8) {
    const need = a.x + a.w + 10 - b.x, left = Math.max(0, a.x - Math.max(from, a.top + 24 - a.w)), right = Math.max(0, Math.min(to - b.w, b.top - 24) - b.x);
    if (left + right >= need) { const go = Math.min(left, Math.max(need / 2, need - right)); a.x -= go; b.x += need - go; }
    else one = true;
  }
  for (const head of heads) {
    const { e, x, y, w, top } = head;
    e.classList.toggle("away", one && head !== newest);
    e.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
    e.style.setProperty("--tail", `${Math.max(22, Math.min(w - 22, top - x)).toFixed(1)}px`);
  }
}
export type { Say };
