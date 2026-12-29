import { money, type Correction, type Recall, type Remedies, type World } from "../api";
import { split } from "../Diff";
import type { Mark } from "../Field";
import P from "./plan.json";
import type { Words } from "./paint";

/** Texts inside the hall. The board has 4 lines of 30 letters. */
export type Line = string | [text: string, tone: number][];
export const PLAIN = 0, WRONG = 1, RIGHT = 2, IMPORTANT = 3;
const { cols, rows } = P.board;

export const signsFor = (w: World): Words => ({
  corrected: "CORRECTED TEXT", original: "ORIGINAL TEXT", owed: "RECALLED", person: "A PERSON DECIDES", out: w.money ? "PAID" : "REOPENED", hall: w.money ? "B7" : "K2",
});

/** Breaks a text with marked parts into lines, only between words. */
export function wrap(parts: [string, number][], lines: number): [string, number][][] {
  const words = parts.flatMap(([t, tone]) => t.replace(/[’‘]/g, "'").replace(/[“”]/g, '"').replace(/[–—]/g, "-").replace(/…/g, "...").split(/\s+/).filter(Boolean).map((w) => [w, tone] as [string, number]));
  const out: [string, number][][] = [[]];
  let used = 0;
  for (const [word, tone] of words) {
    const w = word.slice(0, cols);
    if (used && used + 1 + w.length > cols) {
      if (out.length === lines) return out;
      out.push([]);
      used = 0;
    }
    if (used) out.at(-1)!.push([" ", tone]);
    out.at(-1)!.push([w, tone]);
    used += w.length + (used ? 1 : 0);
  }
  return out;
}

/** The sentence around an edit, short enough for the board. */
export function sentence(before: string, after: string, corrected: boolean): Line[] {
  const a = before.split("\n"), b = after.split("\n"), i = a.length === b.length ? a.findIndex((l, k) => l !== b[k]) : -1;
  const [head, gone, added, tail] = i >= 0 ? split(a[i]!, b[i]!) : split(before, after);
  const word = corrected ? added : gone, room = Math.max(12, (rows - 1) * cols - word.length - 14);
  const near = head.slice(-Math.min(head.length, Math.round(room * (tail.trim().length > 6 ? 0.6 : 0.95)))), start = near.length < head.length ? near.replace(/^\S*\s+/, "") : near;
  return [corrected ? "CORRECTED" : "THE AGENTS READ", ...wrap([[start, PLAIN], [word || "(nothing)", corrected ? RIGHT : WRONG], [tail, PLAIN]], rows - 1)];
}

const row = (label: string, value: string | number, tone = PLAIN): Line => [[label.padEnd(cols - String(value).length).slice(0, cols - String(value).length), PLAIN], [String(value), tone]];

type Now = { world: World; choice: Correction | null; recall: Recall | null; counts: Record<Mark, number>; dead: boolean; attempt: number; shown: boolean; remedies: Remedies | null; reveal: boolean };

export function board({ world, choice, recall: r, counts, dead, attempt, shown, remedies, reveal }: Now): Line[] {
  if (!r) return choice ? sentence(choice.find, choice.replace, false) : [world.title.toUpperCase(), "", row("DECISIONS BY AI AGENTS", world.decisions), row(world.who[1].toUpperCase(), world.people)];
  if (r.status === "failed") return ["THIS RECALL FAILED"];
  if (dead) return [[["WORKER 1 STOPPED", WRONG]], "WORKER 2 WAITS UNTIL ITS CLAIM", "ON THE JOB RUNS OUT"];
  const checked = counts.same + counts.direct + counts.knock_on + counts.person;
  if (!reveal || (!checked && r.status !== "review")) return sentence(r.source.before, r.source.after, reveal);
  if (!shown) return [row(attempt > 1 ? "WORKER 2: CHECKED" : "DECISIONS CHECKED", checked), row("WOULD BE DIFFERENT", counts.direct + counts.knock_on, IMPORTANT), row("UNCLEAR", counts.person), row("THE SAME", counts.same)];
  const bank = remedies?.bank;
  if (bank && bank.paid > 0) {
    const sum = world.money ? money(bank.amount) : String(bank.amount);
    return [row(world.money ? "PAID" : "CASES REOPENED", sum, RIGHT), row(world.who[1].toUpperCase(), bank.paid), row("ORDERS SENT", bank.sent), row(world.money ? "PAID TWICE" : "OPENED TWICE", bank.twice)];
  }
  const s = r.stats;
  if (s.owed) return [row(world.money ? "PEOPLE OWED MONEY" : world.who[1].toUpperCase(), s.people_owed!), row(world.money ? "IN TOTAL" : "CASES TO REOPEN", world.money ? money(s.owed) : s.owed, IMPORTANT), row("UNCLEAR", counts.person), "WAITING FOR APPROVAL"];
  return [row("DECISIONS CHECKED", checked), row("WOULD BE DIFFERENT", counts.direct + counts.knock_on), "", "NOTHING TO PUT RIGHT"];
}
