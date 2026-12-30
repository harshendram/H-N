import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, type CrewLine, type CrewRun } from "./api";
import type { Place } from "./world/robots";

export const CREW = {
  investigator: { name: "Investigator", job: "finds the wrong sentence", hello: "I look for the cause. I can search, open files and test an edit on one person. Code checks every proof that I give." },
  challenger: { name: "Challenger", job: "doubts the result", hello: "If a recall says that nothing changed for somebody, I doubt it. My picks are replayed in full, not believed." },
  examiner: { name: "Examiner", job: "explains unclear cases", hello: "I explain to you why a case did not settle. I may not say how to decide it." },
  correspondent: { name: "Correspondent", job: "writes the letter", hello: "I write one letter for everybody in a group. Names and amounts are filled in by code." },
  proofreader: { name: "Proofreader", job: "sends it back", hello: "I send a letter back until it says only what the facts support. After three drafts, a person has to write it." },
} as const;
export type CrewName = keyof typeof CREW;
export const isCrew = (a: string): a is CrewName => a in CREW;

/** Where in the house each piece of work is done. */
const ROOM: Record<string, Place> = { search_documents: "wall", read_document: "wall", open_case: "shelf", find_cases: "shelf", try_edit: "scales", propose: "desk", decline: "garden" };
export function placesOf(lines: CrewLine[], done: boolean): Record<CrewName, Place> {
  const at: Record<CrewName, Place> = { investigator: "garden", challenger: "garden", examiner: "garden", correspondent: "garden", proofreader: "garden" };
  if (done) return at;
  for (const l of lines) {
    if (l.key.startsWith("investigate/")) at.investigator = ROOM[l.data.tool ?? l.data.output?.actions?.[0]?.tool ?? ""] ?? at.investigator;
    else if (l.agent === "engine") at.investigator = "garden";
    if (l.key.startsWith("challenge/")) at.challenger = "scales";
    if (l.key.startsWith("examine/")) at.examiner = "desk";
    if (l.key.startsWith("letter/")) at.correspondent = at.proofreader = "table";
  }
  return at;
}

export type Team = {
  run: CrewRun | null; lines: CrewLine[]; dead: boolean;
  recall: string | null; // the recall that the crew has started, once that has been told
  done: boolean; // everything that happened has been shown
  error: string | null; lost: boolean; rush: () => void;
};
const FINAL = ["ready", "declined", "failed"];
/** How long a line stays alone, so that it can be read. */
const pause = (l: CrewLine) => Math.min(3400, 550 + l.say.length * 19);

/** Follows one crew and plays its log at a pace that a person can read. What came after the recall waits until `open`. */
export function useCrew(id: string | null, open: boolean): Team {
  const [run, setRun] = useState<CrewRun | null>(null), [lines, setLines] = useState<CrewLine[]>([]), [error, setError] = useState<string | null>(null), [lost, setLost] = useState(false), [left, setLeft] = useState(0);
  const queue = useRef<CrewLine[]>([]), free = useRef(open), hurry = useRef(false);
  free.current = open;
  useEffect(() => {
    setRun(null); setLines([]); setError(null); setLost(false); setLeft(0);
    queue.current = [];
    hurry.current = matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!id) return;
    let stop = false, after = 0, load = 0, show = 0;
    const poll = async () => {
      let wait = 700;
      try {
        const c = await api.crew(id, after);
        if (stop) return;
        after = c.log.at(-1)?.seq ?? after;
        queue.current.push(...c.log.map((l) => ({ ...l, say: l.say.replace(/\b1 cases that were\b/, "1 case that was") })));
        setRun({ ...c, log: [] });
        setLeft(queue.current.length);
        setError(null);
        if (FINAL.includes(c.status) && c.log.length < 200) return;
      } catch (e) {
        if (stop) return;
        setError(e instanceof ApiError ? e.message : "Something went wrong.");
        if (e instanceof ApiError && e.status === 404) { setLost(true); return; } // no such crew
        wait = 3000;
      }
      load = window.setTimeout(poll, wait);
    };
    const play = () => {
      const q = queue.current, waits = (l?: CrewLine) => !l || (!free.current && l.key === "engine/result");
      let wait = 120;
      if (!waits(q[0])) {
        const n = hurry.current ? Math.max(1, q.findIndex((l) => l.key === "engine/result") > 0 && !free.current ? q.findIndex((l) => l.key === "engine/result") : q.length) : 1, next = q.splice(0, n);
        setLines((l) => [...l, ...next]);
        setLeft(q.length);
        // Tools that ran at the same time are shown at the same time, more or less.
        wait = next.at(-1)!.kind === "tool" && q[0]?.kind === "tool" ? 420 : pause(next.at(-1)!);
      }
      show = window.setTimeout(play, wait);
    };
    void poll();
    show = window.setTimeout(play, 300);
    return () => { stop = true; clearTimeout(load); clearTimeout(show); };
  }, [id]);
  const rush = useCallback(() => { hurry.current = true; }, []);
  const r = run?.id === id ? run : null, dead = lines.at(-1)?.kind === "worker_died";
  return {
    run: r, lines, dead, error, lost, rush, recall: r && lines.some((l) => l.key === "hand/engine") ? r.recall_id : null,
    done: Boolean(r && FINAL.includes(r.status) && left === 0 && lines.length > 0) || r?.status === "failed",
  };
}
