import { BoxGeometry, BufferAttribute, BufferGeometry, Color, CustomToneMapping, DirectionalLight, DynamicDrawUsage, InstancedMesh, Matrix4, Mesh, MeshBasicMaterial, PCFShadowMap, Quaternion, Scene, ShaderMaterial, Vector2, Vector3, WebGLRenderer } from "three";
import type { Mark } from "../Field";
import { Crane, type Free, type Shot } from "./camera";
import { Flow, lanes, spotPose, TRAYS, trayPose, type End, type Pose, type Spot } from "./flow";
import { Hall, kinds, MOVING, STILL, Things, type Kinds, type Time } from "./hall";
import { Pace } from "./pace";
import { PHONE } from "./pack";
import type { Words } from "./paint";
import P from "./plan.json";

export type Bag = { id: string; person: string; day: string };
type Cargo = "suitcases" | "freight";
export type View = "arrive" | "board" | "sorting" | "result" | "gate";

const SHOTS: Record<View, Shot> = {
  arrive: { at: [4.5, 1.7, -4.2], wide: 30, tall: 15, side: 33, up: 19 },
  board: { at: [P.board.x, P.board.y - 0.4, P.board.z], wide: 16, tall: 8.5, side: -9, up: 7 },
  sorting: { at: [3.0, 0.6, -2.9], wide: 49.5, tall: 27.5, side: 6, up: 38 },
  result: { at: [-4.0, 2.6, -1.6], wide: 32.5, tall: 21, side: -9, up: 24 },
  gate: { at: [14.6, 1.0, 7.6], wide: 23, tall: 12.5, side: -33, up: 24 },
};
// On a phone the picture is about as wide as high: closer, and more from the side.
const UPRIGHT: Record<View, Shot> = {
  arrive: { at: [4.5, 2.4, -5.0], wide: 24, tall: 20, side: 36, up: 21 },
  board: { at: [P.board.x, P.board.y - 0.6, P.board.z], wide: 14.6, tall: 7, side: -6, up: 6 },
  sorting: { at: [4.6, 0.8, -0.6], wide: 34, tall: 28, side: 27, up: 37 },
  result: { at: [-1.6, 2.4, -1.0], wide: 22, tall: 20, side: -12, up: 25 },
  gate: { at: [16.2, 1.0, 8.2], wide: 16.5, tall: 13, side: -35, up: 25 },
};

const TINTS = {
  suitcases: ["#c7b189", "#6f7a55", "#2f4460", "#74333c", "#474d52", "#8f7c65", "#a3b0ad", "#d8d2c4"],
  freight: ["#c9a173", "#c39a6b", "#cfa97d", "#bd9565"],
};
const STRAP: Partial<Record<Mark, string>> = { same: "#51625f", direct: "#1c78ea", knock_on: "#f2641c", person: "#ffffff" };
const FINE = PHONE ? 10 : 26, CLOSE = PHONE ? 24 : 64; // so many suitcases may be drawn in full detail, in the hall and next to a chosen one

/** The same number for the same text, so that a suitcase always looks the same. */
function hash(text: string): number {
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619);
  return h >>> 0;
}
/** A colour as bytes. Square roots of linear light, as the material expects. */
function bytes(hex: string): [number, number, number] {
  const c = new Color(hex);
  return [c.r, c.g, c.b].map((v) => Math.round(Math.sqrt(v) * 255)) as [number, number, number];
}

/** Lies directly in front of the camera where panels cover the picture. Nothing behind it has to be calculated. */
class Curtain extends Mesh<BufferGeometry, ShaderMaterial> {
  constructor() {
    const g = new BufferGeometry();
    g.setAttribute("position", new BufferAttribute(new Float32Array(24), 3));
    g.setIndex([0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7]);
    super(g, new ShaderMaterial({ vertexShader: "void main() { gl_Position = vec4( position.xy, -1.0, 1.0 ); }", fragmentShader: "void main() { gl_FragColor = vec4( 0.5, 0.5, 0.5, 1.0 ); }" }));
    this.renderOrder = -10;
    this.frustumCulled = false;
  }
  draw(width: number, height: number, panels: Panel[]) {
    const p = this.geometry.getAttribute("position") as BufferAttribute;
    for (let k = 0; k < 2; k++) {
      const r = panels[k] ?? { left: 0, top: 0, right: 0, bottom: 0 }, x0 = (r.left / width) * 2 - 1, x1 = (r.right / width) * 2 - 1, y0 = 1 - (r.bottom / height) * 2, y1 = 1 - (r.top / height) * 2;
      [[x0, y0], [x1, y0], [x1, y1], [x0, y1]].forEach(([x, y], i) => p.setXYZ(k * 4 + i, x!, y!, 0));
    }
    p.needsUpdate = true;
  }
}
export type Panel = { left: number; top: number; right: number; bottom: number };

