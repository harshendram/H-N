import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { Decision, World as Company } from "../api";
import { MARK_TEXT, type Mark } from "../Field";
import { Stage, type View } from "./stage";
import { signsFor, type Line } from "./words";

export type Free = { left: number; top: number; right: number; bottom: number };
type Props = {
  world: Company; decisions: Decision[]; recall: string | null; marks: Mark[]; paid: Set<string>; lines: Line[]; view: View; free: Free;
  dead: boolean; attempt: number; busy: boolean; who: string | null; skip: number; hold: number;
  onPick: (person: string | null) => void; onMoving: (moving: boolean) => void; onFail: (why: "slow" | "broken") => void;
};
const TOTAL = 900_000; // bytes, only for the loading line

/** The hall. Everything in it is a picture of the data in `marks` and `paid`. The same information is in the panel as text. */
export default function World(p: Props) {
  const canvas = useRef<HTMLCanvasElement>(null), tag = useRef<HTMLDivElement>(null), bar = useRef<HTMLDivElement>(null), stage = useRef<Stage | null>(null);
  const [state, setState] = useState<"loading" | "ready">("loading");
  const [over, setOver] = useState(-1);
  const props = useRef(p);
  props.current = p;
  const shown = useRef(-1);

  useEffect(() => {
    let stop = false, bytes = 0;
    const el = canvas.current!, reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let s: Stage;
    try { s = new Stage(el, reduced); } catch (e) { console.error(e); props.current.onFail("broken"); return; }
    stage.current = s;
    s.onArrived = () => props.current.onMoving(false);
    s.onSlow = () => props.current.onFail("slow");
    s.onFrame = () => {
      const t = tag.current, at = t && shown.current >= 0 ? s.above(shown.current) : null;
      if (t && at) t.style.transform = `translate(${at.x.toFixed(1)}px, ${at.y.toFixed(1)}px)`;
    };
    const size = new ResizeObserver(() => s.size(el.clientWidth, el.clientHeight, props.current.free));
    const cargo = props.current.world.money ? "suitcases" : "freight";
    Promise.all([s.open("day", cargo, (n) => { bytes += n; bar.current?.style.setProperty("--done", String(Math.min(1, bytes / TOTAL))); }), document.fonts.load('700 40px "Archivo Variable"')])
      .then(() => { if (!stop) { size.observe(el); setState("ready"); } }, (e) => { if (!stop) { console.error(e); props.current.onFail("broken"); } });
    if (new URLSearchParams(location.search).has("fps")) (window as unknown as { stage: Stage }).stage = s;
    return () => { stop = true; size.disconnect(); s.dispose(); stage.current = null; };
  }, []);

  const ready = state === "ready", [filled, setFilled] = useState<string | null>(null), here = ready && filled === p.world.name;
  useEffect(() => {
    if (!ready || !p.decisions.length) return;
    let stop = false;
    setFilled(null);
    stage.current!.setBags(p.decisions.map((d) => ({ id: d[0], person: d[2], day: d[3] })), p.world.money ? "suitcases" : "freight", signsFor(p.world))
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
  useEffect(() => { if (here) stage.current!.workers(p.dead ? null : p.busy ? (p.attempt > 1 ? 1 : 0) : null, p.dead || (p.attempt > 1 && p.busy) ? 0 : null); }, [here, p.dead, p.busy, p.attempt]);
  useEffect(() => { if (here && p.skip) stage.current!.skip(); }, [here, p.skip]);
  useEffect(() => { if (here) { stage.current!.hall.board.show(p.lines); stage.current!.wake(); } }, [here, p.lines]);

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
  // The suitcase that explains most: a changed one first, then an unclear one
  const best = p.who ? (["direct", "knock_on", "person", "same", "waiting"] as Mark[]).map((m) => p.decisions.findIndex((d, i) => d[2] === p.who && p.marks[i] === m)).find((i) => i >= 0) ?? -1 : -1;
  useEffect(() => {
    if (!here) return;
    if (best >= 0) stage.current!.show(best);
    else stage.current!.look(p.view);
  }, [here, best, p.view]);

  const at = best >= 0 ? best : over, d = p.decisions[at];
  shown.current = at;
  useEffect(() => { if (here) stage.current!.point(d?.[2] ?? null); }, [here, d]);

  const find = (e: React.PointerEvent | React.MouseEvent) => {
    const box = canvas.current!.getBoundingClientRect();
    return { i: here ? stage.current!.pick(e.clientX - box.left, e.clientY - box.top) : -1, x: ((e.clientX - box.left) / box.width) * 2 - 1, y: ((e.clientY - box.top) / box.height) * 2 - 1 };
  };
  const move = (e: React.PointerEvent) => {
    if (e.pointerType === "touch") return;
    const { i, x, y } = find(e);
    setOver(i);
    if (here) { stage.current!.crane.tilt(x, y); stage.current!.wake(); }
  };
  const more = d ? p.decisions.filter((o) => o[2] === d[2]).length - 1 : 0, mark = d ? p.marks[at] ?? "waiting" : "waiting";
  return (
    <div className={`hall ${here ? "ready" : ""}`}>
      <canvas ref={canvas} role="img" aria-label={`A baggage hall with one ${p.world.money ? "suitcase" : "parcel"} for each of ${p.decisions.length} decisions, sorted by the result of the recall. The panel holds the same information as text.`}
        style={{ cursor: over >= 0 ? "pointer" : "default" }} onPointerMove={move} onPointerLeave={() => { setOver(-1); stage.current?.crane.tilt(0, 0); stage.current?.wake(); }}
        onClick={(e) => { const { i } = find(e); setOver(-1); p.onPick(i >= 0 ? p.decisions[i]![2] : null); }} />
      {!here && <div className="opening" ref={bar} style={{ left: f.left }}><p role="status">Opening the hall</p><i /></div>}
      <div className={`luggage ${mark}`} ref={tag} hidden={!d || !here}>
        {d && <div><b>{d[1]}</b> <time>{new Date(`${d[3]}T00:00Z`).toLocaleDateString("en-US", { day: "numeric", month: "short", timeZone: "UTC" })}</time><p>{d[5]}</p>
          {p.recall && <p className="mark">{MARK_TEXT[mark]}</p>}{more > 0 && <p className="quiet">{more === 1 ? "1 more of the same person" : `${more} more of the same person`}</p>}</div>}
      </div>
    </div>
  );
}
