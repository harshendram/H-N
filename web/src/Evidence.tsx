import { useState } from "react";
import { count, money } from "./api";
import data from "./results.json";

type Method = {
  key: string; name: string; found: number; missed: number; to_person: number; wrong: number; needless: number;
  money_wrong?: number; people_paid_wrong?: number; people_held?: number;
};
type Result = {
  key: string; title: string; money: boolean; people: number; decisions: number; set_aside: number; changed: number;
  knock_on: number; truth_answers: number; methods: Method[];
};
type Oracle = Record<string, { reached: number; should_change: number; found: number; to_person: number; missed: number; wrongly_changed: number; amount_right: number }>;
type Totals = {
  decisions: number; changed: number; unclear: number; same: number; later: number; later_changed: number; people_owed: number; owed: number;
  audit: { checked: number; missed: number; challenger_picked: number; challenger_missed: number };
};
type CrewTest = { key: string; title: string; faults: number; corrected: number; wrong_edit: number; others: number; left_alone: number; refused: number; seconds: number; usd: number; misses: { report: string; why: string }[] };
const { titles, corrections, oracle, recalls, crew } = data as unknown as {
  titles: Record<string, string>; corrections: Result[]; oracle: Oracle | null; recalls: Record<string, Totals> | null; crew: CrewTest[];
};

const BARS = [["found", "found"], ["to_person", "sent to a person"], ["missed", "missed"], ["wrong", "wrongly changed"]] as const;

export function Evidence() {
  const [at, setAt] = useState(0);
  const c = corrections[at];
  return (
    <>
      <section className="lead">
        <h1>Does it find the right people?</h1>
        <p>We replayed a random group of decisions many times in both worlds to learn what truly changed. Then we compared Amends with simpler ways to do the job.</p>
      </section>
      {c ? (
        <section className="board">
          <div className="switch wrap" role="tablist" aria-label="Correction">
            {corrections.map((x, i) => <button key={x.key} role="tab" aria-selected={i === at} onClick={() => setAt(i)}>{x.title}</button>)}
          </div>
          <p>
            {c.key === "all" ? "" : `${count(c.people, c.money ? "person" : "team", c.money ? "people" : "teams")}, `}{count(c.decisions, "decision")}. <b>{c.changed} truly changed</b>
            {c.knock_on > 0 && `, ${c.knock_on} of them only because of an earlier decision`}. {c.set_aside > 0 && `${c.set_aside} had no single right answer and ${c.set_aside === 1 ? "is" : "are"} left out.`}
          </p>
          <ul className="legend">{BARS.map(([k, t]) => <li key={k}><i className={`key ${k}`} />{t}</li>)}</ul>
          <p className="quiet">Right of the line: decisions that truly changed. Left of it: decisions that had not.</p>
          <Chart c={c} />
          <details><summary>The same numbers as a table</summary><Numbers c={c} /></details>
          <p className="quiet">Truth: {c.truth_answers} fresh answers per decision in each world, which no method had seen. The decision rules were fixed in the first commit, before any benchmark ran.</p>
        </section>
      ) : <p className="empty">The benchmark is still running.</p>}
      {oracle && (
        <section className="results">
          <h2>A second check, without any model</h2>
          <p>We also coded the airline's expense policy by hand and compared every reached claim with it.</p>
          <Table head={["Correction", "Should change", "Found", "Right amount", "Sent to a person", "Missed", "Wrongly changed"]}
            rows={Object.entries(oracle).map(([k, o]) => [titles[`airline-${k}`] ?? k, o.should_change, o.found, o.amount_right, o.to_person, o.missed, o.wrongly_changed])} />
        </section>
      )}
      {recalls && <Full recalls={recalls} />}
      {crew.length > 0 && <Crew tests={crew} />}
    </>
  );
}

function Crew({ tests }: { tests: CrewTest[] }) {
  const last = tests.at(-1)!;
  return (
    <section className="results">
      <h2>Can the crew find the mistake on its own?</h2>
      <p>We wrote 48 complaints and fixed the right answers before the model saw them. In half of them a document is wrong. In the other half nothing may be changed: the refusal was right, a fact is missing, or the text tries to give orders. The first set found a weakness, so we changed the Investigator's instructions (one of its five misses was a mistake in our own answer key). Only the second set, which nobody tuned for, says how good it is.</p>
      <Table head={["Test", "Faults corrected", "Left alone when nothing was wrong", "Wrong edits proposed", "Attempts refused by code", "Model time, median", "Cost each"]}
        rows={tests.map((t) => [t.title, `${t.corrected} of ${t.faults}`, `${t.left_alone} of ${t.others}`, t.wrong_edit, t.refused, `${t.seconds} s`, `$${t.usd.toFixed(2)}`])} />
      {last.misses.length > 0 && <details><summary>What went wrong in the last test ({last.misses.length})</summary><dl className="breaks">{last.misses.map((m) => <div key={m.report}><dt>{m.report}</dt><dd>The crew declined: {m.why}</dd></div>)}</dl></details>}
    </section>
  );
}