export class Stage {
  readonly renderer: WebGLRenderer;
  readonly crane = new Crane();
  readonly hall: Hall;
  private scene = new Scene();
  /** The hall never moves, so its shadow is drawn once. The second light draws only the shadows of the suitcases, and gives no light. */
  private sun = new DirectionalLight();
  private shades = new DirectionalLight(0, 0);
  private kit: Kinds | null = null;
  private fine: Things[] = [];
  private light: Things[] = [];
  private curtain = new Curtain();
  private trays: Things | null = null;
  private shade: InstancedMesh | null = null; // one plain box per suitcase, only for shadows
  private bags: Bag[] = [];
  private looks: { kind: number; tint: [number, number, number] }[] = [];
  private spots: Spot[] = [];
  private marks: Mark[] = [];
  private flow = new Flow();
  private clock = 0;
  private rate = 0;
  private tempo = 1;
  private halted = false;
  private asleep = true;
  private closed = false;
  private frame = 0;
  private last = 0;
  private dirty = true;
  private arrived = true;
  private upright = false;
  private view: View = "arrive";
  private pace: Pace;
  private shown = -1; // the suitcase that is held up
  private lifted = 0;
  private near = new Set<number>(); // suitcases of the person under the pointer
  private left = 0;
  private width = 1;
  private height = 1;
  private jump = true;
  private first = true;
  stats = { frames: 0, worst: 0, times: [] as number[], calls: 0, triangles: 0 };
  onArrived: () => void = () => {};
  onFrame: () => void = () => {};
  onSlow: () => void = () => {};
  onLeft: (n: number) => void = () => {};

