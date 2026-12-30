import { count, money, type Correction, type Recall, type Remedies, type World } from "../api";
import { split } from "../Diff";
import type { Mark } from "../Field";
import type { BoardName, Face, Piece, RoomName } from "./build";
import type { Job } from "./robots";

/** Everything that is written in the house. */

/** Which robot does the work of which agent. The patch desk has only two agents. */
export const CAST: Record<string, Record<Job, [agent: string, name: string] | null>> = {
  airline: { reader: ["reader", "Reader"], analyst: ["cause", "Cause Analyst"], adjudicator: ["adjudicator", "Adjudicator"], keeper: ["memory", "Memory Keeper"] },
  patchdesk: { reader: ["analyst", "Analyst"], analyst: null, adjudicator: ["triage", "Triage"], keeper: null },
};

export const roomNames = (w: World): Record<RoomName, string> => ({
  original: "With the original text", scales: "Same answer?", corrected: "With the corrected text",
  archive: `Archive: ${count(w.decisions, "decision")}`, desk: "Your desk", cashier: w.money ? "Cashier" : "Work orders",
});

const near = (text: string, n: number, end: "head" | "tail") => {
  if (text.length <= n) return text;
  return end === "head" ? `…${text.slice(-n).replace(/^\S*\s+/, "")}` : `${text.slice(0, n).replace(/\s+\S*$/, "")}…`;
};
/** The sentence around an edit, short enough to be read from a distance. */
export function sentence(before: string, after: string, corrected: boolean): Piece[] {
  const a = before.split("\n"), b = after.split("\n"), i = a.length === b.length ? a.findIndex((l, k) => l !== b[k]) : -1;
  const [head, gone, added, tail] = i >= 0 ? split(a[i]!, b[i]!) : split(before, after), word = near(corrected ? added : gone, 120, "tail");
  const room = Math.max(24, 118 - word.length), short = tail.trim().length < 6;
  return [[near(head, short ? room : Math.round(room * 0.6), "head")], [word || "(nothing)", corrected ? 2 : 1], [near(tail, Math.round(room * 0.4), "tail")]];
}

const num = (n: number) => n.toLocaleString("en-US");
const BLUE = "#1f5fbf", GREEN = "#0f6a43";
export type Now = { world: World; choice: Correction | null; recall: Recall | null; counts: Record<Mark, number>; dead: boolean; attempt: number; shown: boolean; remedies: Remedies | null };

export function faces({ world: w, choice, recall: r, counts, dead, attempt, shown, remedies }: Now): Record<BoardName, Face> {
  const from = r ? [r.source.before, r.source.after] : choice ? [choice.find, choice.replace] : null;
  const checked = counts.same + counts.direct + counts.knock_on + counts.person, differ = counts.direct + counts.knock_on, s = r?.stats, bank = remedies?.bank;
  const scales: Face = r?.status === "failed" ? { title: "Same answer?", text: [["This recall failed."]] }
    : dead ? { title: `Worker ${attempt} stopped`, text: [["Worker 2 takes over when the claim on the job runs out."]] }
    : r ? { numbers: [{ n: num(checked), text: "checked" }, { n: num(differ), text: "different", color: BLUE }] }
    : { title: "On the scales", text: [["What was decided, and what would have been decided."]] };
  const desk: Face = shown && s?.owed ? { numbers: [{ n: num(s.people_owed!), text: s.people_owed === 1 ? `${w.who[0]} affected` : `${w.who[1]} affected` }, w.money ? { n: money(s.owed), text: "owed", color: BLUE } : { n: num(s.owed), text: s.owed === 1 ? "case to reopen" : "cases to reopen", color: BLUE }, { n: num(counts.person), text: "unclear" }] }
    : shown ? { text: [["Nothing to put right."]] }
    : r ? { numbers: [{ n: num(differ), text: "would be different", color: BLUE }, { n: num(counts.person), text: "unclear" }] }
    : { text: [[w.money ? "Nothing is paid before you approve it." : "Nothing is reopened without you.", 3]] };
  const cashier: Face = bank && bank.paid > 0
    ? { numbers: [{ n: w.money ? money(bank.amount) : num(bank.amount), text: w.money ? `paid to ${count(bank.paid, "person", "people")}` : bank.amount === 1 ? "case reopened" : "cases reopened", color: GREEN }, { n: num(bank.twice), text: w.money ? "paid twice" : "opened twice" }] }
    : { text: [[w.money ? "Every payment is made once." : "Every case is reopened once.", 3]] };
  return {
    original: from ? { title: "The agents read", text: sentence(from[0]!, from[1]!, false) } : { title: "The agents read", text: [["The rule as it was. Choose it in the panel."]] },
    corrected: from ? { title: "This is correct", text: sentence(from[0]!, from[1]!, true) } : { title: "This is correct", text: [["You write this one."]] },
    scales, desk, cashier,
  };
}