function Full({ recalls }: { recalls: Record<string, Totals> }) {
  const outage = recalls["airline-outage"];
  return (
    <section className="results">
      <h2>The five full recalls</h2>
      <Table head={["Correction", "Checked", "Changed", "Unclear", "Owed", "Missed in a random check", "Missed among the opponent's picks"]}
        rows={Object.entries(recalls).map(([k, r]) => [
          titles[k] ?? k, r.decisions, r.changed, r.unclear,
          r.people_owed === 0 ? "nothing" : k.startsWith("airline") ? `${money(r.owed)} to ${r.people_owed} people` : `${count(r.owed, "case")} for ${count(r.people_owed, "team")}`,
          `${r.audit.missed} of ${r.audit.checked}`, `${r.audit.challenger_missed} of ${r.audit.challenger_picked}`,
        ])} />
      {outage && <>
        <h2>What we expected and did not find</h2>
        <p>We thought that wrong decisions would often harm the same person's next claim. Amends follows such effects, but in the outage recall only {outage.later_changed} of {outage.later} later claims changed. We report this as it is and did not change the airline's policy to get a better number.</p>
      </>}
    </section>
  );
}

/** One row per method. To the right of the line: decisions that truly changed. To the left: decisions that had not. */
function Chart({ c }: { c: Result }) {
  const left = Math.max(1, ...c.methods.map((m) => m.wrong + m.needless)), right = Math.max(1, c.changed);
  const share = (n: number) => `${(100 * n) / (left + right)}%`;
  return (
    <div className={`chart ${c.money ? "priced" : ""}`}>
      {c.money && <div className="bar head"><span className="name wide" /><span className="wide" /><span className="cost">Paid too much or too little</span></div>}
      {c.methods.map((m) => (
        <div key={m.key} className={`bar ${m.key === "amends" ? "ours" : ""}`}>
          <span className="name">{m.name}</span>
          <div className="track" role="img" aria-label={`${BARS.map(([k, t]) => `${m[k]} ${t}`).join(", ")}, ${m.needless} sent to a person without need`}>
            <span className="side" style={{ width: share(left) }}>
              {m.needless > 0 && <><em>{m.needless}</em><i className="to_person" style={{ width: `${(100 * m.needless) / left}%` }} title={`${m.needless} sent to a person without need`} /></>}
              {m.wrong > 0 && <><em>{m.wrong}</em><i className="wrong" style={{ width: `${(100 * m.wrong) / left}%` }} title={`${m.wrong} wrongly changed`} /></>}
            </span>
            <span className="side right" style={{ width: share(right) }}>
              {(["found", "to_person", "missed"] as const).map((k) => m[k] > 0 && (
                <i key={k} className={k} style={{ width: `${(100 * m[k]) / right}%` }} title={`${m[k]} ${k === "to_person" ? "sent to a person" : k}`}><em>{m[k]}</em></i>
              ))}
            </span>
          </div>
          {c.money && <span className="cost">{m.money_wrong === undefined ? "gives no amounts" : money(m.money_wrong)}</span>}
        </div>
      ))}
    </div>
  );
}

function Numbers({ c }: { c: Result }) {
  return (
    <Table head={["Method", ...BARS.map(([, t]) => t[0]!.toUpperCase() + t.slice(1)), "Sent to a person without need", ...(c.money ? ["Paid too much or too little", "People whose payment waits"] : [])]}
      rows={c.methods.map((m) => [
        m.name, ...BARS.map(([k]) => m[k]), m.needless,
        ...(c.money ? [m.money_wrong === undefined ? "gives no amounts" : money(m.money_wrong), m.people_held ?? "–"] : []),
      ])} />
  );
}

function Table({ head, rows }: { head: string[]; rows: (string | number)[][] }) {
  return (
    <div className="scroll"><table>
      <thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
      <tbody>{rows.map((r) => <tr key={String(r[0])}>{r.map((v, i) => <td key={i}>{v}</td>)}</tr>)}</tbody>
    </table></div>
  );
}
