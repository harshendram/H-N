import { BufferAttribute, BufferGeometry, DataTexture, Euler, FloatType, Matrix4, Mesh, NearestFilter, Quaternion, RGBAFormat, Vector3 } from "three";
import H from "./house.json";
import { geometry } from "./build";
import type { Pack } from "./pack";
import type { Point } from "./tubes";
import { surfaces } from "./surface";

export const AGENTS = ["reader", "analyst", "adjudicator", "keeper"] as const;
export type Job = (typeof AGENTS)[number];
/** Which of the four places behind the counter each agent takes, or -1. Two agents sit in the middle. */
export function seats(present: boolean[]): number[] {
  let next = Math.floor((AGENTS.length - present.filter(Boolean).length) / 2);
  return present.map((p) => (p ? next++ : -1));
}
/** The recall crew. Its members wear the petrol of the house, with a head and a tool of their own. */
const STAFF = { investigator: ["guide", "reader", "reader"], challenger: ["engineer", "analyst", "analyst"], examiner: ["engineer", "adjudicator", "engineer"], correspondent: ["guide", "keeper", "keeper"], proofreader: ["engineer", "cashier", "adjudicator"] } as const;
export type Member = keyof typeof STAFF;
export type Place = "garden" | "wall" | "shelf" | "scales" | "desk" | "table";
const MEMBERS = Object.keys(STAFF) as Member[];
type Spot = [x: number, y: number, z: number, turn: number];
/** Where each of them stands while it works in a room. */
const SPOTS: Record<Exclude<Place, "garden">, Spot[]> = {
  wall: [[-5.2, up(), 1.35, 2.5]], shelf: [[-6.7, 0, -1.55, 2.75]], scales: [[-1.62, up(), 0.95, 0.75], [1.68, up(), 1.15, -0.8]], desk: [[1.95, 0, 1.7, -0.6]], table: [[-6.2, 0, 1.15, 0.9], [-6.2, 0, 1.15, 0.9], [-6.2, 0, 1.15, 0.9], [-6.2, 0, 1.2, 0.95], [-3.55, 0, 1.2, -0.95]],
};
function up() { return H.floors[1]!; }
/** Whoever has no work waits in the garden, but never in front of the room that the visitor looks into, or of a sign. */
const garden = (i: number, view: string): Spot => [(view.includes("cashier") ? H.garden.cashier : view.includes("desk") ? H.garden.desk : H.garden.whole)[i]!, -0.235, H.garden.z + (i % 2 ? 0.25 : 0), 0.02 - 0.05 * i];

/** Somebody in the house. Agents stand once in each room upstairs, `side` says in which. */
export type Actor = { kind: string; job: Job | null; side: -1 | 0 | 1; at: Point; turn: number; size: number; bone: number; phase: number; droop: number; lively: number; toward: number; eyes: number };

const above = H.floors[1]!;
const LIVELY = { eye: [1, 0.86, 0.6] as Point, think: [0.55, 0.95, 1] as Point };

/** All robots and the few other things that move, as one mesh. Every piece follows its own matrix, which is kept in a small texture. */
export class Crew {
  readonly mesh: Mesh;
  readonly actors: Actor[] = [];
  private bones: DataTexture;
  private data: Float32Array;
  private things: Record<string, number> = {};
  private neck: Vector3;
  private shoulder: Vector3;
  private tilt = 0;
  private tiltPace = 0;
  private stampAt = -9;
  private needle = 0;
  time = 0;
  /** What is going on: set by the stage. */
  now = { busy: 0, thinking: 0, halted: false, worker: null as 0 | 1 | null, dead: null as 0 | 1 | null, paying: 0, load: 0, tilt: 0 };

