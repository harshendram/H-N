import { Fragment, useEffect, useRef, useState } from "react";
import { api, count, type CrewLine, type Question } from "./api";
import { Diff } from "./Diff";
import { CREW, isCrew, type CrewName, type Team } from "./useCrew";

const ICONS: Record<string, string> = {
  investigator: "M10.500 4.500a6 6 0 1 0 0 12 6 6 0 0 0 0-12ZM15 15l5 5",
  challenger: "M6 21V4M6 4.500c4-2 7 2 12 0v9c-5 2-8-2-12 0",
  examiner: "M9 8.800a3.200 3.200 0 1 1 4.600 3c-1.100.600-1.600 1.200-1.600 2.500M12 18.300v.200",
  correspondent: "M3.500 6h17v12h-17zM4 6.500l8 6.500 8-6.500",
  proofreader: "M4.500 12.500l5 5L20 7",
  code: "M12 3l7.500 2.800V12c0 4.600-3.200 7.600-7.500 9-4.300-1.400-7.500-4.400-7.500-9V5.800L12 3Z",
  engine: "M12 4v16M7 20h10M4 8h16M4 8l-2 5.500h5L5 8M19 8l-2 5.500h5L20 8",
};
export function Face({ who }: { who: string }) {
  return <svg className={`face ${isCrew(who) ? "" : who}`} viewBox="0 0 24 24" aria-hidden="true"><path d={ICONS[who] ?? ICONS.code} /></svg>;
}
const nameOf = (a: string) => (isCrew(a) ? CREW[a].name : a === "engine" ? "Recall engine" : "Code check");

/** Who belongs to the crew, and who is at work. */
export function Roster({ team }: { team?: Team }) {
  const busy = new Set(team && !team.done ? (team.recall && team.lines.some((l) => l.key === "engine/result") ? team.lines.slice(-4).map((l) => l.agent) : team.lines.some((l) => l.agent === "engine") ? [] : ["investigator"]) : []);
  const did = new Set(team?.lines.map((l) => l.agent));
  return (
    <ul className="roster">
      {(Object.keys(CREW) as CrewName[]).map((c) => <li key={c} className={busy.has(c) ? "on" : did.has(c) ? "did" : ""}><Face who={c} /><b>{CREW[c].name}</b><span>{CREW[c].job}</span></li>)}
    </ul>
  );
}

const TOOL: Record<string, string> = { search_documents: "Search", read_document: "Read", open_case: "Open a file", find_cases: "Find cases", try_edit: "Test an edit", propose: "Propose", decline: "Decline" };

/** One line of the log. The same words several times in a row become one line, and `more` holds the others. */
function Line({ line: l, more: again, crew, last }: { line: CrewLine; more: CrewLine[]; crew: string; last: boolean }) {
  const [open, setOpen] = useState(false), [asked, setAsked] = useState<Question | string | null>(null);
  const d = l.data, refused = d.ok === false || (l.agent === "correspondent" && l.say.startsWith("Code refused")) || l.say.startsWith("Sent back"), edit = d.tool === "try_edit" || d.tool === "propose" ? (d.args as { find: string; replace: string }) : null;
  const more = Boolean(d.output || d.text);
  const read = () => { setAsked("Loading…"); api.question(crew, l.key).then(setAsked, (e) => setAsked(e.message)); };
  return (
    <li className={`${l.kind} ${refused ? "refused" : ""} ${last ? "last" : ""} ${d.tool ? "used" : ""}`}>
      <Face who={l.kind === "worker_died" ? "code" : l.agent} />
      <div>
        <p className="who"><span>{nameOf(l.agent)}</span>{d.tool && l.agent !== "code" && <i>{TOOL[d.tool]}{again.length > 0 && ` × ${again.length + 1}`}</i>}{refused && l.agent === "code" && <i>Refused by code</i>}{more && <button className="more" aria-expanded={open} aria-label={`Details: ${l.say.slice(0, 80)}`} onClick={() => setOpen(!open)}>{open ? "Less" : "Details"}</button>}</p>
        <p>{l.say}</p>
        {edit && d.ok && <Diff before={edit.find} after={edit.replace} near={60} />}
        {open && (
          <div className="inside">
            {d.model && <p className="quiet">{d.model}, {((d.ms ?? 0) / 1000).toFixed(1)} s, {(d.tokens?.[0] ?? 0).toLocaleString("en-US")} tokens read and {(d.tokens?.[1] ?? 0).toLocaleString("en-US")} written, ${(d.usd ?? 0).toFixed(4)}</p>}
            {d.output && <pre>{l.agent === "correspondent" && d.output.body ? `${d.output.subject}\n\n${d.output.body}` : JSON.stringify(d.output, null, 1)}</pre>}
            {[l, ...again].map((x) => <Fragment key={x.key}>{x.data.args && <pre>{JSON.stringify(x.data.args, null, 1)}</pre>}{x.data.text && <pre>{x.data.text}</pre>}</Fragment>)}
            {d.model && !asked && <button className="more" onClick={read}>Show the exact question</button>}
            {typeof asked === "string" ? <p className="quiet">{asked}</p> : asked && <pre>{asked.system}{"\n\n"}{asked.user}</pre>}
          </div>
        )}
      </div>
    </li>
  );
}

