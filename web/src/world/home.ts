import { Color, CustomToneMapping, DirectionalLight, Matrix4, Mesh, MeshBasicMaterial, PCFShadowMap, PerspectiveCamera, Quaternion, RingGeometry, Scene, Vector2, Vector3, WebGLRenderer } from "three";
import type { Mark } from "../Field";
import { geometry, House, MOVING, ROOMS, STILL, Things, type BoardName, type RoomName } from "./build";
import { Crane, type Free, type Shot } from "./camera";
import { Glass } from "./glass";
import H from "./house.json";
import { load, PHONE } from "./pack";
import { Pace } from "./pace";
import { Crew, type Actor, AGENTS, type Member, type Place, seats } from "./robots";
import { glow, shared, surfaces } from "./surface";
import { Flow, hole, type End, type Point, type Pose } from "./tubes";
import { Walk } from "./walk";

export type Item = { id: string; person: string; day: string };
export type View = "whole" | "crew" | "texts" | "sorting" | "desk" | "cashier" | "cabin" | "plan" | `room:${RoomName}`;
export type Hit = { kind: "capsule"; i: number } | { kind: "robot"; k: number } | { kind: "room"; room: RoomName } | { kind: "floor"; x: number; z: number } | { kind: "board"; name: BoardName } | { kind: "stamp" } | null;

const room = (r: RoomName, side: number, up = 3): Shot => ({ at: [ROOMS[r].x, ROOMS[r].floor ? 5.45 : 1.7, -0.6], wide: ROOMS[r].to - ROOMS[r].from + 0.7, tall: 4.1, side, up });
const SHOTS: Record<View, Shot> = {
  whole: { at: [0.2, 4.5, 0.4], wide: 18.9, tall: 11.9, side: -11.5, up: 4.6 },
  crew: { at: [0.35, 4.0, 0.4], wide: 19, tall: 10.6, side: -6, up: 3.4 },
  texts: { at: [0, 5.5, 0], wide: 17.2, tall: 5.4, side: -4, up: 3 },
  sorting: { at: [0.15, 4.0, 0], wide: 19.2, tall: 9.4, side: -7, up: 1.6 }, // low, so that the floor hides none of the boards below it
  desk: { at: [0, 1.85, -0.8], wide: 6.6, tall: 4.3, side: -7, up: 8 },
  cashier: { at: [5.7, 1.75, -0.6], wide: 8.2, tall: 4.4, side: -12, up: 7 },
  plan: { at: [-0.1, 5.05, 0], wide: 18.6, tall: 12.7, side: -5, up: 5 },
  cabin: { at: [0.7, 9.15, -0.6], wide: 9.4, tall: 3.9, side: -9, up: 5 },
  "room:original": room("original", 5), "room:scales": room("scales", -5), "room:corrected": room("corrected", -5),
  "room:archive": room("archive", 5), "room:desk": room("desk", -6), "room:cashier": room("cashier", -5),
};
// On a phone the picture is about as wide as high.
const UPRIGHT: Partial<Record<View, Shot>> = {
  whole: { at: [0, 4.2, 0], wide: 18.4, tall: 12, side: -20, up: 12 },
  crew: { at: [0, 3.9, 0], wide: 17, tall: 10.4, side: -4, up: 3.4 },
  texts: { at: [0, 5.3, 0], wide: 16.8, tall: 6, side: -3, up: 5 },
  sorting: { at: [0, 4.0, 0], wide: 17, tall: 9.6, side: -6, up: 2.5 },
  plan: { at: [0, 5.0, 0], wide: 17, tall: 12.4, side: -3, up: 5 },
};
/** Colours of the results, the same as in the legend of the page. */
const COLORS: Record<Mark, string> = { waiting: "#eadfc8", same: "#8ea4ab", direct: "#1f74e0", knock_on: "#ee6a24", person: "#ffffff" };
const FINE = PHONE ? 16 : 60;
const bytes = (hex: string) => { const c = new Color(hex); return [c.r, c.g, c.b].map((v) => Math.sqrt(v)) as Point; };
const TINT = Object.fromEntries(Object.entries(COLORS).map(([k, v]) => [k, bytes(v)])) as Record<Mark, Point>;
const X = new Vector3(1, 0, 0), UP = new Vector3(0, 1, 0), smooth = (t: number) => t * t * (3 - 2 * t);
const REST = 75_000; // after so long without a visitor's hand on the page, the robots stand still

