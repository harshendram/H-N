import { useEffect, useRef, useState } from "react";
import { api, ApiError, type Recall, type RecallEvent, type Verdict, type Via } from "./api";

export type Live = {
  recall: Recall | null;
  settled: Map<string, { verdict: Verdict; via: Via }>;
  wave: number;
  asked: number;
  reused: number;
  log: string[];
  events: number; // shown so far
  worker: string | null; // its name: the machine, a dash, and one of its places
  attempt: number; // the first worker, or the one that took over
  dead: boolean; // the worker has stopped, and no other one has noticed yet
  done: boolean; // everything that happened has been shown
  error: string | null;
  lost: boolean; // no such recall
};

const EMPTY: Live = { recall: null, settled: new Map(), wave: 0, asked: 0, reused: 0, log: [], events: 0, worker: null, attempt: 1, dead: false, done: false, error: null, lost: false };
const PACE = 420; // ms between two shown moments: stored answers settle faster than anyone can follow. A long story is told in larger steps

function apply(live: Live, e: RecallEvent): Live {
  switch (e.kind) {
    case "started":
      return e.attempt === 1
        ? { ...live, worker: e.worker, log: [...live.log, "Worker 1 started."] }
        : { ...live, worker: e.worker, attempt: e.attempt, dead: false, settled: new Map(), wave: 0, log: [...live.log, `Worker ${e.attempt} took over and started again from the stored answers.`] };
    case "worker_died":
      return { ...live, dead: true, log: [...live.log, `Worker ${live.attempt} stopped without cleaning up. Its claim on the job runs out in a few seconds.`] };
    case "settled": {
      const settled = new Map(live.settled);
      for (const [step, verdict, via] of e.settled) settled.set(step, { verdict, via });
      return { ...live, settled, wave: e.wave, asked: e.asked, reused: e.reused };
    }
    default:
      return { ...live, done: true };
  }
}

/** Follows one recall and plays its events at a pace that a person can see. */
export function useRecall(id: string | null): Live {
  const [live, setLive] = useState<Live>(EMPTY);
  const queue = useRef<RecallEvent[]>([]);
  useEffect(() => {
    setLive(EMPTY);
    queue.current = [];
    if (!id) return;
    let stop = false, after = 0, timer = 0;
    const poll = async () => {
      let wait = 700;
      try {
        const r = await api.recall(id, after);
        if (stop) return;
        after = r.events.at(-1)?.seq ?? after;
        queue.current.push(...r.events);
        setLive((l) => ({ ...l, recall: r, error: null }));
        if (r.status === "review" || r.status === "failed") {
          if (r.events.length < 500) return; // nothing more will come
          wait = 0;
        }
      } catch (e) {
        if (stop) return;
        const lost = e instanceof ApiError && e.status === 404;
        setLive((l) => ({ ...l, lost, error: e instanceof ApiError ? e.message : "Something went wrong." }));
        if (lost) return;
        wait = 3000;
      }
      timer = window.setTimeout(poll, wait);
    };
    poll();
    const quick = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const play = window.setInterval(() => {
      const next = queue.current.splice(0, quick ? queue.current.length : Math.ceil(queue.current.length / 16));
      if (next.length) setLive((l) => ({ ...next.reduce(apply, l), events: l.events + next.length }));
    }, PACE);
    return () => { stop = true; clearTimeout(timer); clearInterval(play); };
  }, [id]);
  return live;
}