  constructor(canvas: HTMLCanvasElement, private reduced: boolean) {
    const r = this.renderer = new WebGLRenderer({ canvas, antialias: true, alpha: false, powerPreference: "high-performance" });
    this.pace = new Pace(Math.min(devicePixelRatio, PHONE ? 1.75 : 1.5), PHONE ? 1 : 0.75);
    r.setPixelRatio(this.pace.ratio);
    r.toneMapping = CustomToneMapping;
    r.toneMappingExposure = 1.12;
    r.shadowMap.enabled = true;
    r.shadowMap.type = PCFShadowMap;
    r.shadowMap.autoUpdate = false;
    this.hall = new Hall(r);
    const [x, y, z] = P.sun as [number, number, number], far = 45 / Math.hypot(x, y, z);
    for (const l of [this.sun, this.shades]) {
      l.position.set(-x * far, -y * far + 2, -z * far - 3);
      l.target.position.set(0, 2, -3);
      l.castShadow = true;
      l.shadow.bias = -0.0006;
      l.shadow.normalBias = 0.025;
      l.shadow.radius = 1.6;
      this.fitShadow(l);
    }
    this.sun.shadow.camera.layers.set(STILL);
    this.sun.shadow.autoUpdate = false;
    this.sun.shadow.needsUpdate = true;
    this.shades.shadow.camera.layers.set(MOVING);
    this.shades.shadow.mapSize.copy(PHONE ? new Vector2(1024, 672) : new Vector2(2048, 1344));
    this.sun.shadow.mapSize.copy(PHONE ? new Vector2(1536, 1024) : new Vector2(2560, 1664));
    this.scene.add(this.sun, this.sun.target, this.shades, this.shades.target, this.hall.group, this.curtain);
    canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); cancelAnimationFrame(this.frame); this.asleep = true; });
    canvas.addEventListener("webglcontextrestored", () => { this.sun.shadow.needsUpdate = true; this.wake(true); });
    document.addEventListener("visibilitychange", this.seen);
    this.crane.go(SHOTS.arrive);
  }

  private seen = () => { if (!document.hidden) this.wake(true); };

  /** The shadow picture covers exactly the hall, seen from the sun. */
  private fitShadow(light: DirectionalLight) {
    const cam = light.shadow.camera, view = new Matrix4().lookAt(light.position, light.target.position, new Vector3(0, 1, 0)).setPosition(light.position).invert();
    const H = P.hall, low = new Vector3(Infinity, Infinity, Infinity), high = low.clone().negate();
    for (const x of [H.left - 0.5, H.right + 0.5]) for (const [y, z] of [[0, H.back - 0.5], [10.2, H.back - 0.5], [10.2, -10], [4.8, H.front], [0, H.front]]) {
      const p = new Vector3(x, y, z).applyMatrix4(view);
      low.min(p);
      high.max(p);
    }
    Object.assign(cam, { left: low.x, right: high.x, bottom: low.y, top: high.y, near: -high.z - 1, far: -low.z + 1 });
    cam.updateProjectionMatrix();
  }

  async open(time: Time, set: Cargo, onBytes?: (n: number) => void) {
    const [kit] = await Promise.all([this.load(set, onBytes), this.hall.open(time, onBytes)]);
    if (this.closed) return;
    this.trays = new Things(kit.tray, this.hall.bagMaterial, TRAYS);
    this.scene.add(this.trays);
    this.sunFor(time);
    this.crane.step(0, true);
  }
  private load(set: Cargo, onBytes?: (n: number) => void): Promise<Kinds> { return (this.loaded[set] ??= kinds(set, onBytes)); }
  private loaded: Partial<Record<Cargo, Promise<Kinds>>> = {};
  async time(time: Time) { await this.hall.light(time); this.sunFor(time); this.wake(true); }
  private sunFor(time: Time) {
    this.sun.color.set(time === "day" ? "#ffe6c6" : "#b3c4ea");
    this.sun.intensity = time === "day" ? 3.5 : 0.24;
    this.renderer.toneMappingExposure = time === "day" ? 1.12 : 1.25;
    this.renderer.setClearColor(time === "day" ? "#dfe4e3" : "#12181b", 1); // the ground colour of the page
  }

  private fill(set: Cargo) {
    for (const t of [...this.fine, ...this.light]) { this.scene.remove(t); t.geometry.dispose(); t.dispose(); }
    this.fine = this.light = [];
    if (this.shade) { this.scene.remove(this.shade); this.shade.geometry.dispose(); this.shade.dispose(); this.shade = null; }
    if (!this.kit || !this.bags.length) return;
    this.shade = new InstancedMesh(new BoxGeometry().translate(0, 0.5, 0), new MeshBasicMaterial(), this.bags.length);
    this.shade.instanceMatrix.setUsage(DynamicDrawUsage);
    this.shade.layers.set(MOVING);
    this.shade.castShadow = true;
    this.shade.frustumCulled = false;
    this.scene.add(this.shade);
    const tints = TINTS[set].map(bytes), dark = bytes("#4b5358"), crate = bytes("#6f9f97");
    this.looks = this.bags.map((b) => {
      const kind = hash(b.id) % this.kit!.sizes.length, tint = tints[hash(`${b.id}/colour`) % tints.length]!;
      return { kind, tint: set === "freight" && kind === 3 ? dark : set === "freight" && kind === 1 ? crate : tint };
    });
    const count = this.kit.sizes.map((_, k) => Math.max(1, this.looks.filter((l) => l.kind === k).length));
    this.fine = this.kit.fine.map((g, k) => new Things(g, this.hall.bagMaterial, Math.min(CLOSE, count[k]!)));
    this.light = this.kit.light.map((g, k) => new Things(g, this.hall.bagMaterial, count[k]!));
    this.scene.add(...this.fine, ...this.light);
  }

  /** Puts the decisions of one company into the hall. */
  async setBags(bags: Bag[], set: Cargo, words: Words) {
    const kit = await this.load(set);
    if (this.closed) return;
    this.kit = kit;
    this.bags = bags;
    const { spots } = lanes(bags.map((b) => b.day)), labels: string[] = [];
    this.spots = spots;
    spots.forEach((s, i) => { labels[s.lane] ??= String(Number(bags[i]!.day.slice(8))); });
    this.reset();
    this.hall.label(words, Array.from({ length: P.lanes.count }, (_, i) => labels[i] ?? ""));
    this.fill(set);
    if (this.first && !this.reduced) { // the camera comes in slowly, once
      const s = (this.upright ? UPRIGHT : SHOTS)[this.view];
      this.crane.go({ ...s, wide: s.wide * 1.35, tall: s.tall * 1.35, side: s.side - 16, up: s.up + 7 });
      this.crane.step(0, true);
      this.crane.go(s, 3.4);
      this.jump = false;
    }
    this.first = false;
    this.place();
    await this.renderer.compileAsync(this.scene, this.crane.camera);
    this.wake(true);
  }

  reset() {
    this.marks = this.bags.map(() => "waiting");
    this.flow = new Flow();
    this.clock = this.rate = this.left = 0;
    this.arrived = true;
    this.wake(true);
  }

  /** New results send their suitcases through the hall. Those already on their way keep moving. */
  setMarks(marks: Mark[]) {
    let some = false;
    marks.forEach((m, i) => {
      if (m === "waiting" || this.flow.trips.has(i)) return;
      const end: End = m === "same" ? "back" : m === "person" ? "person" : "owed";
      this.flow.release(i, this.spots[i]!, end, this.clock);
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
  setPaid(bags: number[]) {
    const before = this.flow.end;
    this.flow.leave(bags, this.clock);
    if (this.flow.end === before) return;
    this.hurry();
    if (this.reduced) this.skip();
    this.wake(true);
  }
  private hurry() { this.tempo = Math.min(2.2, Math.max(1, (this.flow.end - this.clock) / 20)); }
  /** Lets the belts wait, for as long as the camera looks at something else. */
  hold(seconds: number) { if (!this.reduced) this.holdUntil = performance.now() + seconds * 1000; }
  private holdUntil = 0;
  skip() { this.holdUntil = 0; this.clock = Math.max(this.clock, this.flow.end); this.rate = 0; this.dirty = true; this.wake(true); }
  get moving() { return this.clock < this.flow.end; }

  /** One of the two workers does the job. If it dies, its room goes dark and the belts stop. */
  workers(active: 0 | 1 | null, dead: 0 | 1 | null) {
    this.halted = dead !== null && active === null;
    (["cabin_a", "cabin_b"] as const).forEach((c, i) => this.hall.set(c, dead === i ? 0 : active === i ? 1.25 : 0.42));
    this.hall.set("beacon", dead !== null ? 0.9 : 0);
    for (const s of ["scan_a", "scan_b"]) this.hall.set(s, this.halted ? 0 : 0.9);
    this.wake(true);
  }

  look(view: View, seconds = 1.6) {
    this.view = view;
    this.shown = -1;
    this.crane.go((this.upright ? UPRIGHT : SHOTS)[view], seconds);
    this.wake(true);
  }
  /** Lifts one suitcase out of its row and goes close to it. */
  show(i: number) {
    const p = this.poseOf(i);
    if (!p || !this.kit) return;
    this.shown = i;
    this.lifted = this.reduced ? 1 : 0;
    this.crane.go({ at: [p.x, p.y + 1.22, p.z], wide: 3.3, tall: 2.3, side: 20, up: 13 }, 1.5);
    this.wake(true);
  }
  point(person: string | null) {
    const before = this.near.size;
    this.near.clear();
    if (person) this.bags.forEach((b, i) => { if (b.person === person) this.near.add(i); });
    if (before || this.near.size) this.wake(true);
  }

  size(width: number, height: number, free: Free) {
    this.width = width;
    this.height = height;
    this.upright = width - free.left - free.right < (height - free.top - free.bottom) * 1.15;
    this.renderer.setSize(width, height, false);
    this.crane.size(width, height, free);
    if (this.shown < 0) this.crane.go((this.upright ? UPRIGHT : SHOTS)[this.view], this.jump ? 0.01 : 1.2);
    this.wake(true);
  }

  /** Which parts of the picture are hidden behind panels? */
  cover(panels: Panel[]) { this.curtain.draw(this.width, this.height, panels); this.wake(); }

  wake(dirty = false) {
    this.dirty ||= dirty;
    if (!this.asleep || this.closed || !this.kit) return;
    this.asleep = false;
    this.last = 0;
    this.frame = requestAnimationFrame(this.tick);
  }

  private tick = (now: number) => {
    const gap = this.last ? now - this.last : 1000 / 60;
    this.last = now;
    const dt = Math.min(0.05, gap / 1000), goal = this.moving && !this.halted && now > this.holdUntil ? 1 : 0;
    this.rate = goal || this.rate > 0.01 ? this.rate + (goal - this.rate) * (1 - Math.exp(-dt * (goal ? 3 : 5))) : 0;
    if (this.rate) { this.clock += dt * this.rate * this.tempo; this.dirty = true; }
    if (!this.arrived && !this.moving) { this.arrived = true; this.onArrived(); }
    const left = this.flow.left(this.clock);
    if (left !== this.left) { this.left = left; this.onLeft(left); }
    if (this.shown >= 0 && this.lifted < 1) { this.lifted = Math.min(1, this.lifted + dt / 1.3); this.dirty = true; }
    const flaps = this.hall.board.step(this.reduced ? 9 : dt);
    const panning = this.crane.step(dt, this.reduced || this.jump);
    this.jump = false;
    if (this.dirty || panning) this.place();
    this.renderer.shadowMap.needsUpdate = this.dirty;
    this.dirty = false;
    this.renderer.render(this.scene, this.crane.camera);
    this.measure(gap);
    this.onFrame();
    if (panning || flaps || this.rate || (this.moving && !this.halted) || (this.shown >= 0 && this.lifted < 1)) this.frame = requestAnimationFrame(this.tick);
    else this.asleep = true;
  };

  /** Draws fewer pixels if this device cannot keep up. */
  private measure(gap: number) {
    const s = this.stats, r = this.renderer.info.render;
    s.frames++; s.calls = r.calls; s.triangles = r.triangles; s.worst = Math.max(s.worst, gap);
    if (s.times.push(gap) > 900) s.times.splice(0, 300);
    const change = this.pace.frame(gap);
    if (change === "stop") this.onSlow();
    else if (change) { this.renderer.setPixelRatio(this.pace.ratio); this.renderer.setSize(this.width, this.height, false); }
  }

  /** Where on the screen is the top of this suitcase? */
  above(i: number): { x: number; y: number } | null {
    const p = this.poseOf(i);
    if (!p || !this.kit) return null;
    const v = new Vector3(p.x, p.y + this.kit.sizes[this.looks[i]!.kind]![1] + 0.16, p.z);
    if (i === this.shown) v.y += 0.92 * this.lifted * this.lifted * (3 - 2 * this.lifted);
    v.project(this.crane.camera);
    return { x: ((v.x + 1) / 2) * this.width, y: ((1 - v.y) / 2) * this.height };
  }

  poseOf(i: number): Pose | null {
    const trip = this.flow.trips.get(i);
    return trip ? this.flow.pose(trip, this.clock) : spotPose(this.spots[i]!);
  }

  private place() {
    if (!this.kit) return;
    const m = new Matrix4(), q = new Quaternion(), up = new Vector3(0, 1, 0), at = new Vector3(), one = new Vector3(1, 1, 1), cam = this.crane.camera;
    if (this.trays) {
      for (let k = 0; k < TRAYS; k++) {
        const p = trayPose(k, this.clock);
        this.trays.setMatrixAt(k, m.compose(at.set(p.x, p.y, p.z), q.setFromAxisAngle(up, p.turn), one));
      }
      this.trays.done(TRAYS);
    }
    if (!this.light.length) return;
    const poses: (Pose | null)[] = [], close: [number, number][] = [], seen: boolean[] = [], look = new Matrix4().multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse);
    const perMetre = this.height / (2 * Math.tan((cam.fov * Math.PI) / 360));
    for (let i = 0; i < this.bags.length; i++) {
      const p = this.poseOf(i);
      poses.push(p);
      if (!p) continue;
      if (i === this.shown) {
        const t = this.lifted * this.lifted * (3 - 2 * this.lifted);
        p.y += 0.92 * t;
        p.turn += (1 - (1 - t) ** 2) * Math.PI * 2;
      } else if (this.near.has(i)) p.y += 0.07;
      const d = at.set(p.x, p.y, p.z).distanceTo(cam.position);
      at.applyMatrix4(look);
      seen[i] = Math.abs(at.x) < 1.15 && at.y > -1.35 && at.y < 1.15;
      if (i === this.shown) close.push([0, i]);
      else if (seen[i] && perMetre / d > 100) close.push([d, i]);
    }
    const fine = new Set(close.sort((a, b) => a[0] - b[0]).slice(0, this.shown >= 0 ? CLOSE : FINE).map((c) => c[1]));
    const n = { fine: this.fine.map(() => 0), light: this.light.map(() => 0) };
    const box = new Matrix4();
    let boxes = 0;
    for (let i = 0; i < this.bags.length; i++) {
      const p = poses[i];
      if (!p) continue;
      const { kind, tint } = this.looks[i]!, [w, h, deep] = this.kit.sizes[kind]!;
      m.compose(at.set(p.x, p.y, p.z), q.setFromAxisAngle(up, p.turn), one);
      this.shade!.setMatrixAt(boxes++, box.copy(m).scale(at.set(w * 0.9, h * 0.95, deep * 0.86)));
      if (!seen[i] && i !== this.shown) continue;
      const which = fine.has(i) ? "fine" : "light", things = this[which][kind]!, at4 = n[which][kind]!++;
      things.setMatrixAt(at4, m);
      things.tint.setXYZW(at4, tint[0] / 255, tint[1] / 255, tint[2] / 255, this.near.has(i) ? 1 : 0);
      const trip = this.flow.trips.get(i), strap = trip && this.clock >= trip.scanned ? STRAP[this.marks[i]!] : undefined;
      const c = strap ? (this.straps[strap] ??= bytes(strap)) : null;
      things.strap.setXYZW(at4, c ? c[0] / 255 : 0, c ? c[1] / 255 : 0, c ? c[2] / 255 : 0, c ? 1 : 0);
    }
    this.shade!.count = boxes;
    this.shade!.instanceMatrix.needsUpdate = true;
    this.fine.forEach((t, k) => t.done(n.fine[k]!));
    this.light.forEach((t, k) => t.done(n.light[k]!));
  }
  private straps: Record<string, [number, number, number]> = {};

  /** Which suitcase is under this place on the screen? */
  pick(px: number, py: number): number {
    if (!this.kit) return -1;
    const cam = this.crane.camera, from = cam.position, to = new Vector3((px / this.width) * 2 - 1, 1 - (py / this.height) * 2, 0.5).unproject(cam).sub(from).normalize();
    let best = Infinity, found = -1;
    for (let i = 0; i < this.bags.length; i++) {
      const p = this.poseOf(i);
      if (!p) continue;
      const [w, h, d] = this.kit.sizes[this.looks[i]!.kind]!, c = Math.cos(p.turn), s = Math.sin(p.turn);
      const ox = from.x - p.x, oy = from.y - p.y, oz = from.z - p.z;
      const o = [ox * c - oz * s, oy, ox * s + oz * c], v = [to.x * c - to.z * s, to.y, to.x * s + to.z * c];
      const low = [-w / 2 - 0.03, 0, -d / 2 - 0.05], high = [w / 2 + 0.03, h + 0.1, d / 2 + 0.05];
      let a = 0, b = best;
      for (let k = 0; k < 3 && a <= b; k++) {
        const t0 = (low[k]! - o[k]!) / v[k]!, t1 = (high[k]! - o[k]!) / v[k]!;
        a = Math.max(a, Math.min(t0, t1));
        b = Math.min(b, Math.max(t0, t1));
      }
      if (a <= b) { best = a; found = i; }
    }
    return found;
  }

  dispose() {
    this.closed = true;
    cancelAnimationFrame(this.frame);
    document.removeEventListener("visibilitychange", this.seen);
    this.scene.traverse((o) => (o as unknown as { geometry?: { dispose(): void } }).geometry?.dispose());
    this.renderer.dispose();
  }
}