export class Home {
  readonly renderer: WebGLRenderer;
  readonly crane = new Crane();
  readonly walk = new Walk();
  readonly house: House;
  crew: Crew | null = null;
  readonly camera = new PerspectiveCamera(26, 1, 0.3, 260); // the one that is drawn: outside, inside, or on the way between
  private scene = new Scene();
  /** The house never moves, so its shadow is drawn once. The second light draws only the shadows of what moves, and gives no light. */
  private sun = new DirectionalLight("#ffe9cd", 3.6);
  private shades = new DirectionalLight(0, 0);
  private toSun = new Vector3(...(H.sun as Point)).normalize().negate();
  private fine: Things | null = null;
  private plain: Things | null = null;
  private going: Things | null = null; // those that are on their way. Only they throw shadows
  private items: Item[] = [];
  private marks: Mark[] = [];
  private flow = new Flow();
  private glass = new Glass();
  private busyUntil = 0; // panels of the page are moving
  private touched = performance.now();
  private clock = 0;
  private rate = 0;
  private tempo = 1;
  private halted = false;
  private alarm: 0 | 1 | null = null; // the worker that was stopped
  private asleep = true;
  private closed = false;
  private frame = 0;
  private last = 0;
  private dirty = true;
  private arrived = true;
  private upright = false;
  private view: View = "whole";
  private free: Free = { left: 0, top: 0, right: 0, bottom: 0 };
  private pace: Pace;
  private shown = -1; // the capsule that is held up
  private lifted = 0;
  private near = new Set<number>(); // capsules of the person under the pointer
  private width = 1;
  private height = 1;
  private jump = true;
  private first = true;
  private inside = 0; // 0 is the crane outside, 1 are the visitor's own eyes
  walking = false;
  private ahead = new Vector3();
  private even = false;
  private owing = false; // a shadow that is not up to date
  private ring = new Mesh(new RingGeometry(0.17, 0.235, 40).rotateX(-Math.PI / 2), new MeshBasicMaterial({ color: "#e8662a", transparent: true, opacity: 0.85, depthWrite: false })); // where a click would lead
  private room: RoomName | null = null; // in which the visitor walks
  onRoom: (room: RoomName) => void = () => {};
  private planGoal = 0;
  stats = { frames: 0, worst: 0, times: [] as number[], calls: 0, triangles: 0 };
  onArrived: () => void = () => {};
  onFrame: () => void = () => {};
  onSlow: () => void = () => {};