  constructor(pack: Pack) {
    const names = pack.head.names as string[], index = (n: string) => names.indexOf(n);
    this.neck = new Vector3(...(pack.head.neck as Point));
    this.shoulder = new Vector3(...(pack.head.shoulder as Point));
    const pieces: { piece: number; bone: number }[] = [];
    let bone = 0;
    const add = (kind: string, at: Point, turn = 0, size = 1.1, side: -1 | 0 | 1 = 0, looks: readonly string[] = [kind, kind, kind]) => {
      const job = (AGENTS as readonly string[]).includes(kind) ? (kind as Job) : null;
      this.actors.push({ kind, job, side, at, turn, size, bone, phase: this.actors.length * 1.7, droop: 0, lively: 0, toward: 0, eyes: 1 });
      ["body", "head", "arm"].forEach((p, i) => pieces.push({ piece: index(`${looks[i]}/${p}`), bone: bone++ }));
    };
    for (const side of [-1, 1] as const) AGENTS.forEach((kind, i) => add(kind, [side * H.agents.at[i]!, above + H.agents.up, H.agents.z], 0, 1.1, side));
    for (const x of [-H.cabin.side / 2, H.cabin.side / 2]) add("engineer", [x, H.roof + 0.36, -1.0], 0, 1.08);
    add("cashier", [6.05, 0.36, -2.15]);
    MEMBERS.forEach((m, i) => { const [x, y, z, turn] = garden(i, "whole"); add(m, [x, y, z], turn, H.garden.size, 0, STAFF[m]); });
    const [x, y, z, turn] = H.guide.whole as [number, number, number, number];
    add("guide", [x, y, z], turn, 1.3);
    for (const t of ["beam", "pan", "stamp", "needle"]) {
      this.things[t] = bone;
      pieces.push({ piece: index(`thing/${t}`), bone: bone++ });
      if (t === "pan") pieces.push({ piece: index("thing/pan"), bone: bone++ });
    }
    const parts = pieces.map((p) => ({ g: geometry(pack, `${p.piece}/`), bone: p.bone })), total = parts.reduce((n, p) => n + p.g.getAttribute("position").count, 0);
    const pos = new Float32Array(total * 3), nor = new Int8Array(total * 3), mat = new Uint8Array(total), shade = new Uint8Array(total), who = new Uint8Array(total), idx: number[] = [];
    let at = 0;
    for (const { g, bone: b } of parts) {
      const n = g.getAttribute("position").count;
      pos.set(g.getAttribute("position").array, at * 3);
      nor.set(g.getAttribute("normal").array as Int8Array, at * 3);
      mat.set(g.getAttribute("aMat").array as Uint8Array, at);
      shade.set(g.getAttribute("aShade").array as Uint8Array, at);
      who.fill(b, at, at + n);
      for (const i of g.index!.array) idx.push(i + at);
      at += n;
    }
    const g = new BufferGeometry();
    g.setAttribute("position", new BufferAttribute(pos, 3));
    g.setAttribute("normal", new BufferAttribute(nor, 3, true));
    g.setAttribute("aMat", new BufferAttribute(mat, 1));
    g.setAttribute("aShade", new BufferAttribute(shade, 1, true));
    g.setAttribute("aBone", new BufferAttribute(who, 1));
    g.setIndex(new BufferAttribute(new Uint32Array(idx), 1));
    this.data = new Float32Array(bone * 5 * 4);
    this.bones = new DataTexture(this.data, 5, bone, RGBAFormat, FloatType);
    this.bones.minFilter = this.bones.magFilter = NearestFilter;
    this.mesh = new Mesh(g, surfaces.robot(this.bones));
    this.mesh.customDepthMaterial = surfaces.robotShadow(this.bones);
    this.mesh.castShadow = this.mesh.receiveShadow = true;
    this.mesh.frustumCulled = false;
    this.step(0, null, true);
  }

  get guide() { return this.actors.at(-1)!; }
  /** Not every company has all four agents. */
  present(jobs: boolean[]) {
    const at = seats(jobs);
    for (const a of this.actors) if (a.job) { const s = at[AGENTS.indexOf(a.job)]!; a.size = s < 0 ? 0 : 1.1; if (s >= 0) a.at[0] = a.side * H.agents.at[s]!; }
  }

  private put(bone: number, m: Matrix4, eyes?: [number, number, number, number]) {
    this.data.set(m.elements, bone * 20);
    if (eyes) this.data.set(eyes, bone * 20 + 16);
  }

  stamp() { this.stampAt = this.time; }

