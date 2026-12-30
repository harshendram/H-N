import { PerspectiveCamera, Vector3 } from "three";
import H from "./house.json";

/** Walking through the house: keys, a drag to look around, or a click on the floor. The two floors are joined by the lift. */
type Box = [x0: number, z0: number, x1: number, z1: number];
const BODY = 0.27, EYE = 1.56, STEP = 2.6, D = H.door, L = H.lift;
const c = H.counter, q = H.desk;
const THINGS: [Box[], Box[]] = [
  [
    [-H.side, H.back, -H.mid, -2.5], [-3.4, -1.7, -2.48, -1.05], [-6.0, 0.35, -4.45, 1.4], [-H.side, 1.0, -7.55, 2.1], [-6.65, -2.5, -6.05, -1.85], // shelves, intake, table, cabinet, ladder
    [-2.3, H.back, 1.05, -2.5], [q.x - q.wide / 2, q.z - q.deep / 2, q.x + q.wide / 2, q.z + q.deep / 2], [1.92, -1.55, 2.4, -1.05], [-0.75, 1.05, -0.15, 1.75], // shelf, desk, mouth, chair
    [3.9, -1.75, 6.5, -0.8], [3.78, 1.13, 6.12, 1.43], [H.side - 0.85, 0.35, H.side, 1.65], [6.5, -1.45, H.side, -1.15],
  ],
  [
    [-c.to - 0.1, c.back, -c.from + 0.1, c.front + 0.1], [c.from - 0.1, c.back, c.to + 0.1, c.front + 0.1], [-c.from, -0.3, -H.mid, 0.05], [H.mid, -0.3, c.from, 0.05], [-H.side, -0.4, -c.to, 0.1], [c.to, -0.4, H.side, 0.1],
    [-0.78, -0.93, 0.78, 0.63], [-1.8, -0.3, -1.4, 0.05], [1.4, -0.3, 1.8, 0.05], [-0.36, -2.6, 0.36, -1.85], [-6.6, H.back, -3.9, -2.66], [3.9, H.back, 6.6, -2.66],
  ],
];
const WALLS: Box[] = [-H.mid, H.mid].flatMap((x) => [[x - 0.08, H.back, x + 0.08, D.from], [x - 0.08, D.to, x + 0.08, H.front]] as Box[]);
const LIFT: Place = [L.x - 0.2, L.z + 1.0];
type Place = [x: number, z: number];
type Goal = { x: number; z: number } | { lift: 0 | 1 };

export class Walk {
  readonly camera = new PerspectiveCamera(62, 1, 0.05, 200);
  private upright = false;
  /** A phone held upright sees little to the sides. It gets a wider view and looks down a bit, so that there is floor to tap on. */
  shape(upright: boolean) { this.upright = upright; this.camera.fov = upright ? 76 : 62; }
  floor: 0 | 1 = 1;
  x = -0.6; z = 2.3; yaw = 0; pitch = -0.04;
  private vx = 0; private vz = 0;
  private wantYaw: number | null = null;
  private goals: Goal[] = [];
  private riding = -1; // 0 to 1 while the lift moves
  private keys = new Set<string>();
  private bob = 0;
  moved = 0; // metres, for the guide

  key(code: string, down: boolean): boolean {
    if (!/^(Key[WASDQE]|Arrow(Up|Down|Left|Right))$/.test(code)) return false;
    if (down) { this.keys.add(code); this.goals = []; this.wantYaw = null; } else this.keys.delete(code);
    return true;
  }
  release() { this.keys.clear(); }
  turn(dx: number, dy: number) { this.yaw += dx; this.pitch = Math.max(-0.9, Math.min(0.75, this.pitch + dy)); this.wantYaw = null; }

  place(x: number, z: number, floor: 0 | 1, yaw = 0) { Object.assign(this, { x, z, floor, yaw, vx: 0, vz: 0, riding: -1, wantYaw: null, pitch: this.upright ? -0.3 : -0.04, leaving: false }); this.goals = []; }

