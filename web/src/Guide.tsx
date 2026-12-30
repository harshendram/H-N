import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ApiError, api, count, money, type Correction, type Decision, type Group, type Person, type Recall, type Remedies, type Trace, type World } from "./api";
import type { Mark } from "./Field";
import type { RoomName } from "./world/build";
import type { View } from "./world/home";
import type { Job } from "./world/robots";
import type { Live } from "./useRecall";
import { nameOf } from "./Trace";
import { STORY } from "./Start";
import { CREW, isCrew, type CrewName, type Team } from "./useCrew";
import { CAST } from "./world/words";

/**
 * Remy, the robot that shows visitors around. The tour is one real case, in five things to do. Whoever skips it gets help only
 * where they are. Agents speak only words that they really said: those stored in the ledger, or the answers of the recall.
 */
export type Say = { who: "guide" | { job: Job; side: -1 | 1 } | { member: CrewName }; text: ReactNode; note?: string; buttons?: { label: string; go: () => void; main?: boolean }[]; key: string };
export type Step = "hello" | "claim" | "ask" | "fix" | "one" | "weighed" | "worker" | "run" | "off";

/** One stored case with everything the agents said about it. */
type Told = { person: Person; recall: string; step: string; case_: string; corrected: Record<string, Trace> };
function useStory(world: World, choice: Correction | null, on: boolean): [told: Told | null, failed: boolean, retry: () => void] {
  const [told, setTold] = useState<Told | null>(null), [failed, setFailed] = useState(false), [tries, setTries] = useState(0), step = choice && STORY[`${world.name}/${choice.key}`]?.step;
  useEffect(() => {
    setTold(null); setFailed(false);
    if (!on || !step || !choice) return;
    let stop = false;
    (async () => {
      const [shown, all] = await Promise.all([api.showcase(), api.decisions(world.name)]), recall = shown.find((r) => r.world === world.name && r.title === choice.title), who = all.find((d) => d[0] === step);
      if (!recall || !who) throw new Error("no such case");
      const person = await api.person(recall.id, who[2]), changed = person.steps.filter((s) => s.case === who[1] && s.verdict === "changed");
      const traces = await Promise.all(changed.map((s) => api.trace(recall.id, s.id)));
      if (!stop) setTold({ person, recall: recall.id, step, case_: who[1], corrected: Object.fromEntries(traces.map((t) => [t.agent, t])) });
    })().catch(() => { if (!stop) setFailed(true); }); // without it the visitor still has the panel
    return () => { stop = true; };
  }, [world, choice, step, on, tries]);
  return [told, failed, useCallback(() => setTries((n) => n + 1), [])];
}

const dollars = (v: unknown) => (typeof v === "number" ? v.toLocaleString("en-US", { style: "currency", currency: "USD", minimumFractionDigits: v % 1 ? 2 : 0 }) : "");
/** What an agent wrote. The Reader writes only facts, so these are put into a sentence. */
export function words(output: Record<string, unknown>): string {
  const said = output.reason ?? output.note ?? output.summary;
  if (typeof said === "string") return `“${said}”`;
  const costs = ["meals", "hotel", "transport"].flatMap((k) => { const e = output[k] as { evidence?: string; amount_usd?: number } | undefined; return e?.amount_usd ? [`${k} ${dollars(e.amount_usd)} (${String(e.evidence).replaceAll("_", " ")})`] : []; });
  if (costs.length) return `Facts it noted: ${costs.join(", ")}.`;
  return Object.entries(output).filter(([, v]) => typeof v !== "object").map(([k, v]) => `${k.replaceAll("_", " ")}: ${String(v).replaceAll("_", " ")}`).join(", ") || "Nothing noted.";
}
const said = (o: Record<string, unknown>) => { const w = words(o); return w.length > 260 ? `${w.slice(0, 240).replace(/\s+\S*$/, "")}…”` : w; };

