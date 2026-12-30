import { useEffect, useRef, useState } from "react";
import { api, count, type Answer, type Person, type PersonStep, type Trace as Data, type World } from "./api";
import { split } from "./Diff";

export const JOBS: Record<string, [name: string, did: string]> = {
  reader: ["Reader", "took the facts from the message"], cause: ["Cause Analyst", "judged who was responsible"], adjudicator: ["Adjudicator", "decided the claim"],
  memory: ["Memory Keeper", "wrote a note for the next claim"], triage: ["Triage", "decided what to do"], analyst: ["Analyst", "read the advisory"], planner: ["Planner", "kept the patch window"],
};
export const nameOf = (agent: string) => JOBS[agent]?.[0] ?? agent;
export const toneOf = (s: Pick<PersonStep, "verdict" | "via">) => (s.verdict === "changed" ? s.via! : s.verdict === "unstable" || s.verdict === "cannot_replay" ? "person" : s.verdict ? "same" : "waiting");
const SHORT: Record<string, string> = {
  changed: "Changed", unaffected: "Same result", same_input: "Read nothing that changed", carried: "Rewritten", unstable: "Unclear", cannot_replay: "Cannot be replayed",
};
const day = (iso: string) => new Date(iso).toLocaleDateString("en-US", { day: "numeric", month: "short", timeZone: "UTC" });
const usd = (v: number) => (v === 0 ? "$0" : v < 0.0095 ? `${(v * 100).toFixed(3)} cents` : `$${v.toFixed(3)}`);

