import { useState } from "react";
import { count, money } from "./api";
import data from "./results.json";

type Method = { key: string; name: string; found: number; missed: number; to_person: number; wrong: number; money_wrong?: number; people_paid_wrong?: number };
type Result = {
  key: string; title: string; money: boolean; people: number; decisions: number; set_aside: number; changed: number;
  knock_on: number; truth_answers: number; methods: Method[];
};
type Oracle = Record<string, { reached: number; should_change: number; found: number; to_person: number; missed: number; wrongly_changed: number; amount_right: number }>;
const { corrections, oracle } = data as unknown as { corrections: Result[]; oracle: Oracle | null };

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
            {count(c.people, c.money ? "person" : "team", c.money ? "people" : "teams")}, {count(c.decisions, "decision")}. <b>{c.changed} truly changed</b>
            {c.knock_on > 0 && `, ${c.knock_on} of them only because of an earlier decision`}. {c.set_aside > 0 && `${c.set_aside} had no single right answer and are left out.`}
          </p>
          <ul className="legend">{BARS.map(([k, t]) => <li key={k}><i className={`key ${k}`} />{t}</li>)}</ul>
          <Chart c={c} />
          <details><summary>The same numbers as a table</summary><Numbers c={c} /></details>
          <p className="quiet">Truth: {c.truth_answers} fresh answers per decision in each world, which no method had seen. The decision rules were fixed in the first commit, before any benchmark ran.</p>
        </section>
      ) : <p className="empty">The benchmark is still running.</p>}
      {oracle && (
        <section className="results">
          <h2>A second check, without any model</h2>
          <p>We also coded the airline's expense policy by hand and compared every reached claim with it.</p>
          <div className="scroll"><table>
            <thead><tr><th>Correction</th><th>Should change</th><th>Found</th><th>Right amount</th><th>Sent to a person</th><th>Missed</th><th>Wrongly changed</th></tr></thead>
            <tbody>{Object.entries(oracle).map(([k, o]) => (
              <tr key={k}><td>{corrections.find((x) => x.key === `airline-${k}`)?.title ?? k}</td><td>{o.should_change}</td><td>{o.found}</td><td>{o.amount_right}</td><td>{o.to_person}</td><td>{o.missed}</td><td>{o.wrongly_changed}</td></tr>
            ))}</tbody>
          </table></div>
        </section>
      )}
    </>
  );
}

/** One row per method. To the right of the line: decisions that truly changed. To the left: people disturbed for nothing. */
function Chart({ c }: { c: Result }) {
  const left = Math.max(1, ...c.methods.map((m) => m.wrong)), right = Math.max(1, c.changed);
  const share = (n: number) => `${(100 * n) / (left + right)}%`;
  return (
    <div className="chart">
      {c.methods.map((m) => (
        <div key={m.key} className={`bar ${m.key === "amends" ? "ours" : ""}`}>
          <span className="name">{m.name}</span>
          <div className="track" role="img" aria-label={BARS.map(([k, t]) => `${m[k]} ${t}`).join(", ")}>
            <span className="side" style={{ width: share(left) }}>
              {m.wrong > 0 && <><em>{m.wrong}</em><i className="wrong" style={{ width: `${(100 * m.wrong) / left}%` }} title={`${m.wrong} wrongly changed`} /></>}
            </span>
            <span className="side right" style={{ width: share(right) }}>
              {(["found", "to_person", "missed"] as const).map((k) => m[k] > 0 && (
                <i key={k} className={k} style={{ width: `${(100 * m[k]) / right}%` }} title={`${m[k]} ${k === "to_person" ? "sent to a person" : k}`}><em>{m[k]}</em></i>
              ))}
            </span>
          </div>
        </div>
      ))}
    </div>
  );
}

function Numbers({ c }: { c: Result }) {
  return (
    <div className="scroll"><table>
      <thead><tr><th>Method</th>{BARS.map(([k, t]) => <th key={k}>{t[0]!.toUpperCase() + t.slice(1)}</th>)}{c.money && <th>Money paid wrongly</th>}</tr></thead>
      <tbody>{c.methods.map((m) => (
        <tr key={m.key}><td>{m.name}</td>{BARS.map(([k]) => <td key={k}>{m[k]}</td>)}{c.money && <td>{m.money_wrong === undefined ? "gives no amounts" : money(m.money_wrong)}</td>}</tr>
      ))}</tbody>
    </table></div>
  );
}
