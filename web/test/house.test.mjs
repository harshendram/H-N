// The house must show the data, and only the data. Run with: pnpm test
import assert from "node:assert/strict";
import { after, test } from "node:test";
import { createServer } from "vite";

const vite = await createServer({ server: { middlewareMode: true, ws: false }, appType: "custom", logLevel: "error" });
after(() => vite.close());
const { Flow, hole, PATHS, shelf, tray } = await vite.ssrLoadModule("/src/world/tubes.ts");
const { faces, sentence } = await vite.ssrLoadModule("/src/world/words.ts");
const { Walk } = await vite.ssrLoadModule("/src/world/walk.ts");
const { facing, nearFirst } = await vite.ssrLoadModule("/src/world/order.ts");
const { Pace } = await vite.ssrLoadModule("/src/world/pace.ts");
const H = (await vite.ssrLoadModule("/src/world/house.json")).default;

const N = 600, ends = Array.from({ length: N }, (_, i) => (i % 2 ? null : i % 5 === 0 ? "owed" : i % 44 === 2 ? "person" : "back"));
function run() {
  const flow = new Flow();
  ends.forEach((end, i) => end && flow.release(i, end, Math.floor(i / 60) * 0.4)); // results come in batches
  return flow;
}
const apart = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
const near = (a, b, far, what) => assert.ok(apart(a, b) < far, `${what}: ${a.map((v) => v.toFixed(2))} is not at ${b.map((v) => v.toFixed(2))}`);
const flat = (p) => p.map((v) => v.toFixed(3)).join();

test("every decision has its own pigeonhole, in the order of time", () => {
  const all = Array.from({ length: N }, (_, i) => hole(i));
  assert.equal(new Set(all.map(flat)).size, N);
  for (let i = 1; i < N; i++) assert.ok(all[i][0] > all[i - 1][0] || (all[i][0] === all[i - 1][0] && all[i][1] > all[i - 1][1]));
  assert.ok(all.every((p) => p[0] > -H.side && p[0] < -H.mid && p[1] > 0 && p[1] < H.high));
});

test("every checked decision ends where its result says, and no two share a place", () => {
  const flow = run(), places = new Set();
  for (const t of flow.trips.values()) {
    const p = flow.pose(t, flow.end + 1);
    near(p.at, t.end === "back" ? hole(t.item) : t.end === "owed" ? shelf(t.place) : tray(t.place), 1e-6, t.end);
    assert.ok(!places.has(flat(p.at)), "two capsules on one place");
    places.add(flat(p.at));
  }
  for (const end of ["owed", "person", "back"]) assert.equal([...flow.trips.values()].filter((t) => t.end === end).length, ends.filter((e) => e === end).length);
});

test("both versions pass all four agents and land on the scales in the same moment", () => {
  const flow = run();
  assert.ok(Math.abs(PATHS.left.length - PATHS.right.length) < 1e-9);
  for (const t of [...flow.trips.values()].slice(0, 40)) {
    for (const [side, of] of [[-1, (now) => flow.pose(t, now)], [1, (now) => flow.twin(t, now)]]) {
      const seen = H.agents.at.map(() => false);
      for (let now = t.split; now < t.weigh; now += 0.005) { const p = of(now).at; H.agents.at.forEach((x, k) => { if (Math.abs(p[0] - side * x) < 0.05 && p[1] > H.floors[1]) seen[k] = true; }); }
      assert.ok(seen.every(Boolean), "an agent was left out");
      near(of(t.weigh).at, [side * H.scale.arm, H.floors[1] + H.scale.pan + 0.05, H.scale.z], 0.01, "the pan");
    }
    assert.equal(flow.twin(t, t.split - 0.01), null);
    assert.equal(flow.twin(t, t.merge + 0.01), null);
  }
});

test("capsules never jump, and never lie inside each other in the tube", () => {
  const flow = run(), all = [...flow.trips.values()];
  flow.leave(all.filter((t) => t.end === "owed").map((t) => t.item), flow.end);
  for (const t of [all[0], all[7], all.find((t) => t.end === "person"), all.find((t) => t.end === "owed" && t.place > 20), all.at(-1)]) {
    let last = flow.pose(t, t.start - 0.1).at;
    for (let now = t.start - 0.1; now < Math.min(flow.gone(t), flow.end); now += 1 / 120) {
      const p = flow.pose(t, now);
      if (!p) break;
      assert.ok(p.at.every(Number.isFinite) && p.along.every(Number.isFinite) && Math.abs(Math.hypot(...p.along) - 1) < 1e-6);
      assert.ok(apart(p.at, last) < 0.24, `a jump of ${apart(p.at, last).toFixed(2)} m for ${t.end} at ${(now - t.start).toFixed(2)} s`);
      last = p.at;
    }
  }
  for (let now = 0; now < flow.end; now += 1.37) {
    const inside = all.filter((t) => now > t.split && now < t.weigh - 0.25).map((t) => flow.pose(t, now).at);
    inside.forEach((a, i) => inside.slice(i + 1).forEach((b) => assert.ok(apart(a, b) > 0.28, "two capsules inside each other")));
  }
});

test("only approved capsules leave, one after the other", () => {
  const flow = run(), owed = [...flow.trips.values()].filter((t) => t.end === "owed").map((t) => t.item), some = owed.slice(0, 20);
  flow.leave([...some, 2, 44], 5); // 2 is unclear, 44 goes back
  flow.leave(some, 6); // approving twice changes nothing
  assert.equal(flow.left(flow.end + 1), some.length);
  const gone = some.map((b) => flow.trips.get(b).out).sort((a, b) => a - b);
  gone.slice(1).forEach((t, i) => assert.ok(t - gone[i] > 0.08));
  assert.equal([...flow.trips.values()].filter((t) => flow.pose(t, flow.end + 1) === null).length, some.length);
});