  /** Goes there by itself: around the furniture, through the doors, and with the lift if it is on the other floor. */
  go(x: number, z: number, floor: 0 | 1 = this.floor, yaw: number | null = null) {
    const goals: Goal[] = [], here: Place = [this.x, this.z];
    if (floor !== this.floor) {
      goals.push(...this.path(here, LIFT, this.floor), { lift: floor }, { x: LIFT[0], z: LIFT[1] }, ...this.path(LIFT, [x, z], floor));
    } else goals.push(...this.path(here, [x, z], floor));
    this.goals = goals;
    this.wantYaw = yaw;
  }
  /** The shortest way around the furniture: a search on a grid, then every corner that is not needed is left out. */
  private path(a: Place, b: Place, floor: 0 | 1): { x: number; z: number }[] {
    const S = 0.16, W = Math.ceil((2 * H.side) / S), D = Math.ceil((H.front - H.back) / S), at = (i: number): Place => [-H.side + ((i % W) + 0.5) * S, H.back + (Math.floor(i / W) + 0.5) * S];
    const open = Uint8Array.from({ length: W * D }, (_, i) => (this.free(...at(i), floor) ? 1 : 0));
    const nearest = (p: Place) => { let best = 0, far = Infinity; for (let i = 0; i < open.length; i++) if (open[i]) { const q = at(i), d = Math.hypot(q[0] - p[0], q[1] - p[1]); if (d < far) { far = d; best = i; } } return best; };
    const from = nearest(a), to = nearest(b), cost = new Float32Array(W * D).fill(Infinity), back = new Int32Array(W * D).fill(-1), todo = [to];
    cost[to] = 0;
    for (let k = 0; k < todo.length; k++) { // from the goal outwards, until nothing gets shorter
      const i = todo[k]!, c = i % W, r = Math.floor(i / W);
      for (let dr = -1; dr <= 1; dr++) for (let dc = -1; dc <= 1; dc++) {
        const j = (r + dr) * W + c + dc;
        if ((!dr && !dc) || c + dc < 0 || c + dc >= W || r + dr < 0 || r + dr >= D || !open[j] || !open[r * W + c + dc] || !open[(r + dr) * W + c]) continue;
        const next = cost[i]! + Math.hypot(dr, dc);
        if (next < cost[j]! - 1e-4) { cost[j] = next; back[j] = i; todo.push(j); }
      }
    }
    const way: Place[] = [a];
    for (let i = from; i >= 0 && way.length < 400; i = back[i]!) way.push(at(i));
    if (cost[from] === Infinity) return [];
    way.push(this.free(...b, floor) ? b : at(to));
    const clear = (p: Place, q: Place) => { const n = Math.ceil(Math.hypot(q[0] - p[0], q[1] - p[1]) / 0.05); for (let i = 0; i <= n; i++) if (!this.free(p[0] + ((q[0] - p[0]) * i) / n, p[1] + ((q[1] - p[1]) * i) / n, floor)) return false; return true; };
    const out: { x: number; z: number }[] = [];
    for (let i = 0; i < way.length - 1;) {
      let j = way.length - 1;
      while (j > i + 1 && !clear(way[i]!, way[j]!)) j--;
      out.push({ x: way[j]![0], z: way[j]![1] });
      i = j;
    }
    return out;
  }
  get busy() { return this.goals.length > 0 || this.riding >= 0; }

  /** Returns true while something changes. */
  step(dt: number): boolean {
    const k = this.keys, before = [this.x, this.z, this.yaw, this.pitch, this.floor].join();
    let ahead = (k.has("KeyW") || k.has("ArrowUp") ? 1 : 0) - (k.has("KeyS") || k.has("ArrowDown") ? 1 : 0), side = (k.has("KeyD") ? 1 : 0) - (k.has("KeyA") ? 1 : 0);
    const turn = (k.has("ArrowLeft") || k.has("KeyQ") ? 1 : 0) - (k.has("ArrowRight") || k.has("KeyE") ? 1 : 0);
    this.yaw += turn * 1.9 * dt;
    let wx = 0, wz = 0, high = this.floor as number;
    if (this.riding >= 0) {
      const g = this.goals[0] as { lift: 0 | 1 };
      this.riding += dt / 1.9;
      const t = Math.min(1, this.riding), e = t * t * (3 - 2 * t);
      high = g.lift ? e : 1 - e;
      if (t >= 1) { this.riding = -1; this.floor = g.lift; this.leaving = true; this.goals.shift(); }
    } else if (this.goals.length) {
      const g = this.goals[0]!;
      if ("lift" in g) {
        const d = Math.hypot(L.x - this.x, L.z - this.z);
        if (d < 0.06) this.riding = 0;
        else { wx = (L.x - this.x) / d; wz = (L.z - this.z) / d; const s = Math.min(1, d * 3); wx *= s; wz *= s; }
      } else {
        const dx = g.x - this.x, dz = g.z - this.z, d = Math.hypot(dx, dz), last = this.goals.length === 1;
        if (d < (last ? 0.06 : 0.22)) this.goals.shift();
        else { const s = last ? Math.min(1, d * 2.4 + 0.12) : 1; wx = (dx / d) * s; wz = (dz / d) * s; }
        if (d > 0.7 && (!last || this.wantYaw === null)) this.face(Math.atan2(-dx, -dz), dt, 3.2);
      }
      ahead = side = 0;
    } else {
      const l = Math.hypot(ahead, side) || 1, s = Math.sin(this.yaw), o = Math.cos(this.yaw);
      ahead /= l; side /= l;
      wx = -s * ahead + o * side; wz = -o * ahead - s * side;
    }
    if (this.wantYaw !== null && this.goals.length < 2) { if (Math.abs(this.face(this.wantYaw, dt, 3.4)) < 0.004 && !this.goals.length) this.wantYaw = null; this.pitch += (-0.05 - this.pitch) * Math.min(1, dt * 3); }
    const f = 1 - Math.exp(-dt * 9);
    this.vx += (wx * STEP - this.vx) * f;
    this.vz += (wz * STEP - this.vz) * f;
    if (Math.abs(this.vx) + Math.abs(this.vz) < 0.004) this.vx = this.vz = 0;
    const x0 = this.x, z0 = this.z;
    this.x += this.vx * dt;
    this.z += this.vz * dt;
    if (this.riding < 0 && !(this.goals[0] && "lift" in this.goals[0])) this.bump();
    const way = Math.hypot(this.x - x0, this.z - z0);
    this.moved += way;
    this.bob += way * 5.4;
    if (this.goals.length && way < 0.0004 && this.riding < 0 && ++this.stuck > 40) { this.goals = []; this.stuck = 0; } else if (way >= 0.0004) this.stuck = 0;
    const cam = this.camera, y = H.floors[0]! + (H.floors[1]! - H.floors[0]!) * high + EYE + Math.sin(this.bob) * 0.014;
    cam.position.set(this.x, y, this.z);
    cam.rotation.set(this.pitch, this.yaw, 0, "YXZ");
    return before !== [this.x, this.z, this.yaw, this.pitch, this.floor].join() || this.busy || this.vx !== 0 || this.vz !== 0 || k.size > 0;
  }
  private stuck = 0;
  private leaving = false; // still in the lift after a ride

