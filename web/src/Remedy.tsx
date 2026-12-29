import { useCallback, useEffect, useState } from "react";
import { api, ApiError, count, money, type Group, type GroupName, type Letter, type Remedies } from "./api";

const NAMES: Record<GroupName, [string, string]> = {
  direct: ["Judged on the wrong document", "Pay the difference."],
  knock_on: ["Harmed only by an earlier wrong decision", "Their own claim never touched the wrong document. A search for it would miss them."],
  both: ["Harmed twice", "The wrong document spoiled one decision, and that decision spoiled the next."],
  needs_person: ["Unclear", "The answers did not settle, so nobody is paid or told anything until a person decides."],
  no_payment: ["Received too much", "They keep it. Amends never takes money back by itself."],
};
const ORDER: GroupName[] = ["both", "knock_on", "direct", "needs_person", "no_payment"];

type Props = { recall: string; open: boolean; onPick: (person: string) => void };

export function RemedyList({ recall, open, onPick }: Props) {
  const [data, setData] = useState<Remedies | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => api.remedies(recall).then(setData, (e) => setError(e.message)), [recall]);
  useEffect(() => { void load(); }, [load]);
  const waiting = data?.groups.some((g) => (g.states.approved ?? 0) > 0) ?? false;
  useEffect(() => {
    if (!waiting) return;
    const t = setInterval(load, 700);
    return () => clearInterval(t);
  }, [waiting, load]);

  const approve = async (g: Group) => {
    setError(null);
    try {
      await api.approve(recall, g.group, g.seal);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong.");
    }
    await load();
  };

  if (!data) return error ? <p className="error" role="alert">{error}</p> : <p className="quiet">Loading…</p>;
  if (!data.groups.length) {
    return <p className="empty">Nobody is owed anything. Every decision came out the same with the corrected text.</p>;
  }
  return (
    <div className="remedies">
      {error && <p className="error" role="alert">{error}</p>}
      {ORDER.flatMap((name) => data.groups.filter((g) => g.group === name)).map((g) => (
        <GroupCard key={g.group} recall={recall} group={g} open={open} onApprove={() => approve(g)} onPick={onPick} />
      ))}
      {data.bank.paid > 0 && (
        <p className="bank" role="status">
          The simulated bank paid {count(data.bank.paid, "person", "people")} {money(data.bank.cents)} in total.
          Orders sent: {data.bank.sent}. People paid twice: {data.bank.twice}.
        </p>
      )}
    </div>
  );
}

function GroupCard({ recall, group: g, open, onApprove, onPick }: {
  recall: string; group: Group; open: boolean; onApprove: () => void; onPick: (p: string) => void;
}) {
  const [letter, setLetter] = useState<Letter | string | null>(null);
  const [all, setAll] = useState(false);
  const [busy, setBusy] = useState(false);
  const draft = g.states.draft ?? 0, paid = g.states.paid ?? 0;
  const payable = g.group === "direct" || g.group === "knock_on" || g.group === "both";
  const shown = all ? g.people : g.people.slice(0, 8);
  const read = async () => {
    setLetter("Writing…");
    try { setLetter(await api.letter(recall, g.group)); } catch (e) { setLetter((e as Error).message); }
  };
  return (
    <article className={`group ${g.group}`}>
      <header>
        <h3>{NAMES[g.group][0]}</h3>
        <p className="sum">{count(g.people.length, "person", "people")}{payable && <>, <b>{money(g.total_cents)}</b></>}</p>
      </header>
      <p>{NAMES[g.group][1]}</p>
      <ul className="people">
        {shown.map((p) => (
          <li key={p.id}><button onClick={() => onPick(p.id)}>{p.name}{payable && <span>{money(p.cents)}</span>}</button></li>
        ))}
        {g.people.length > 8 && <li><button className="more" onClick={() => setAll(!all)}>{all ? "Show fewer" : `${g.people.length - 8} more`}</button></li>}
      </ul>
      {payable && (
        <div className="row">
          {draft > 0
            ? <button className="go" disabled={!open || busy} onClick={async () => { setBusy(true); await onApprove(); setBusy(false); }}>
                Approve {count(draft, "payment")}</button>
            : <p className="paid">{paid === g.people.length ? `Paid ${count(paid, "person", "people")}` : `Paying… ${paid} of ${g.people.length}`}</p>}
          {letter === null && <button onClick={read}>Read the letter</button>}
        </div>
      )}
      {typeof letter === "string" && <p className="quiet">{letter}</p>}
      {letter && typeof letter === "object" && (
        <blockquote>
          <b>{letter.example.subject}</b>
          {letter.example.body.split(/\n+/).map((p, i) => <p key={i}>{p}</p>)}
          <footer>Written by an agent for the whole group. Name, amount and claims are filled in by code.</footer>
        </blockquote>
      )}
    </article>
  );
}
