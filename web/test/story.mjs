// The two stories on the first page name real cases. This compares every fact in them with the stored results.
// Run with: node test/story.mjs [address of the API]
import assert from "node:assert/strict";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

const base = `${(process.argv[2] ?? "http://localhost:8000").replace(/\/$/, "")}/api`, get = (p) => fetch(base + p).then((r) => (r.ok ? r.json() : Promise.reject(new Error(`${p}: ${r.status}`))));
const vite = await createServer({ server: { middlewareMode: true, ws: false }, appType: "custom", logLevel: "error" });
const { STORY } = await vite.ssrLoadModule("/src/Start.tsx"), { words } = await vite.ssrLoadModule("/src/Guide.tsx"), { CAST } = await vite.ssrLoadModule("/src/world/words.ts");
const plain = (node) => renderToStaticMarkup(node).replace(/<[^>]+>/g, "").replaceAll("&#x27;", "'"), usd = (v) => v.toLocaleString("en-US", { style: "currency", currency: "USD" });
const [shown, { worlds }] = await Promise.all([get("/showcase"), get("/worlds").then((w) => ({ worlds: Array.isArray(w) ? w : w.worlds }))]);

for (const [key, story] of Object.entries(STORY)) {
  const [name, preset] = key.split("/"), world = worlds.find((w) => w.name === name), title = world.corrections.find((c) => c.key === preset).title, recall = shown.find((r) => r.world === name && r.title === title);
  const row = (await get(`/worlds/${name}/decisions`)).find((d) => d[0] === story.step), person = await get(`/recalls/${recall.id}/people/${row[2]}`);
  const mine = person.steps.filter((s) => s.case === row[1]), step = mine.find((s) => s.id === story.step), text = plain(story.text), hello = plain(story.hello), agents = { 2: "two", 3: "three", 4: "four" }[new Set(mine.map((s) => s.agent)).size];
  assert.deepEqual(new Set(mine.map((s) => s.agent)), new Set(Object.values(CAST[name]).filter(Boolean).map(([a]) => a)), `${name}: the robots in the house are the agents of this company`);
  assert.equal(person.name, story.name);
  assert.equal(step.verdict, "changed");
  assert.ok(hello.includes(`${agents} AI agents`), `${key}: ${agents} agents worked on it`);
  for (const t of [text, hello]) assert.ok(t.includes(story.name));
  if (world.money) {
    const facts = mine.find((s) => s.agent === "reader").output, claimed = usd(["meals", "hotel", "transport"].reduce((a, k) => a + facts[k].amount_usd, 0));
    assert.ok(text.includes(claimed) && hello.includes(claimed), `the receipts are ${claimed}`);
    assert.match(step.label, /^\$0\.00 expenses/);
    const owed = Number(step.new_label.match(/^\$([\d.,]+)/)[1].replace(",", ""));
    assert.ok(text.includes(`is owed ${usd(owed).replace(/\.00$/, "")}.`), `owed: ${owed}`);
  } else {
    assert.match(step.label, /this week/);
    const late = step.new_label.match(/within 24 hours/)[0];
    assert.ok(text.includes("this week") && text.includes(late));
  }
  console.log(`${key}: ${row[1]}, ${story.name}. Then "${step.label}", corrected "${step.new_label}" in ${step.evidence.corrected[0].n} of ${step.evidence.corrected.reduce((a, b) => a + b.n, 0)} answers.`);
  for (const s of mine) console.log(`  ${s.agent}: ${words(s.output)}`);
}
await vite.close();
