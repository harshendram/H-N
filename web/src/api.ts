export type Decision = [step: string, case_: string, person: string, day: string, cents: number, label: string];
export type Correction = { key: string; title: string; story: string; edits: number; find: string; replace: string };
export type World = {
  name: string; title: string; money: boolean; who: [one: string, many: string]; decisions: number; people: number; steps: number; corrections: Correction[];
};
export type Source = { id: string; version: number; kind: string; title: string; body: string; readers: number };
export type Verdict = "same_input" | "unaffected" | "changed" | "carried" | "unstable" | "cannot_replay";
export type Via = "direct" | "knock_on";
export type RecallEvent =
  | { seq: number; kind: "started"; worker: string; attempt: number }
  | { seq: number; kind: "settled"; wave: number; settled: [string, Verdict, Via][]; asked: number; reused: number }
  | { seq: number; kind: "worker_died"; worker: string }
  | { seq: number; kind: "finished" }
  | { seq: number; kind: "failed"; why: string };
export type Stats = {
  reached_decisions: number; reached_people: number; verdicts: Partial<Record<Verdict, number>>; knock_on: number;
  people_owed: number; owed: number; needs_person: number; asked: number; reused: number; seconds: number;
  fdr: number; waves: number; audit?: Audit;
};
export type Audit = {
  pile: number; checked: number; missed: { step: string }[]; upper_share: number; upper_people: number;
  rebuilt: { steps: number; exact: number };
  challenger?: { shown: number; picked: { step: string; reason: string }[]; missed: { step: string }[] };
};
export type Recall = {
  id: string; world: string; title: string; status: "queued" | "running" | "review" | "failed"; stats: Partial<Stats>;
  error: string | null; attempts: number; ahead: number; asked: number; purpose: string; people: number | null;
  source: { id: string; title: string; before: string; after: string; edits: number }; events: RecallEvent[];
};
export type GroupName = "direct" | "knock_on" | "both" | "no_payment" | "needs_person";
export type Group = {
  group: GroupName; total: number; seal: string; states: Record<string, number>;
  people: { id: string; name: string; amount: number; state: string; cases: string[] }[];
};
export type Remedies = { groups: Group[]; bank: { paid: number; amount: number; sent: number; twice: number } };
export type Tally = { label: string; n: number; same: boolean };
export type PersonStep = {
  id: string; case: string; agent: string; at: string; output: Record<string, unknown>; label: string | null;
  new_label: string | null; new_passed_on: unknown; verdict: Verdict | null; via: Via | null; wave: number | null;
  evidence: { p?: number | null; why?: string | null; clear?: boolean | null; corrected?: Tally[]; control?: Tally[] };
  reads: { kind: "source" | "step"; ref: string; slot: string; version: number | null; title: string }[];
};
export type Person = {
  id: string; name: string; steps: PersonStep[]; texts: Record<string, string>;
  remedy: { amount: number; grp: GroupName; state: string } | null;
};
export type Answer = { output: Record<string, unknown>; label: string; ms: number | null; tokens: [number, number] | null; usd: number | null; fresh: boolean };
export type Trace = {
  id: string; agent: string; at: string; model: string; effort: string; system: string; matches: boolean; verdict: Verdict | null; via: Via | null; wave: number | null;
  p: number | null; why: string | null; clear: boolean | null; passed_on: { old: unknown; new: unknown };
  reads: { kind: "source" | "step"; ref: string; slot: string; version: number | null; title: string; changed: boolean }[];
  original: { hash: string; user: string; recorded: Answer; answers: Answer[] }; corrected: { hash: string; user: string; answers: Answer[] } | null;
};
/** What every part of the system is doing now. */
export type System = {
  queued: number; running: number; finished: number; workers: number; busy: number; steps: number; answers: number; last_minute: number; calls_today: number;
  crews?: number; adaption?: boolean; per_minute: number | null; unpaid: number; paid: number; twice: number;
};
export type Letter = { example: { subject: string; body: string } };
/** One line in the log of a recall crew: a thought, a tool that was used, or something handed over. */
export type CrewLine = {
  seq: number; key: string; agent: string; kind: "think" | "tool" | "hand" | "note" | "worker_died"; say: string; worker: string | null; at: string;
  data: {
    output?: Record<string, unknown> & { actions?: { tool: string }[]; subject?: string; body?: string }; model?: string; tokens?: [number, number]; ms?: number; usd?: number;
    tool?: string; args?: Record<string, unknown>; ok?: boolean; text?: string; shown?: Record<string, unknown>; stored?: boolean;
  };
};
export type CrewRun = {
  id: string; world: string; purpose: string; report: string; status: "queued" | "working" | "waiting" | "ready" | "declined" | "failed";
  recall_id: string | null; error: string | null; attempts: number; at: string; log: CrewLine[];
};
export type KeptRun = { id: string; world: string; report: string; status: "ready" | "declined"; recall_id: string | null; at: string; seconds: number };
export type Question = { model: string; effort: string; system: string; user: string };