  constructor(canvas: HTMLCanvasElement, private reduced: boolean) {
    const r = this.renderer = new WebGLRenderer({ canvas, antialias: true, alpha: false, powerPreference: "high-performance" });
    this.pace = new Pace(Math.min(devicePixelRatio, PHONE ? 1.75 : 1.5), PHONE ? 1 : 0.75);
    r.setPixelRatio(this.pace.ratio);
    r.toneMapping = CustomToneMapping;
    r.toneMappingExposure = 1.1;
    r.shadowMap.enabled = true;
    r.shadowMap.type = PCFShadowMap;
    r.shadowMap.autoUpdate = false;
    this.house = new House(r, this.toSun);
    for (const l of [this.sun, this.shades]) {
      l.target.position.set(0, 3.5, 0);
      l.position.copy(l.target.position).addScaledVector(this.toSun, 40);
      l.castShadow = true;
      l.shadow.bias = -0.0005;
      l.shadow.normalBias = 0.02;
      l.shadow.radius = 1.5;
    }
    this.fitShadow(this.sun, [-12, 13], [-1, 11], [-8, 8]);
    this.fitShadow(this.shades, [-8.4, 9.6], [-0.1, 9.6], [-3, 3]);
    this.sun.shadow.camera.layers.set(STILL);
    this.sun.shadow.autoUpdate = false;
    this.sun.shadow.needsUpdate = true;
    this.shades.shadow.camera.layers.set(MOVING);
    this.sun.shadow.mapSize.copy(PHONE ? new Vector2(1536, 1024) : new Vector2(3072, 2304));
    this.shades.shadow.mapSize.copy(PHONE ? new Vector2(1024, 768) : new Vector2(2048, 1536));
    this.scene.add(this.sun, this.sun.target, this.shades, this.shades.target, this.house.group);
    canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); cancelAnimationFrame(this.frame); this.asleep = true; });
    canvas.addEventListener("webglcontextrestored", () => { this.sun.shadow.needsUpdate = true; this.wake(true); });
    document.addEventListener("visibilitychange", this.seen);
    addEventListener("pointermove", this.touch, { passive: true });
    addEventListener("keydown", this.touch);
    addEventListener("scroll", this.touch, { passive: true, capture: true });
    this.crane.go(SHOTS.whole);
  }

  private seen = () => { if (!document.hidden) this.wake(true); };
  private touch = () => { this.touched = performance.now(); if (this.asleep) this.wake(); };

  /** A shadow picture covers exactly the given box, seen from the sun. */
  private fitShadow(light: DirectionalLight, xs: number[], ys: number[], zs: number[]) {
    const cam = light.shadow.camera, view = new Matrix4().lookAt(light.position, light.target.position, UP).setPosition(light.position).invert();
    const low = new Vector3(Infinity, Infinity, Infinity), high = low.clone().negate();
    for (const x of xs) for (const y of ys) for (const z of zs) { const p = new Vector3(x, y, z).applyMatrix4(view); low.min(p); high.max(p); }
    Object.assign(cam, { left: low.x, right: high.x, bottom: low.y, top: high.y, near: Math.max(0.5, -high.z - 1), far: -low.z + 1 });
    cam.updateProjectionMatrix();
  }

  async open(onBytes?: (n: number) => void) {
    const [pack] = await Promise.all([load("robots.bin", onBytes), this.house.open(onBytes)]);
    if (this.closed) return;
    this.crew = new Crew(pack);
    this.crew.mesh.layers.enable(MOVING);
    const material = surfaces.capsule();
    this.fine = new Things(geometry(pack, "a"), material, FINE);
    this.plain = new Things(geometry(pack, "c"), material, 700); // only their front, because they stand in pigeonholes
    this.going = new Things(geometry(pack, "b"), material, 1300); // capsules and their twins
    this.going.castShadow = true;
    this.going.layers.enable(MOVING);
    this.ring.visible = false;
    this.scene.add(this.crew.mesh, this.fine, this.plain, this.going, this.ring);
    this.crane.step(0, true);
  }

  /** Puts the decisions of one company into the archive, in the order in which they were made. */
  async setItems(items: Item[], rooms: Record<RoomName, string>, agents: string[], present: boolean[]) {
    this.items = items;
    this.crew!.present(present);
    const days: { text: string; col: number }[] = [];
    let last = -9;
    items.forEach((d, i) => {
      const col = Math.floor(i / H.racks.archive.rows);
      if ((i === 0 || d.day !== items[i - 1]!.day) && col - last >= 5) { days.push({ text: new Date(`${d.day}T00:00Z`).toLocaleDateString("en-US", { day: "numeric", month: "short", timeZone: "UTC" }), col }); last = col; }
    });
    const plates = AGENTS.map(() => "");
    seats(present).forEach((s, i) => { if (s >= 0) plates[s] = agents[i]!; });
    this.house.label(rooms, plates, days);
    this.reset();
    if (this.first && !this.reduced) { // the camera comes in slowly, once
      const s = this.shot();
      this.crane.go({ ...s, wide: s.wide * 1.3, tall: s.tall * 1.3, side: s.side - 20, up: s.up + 7 });
      this.crane.step(0, true);
      this.crane.go(s, 3.2);
      this.jump = false;
    }
    this.first = false;
    this.place();
    await this.renderer.compileAsync(this.scene, this.camera);
    this.wake(true);
  }

  reset() {
    this.marks = this.items.map(() => "waiting");
    this.flow = new Flow();
    this.clock = this.rate = 0;
    this.arrived = true;
    this.wake(true);
  }

  /** New results send their capsules through the house. Those already on their way keep moving. */
  setMarks(marks: Mark[]) {
    let some = false;
    marks.forEach((m, i) => {
      if (m === "waiting" || this.flow.trips.has(i)) return;
      const end: End = m === "same" ? "back" : m === "person" ? "person" : "owed";
      this.flow.release(i, end, this.clock);
      some = true;
    });
    // After a crash the next worker starts again from the stored answers. What has been sorted stays sorted.
    this.marks = marks.map((m, i) => (m === "waiting" ? this.marks[i]! : m));
    if (!some) { this.wake(true); return; }
    this.arrived = false;
    this.hurry();
    if (this.reduced) this.skip();
    this.wake(true);
  }
  setPaid(items: number[]) {
    const before = this.flow.end;
    this.flow.leave(items, this.clock);
    if (this.flow.end === before) return;
    this.crew?.stamp();
    this.hurry();
    if (this.reduced) this.skip();
    this.wake(true);
  }
  private hurry() { this.tempo = Math.min(2, Math.max(1, (this.flow.end - this.clock) / 22)); }
  /** Lets the tubes wait, for as long as the camera looks at something else. */
  hold(seconds: number) { if (!this.reduced) this.holdUntil = performance.now() + seconds * 1000; }
  private holdUntil = 0;
  skip() { this.holdUntil = 0; this.clock = Math.max(this.clock, this.flow.end); this.rate = 0; this.wake(true); }
  get moving() { return this.clock < this.flow.end; }

  /** One of the two workers does the job. If it dies, its room goes dark and the tubes stop. */
  workers(active: 0 | 1 | null, dead: 0 | 1 | null, thinking: number, load: number) {
    this.halted = dead !== null && active === null;
    (["light_a", "light_b"] as const).forEach((l, i) => glow(l, dead === i ? 0 : active === i ? 1.3 : 0.35));
    (["screen_a", "screen_b"] as const).forEach((s, i) => glow(s, dead === i ? 0 : active === i ? 2.6 : 0.7));
    this.alarm = dead;
    (["beacon_a", "beacon_b"] as const).forEach((s) => glow(s, 0));
    if (this.crew) Object.assign(this.crew.now, { worker: active, dead, halted: this.halted, thinking, load });
    this.wake(true);
  }

  private shot(): Shot { return (this.upright && UPRIGHT[this.view]) || SHOTS[this.view]; }
  look(view: View, seconds = 1.6) {
    this.view = view;
    this.shown = -1;
    this.crane.go(this.shot(), seconds);
    this.crew?.send((view === "crew" ? "whole" : view.replace("room:", "")) as keyof typeof H.guide, this.reduced);
    this.wake(true);
  }
  /** Takes one capsule out of its place and goes close to it. */
  show(i: number) {
    const p = this.poseOf(i);
    if (!p || !this.crew) return;
    this.shown = i;
    this.lifted = this.reduced ? 1 : 0;
    const at = this.heldAt(p.at);
    // Seen from the middle of the room, or a wall would stand between the viewer and a capsule in a corner.
    const middle = Object.values(ROOMS).reduce((a, r) => (Math.abs(r.x - at[0]) < Math.abs(a - at[0]) ? r.x : a), 99), off = Math.max(-1, Math.min(1, (middle - at[0]) / 2));
    if (!this.walking) this.crane.go({ at: [at[0] + off * 0.5, at[1] + 0.05, at[2]], wide: 3.8, tall: 2.7, side: off * 14, up: 3 }, 1.5);
    this.wake(true);
  }
  /** A capsule that somebody looks at floats in front of the shelf, above the furniture. */
  private heldAt(p: Point): Point { return [Math.abs(p[0]) < H.mid ? Math.max(-1.2, Math.min(1.2, p[0])) : Math.max(-7.3, Math.min(7.3, p[0])), Math.max(p[1], p[1] > 3.7 ? 5.4 : 1.7), Math.max(-1.75, p[2] + 0.4)]; }
  point(person: string | null) {
    const before = this.near.size;
    this.near.clear();
    if (person) this.items.forEach((b, i) => { if (b.person === person) this.near.add(i); });
    if (before || this.near.size) this.wake(true);
  }

  private roomOf(): RoomName | null { return (Object.entries(ROOMS) as [RoomName, (typeof ROOMS)[RoomName]][]).find(([, r]) => r.floor === this.walk.floor && this.walk.x > r.from && this.walk.x < r.to)?.[0] ?? null; }
  /** Marks the place on the floor under the pointer. */
  spot(p: { x: number; z: number } | null) {
    this.ring.visible = Boolean(p) && this.walking;
    if (p) this.ring.position.set(p.x, H.floors[this.walk.floor]! + 0.012, p.z);
    this.dirty = true;
  }

  /** Goes into the house, or back out. */
  enter(on: boolean, at?: { x: number; z: number; floor: 0 | 1; yaw?: number }) {
    this.walking = on;
    if (on && at) this.walk.place(at.x, at.z, at.floor, at.yaw ?? 0);
    this.room = on ? this.roomOf() : null;
    this.ring.visible = false;
    if (on) this.shown = -1;
    else { this.walk.release(); this.crane.go(this.shot(), 1.6); }
    if (this.reduced) this.inside = on ? 1 : 0;
    this.wake(true);
  }
  /** Shows the house as a drawing of the system. */
  plan(on: boolean) { this.planGoal = on ? 1 : 0; if (this.reduced) shared.uPlan.value = this.planGoal; this.wake(true); }

  size(width: number, height: number, free: Free) {
    const other = width !== this.width || height !== this.height;
    this.width = width;
    this.height = height;
    this.free = free;
    this.upright = width - free.left - free.right < (height - free.top - free.bottom) * 1.15;
    this.walk.shape(width < height * 0.8);
    if (other) this.renderer.setSize(width, height, false);
    this.crane.size(width, height, free);
    this.camera.aspect = this.walk.camera.aspect = width / height;
    if (this.shown < 0) this.crane.go(this.shot(), this.jump ? 0.01 : 1.2);
    if (other && this.crew && !this.jump && !this.renderer.getContext().isContextLost()) { this.travel(0); this.paint(true); } // a canvas is empty after its size changed, and the browser would show that
    this.wake(true);
  }

  /** Keeps drawing for a moment, because a glass panel moves. */
  follow(ms = 500) { this.busyUntil = performance.now() + ms; this.wake(); }

  wake(dirty = false) {
    this.dirty ||= dirty;
    if (!this.asleep || this.closed || !this.crew) return;
    this.asleep = false;
    this.last = 0;
    this.frame = requestAnimationFrame(this.tick);
  }

  private tick = (now: number) => {
    const gap = this.last ? now - this.last : 1000 / 60;
    this.last = now;
    this.measure(gap); // before drawing, because fewer pixels mean a new, empty canvas
    const dt = Math.min(0.05, gap / 1000), goal = this.moving && !this.halted && now > this.holdUntil ? 1 : 0, crew = this.crew!;
    this.rate = goal || this.rate > 0.01 ? this.rate + (goal - this.rate) * (1 - Math.exp(-dt * (goal ? 3 : 5))) : 0;
    if (this.rate) { this.clock += dt * this.rate * this.tempo; this.dirty = true; }
    if (!this.arrived && !this.moving) { this.arrived = true; this.onArrived(); }
    if (this.shown >= 0 && this.lifted < 1) { this.lifted = Math.min(1, this.lifted + dt / 1.1); this.dirty = true; }
    const plan = shared.uPlan.value, drawing = Math.abs(plan - this.planGoal) > 0.002;
    shared.uPlan.value = drawing ? plan + (this.planGoal - plan) * (1 - Math.exp(-dt * 5)) : this.planGoal;

    const awake = !this.reduced && !document.hidden && (now - this.touched < REST || this.rate > 0 || this.walking);
    this.house.setLetters(1 - 0.78 * shared.uPlan.value);
    if (this.alarm !== null) glow(this.alarm ? "beacon_b" : "beacon_a", this.halted && !this.reduced ? 1.3 + 1.7 * Math.max(0, Math.sin(now / 160)) : 1.6);
    if (awake || this.dirty) { this.busy(); crew.step(this.reduced ? 0.4 : awake ? dt : 0, this.inside > 0.6 ? this.walk.camera.position : null, this.reduced); }
    const panning = this.crane.step(dt, this.reduced || this.jump);
    this.jump = false;
    const walks = this.walking && this.walk.step(dt), wayIn = this.travel(dt), room = walks ? this.roomOf() : this.room;
    if (room && room !== this.room) { this.room = room; this.onRoom(room); }
    if (this.dirty || panning || walks || wayIn) this.place();
    this.house.look(this.camera.getWorldDirection(this.ahead));
    const goesOn = awake || now < this.busyUntil || panning || walks || wayIn || drawing || this.rate > 0 || (this.moving && !this.halted) || (this.shown >= 0 && this.lifted < 1);
    // Soft shadows are refreshed in one frame and the blur behind the panels in the next, so no frame has to do both. The last one before a rest does.
    this.even = !this.even;
    this.renderer.shadowMap.needsUpdate = (awake || this.dirty || this.owing) && (this.even || !goesOn);
    this.owing = (awake || this.dirty || this.owing) && !this.renderer.shadowMap.needsUpdate;
    this.dirty = false;
    this.paint(!this.even || !goesOn);
    if (goesOn) this.frame = requestAnimationFrame(this.tick);
    else this.asleep = true;
  };

  private paint(fresh: boolean) {
    this.renderer.render(this.scene, this.camera);
    this.onFrame(); // first the bubbles move, then the glass behind them is drawn
    this.glass.draw(this.renderer, this.renderer.domElement, fresh);
  }

  /** How busy everybody is, read from the capsules that are on their way right now. */
  private busy() {
    const t = this.clock, n = this.crew!.now;
    let reading = 0, paying = 0, weighed = 0, different = 0;
    if (this.moving) for (const trip of this.flow.trips.values()) {
      if (t > trip.split && t < trip.weigh) reading++;
      if (t > trip.weigh - 0.1 && t < trip.weigh + 0.35) { weighed++; if (trip.end !== "back") different++; }
      if (t > trip.out && t < trip.out + 3) paying++;
    }
    n.busy = reading; n.paying = paying;
    n.tilt = weighed ? 0.24 * (different / weighed) : 0;
  }

  /** The camera between outside and inside. */
  private travel(dt: number): boolean {
    const goal = this.walking ? 1 : 0, before = this.inside;
    this.inside = goal > this.inside ? Math.min(1, this.inside + dt / 1.5) : Math.max(0, this.inside - dt / 1.3);
    const t = smooth(this.inside), a = this.crane.camera, b = this.walk.camera, c = this.camera, f = this.free;
    if (this.inside > 0) { b.setViewOffset(this.width, this.height, -(f.left - f.right) / 2, -(f.top - f.bottom) / 2, this.width, this.height); b.updateMatrixWorld(); }
    const q = this.inside === 0 ? a : b;
    if (t === 0 || t === 1) { c.position.copy(q.position); c.quaternion.copy(q.quaternion); c.fov = q.fov; c.near = this.inside ? 0.06 : Math.max(0.3, a.near); c.far = 260; }
    else {
      c.position.lerpVectors(a.position, b.position, t);
      c.quaternion.slerpQuaternions(a.quaternion, b.quaternion, t);
      c.fov = a.fov + (b.fov - a.fov) * t; c.near = 0.1; c.far = 260;
    }
    c.setViewOffset(this.width, this.height, -(f.left - f.right) / 2, -(f.top - f.bottom) / 2, this.width, this.height);
    c.updateMatrixWorld();
    return before !== this.inside;
  }

  /** Draws fewer pixels if this device cannot keep up. */
  private measure(gap: number) {
    const s = this.stats, r = this.renderer.info.render;
    s.frames++; s.calls = r.calls; s.triangles = r.triangles; s.worst = Math.max(s.worst, gap);
    if (s.times.push(gap) > 900) s.times.splice(0, 300);
    const change = this.pace.frame(gap);
    if (change === "stop") this.onSlow();
    else if (change) { this.renderer.setPixelRatio(this.pace.ratio); this.renderer.setSize(this.width, this.height, false); }
  }

  /** Where on the screen is this point? Null if it lies behind the viewer. */
  project([x, y, z]: Point): { x: number; y: number; far: number } | null {
    const v = new Vector3(x, y, z), far = v.distanceTo(this.camera.position);
    v.project(this.camera);
    return v.z > 1 ? null : { x: ((v.x + 1) / 2) * this.width, y: ((1 - v.y) / 2) * this.height, far };
  }
  above(i: number) {
    const p = this.poseOf(i);
    if (!p) return null;
    const at = i === this.shown ? this.held(p).at : p.at;
    return this.project([at[0], at[1] + (i === this.shown ? 0.14 : 0.08), at[2]]);
  }
  actor(k: number): Actor | undefined { return this.crew?.actors[k]; }
  /** The robot with this job in this room. */
  agent(job: string, side: number): Actor | undefined { return this.crew?.actors.find((a) => a.job === job && a.side === side); }
  member(name: string): Actor | undefined { return this.crew?.member(name); }
  /** The recall crew: who is where, who speaks, and whether its worker has stopped. */
  gather(places: Record<Member, Place> | null, speaks: string | null, asleep: boolean) {
    const home: Record<Member, Place> = { investigator: "garden", challenger: "garden", examiner: "garden", correspondent: "garden", proofreader: "garden" };
    this.crew?.gather(places ?? home, speaks, asleep, this.reduced);
    this.wake(true);
  }
  private stampAt() { return -1.02; }

  poseOf(i: number): Pose | null {
    const trip = this.flow.trips.get(i);
    return trip ? this.flow.pose(trip, this.clock) : i < this.items.length ? { at: hole(i), along: [0, 0, 1], size: 1 } : null;
  }
  private held(p: Pose): Pose {
    const t = smooth(this.lifted), to = this.heldAt(p.at), a = t * Math.PI * 0.5, near = Math.min(1, t * 2.2), up = Math.max(0, t * 1.6 - 0.6);
    // first out of the pigeonhole, then up, while it turns to show its side
    return { at: [p.at[0] + (to[0] - p.at[0]) * up, p.at[1] + (to[1] - p.at[1]) * up, p.at[2] + (to[2] - p.at[2]) * near], along: [Math.sin(a), 0.1 * t, Math.cos(a)], size: p.size + (2.1 - p.size) * t };
  }

  private place() {
    if (!this.plain || !this.fine) return;
    const m = new Matrix4(), q = new Quaternion(), at = new Vector3(), to = new Vector3(), s = new Vector3(), cam = this.camera, look = new Matrix4().multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse);
    const perMetre = this.height / (2 * Math.tan((cam.fov * Math.PI) / 360)), all: { p: Pose; tint: Point; glow: number; d: number; goes: boolean }[] = [], t = this.clock, tilt = this.crew!.tilted;
    const solo = this.flow.trips.size === 1 ? 1.32 : 1; // a capsule that travels alone is drawn larger, so that it is easy to follow
    const add = (p: Pose, mark: Mark, shine: number, goes = false) => {
      at.set(...p.at);
      const d = at.distanceTo(cam.position);
      at.applyMatrix4(look);
      if (Math.abs(at.x) > 1.1 || Math.abs(at.y) > 1.1) { if (Math.abs(p.along[2]) === 1) return; }
      all.push({ p, tint: TINT[mark], glow: shine, d: perMetre * p.size / d, goes });
    };
    for (let i = 0; i < this.items.length; i++) {
      let p = this.poseOf(i);
      if (!p) continue;
      const trip = this.flow.trips.get(i), near = this.near.has(i);
      if (trip && t > trip.weigh - 0.2 && t < trip.merge + 0.2) { // it lies on a pan, and the pans move
        const k = Math.min(1, (t - trip.weigh + 0.2) / 0.2, (trip.merge + 0.2 - t) / 0.2), y = H.scale.arm * Math.sin(tilt) * k;
        const twin = this.flow.twin(trip, t);
        p.at[1] += y;
        if (twin) { twin.at[1] -= y; add(twin, t >= trip.weigh ? this.marks[i]! : "person", 0, true); }
      } else if (trip) { const twin = this.flow.twin(trip, t); if (twin) { twin.size *= solo; add(twin, "person", solo > 1 ? 0.35 : 0, true); } }
      if (trip && solo > 1 && t > trip.start && t < trip.still) p = { ...p, size: p.size * solo };
      if (i === this.shown) p = this.held(p);
      else if (near) p = { ...p, at: [p.at[0], p.at[1], p.at[2] + 0.05] };
      add(p, trip && t >= trip.weigh ? this.marks[i]! : "waiting", i === this.shown ? 0.12 : near ? 0.5 : trip && t >= trip.weigh ? 0.16 : solo > 1 && trip ? 0.35 : 0, i !== this.shown && trip !== undefined && ((t > trip.start && t < trip.still) || t > trip.out));
    }
    all.sort((a, b) => b.d - a.d);
    let fine = 0, plain = 0, going = 0;
    for (const { p, tint, glow: g, d, goes } of all) {
      const close = !goes && d > 130 && fine < FINE, which: Things = goes ? this.going! : close ? this.fine : this.plain, k = goes ? going++ : close ? fine++ : plain++;
      m.compose(at.set(...p.at), q.setFromUnitVectors(X, to.set(...p.along).normalize()), s.setScalar(p.size));
      which.setMatrixAt(k, m);
      which.tint.setXYZW(k, tint[0], tint[1], tint[2], g);
    }
    this.fine.done(fine);
    this.plain.done(plain);
    this.going!.done(going);
  }

  private ray(px: number, py: number): [Vector3, Vector3] {
    const from = this.camera.position.clone();
    return [from, new Vector3((px / this.width) * 2 - 1, 1 - (py / this.height) * 2, 0.5).unproject(this.camera).sub(from).normalize()];
  }
  /** What is under this place on the screen? */
  pick(px: number, py: number): Hit {
    if (!this.crew) return null;
    const [from, dir] = this.ray(px, py), at = new Vector3(), pixel = (2 * Math.tan((this.camera.fov * Math.PI) / 360)) / this.height;
    /** How far away this ball is hit. Small ones may be missed by a few pixels. */
    const ball = (p: Point, r: number) => {
      at.set(...p).sub(from);
      const d = at.dot(dir);
      return d > 0 && at.addScaledVector(dir, -d).length() < Math.max(r, d * pixel * 5) ? d : Infinity;
    };
    let robot = -1, capsule = -1, far = Infinity, deep = Infinity;
    this.crew.actors.forEach((a, k) => { for (const y of [0.35, 0.75, 1.15]) { const d = ball([a.at[0], a.at[1] + y, a.at[2]], 0.3); if (d < far) { far = d; robot = k; } } });
    for (let i = 0; i < this.items.length; i++) { const p = this.poseOf(i), d = p ? ball(p.at, 0.075 * p.size) : Infinity; if (d < deep) { deep = d; capsule = i; } }
    if (ball([this.stampAt(), H.desk.high + 0.36, 0.1], 0.3) < Math.min(far, deep)) return { kind: "stamp" };
    if (capsule >= 0 && deep < far + 0.3) return { kind: "capsule", i: capsule };
    if (robot >= 0) return { kind: "robot", k: robot };
    const wall = (H.back + 0.033 - from.z) / dir.z, bx = from.x + dir.x * wall, by = from.y + dir.y * wall;
    if (this.walking || this.view.startsWith("room")) for (const [name, b] of Object.entries(H.boards)) if (Math.abs(bx - b.x) < b.wide / 2 && Math.abs(by - b.y) < b.high / 2) return { kind: "board", name: name as BoardName };
    if (this.walking) { const f = this.walk.ground(from, dir); return f && this.walk.free(...f) ? { kind: "floor", x: f[0], z: f[1] } : null; }
    const d = (H.front - 0.4 - from.z) / dir.z, x = from.x + dir.x * d, y = from.y + dir.y * d;
    for (const [name, r] of Object.entries(ROOMS)) if (x > r.from && x < r.to && y > H.floors[r.floor]! - 0.1 && y < H.floors[r.floor]! + H.high) return { kind: "room", room: name as RoomName };
    return null;
  }

  dispose() {
    this.closed = true;
    cancelAnimationFrame(this.frame);
    document.removeEventListener("visibilitychange", this.seen);
    removeEventListener("pointermove", this.touch);
    removeEventListener("keydown", this.touch);
    removeEventListener("scroll", this.touch, { capture: true });
    this.scene.traverse((o) => (o as unknown as { geometry?: { dispose(): void } }).geometry?.dispose());
    this.glass.dispose();
    this.renderer.dispose();
  }
}