/** Every step of one person: what it read, the exact question in both worlds, all answers, and how the verdict was reached. */
export function Trace({ recall, world, person, start, onClose }: { recall: string; world: World; person: Person; start: string; onClose: () => void }) {
  const [at, setAt] = useState(start), [data, setData] = useState<Data | null>(null), [error, setError] = useState<string | null>(null);
  const box = useRef<HTMLDialogElement>(null);
  useEffect(() => { box.current?.showModal(); }, []);
  useEffect(() => {
    let stop = false;
    setError(null);
    api.trace(recall, at).then((d) => { if (!stop) setData(d); }, (e) => { if (!stop) setError(e.message); });
    return () => { stop = true; };
  }, [recall, at]);
  const cases = [...new Set(person.steps.map((s) => s.case))];
  return (
    <dialog ref={box} className="trace" onClose={(e) => { e.stopPropagation(); onClose(); }} onClick={(e) => e.target === box.current && box.current?.close()} aria-label={`Trace of ${person.name}`}>
      <header>
        <h2>Trace of {person.name}</h2>
        <button className="close" onClick={() => box.current?.close()} aria-label="Close the trace">×</button>
      </header>
      <nav className="steps" aria-label="Steps">
        {cases.map((c) => {
          const steps = person.steps.filter((s) => s.case === c);
          return (
            <section key={c}>
              <h3>{world.money ? "Claim" : "Case"} {c} <time>{day(steps[0]!.at)}</time></h3>
              <ol>{steps.map((s) => {
                const from = s.reads.filter((r) => r.kind === "step" && !r.ref.startsWith(`${c}/`));
                return (
                  <li key={s.id}>
                    {from.map((r) => <p key={r.ref} className="link">reads the {nameOf(r.ref.split("/")[1]!)}'s note from {r.ref.split("/")[0]}</p>)}
                    <button className={toneOf(s)} aria-current={s.id === at ? "step" : undefined} ref={s.id === start ? show : undefined} onClick={() => setAt(s.id)}>
                      <b>{nameOf(s.agent)}</b><span>{s.verdict ? SHORT[s.verdict] : "Not reached"}</span>
                    </button>
                  </li>
                );
              })}</ol>
            </section>
          );
        })}
      </nav>
      <div className="detail" aria-live="polite">
        {error ? <p className="error" role="alert">{error}</p> : !data ? <p className="quiet">Rebuilding the question from the ledger…</p> : <Step key={data.id} t={data} />}
      </div>
    </dialog>
  );
}

/** On a phone the steps are one long row, so the chosen one has to be moved into the picture. */
const show = (e: HTMLElement | null) => e?.scrollIntoView({ block: "nearest", inline: "center" });

function Step({ t }: { t: Data }) {
  const [side, setSide] = useState<"both" | "original" | "corrected">(t.corrected ? "both" : "original");
  const used = [...t.original.answers, ...(t.corrected?.answers ?? [])], tokens = used.reduce((n, a) => n + (a.tokens ? a.tokens[0] + a.tokens[1] : 0), 0), cost = used.reduce((n, a) => n + (a.usd ?? 0), 0), fresh = used.filter((a) => a.fresh).length;
  return (
    <>
      <h3 className="who">{nameOf(t.agent)} <span>{JOBS[t.agent]?.[1]}</span></h3>
      <p className="how">{verdictText(t)}</p>
      <section>
        <h4>What it read</h4>
        <ul className="reads">{t.reads.map((r, i) => (
          <li key={i} className={r.changed ? "changed" : ""}>
            <span>{r.kind === "source" ? r.title : `The ${nameOf(r.ref.split("/")[1]!)}'s result for ${r.ref.split("/")[0]}`}</span>
            {r.changed && <b>{r.kind === "source" ? "corrected" : "changed earlier in this recall"}</b>}
          </li>
        ))}</ul>
      </section>
      <section>
        <div className="heading">
          <h4>The question</h4>
          {t.corrected && <div className="pick" role="radiogroup" aria-label="Which question">
            {([["both", "What differs"], ["original", "Original"], ["corrected", "Corrected"]] as const).map(([k, name]) => <button key={k} role="radio" aria-checked={side === k} onClick={() => setSide(k)}>{name}</button>)}
          </div>}
        </div>
        <pre tabIndex={0}>{side === "both" && t.corrected ? <Both a={t.original.user} b={t.corrected.user} /> : side === "corrected" && t.corrected ? t.corrected.user : t.original.user}</pre>
        <details><summary>The agent's standing instructions</summary><pre tabIndex={0}>{t.system}</pre></details>
      </section>
      <section>
        <h4>The answers</h4>
        <div className="sides">
          <Side title="Original text" first={t.original.recorded} answers={t.original.answers} />
          {t.corrected && <Side title="Corrected text" answers={t.corrected.answers} base={t.original.recorded.label} />}
        </div>
        {used.length > 0 && <p className="quiet">Together {count(used.length, "answer")}, {tokens.toLocaleString("en-US")} tokens, {usd(cost)}. {fresh ? `${fresh === used.length ? "All" : fresh} asked during this recall${fresh < used.length ? ", the rest came from storage" : ""}.` : "All came from storage, so they cost nothing this time."}</p>}
      </section>
      <p className={`proof ${t.matches ? "" : "error"}`}>
        {t.matches ? "This question was just rebuilt from the ledger and matches the stored one, letter for letter." : "The rebuilt question does not match the stored one, so this step cannot be replayed."}
        <code title="Fingerprint of the original question">{t.original.hash.slice(0, 16)}</code>
      </p>
      <p className="quiet">{t.model}, reasoning effort {t.effort}. The agent ran on {new Date(t.at).toLocaleString("en-US", { dateStyle: "long", timeStyle: "short", timeZone: "UTC" })} UTC.</p>
    </>
  );
}

/** The parts of two questions that differ, line by line, with a little of what stands around them. */
function Both({ a, b }: { a: string; b: string }) {
  const x = a.split("\n"), y = b.split("\n");
  let i = 0, j = 0;
  while (i < x.length && i < y.length && x[i] === y[i]) i++;
  while (j < x.length - i && j < y.length - i && x[x.length - 1 - j] === y[y.length - 1 - j]) j++;
  const [head, gone, added, tail] = split(x.slice(i, x.length - j).join("\n"), y.slice(i, y.length - j).join("\n"));
  const above = x.slice(Math.max(0, i - 3), i).join("\n"), below = x.slice(x.length - j, x.length - j + 3).join("\n");
  return <>{i > 3 && <span className="cut">{count(i - 3, "equal line")} above{"\n"}</span>}{above && `${above}\n`}{head}{gone && <del>{gone}</del>}{gone && added && " "}{added && <ins>{added}</ins>}{tail}{below && `\n${below}`}{j > 3 && <span className="cut">{"\n"}{count(j - 3, "equal line")} below</span>}</>;
}

function Side({ title, first, answers, base }: { title: string; first?: Answer; answers: Answer[]; base?: string }) {
  const all = first ? [first, ...answers] : answers, longest = Math.max(1, ...answers.map((a) => a.ms ?? 0)), was = base ?? first?.label;
  return (
    <div>
      <h5>{title}</h5>
      {all.length === 0 && <p className="quiet">No answer was needed.</p>}
      <ol>{all.map((a, i) => (
        <li key={i} className={a.label === was ? "same" : "other"}>
          <details>
            <summary>
              <span className="label">{short(a)}</span>
              <span className="from">{first && i === 0 ? "what happened" : a.fresh ? "asked now" : "stored"}</span>
              {a.ms !== null && <span className="ms"><i style={{ width: `${Math.max(3, (70 * a.ms) / longest)}%` }} />{(a.ms / 1000).toFixed(1)} s</span>}
            </summary>
            <pre tabIndex={0}>{JSON.stringify(a.output, null, 2)}</pre>
            {a.tokens && <p className="quiet">{a.tokens[0].toLocaleString("en-US")} tokens in, {a.tokens[1].toLocaleString("en-US")} out, {usd(a.usd ?? 0)}</p>}
          </details>
        </li>
      ))}</ol>
    </div>
  );
}
/** Free text and long facts are shortened here; the full answer opens with a click. */
const short = (a: Answer) => (a.label.length > 90 ? `${a.label.slice(0, 88).replace(/\s+\S*$/, "")}…` : a.label);

/** How the verdict was reached, in words. */
function verdictText(t: Data): string {
  const n = t.corrected?.answers.length ?? 0, m = t.original.answers.length + 1;
  const luck = t.p == null ? "" : t.p < 0.001 ? "less than 1 in 1,000" : `${(t.p * 100).toFixed(1)}%`;
  switch (t.verdict) {
    case null: return "The wrong text never reached this step, so the recall left it alone.";
    case "same_input": return "The correction reached the case, but this step would read exactly the same as before. Nothing had to be asked.";
    case "unaffected": return n <= 2 && t.p == null ? `Asked ${count(n, "time")} with the corrected text. The answers matched what really happened, so the check stopped there.` : `Asked ${n} times with the corrected text and ${m} times with the original. The two groups do not differ more than chance allows.`;
    case "changed": return `Asked ${n} times with the corrected text and ${m} times with the original. A gap this large by luck: ${luck || "very unlikely"}. So the decision would have been different${t.via === "knock_on" ? ", only because an earlier decision changed" : ""}.`;
    case "carried": return t.why ? `This is a free note. ${t.why[0]!.toUpperCase()}${t.why.slice(1)}, so it was not written again.` : "This is a free note. Two notes are never equal, so it was written again, and the next decision that reads it is tested.";
    case "unstable": return `Asked ${n} times with the corrected text and ${m} times with the original. The answers do not settle on one result, so a person decides.`;
    default: return `This step cannot be replayed${t.why ? `: ${t.why}` : ""}. A person decides.`;
  }
}