const TOUCH = globalThis.matchMedia?.("(pointer: coarse)").matches ?? false, CLICK = TOUCH ? "Tap" : "Click";
/** Short help for every place, for visitors who look around alone. */
const HELP = (w: World): Partial<Record<View | "walk", string>> => ({
  "room:original": `These agents made every decision, one after the other. ${CLICK} one of them to hear what it wrote.`,
  "room:corrected": `The same agents again, with one difference: the corrected text. ${CLICK} one of them to hear its new answer.`,
  "room:scales": "Both answers land here. If they are the same, the decision goes back to the archive. If not, it goes to your desk.",
  "room:archive": `All ${count(w.decisions, "decision")}, one capsule each, in the order of time. ${CLICK} one to read what was decided.`,
  "room:desk": w.money ? "Decisions that would have been different wait here. No money moves before you approve it." : "Decisions that would have been different wait here. No case is reopened before you approve it.",
  "room:cashier": w.money ? "Each payment order carries its own number. If it is sent twice, the bank still pays once." : "Each order carries its own number. If it is sent twice, the case is still reopened once.",
  walk: `${TOUCH ? "Tap the floor to walk" : "Use W A S D or click the floor to walk"}, and drag to look around. The glass lift joins the two floors.`,
});

type Input = {
  on: boolean; team: Team | null; world: World; choice: Correction | null; decisions: Decision[]; live: Live; recall: Recall | null; shown: boolean; remedies: Remedies | null; waiting: number; moving: boolean; view: View; room: RoomName | null; walking: boolean; narrow: boolean;
  start: (crash: boolean) => Promise<void>; stamp: (crash: boolean) => Promise<void>; own: () => void; see: (map: boolean) => void;
};
export type Guided = { step: Step; tour: boolean; done: number; says: Say[]; view: View | null; held: number; becomes: string | null; marks: Mark[] | null; veiled: boolean; wall: [before: string, after: string] | null | "wait"; again: () => void; leave: () => void; onRobot: (job: Job | null, side: -1 | 0 | 1, kind: string) => void; onBoard: () => boolean };