  private face(yaw: number, dt: number, speed: number) {
    const gap = Math.atan2(Math.sin(yaw - this.yaw), Math.cos(yaw - this.yaw));
    this.yaw += gap * (1 - Math.exp(-dt * speed));
    return gap;
  }

  /** Nobody walks through walls and tables: whoever stands inside one is pushed out along the shortest way. */
  private bump() {
    this.x = Math.max(-H.side + BODY, Math.min(H.side - BODY, this.x));
    this.z = Math.max(H.back + BODY, Math.min(H.front - BODY - 0.05, this.z));
    if (this.leaving && (Math.abs(this.x - L.x) > L.r + BODY || Math.abs(this.z - L.z) > L.r + BODY)) this.leaving = false;
    const lift: Box[] = this.leaving ? [] : [[L.x - L.r, L.z - L.r, L.x + L.r, L.z + L.r]];
    for (let n = 0; n < 2; n++) for (const [x0, z0, x1, z1] of [...WALLS, ...THINGS[this.floor], ...lift]) {
      const nx = Math.max(x0, Math.min(x1, this.x)), nz = Math.max(z0, Math.min(z1, this.z)), dx = this.x - nx, dz = this.z - nz, d = Math.hypot(dx, dz);
      if (d >= BODY) continue;
      if (d > 1e-5) { this.x = nx + (dx / d) * BODY; this.z = nz + (dz / d) * BODY; continue; }
      const out = [this.x - x0, x1 - this.x, this.z - z0, z1 - this.z], i = out.indexOf(Math.min(...out));
      if (i === 0) this.x = x0 - BODY; else if (i === 1) this.x = x1 + BODY; else if (i === 2) this.z = z0 - BODY; else this.z = z1 + BODY;
    }
  }

  /** Can somebody stand here? */
  free(x: number, z: number, floor: 0 | 1 = this.floor): boolean {
    if (Math.abs(x) > H.side - BODY || z < H.back + BODY || z > H.front - BODY) return false;
    return ![...WALLS, ...THINGS[floor], [L.x - L.r, L.z - L.r, L.x + L.r, L.z + L.r] as Box].some(([x0, z0, x1, z1]) => Math.hypot(x - Math.max(x0, Math.min(x1, x)), z - Math.max(z0, Math.min(z1, z))) < BODY - 0.01);
  }
  /** Where does this line from the eye meet the floor? */
  ground(from: Vector3, dir: Vector3): [number, number] | null {
    const y = H.floors[this.floor]!, t = (y - from.y) / dir.y;
    if (!(t > 0) || t > 30) return null;
    const x = from.x + dir.x * t, z = from.z + dir.z * t;
    return Math.abs(x) < H.side && z > H.back && z < H.front ? [x, z] : null;
  }
}