// Empty when the API serves this page itself. On Amplify, the page and the API have different addresses.
export const API = `${import.meta.env.VITE_API}/api`;

export class ApiError extends Error {
  constructor(message: string, readonly status = 0) { super(message); }
}

async function call<T>(path: string, body?: unknown): Promise<T> {
  let reply: Response;
  try {
    reply = await fetch(`${API}${path}`, body === undefined ? undefined : {
      method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
    });
  } catch {
    throw new ApiError("The server cannot be reached. Please check your connection.");
  }
  if (!reply.ok) {
    const detail = (await reply.json().catch(() => null))?.detail;
    throw new ApiError(typeof detail === "string" ? detail : "Something went wrong. Please try again.", reply.status);
  }
  return reply.json();
}

export const api = {
  worlds: () => call<World[]>("/worlds"),
  decisions: (w: string) => call<Decision[]>(`/worlds/${w}/decisions`),
  sources: (w: string) => call<Source[]>(`/worlds/${w}/sources`),
  report: (world: string, report: string) => call<{ id: string }>("/crews", { world, report }),
  crews: () => call<KeptRun[]>("/crews"),
  crew: (id: string, after: number) => call<CrewRun>(`/crews/${id}?after=${after}`),
  question: (id: string, key: string) => call<Question>(`/crews/${id}/question/${key}`),
  killCrew: (id: string) => call<{ killed: boolean }>(`/crews/${id}/kill`, {}),
  start: (ask: { world: string; preset?: string; source_id?: string; version?: number; body?: string; people?: number; crash?: boolean }) =>
    call<{ id: string }>("/recalls", ask),
  recall: (id: string, after: number) => call<Recall>(`/recalls/${id}?after=${after}`),
  remedies: (id: string) => call<Remedies>(`/recalls/${id}/remedies`),
  approve: (id: string, group: string, seal: string, crash: boolean) => call<{ approved: number }>(`/recalls/${id}/approve`, { group, seal, crash }),
  kill: (id: string) => call<{ killed: boolean }>(`/recalls/${id}/kill`, {}),
  person: (id: string, who: string) => call<Person>(`/recalls/${id}/people/${who}`),
  trace: (id: string, step: string) => call<Trace>(`/recalls/${id}/trace/${step}`),
  system: () => call<System>("/system"),
  letter: (id: string, group: string) => call<Letter>(`/recalls/${id}/letters/${group}`),
  examine: (id: string, step: string) => call<{ why: string; check: string }>(`/recalls/${id}/examine/${step}`),
  showcase: () => call<{ id: string; world: string; title: string; stats: Stats }[]>("/showcase"),
};

export const money = (cents: number) =>
  (cents / 100).toLocaleString("en-US", { style: "currency", currency: "USD", minimumFractionDigits: cents % 100 ? 2 : 0 });
export const count = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;