/** Everything the crew does, line by line, as it is written to its log. */
export function CrewLog({ team, follow }: { team: Team; follow: boolean }) {
  const end = useRef<HTMLOListElement>(null), n = team.lines.length;
  useEffect(() => {
    if (!follow || !n) return;
    const box = end.current?.closest(".sheet");
    if (box && box.scrollHeight - box.scrollTop - box.clientHeight < 420) box.scrollTo({ top: box.scrollHeight, behavior: "smooth" });
  }, [n, follow]);
  const rows: CrewLine[][] = [];
  for (const l of team.lines) { const r = rows.at(-1); if (l.kind === "tool" && r?.[0]!.say === l.say && r[0]!.agent === l.agent) r.push(l); else rows.push([l]); }
  return <ol className="crewlog" ref={end} aria-live="polite">{rows.map(([l, ...more], i) => <Line key={l!.key} line={l!} more={more} crew={team.run!.id} last={i === rows.length - 1 && !team.done} />)}</ol>;
}

/** The one line that is happening now. */
export function CrewNow({ team }: { team: Team }) {
  const l = [...team.lines].reverse().find((x) => isCrew(x.agent) || x.kind === "worker_died");
  return l ? <p className="crewnow" key={l.key}><Face who={l.kind === "worker_died" ? "code" : l.agent} /><span>{l.say}</span></p> : null;
}

/** What the last four agents added to the result: a doubt that was tested, an explanation, and a letter. */
export function CrewFindings({ team }: { team: Team }) {
  const of = (key: string) => team.lines.find((l) => l.key === key), replay = of("challenge/replay"), calm = of("challenge/1") ?? of("challenge/none"), clear = of("examine/none"), silent = of("letter/none");
  const cases = team.lines.filter((l) => l.key.startsWith("examine/") && l.data.output), back = team.lines.filter((l) => l.say.startsWith("Sent back"));
  const groups = [...new Set(team.lines.filter((l) => /^letter\/[^/]+\/draft/.test(l.key)).map((l) => l.key.split("/")[1]!))];
  const letter = groups.map((g) => ({ g, drafts: team.lines.filter((l) => l.key.startsWith(`letter/${g}/draft/`)), back: back.filter((l) => l.key.startsWith(`letter/${g}/`)) })).sort((a, b) => b.back.length - a.back.length)[0];
  const final = letter?.drafts.at(-1)?.data.output;
  return (
    <section className="findings">
      <h3>What the crew adds</h3>
      <ul>
        {(replay || calm) && <li><Face who="challenger" /><p>{replay ? <>The Challenger doubted {count((replay.data as { picked?: unknown[] }).picked?.length ?? 0, "result")} that had stayed the same. {replay.say}</> : <>The Challenger: “{calm!.say}”</>}</p></li>}
        {cases.length > 0 && <li><Face who="examiner" /><div>
          <p>The Examiner explained why {count(cases.length, "case is", "cases are")} unclear.</p>
          <details><summary>Read {cases.length === 1 ? "the explanation" : "the explanations"}</summary>{cases.map((l) => <p key={l.key}>{l.say}</p>)}</details>
        </div></li>}
        {clear && <li><Face who="examiner" /><p>{clear.say}</p></li>}
        {silent && <li><Face who="correspondent" /><p>{silent.say}</p></li>}
        {final?.body && <li><Face who="correspondent" /><div>
          <p>{letter!.back.length ? `The Proofreader sent the letter back ${letter!.back.length === 1 ? "once" : `${letter!.back.length} times`}. ${letter!.back.at(-1)!.say.replace("Sent back: ", "“")}”` : "The Proofreader accepted the first draft of the letter."}</p>
          <details><summary>Read the letter</summary><article className="paper"><b>{final.subject}</b><p>{final.body.split(/(\{\w+\})/).map((t, i) => (/^\{/.test(t) ? <mark key={i}>{t.slice(1, -1)}</mark> : t))}</p><p className="quiet">Code fills in the marked blanks. An agent never writes a name or an amount.</p></article></details>
        </div></li>}
      </ul>
    </section>
  );
}

/** What it took: read from the log, not estimated. */
export function CrewCost({ team }: { team: Team }) {
  const l = team.lines, asked = l.filter((x) => x.data.model), usd = asked.reduce((a, x) => a + (x.data.usd ?? 0), 0), tools = l.filter((x) => x.data.tool).length, no = l.filter((x) => x.data.ok === false).length;
  const seconds = l.length ? Math.max(1, Math.round((Date.parse(l.at(-1)!.at) - Date.parse(l[0]!.at) + (l[0]!.data.ms ?? 0)) / 1000)) : 0, models = [...new Set(asked.map((x) => x.data.model))];
  return <p className="quiet">{count(asked.length, "question")} to {models.join(" and ") || "no model"}, {count(tools, "tool call")}, {no ? `${no} refused by code` : "none refused by code"}, {seconds} seconds, ${usd.toFixed(2)}. Nothing in this log was written by hand.</p>;
}
