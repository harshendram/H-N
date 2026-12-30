import { useCallback, useEffect, useState } from "react";
import { api, ApiError, count, money, type Group, type GroupName, type Letter, type Remedies, type World } from "./api";

const NAMES: Record<GroupName, [string, string]> = {
  direct: ["Judged on the wrong document", "Pay the difference."],
  knock_on: ["Owed only because of an earlier decision", "Their own claim never touched the wrong document. A search for it would miss them."],
  both: ["Two decisions changed", "The wrong document changed one decision, and that decision changed the next. The amount is the balance of both."],
  needs_person: ["Unclear", "The answers did not settle, so nobody is paid or told anything until a person decides."],
  no_payment: ["Received too much", "They keep it. Amends never takes money back by itself."],
};
// Where the remedy is a reopened case, not money.
const TICKETS: Partial<Record<GroupName, [string, string]>> = {
  direct: ["Must be patched sooner", "The corrected score calls for faster action. Approving reopens these cases."],
  knock_on: ["Pushed back by an earlier wrong decision", "A false emergency used up the team's one emergency change, and a real problem had to wait."],
  both: ["Affected twice", "One score was wrong, and that decision also pushed back another one."],
  no_payment: ["Rushed without need", "These could have waited. The work is done, so there is nothing to undo."],
};
const ORDER: GroupName[] = ["both", "knock_on", "direct", "needs_person", "no_payment"];

type Props = { recall: string; world: World; open: boolean; nudge?: number; onPick: (person: string) => void; onData?: (data: Remedies) => void };

export function RemedyList({ recall, world, open, nudge, onPick, onData }: Props) {
  const [data, setData] = useState<Remedies | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => api.remedies(recall).then((d) => { setData(d); onData?.(d); }, (e) => setError(e.message)), [recall, onData]);
  useEffect(() => { void load(); }, [load, nudge]);
  const waiting = data?.groups.some((g) => (g.states.approved ?? 0) > 0) ?? false;
  useEffect(() => {
    if (!waiting) return;
    const t = setInterval(load, 700);
    return () => clearInterval(t);
  }, [waiting, load]);

  const approve = async (g: Group, crash: boolean) => {
    setError(null);
    try {
      await api.approve(recall, g.group, g.seal, crash);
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
      {!open && <p className="quiet">This result is shared by all visitors, so nothing can be approved here. Start over and run your own recall to approve payments.</p>}
      {ORDER.flatMap((name) => data.groups.filter((g) => g.group === name)).map((g) => (
        <GroupCard key={g.group} recall={recall} world={world} group={g} open={open} onApprove={(crash) => approve(g, crash)} onPick={onPick} />
      ))}
      {data.bank.paid > 0 && (
        <p className="bank" role="status">
          {world.money
            ? <>The simulated bank paid {count(data.bank.paid, ...world.who)} {money(data.bank.amount)} in total. Orders sent: {data.bank.sent}. People paid twice: {data.bank.twice}.</>
            : <>The simulated ticket system reopened {count(data.bank.amount, "case")} for {count(data.bank.paid, ...world.who)}. Orders sent: {data.bank.sent}. Opened twice: {data.bank.twice}.</>}
        </p>
      )}
    </div>
  );
}

function GroupCard({ recall, world, group: g, open, onApprove, onPick }: {
  recall: string; world: World; group: Group; open: boolean; onApprove: (crash: boolean) => Promise<void>; onPick: (p: string) => void;
}) {
  const [letter, setLetter] = useState<Letter | string | null>(null);
  const [all, setAll] = useState(false);
  const [busy, setBusy] = useState(false);
  const draft = g.states.draft ?? 0, paid = g.states.paid ?? 0;
  const payable = g.group === "direct" || g.group === "knock_on" || g.group === "both";
  const [title, text] = (world.money ? undefined : TICKETS[g.group]) ?? NAMES[g.group];
  const worth = (n: number) => (world.money ? money(n) : count(n, "case"));
  const shown = all ? g.people : g.people.slice(0, 8);
  const go = async (crash: boolean) => { setBusy(true); await onApprove(crash); setBusy(false); };
  const read = async () => {
    setLetter("Writing…");
    try { setLetter(await api.letter(recall, g.group)); } catch (e) { setLetter((e as Error).message); }
  };
  return (
    <article className={`group ${g.group}`}>
      <header>
        <h3>{title}</h3>
        <p className="sum">{count(g.people.length, ...world.who)}{payable && <>, <b>{worth(g.total)}</b></>}</p>
      </header>
      <p>{text}</p>
      <ul className="people">
        {shown.map((p) => (
          <li key={p.id}><button onClick={() => onPick(p.id)}>{p.name}{payable && <span>{worth(p.amount)}</span>}</button></li>
        ))}
        {g.people.length > 8 && <li><button className="more" onClick={() => setAll(!all)}>{all ? "Show fewer" : `${g.people.length - 8} more`}</button></li>}
      </ul>
      {payable && (
        <div className="row">
          {draft > 0
            ? <>
                <button className="go" disabled={!open || busy} onClick={() => go(false)}>{world.money ? `Approve ${count(draft, "payment")}` : `Reopen for ${count(draft, ...world.who)}`}</button>
                <button disabled={!open || busy} onClick={() => go(true)}>Approve, and kill the worker while it {world.money ? "pays" : "works"}</button>
              </>
            : <p className="paid">{paid === g.people.length ? `Done for ${count(paid, ...world.who)}` : `Working… ${paid} of ${g.people.length}. If a worker has died, its orders are sent again after 8 seconds.`}</p>}
          {world.money && letter === null && <button onClick={read}>Read the letter</button>}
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