  /** The guide is always where the visitor looks. The crew steps aside. */
  send(where: keyof typeof H.guide, now = false) { this.move(this.guide, H.guide[where] as Spot, now); this.view = where; this.stand(now); }
  member(name: string): Actor | undefined { return this.actors.find((a) => a.kind === name && name in STAFF); }
  /** Everybody of the crew goes where their work is. */
  gather(at: Record<Member, Place> | null, speaks: string | null, asleep: boolean, now = false) { this.places = at; this.team = { speaks, asleep }; this.stand(now); }
  private stand(now: boolean) {
    MEMBERS.forEach((m, i) => {
      const where = this.places?.[m] ?? "garden", spots = where === "garden" ? null : SPOTS[where];
      this.move(this.member(m)!, spots ? spots[i] ?? spots[0]! : garden(i, this.view), now);
    });
  }
  private places: Record<Member, Place> | null = null;
  private view = "whole";
  private team: { speaks: string | null; asleep: boolean } = { speaks: null, asleep: false };

  /** Robots do not walk. They hop: small, away, and there again. */
  private move(a: Actor, to: Spot, now: boolean) {
    const old = this.hops.get(a)?.to ?? null;
    if (old && old.every((v, i) => v === to[i])) return;
    if (now) { a.at = [to[0], to[1], to[2]]; a.turn = to[3]; }
    this.hops.set(a, { to, done: now ? 1 : 0 });
  }
  private hops = new Map<Actor, { to: Spot; done: number }>();