test("the boards say what the API says", () => {
  const world = { name: "airline", title: "x", money: true, who: ["person", "people"], decisions: 600, people: 470, corrections: [] };
  const choice = { find: "from 19 to 25 July, as uncontrollable.", replace: "from 19 to 25 July, as controllable." }, none = { waiting: 0, same: 0, direct: 0, knock_on: 0, person: 0 };
  assert.deepEqual(sentence(choice.find, choice.replace, false).filter((p) => p[1] === 1), [["uncontrollable.", 1]]);
  assert.deepEqual(sentence(choice.find, choice.replace, true).filter((p) => p[1] === 2), [["controllable.", 2]]);
  const recall = { status: "review", stats: { people_owed: 116, owed: 1255658 }, source: { before: choice.find, after: choice.replace } }, counts = { waiting: 285, same: 163, direct: 140, knock_on: 1, person: 11 };
  const now = { world, choice: null, recall, counts, dead: false, attempt: 1, shown: true, remedies: { groups: [], bank: { paid: 116, amount: 1255658, sent: 116, twice: 0 } } }, f = faces(now);
  assert.deepEqual(f.scales.numbers.map((n) => n.n), ["315", "141"]);
  assert.deepEqual(f.desk.numbers.map((n) => n.n), ["116", "$12,556.58", "11"]);
  assert.deepEqual(f.cashier.numbers.map((n) => n.n), ["$12,556.58", "0"]);
  assert.ok(!faces({ ...now, recall: null, choice, counts: none, shown: false, remedies: null }).cashier.numbers, "a payment before there was one");
});

test("walking reaches every room, and nobody walks through walls", () => {
  const spots = [[-5.2, 2.2, 1], [0, 2.3, 1], [5.2, 2.2, 1], [-3.2, -0.2, 0], [0.4, 2.3, 0], [4.8, 0.35, 0]], w = new Walk();
  for (const from of spots) for (const to of spots) {
    if (from === to) continue;
    w.place(...from);
    assert.ok(w.free(from[0], from[1], from[2]), `nobody can stand at ${from}`);
    w.go(...to);
    let n = 0;
    for (; w.busy && n < 60 * 40; n++) {
      const x = w.x, z = w.z;
      w.step(1 / 60);
      assert.ok(Math.hypot(w.x - x, w.z - z) < 0.12, "a jump");
      const wall = [-H.mid, H.mid].some((b) => Math.abs(w.x - b) < 0.2) && (w.z < H.door.from || w.z > H.door.to);
      assert.ok(!wall, `inside a wall at ${w.x.toFixed(2)}, ${w.z.toFixed(2)}`);
    }
    assert.equal(w.floor, to[2]);
    assert.ok(Math.hypot(w.x - to[0], w.z - to[1]) < 0.35, `from ${from} to ${to}: stopped at ${w.x.toFixed(2)}, ${w.z.toFixed(2)} after ${(n / 60).toFixed(1)} s`);
  }
});

test("a slow device gets fewer pixels, and the plain view only when 3D is hopeless", () => {
  const seconds = (pace, gap, s) => { const said = []; for (let t = 0; t < s * 1000;) { const g = gap(pace.ratio); t += g; const a = pace.frame(g); if (a) said.push(a); } return said; };
  assert.deepEqual(seconds(new Pace(1, 0.75), () => 16.7, 60), [], "60 frames a second: nothing changes");
  const laptop = new Pace(1.5, 0.75);
  assert.ok(!seconds(laptop, (r) => Math.max(16.7, 28 * (r / 1.5) ** 2), 60).includes("stop"));
  assert.ok(laptop.ratio < 1.5 && laptop.ratio > 0.75, "stops as soon as it is quick enough");
  const saving = new Pace(1.75, 1);
  assert.equal(seconds(saving, () => 33.3, 120).at(-1), "more", "30 frames whatever we do: all pixels back, and the house stays");
  assert.equal(saving.ratio, 1.75);
  assert.equal(seconds(new Pace(1, 0.75), () => 90, 40).at(-1), "stop", "11 frames a second");
  assert.equal(seconds(new Pace(1, 0.75), () => 300, 40).at(-1), "stop", "3 frames a second");
  assert.deepEqual(seconds(new Pace(1, 0.75), () => 5000, 100), [], "a hidden tab says nothing about speed");
});

test("drawing near things first loses no triangle, for every direction", () => {
  let seed = 7;
  const next = () => (seed = (seed * 16807) % 2147483647) / 2147483647, at = Float32Array.from({ length: 900 }, () => next() * 16 - 8), index = Uint16Array.from({ length: 1500 }, () => Math.floor(next() * 300));
  const list = (a) => Array.from({ length: a.length / 3 }, (_, i) => a.slice(i * 3, i * 3 + 3).join()).sort();
  for (let k = 0; k < 8; k++) {
    const a = (k / 8) * 2 * Math.PI, dx = Math.sin(a), dz = -Math.cos(a), sorted = nearFirst(index, at, dx, dz);
    assert.deepEqual(list(sorted), list(index));
    const far = Array.from({ length: 500 }, (_, i) => Math.min(...[0, 1, 2].map((c) => { const v = sorted[i * 3 + c] * 3; return at[v] * dx + at[v + 2] * dz; })));
    for (let i = 1; i < far.length; i++) assert.ok(far[i] > far[i - 1] - 0.03);
    assert.equal(facing(dx, dz, -1, 8), k);
    assert.equal(facing(Math.sin(a + 0.45), -Math.cos(a + 0.45), k, 8), k, "a small turn changes nothing");
    assert.equal(facing(Math.sin(a + 0.6), -Math.cos(a + 0.6), k, 8), (k + 1) % 8);
  }
});
