// The hall must show the data, and only the data. Run with: pnpm test
import assert from "node:assert/strict";
import { after, test } from "node:test";
import { createServer } from "vite";

const vite = await createServer({ server: { middlewareMode: true, ws: false }, appType: "custom", logLevel: "error" });
after(() => vite.close());
const { Flow, lanes, trayPose, TRAYS } = await vite.ssrLoadModule("/src/world/flow.ts");
const { board, sentence, wrap } = await vite.ssrLoadModule("/src/world/words.ts");
const { Pace } = await vite.ssrLoadModule("/src/world/pace.ts");
const plan = (await vite.ssrLoadModule("/src/world/plan.json")).default;

// 600 decisions in July. The six busiest days are those of the airline's data, and the busiest one fills its lane completely.
const busy = { 31: 76, 21: 66, 22: 60, 30: 57, 29: 54, 20: 50 }, quiet = Array.from({ length: 30 }, (_, i) => i + 2).filter((d) => !busy[d]);
const days = [...Object.entries(busy).flatMap(([d, n]) => Array(n).fill(Number(d))), ...Array.from({ length: 237 }, (_, i) => quiet[i % quiet.length])]
  .sort((a, b) => a - b).map((d) => `2024-07-${String(d).padStart(2, "0")}`);
const { spots } = lanes(days);
const ends = days.map((_, i) => (i % 2 ? null : i % 5 === 0 ? "owed" : i % 44 === 2 ? "person" : "back"));
function run() {
  const flow = new Flow();
  ends.forEach((end, i) => end && flow.release(i, spots[i], end, Math.floor(i / 60) * 0.4)); // results come in batches
  return flow;
}
const flat = (p) => [p.x.toFixed(3), p.y.toFixed(3), p.z.toFixed(3)].join();

test("every decision stands on its own place, in the lane of its day", () => {
  assert.equal(new Set(spots.map((s) => `${s.lane} ${s.row} ${s.side}`)).size, 600);
  spots.forEach((s, i) => assert.equal(s.lane, Number(days[i].slice(8)) - 1));
  assert.ok(Math.max(...spots.map((s) => s.row)) < plan.lanes.rows);
});

test("every checked decision ends where its result says, and no two share a place", () => {
  const flow = run(), where = new Map();
  for (const t of flow.trips.values()) {
    const p = flow.pose(t, flow.end + 1);
    assert.ok(!where.has(flat(p)), "two suitcases on one place");
    where.set(flat(p), t.bag);
    const bed = plan[t.end];
    if (t.end === "back") assert.deepEqual([t.spot.lane, t.spot.row], [spots[t.bag].lane, spots[t.bag].row]);
    else assert.ok(p.x > bed.left && p.x < bed.left + bed.cols * bed.col && p.z > bed.start - 0.1 && p.z < bed.start + bed.rows * bed.row + 0.1);
  }
  for (const end of ["owed", "person", "back"]) assert.equal([...flow.trips.values()].filter((t) => t.end === end).length, ends.filter((e) => e === end).length);
});

test("suitcases ride on trays, never two on one spot, and pass both scanners first", () => {
  const flow = run(), all = [...flow.trips.values()];
  for (let now = 0; now < flow.end; now += 0.73) {
    const seats = new Set(), trays = Array.from({ length: TRAYS }, (_, k) => trayPose(k, now));
    for (const t of all.filter((t) => now > t.on + 0.01 && now < t.off - 0.01)) {
      const p = flow.pose(t, now);
      assert.ok(!seats.has(flat(p)), `two suitcases on one spot at ${now}`);
      seats.add(flat(p));
      assert.ok(trays.some((q) => Math.hypot(q.x - p.x, q.z - p.z) < plan.loop.side + 0.02), "a suitcase floats beside its tray");
    }
  }
  for (const t of all) assert.ok(t.scanned > t.on && t.scanned < t.off, "sorted before it was checked");
});

test("only approved suitcases leave, one after the other", () => {
  const flow = run(), owed = [...flow.trips.values()].filter((t) => t.end === "owed").map((t) => t.bag), some = owed.slice(0, 20);
  flow.leave(some, flow.end);
  flow.leave(some, flow.end); // asking twice changes nothing
  assert.equal(flow.left(flow.end), 20);
  for (const t of flow.trips.values()) assert.equal(flow.pose(t, flow.end + 5) === null, some.includes(t.bag));
});

test("the board never cuts a line", () => {
  const width = (line) => (typeof line === "string" ? line : line.map(([t]) => t).join("")).length;
  const text = "Classify flights cancelled or delayed by the outage and the recovery from it, from 19 to 25 July, as uncontrollable. Other flights follow the usual rules.";
  const cases = [sentence(text, text.replace("uncontrollable", "controllable"), false), sentence(text, text.replace("uncontrollable", "controllable"), true), sentence("a\nb 4 c", "a\nb 3 c", true), sentence("one", "", true)];
  for (const lines of cases) { assert.ok(lines.length <= plan.board.rows); for (const l of lines) assert.ok(width(l) <= plan.board.cols, JSON.stringify(l)); }
  assert.ok(cases[0].flat().some((p) => p[0]?.startsWith("uncontrollable") && p[1] === 1), "the wrong word is marked");
  assert.ok(wrap([["x".repeat(80), 0]], 3).every((l) => width(l) <= plan.board.cols));
  const world = { name: "airline", title: "Meridian Air claims desk", money: true, who: ["person", "people"], decisions: 600, people: 470, corrections: [] };
  const recall = { status: "review", stats: { owed: 1255658, people_owed: 116, needs_person: 11 }, source: { before: text, after: text } };
  const now = { world, choice: null, recall, counts: { waiting: 285, same: 163, direct: 140, knock_on: 1, person: 11 }, dead: false, attempt: 1, shown: true, remedies: null, reveal: true };
  const lines = board(now).map((l) => (typeof l === "string" ? l : l.map(([t]) => t).join("")));
  assert.match(lines[0], /^PEOPLE OWED MONEY +116$/);
  assert.match(lines[1], /^IN TOTAL +\$12,556\.58$/);
  for (const l of lines) assert.ok(l.length <= plan.board.cols);
});

test("a slow device gets fewer pixels, and the plain view only when 3D is hopeless", () => {
  const seconds = (pace, gap, s) => { const said = []; for (let t = 0; t < s * 1000;) { const g = gap(pace.ratio); t += g; const a = pace.frame(g); if (a) said.push(a); } return said; };
  assert.deepEqual(seconds(new Pace(1, 0.75), () => 16.7, 60), [], "60 frames a second: nothing changes");
  const laptop = new Pace(1.5, 0.75);
  assert.ok(!seconds(laptop, (r) => Math.max(16.7, 28 * (r / 1.5) ** 2), 60).includes("stop"));
  assert.ok(laptop.ratio < 1.5 && laptop.ratio > 0.75, "stops as soon as it is quick enough");
  const saving = new Pace(1.75, 1);
  assert.equal(seconds(saving, () => 33.3, 120).at(-1), "more", "30 frames whatever we do: all pixels back, and the hall stays");
  assert.equal(saving.ratio, 1.75);
  assert.equal(seconds(new Pace(1, 0.75), () => 90, 40).at(-1), "stop", "11 frames a second");
  assert.equal(seconds(new Pace(1, 0.75), () => 300, 40).at(-1), "stop", "3 frames a second");
  assert.deepEqual(seconds(new Pace(1, 0.75), () => 5000, 100), [], "a hidden tab says nothing about speed");
});