  /** Moves everybody on. `eye` is where the visitor stands, if near enough to be greeted. */
  step(dt: number, eye: Vector3 | null, quiet = false) {
    this.time += dt;
    const t = this.time, n = this.now, m = new Matrix4(), a = new Matrix4(), q = new Quaternion(), e = new Euler(), one = new Vector3(1, 1, 1), s = new Vector3(), p = new Vector3();
    const near = (from: number, to: number, speed: number) => from + (to - from) * (1 - Math.exp(-dt * speed));
    let engineer = 0;
    for (const [g, h] of this.hops) {
      if (h.done >= 1) continue;
      const before = h.done;
      h.done = Math.min(1, h.done + (quiet ? 1 : dt / 0.62));
      if (before < 0.45 && h.done >= 0.45) { g.at = [h.to[0], h.to[1], h.to[2]]; g.turn = h.to[3]; }
      const k = h.done < 0.45 ? 1 - h.done / 0.45 : (h.done - 0.45) / 0.55, back = h.done < 0.45 ? k * k : 1 + 2.4 * (k - 1) ** 3 + 1.4 * (k - 1) ** 2; // comes back with a little swing
      g.size = Math.max(0.001, (g.at[1] < 0 ? (g.kind === "guide" ? 1.3 : H.garden.size) : g.at[1] > 7 ? 1 : 1.1) * back);
    }
    for (const r of this.actors) {
      const me = r.kind === "engineer" ? engineer++ : -1;
      const staff = r.kind in STAFF, asleep = me >= 0 ? n.dead === me : staff ? this.team.asleep : n.halted && r.job !== null, works = me >= 0 ? n.worker === me : staff ? this.team.speaks === r.kind : r.kind === "cashier" ? n.paying > 0 : r.job !== null && n.busy > 0 && !n.halted;
      r.droop = near(r.droop, asleep ? 1 : 0, 5);
      r.lively = near(r.lively, works ? 1 : 0, 6);
      const wave = quiet ? 0 : 1, w = t * 1.5 + r.phase, beat = t * (r.kind === "engineer" ? 9 : 5.2) + r.phase * 2.1;
      const breath = 0.006 * Math.sin(w * 1.4) * wave * (1 - r.droop);
      // the body leans a little; the wide foot stays on the floor
      p.set(...r.at);
      e.set(0.02 * Math.sin(w * 0.7) * wave + 0.16 * r.droop + 0.05 * r.lively, r.turn + 0.1 * Math.sin(w * 0.31) * wave, 0.018 * Math.sin(w) * wave, "YXZ");
      m.compose(p, q.setFromEuler(e), s.set(r.size, r.size * (1 + breath), r.size));
      this.put(r.bone, m);
      // the head: looks around, down at the tube while working, and at the visitor if near
      let yaw = 0.34 * Math.sin(w * 0.37) * Math.sin(w * 0.13 + 1) * wave, nod = 0.05 * Math.sin(w * 0.53) * wave;
      if (r.job) { yaw = yaw * (1 - r.lively) + r.lively * 0.3 * Math.sin(beat * 0.5) * -r.side; nod += r.lively * 0.24; }
      let greet = 0;
      if (eye) {
        const dx = eye.x - r.at[0], dz = eye.z - r.at[2], far = Math.hypot(dx, dz, (eye.y - r.at[1] - 1.1) * 2);
        greet = far < 4.2 && !asleep ? 1 : 0;
        r.toward = near(r.toward, greet, 4);
        const want = Math.max(-1.2, Math.min(1.2, Math.atan2(dx, dz) - r.turn));
        yaw += (want - yaw) * r.toward;
        nod += (Math.max(-0.4, Math.min(0.2, -Math.atan2(eye.y - r.at[1] - 1.15, Math.hypot(dx, dz)))) - nod) * r.toward;
      } else r.toward = near(r.toward, 0, 4);
      e.set(nod + 0.62 * r.droop, yaw * (1 - r.droop), 0.05 * Math.sin(w * 0.61) * wave + 0.12 * r.droop, "YXZ");
      a.compose(this.neck, q.setFromEuler(e), one).premultiply(m);
      const thinks = r.side !== 0 ? n.thinking : staff && works ? 1 : 0, blink = Math.sin(w * 0.9) > 0.988 ? 0.15 : 1, c = LIVELY.eye.map((v, i) => v + (LIVELY.think[i]! - v) * thinks);
      r.eyes = near(r.eyes, asleep ? 0.02 : 0.85 + 0.9 * thinks * (0.6 + 0.4 * Math.sin(t * 7 + r.phase)), 8);
      this.put(r.bone + 1, a, [c[0]!, c[1]!, c[2]!, r.eyes * blink]);
      // the arm with the tool
      let lift = 0.06 * Math.sin(w * 0.8) * wave, out = 0;
      if (r.job === "adjudicator") lift += r.lively * (0.35 * Math.max(0, Math.sin(beat)) - 0.42);
      else if (r.job) lift += r.lively * (0.2 * Math.sin(beat) - 0.12);
      if (r.kind === "engineer") lift += r.lively * 0.16 * Math.sin(beat);
      if (r.kind === "cashier") lift += r.lively * 0.3 * Math.sin(beat);
      if (staff) lift += r.lively * (0.22 * Math.sin(beat * 0.6) - 0.3);
      if (r.kind === "guide") { lift -= 0.22 + 0.3 * r.lively; out = 0.18 * Math.sin(t * 2.6) * wave; }
      e.set(-lift + 0.55 * r.droop, 0, out, "XYZ");
      a.compose(this.shoulder, q.setFromEuler(e), one).premultiply(m);
      this.put(r.bone + 2, a);
    }
    // The scales: a slow spring towards the share of different answers
    const S = H.scale, y = above + S.beam, goal = n.halted ? this.tilt : n.tilt;
    this.tiltPace += ((goal - this.tilt) * 26 - this.tiltPace * 4.6) * dt;
    this.tilt += this.tiltPace * dt;
    m.compose(p.set(0, y, S.z), q.setFromEuler(e.set(0, 0, -this.tilt)), one);
    this.put(this.things.beam!, m);
    [-1, 1].forEach((side, i) => this.put(this.things.pan! + i, m.compose(p.set(side * S.arm * Math.cos(this.tilt), y - side * S.arm * Math.sin(this.tilt), S.z), q.identity(), one)));
    const k = t - this.stampAt, press = k < 0.9 ? (k < 0.35 ? Math.sin((k / 0.35) * Math.PI * 0.5) * 0.34 : k < 0.47 ? 0.34 * (1 - (k - 0.35) / 0.12) : 0) : 0;
    this.put(this.things.stamp!, m.compose(p.set(k < 0.9 ? -0.42 : -1.02, H.desk.high + 0.018 + press, k < 0.9 ? 0.6 : 0.1), q.setFromEuler(e.set(0, 0.12, 0)), one));
    this.needle = near(this.needle, n.load, 3);
    this.put(this.things.needle!, m.compose(p.set(4.45, H.roof + 1.25, 0.987), q.setFromEuler(e.set(-0.209, 0, (120 - 240 * this.needle) * (Math.PI / 180), "XYZ")), one));
    this.bones.needsUpdate = true;
  }
  get tilted() { return this.tilt; }

  dispose() { this.mesh.geometry.dispose(); this.bones.dispose(); }
}