export function useGuide(q: Input): Guided {
  const { world: w, live, recall: r, team } = q, crewed = Boolean(team), [asked, setAsked] = useState<CrewName | null>(null);
  const [step, setStep] = useState<Step>("hello"), [talk, setTalk] = useState<{ job: Job; side: -1 | 1 } | null>(null), [help, setHelp] = useState(true), [busy, setBusy] = useState(false), [broke, setBroke] = useState(false), [oops, setOops] = useState<string | null>(null);
  const [told, noCase, retry] = useStory(w, q.choice, q.on), cast = CAST[w.name] ?? CAST.airline!;
  const at = useMemo(() => q.decisions.findIndex((d) => d[0] === told?.step), [q.decisions, told]);
  useEffect(() => { setStep("hello"); setTalk(null); }, [w.name]);
  // Whoever starts a recall gets told what happens, also after having looked around alone.
  useEffect(() => { if (r) setStep((s) => (s === "off" && r.purpose !== "visitor" ? s : "run")); else if (crewed) setStep("run"); else setStep((s) => (s === "run" ? "off" : s)); }, [r?.id, crewed]); // eslint-disable-line
  useEffect(() => { setHelp(true); setTalk(null); setAsked(null); }, [q.room, q.walking, step]);
  useEffect(() => setBroke(false), [r?.id]);
  // One capsule goes through the house alone. When it has arrived, Remy says what came out.
  const went = useRef(false);
  useEffect(() => {
    if (step !== "one") { went.current = false; return; }
    if (q.moving) went.current = true;
    const t = setTimeout(() => setStep("weighed"), !q.moving && went.current ? 300 : 16000);
    return () => clearTimeout(t);
  }, [step, q.moving]);

  const outputOf = useCallback((job: Job, side: -1 | 1): { text: string; note: string } | null => {
    const agent = cast[job]?.[0], s = told?.person.steps.find((x) => x.case === told.case_ && x.agent === agent);
    if (!s || !told) return null;
    const about = `${nameOf(s.agent)} about ${told.person.name}, case ${told.case_}.`;
    if (side < 0) return { text: said(s.output), note: `${about} Written then, stored since.` };
    const t = told.corrected[s.agent], best = t?.corrected && [...t.corrected.answers].sort((a, b) => t.corrected!.answers.filter((x) => x.label === b.label).length - t.corrected!.answers.filter((x) => x.label === a.label).length)[0];
    if (!best) return { text: s.agent === "reader" ? "It read nothing that was wrong, so nobody has to ask it again." : said(s.output), note: about };
    const n = t.corrected!.answers.filter((x) => x.label === best.label).length;
    return { text: said(best.output), note: `${about} ${n} of ${t.corrected!.answers.length} new answers agree.` };
  }, [told, cast]);

  const says: Say[] = [];
  const guide = (key: string, text: ReactNode, ...buttons: NonNullable<Say["buttons"]>) => says.push({ who: "guide", key, text, buttons });
  const off = { label: "Look around alone", go: () => setStep("off") }, bank = q.remedies?.bank;
  const act = (f: () => Promise<void>) => async () => { if (busy) return; setBusy(true); setOops(null); try { await f(); } catch (e) { setOops(e instanceof ApiError ? e.message : "Something went wrong. Please try again."); setBroke(false); } finally { setBusy(false); } };
  let view: View | null = null, held = -1, becomes: string | null = null;
  const story = q.choice && STORY[`${w.name}/${q.choice.key}`], tour = step !== "off" && step !== "run" && Boolean(story);
  if (q.on && !r && tour && step === "hello") { view = "whole"; guide(step, story!.hello, { label: "Yes, show me", go: () => setStep("claim"), main: true }, off); }
  if (q.on && !r && tour && step !== "hello" && (!told || at < 0)) { if (noCase) guide("nocase", <>I cannot fetch the case right now. Please try again, or look around alone.</>, { label: "Try again", go: retry, main: true }, off); else guide("wait", <>One moment, I am fetching the case.</>, off); }
  if (q.on && !r && tour && told && at >= 0) {
    const d = q.decisions[at]!, tally = told.corrected[Object.keys(told.corrected).at(-1)!]?.corrected, best = tally && told.person.steps.find((s) => s.id === told.step)?.evidence.corrected?.slice().sort((a, b) => b.n - a.n)[0];
    if (step === "claim") { view = "room:archive"; held = at; guide(step, <>Every capsule is one decision. This one is about {told.person.name}: <b>{d[5]}</b>. Let us ask the agents.</>, { label: "Ask the agents", go: () => { setStep("ask"); }, main: true }, off); }
    if (step === "ask") { view = "room:original"; guide(step, <>They all relied on the text on the wall. One part of it is wrong. <b>{CLICK} the red words</b> to correct them.</>, { label: "Correct the text", go: () => setStep("fix"), main: true }); }
    if (step === "fix") { view = "room:corrected"; guide(step, <>In this second room, the same agents get the corrected text. Everything else stays the same. Now we ask them again about {told.person.name}.</>, { label: "Ask them again", go: () => setStep("one"), main: true }); }
    if (step === "one") { view = "sorting"; guide(step, <>The original answer comes from the left, the new one from the right. Watch the scales.</>); }
    if (step === "weighed") { view = "room:desk"; held = at; becomes = best?.label ?? null; guide(step, <>Different. {best && <>{best.n} of {told.person.steps.find((s) => s.id === told.step)!.evidence.corrected!.reduce((a, b) => a + b.n, 0)} new answers say <b>{best.label}</b>. </>}So this decision goes to your desk. Now all {w.decisions}?</>, { label: `Check all ${w.decisions}`, go: () => setStep("worker"), main: true }); }
    if (step === "worker") { view = "cabin"; guide(step, <>One of these two programs does the work on our server. If you like, we really stop it halfway.</>, { label: busy ? "Starting…" : "Start, and stop worker 1 halfway", go: act(() => q.start(true)), main: true }, { label: "Just start", go: act(() => q.start(false)) }); }
  }
  if (q.on && team?.run && step === "run" && (!r || (q.shown && !team.done))) {
    const last = team.lines.at(-1), end = team.run.status, back = { label: "Report something else", go: q.own, main: true };
    if (team.dead) guide("crew/dead", <>The worker of the crew is gone. Another one takes over, reads the log and goes on where the first one stopped.</>);
    else if (r) guide("crew/after", w.money ? <>The recall is finished. Now the other four go to work at the same time: one doubts the result, one explains what is unclear, and two argue about the letter.</> : <>The recall is finished. Now others of the crew check it: one doubts the result, and one explains what is unclear.</>);
    else if (team.done && end === "declined") guide("crew/no", <>Nothing was wrong here, and the crew says why. An agent that can say no is worth more than one that always finds something.</>, back);
    else if (team.done) guide("crew/failed", <>This time the crew had to stop. The panel says why, and nothing was changed.</>, back);
    else if (last?.key === "hand/engine") guide("crew/hand", <>The proof holds. Now the recall engine checks everybody who was decided with this text.</>);
    else if (last?.data.ok === false) guide("crew/refused", <>Code has just refused something. An agent's word is never enough here: it needs an exact edit, a real quote and a test.</>);
    else if (!last && end === "queued") guide("crew/queue", <>Your report is in the queue. The next free place of a worker takes it.</>);
    else guide("crew/look", <>The Investigator looks for the cause. It can search, read and test. It cannot pay, approve or change anything.</>);
  }
  else if (q.on && r && step === "run") {
    const s = r.stats;
    if (r.status === "failed") { /* the panel says why */ }
    else if (live.dead) { view = "cabin"; guide("dead", <>Worker {live.attempt} is gone. We really stopped it. Worker 2 takes over as soon as the claim on the job runs out.</>); }
    else if (live.done && !q.shown && r.status === "review") guide("sorting", <>Same answer: back to the archive. Different answer: down to your desk. If the answers did not settle, a person has to decide.</>);
    else if (!q.shown && live.attempt > 1) guide("second", <>Worker 2 has taken over. It starts again from the stored answers.</>);
    else if (!q.shown) guide(r.people ? `own${Math.sign(live.asked)}` : "run", r.purpose === "visitor" && r.people ? (live.asked ? <>Now the agents really think. Blue eyes mean that the model is answering. Each capsule leaves when its answers are in.</> : <>Your correction is with the worker. It asks only what has not been asked before.</>) : <>The answers to these questions were stored when we first ran this recall, so you see it faster than it ran.</>);
    else if (bank && q.waiting > 0) guide(broke ? "broke" : "paying", broke ? <>{w.money ? "The bank paid" : "Cases were reopened"}, but the worker stopped before it could write that down. After 8 seconds the same orders are sent again. {w.money ? "Will anybody be paid twice?" : "Will any case be opened twice?"}</> : <>The orders are on their way. Each one carries its own number.</>);
    else if (bank && bank.paid > 0 && broke && bank.sent > bank.paid) guide("twice", <>{bank.sent} orders were sent for {count(bank.paid, "person", "people")}. <b>{w.money ? "Paid twice" : "Opened twice"}: {bank.twice}.</b> The number on each order makes sending it again harmless. Now report a mistake yourself, then five more agents go to work.</>, { label: "Report a mistake", go: q.own, main: true }, { label: "How is it built?", go: () => q.see(true) });
    else if (bank && bank.paid > 0) guide("paid", w.money ? <>{count(bank.paid, "person", "people")} paid, nobody twice. Now report a mistake yourself. Then five more agents go to work.</> : <>{count(bank.amount, "case")} reopened, none twice. Now report a mistake yourself. Then five more agents go to work.</>, { label: "Report a mistake", go: q.own, main: true }, { label: "How is it built?", go: () => q.see(true) });
    else if (s.owed && r.purpose !== "visitor" && team) guide("shared", <>{count(s.people_owed!, "person is", "people are")} owed <b>{w.money ? money(s.owed) : count(s.owed, "reopened case")}</b>. You saw a recorded run, so there is nothing to stamp. Send the crew yourself, then it is yours to decide.</>, { label: "Send the crew", go: q.own, main: true });
    else if (s.owed && r.purpose === "visitor") guide("stamp", w.money ? <>{count(s.people_owed!, "person is", "people are")} owed <b>{money(s.owed)}</b>. Money moves only with your stamp.</> : <>{count(s.owed, "case")} should be reopened. That happens only with your stamp.</>, { label: busy ? "Stamping…" : "Stamp it", go: act(() => q.stamp(false)), main: true }, { label: "Stamp it, and stop the worker", go: act(async () => { setBroke(true); await q.stamp(true); }) });
    else if (!s.owed) guide("none", <>No decision was found to be different. {s.needs_person ? <>{count(s.needs_person, "person has", "people have")} an unclear case, so somebody has to look at it.</> : <>That is a result too.</>}</>, { label: "Report a mistake", go: q.own, main: true });
  }
  if (q.on && step === "off" && help) {
    const text = HELP(w)[q.walking && !q.room ? "walk" : q.room ? `room:${q.room}` as const : "whole"];
    if (text) guide(`help/${q.room}/${q.walking}`, text, { label: "Got it", go: () => setHelp(false) });
    else if (!r && !live.lost && story && !q.room) guide("offer", <>Choose a mistake {q.narrow ? "below" : "on the left"}, or {CLICK.toLowerCase()} a room to look into it. I can also show you the case of {story.name}.</>, { label: "Show me the case", go: () => setStep("claim"), main: true }, { label: "Later", go: () => setHelp(false) });
  }
  // The crew says what it writes into its log, and nothing else. Whoever is clicked introduces itself.
  if (q.on && asked) says.push({ who: { member: asked }, key: `hello/${asked}`, text: CREW[asked].hello, note: CREW[asked].name });
  else if (q.on && team && !team.done && !team.dead && (!r || q.shown)) {
    const now = new Map<CrewName, Say>();
    for (const l of team.lines.slice(-3)) if (isCrew(l.agent) && l.say) now.set(l.agent, { who: { member: l.agent }, key: l.agent, text: l.say.length > 170 ? `${l.say.slice(0, 160).replace(/\s+\S*$/, "")}…` : l.say, note: CREW[l.agent].name });
    const all = [...now.values()];
    says.push(...(q.narrow ? all.slice(-1) : all.slice(-2)));
  }
  // In the tour the Cause Analyst speaks first, because it names the text that was wrong.
  const speaker = talk ?? (tour && step === "ask" ? { job: (cast.analyst ? "analyst" : "adjudicator") as Job, side: -1 as const } : null), line = speaker && q.on ? outputOf(speaker.job, speaker.side) : null;
  if (speaker && line) says.push({ who: speaker, key: `${speaker.job}${speaker.side}`, ...line });

  const marks = useMemo<Mark[] | null>(() => (!r && at >= 0 && (step === "one" || step === "weighed" || step === "worker") ? q.decisions.map((_, i) => (i === at ? "direct" : "waiting")) : null), [r, at, step, q.decisions]);
  // If a recall corrects many documents, the wall shows the one that this case was decided with.
  const own = tour && !r && q.choice && q.choice.edits > 1 ? Object.values(told?.corrected ?? {}).find((t) => t.corrected && t.reads.some((x) => x.changed && x.kind === "source")) : null;
  const wall: Guided["wall"] = own ? [own.original.user, own.corrected!.user] : own === undefined ? "wait" : null;
  const refused = says.find((x) => x.key === "worker" || x.key === "stamp");
  if (oops && refused) refused.text = oops;

  return {
    wall, step, tour: tour && !r, done: r ? 6 : ["hello", "claim", "ask", "fix", "one", "weighed", "worker"].indexOf(step), says, view, held, becomes, marks, veiled: tour && !r && (step === "hello" || step === "claim" || step === "ask"),
    again: () => setStep("hello"), leave: () => setStep("off"),
    onRobot: (job, side, kind) => { if (kind === "guide") { setHelp(true); return; } if (isCrew(kind)) { setAsked((a) => (a === kind ? null : kind)); return; } if (step === "worker" && kind === "engineer") { void act(() => q.start(true))(); return; } if (job && side) setTalk((t) => (t?.job === job && t.side === side ? null : { job, side })); },
    onBoard: () => { if (step !== "ask") return false; setStep("fix"); return true; },
  };
}
export const payable = (g: Group) => (g.group === "direct" || g.group === "knock_on" || g.group === "both") && (g.states.draft ?? 0) > 0;
