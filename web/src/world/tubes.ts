import H from "./house.json";

/**
 * Where every decision is at any moment. All of it is calculated from the time, so the same recall always looks the same.
 *
 * A capsule leaves its pigeonhole and is drawn into the tube. Below the ceiling it parts: the capsule goes past the agents who read
 * the original text, its twin past the same agents with the corrected text. Both land on the scales in the same moment. Then there is
 * only one capsule again, and it goes where its result says.
 */
export type Point = [x: number, y: number, z: number];
export type End = "back" | "owed" | "person";
export type Pose = { at: Point; along: Point; size: number }; // the axis of the capsule, and how large it is drawn
export type Trip = { bag: number; end: End; start: number; split: number; weigh: number; merge: number; still: number; place: number; out: number }; // seconds; `out` is when it leaves for the cashier

const { archive: A, recalled: R } = H.racks, T = H.tubes as unknown as Record<"draw" | "left" | "right" | "down" | "back" | "paid", Point[]>;
export const PLACES = A.cols * A.rows;
const SPEED = 6.4, GAP = 0.062, REST = 0.2, SLIDE = 0.24;
const clamp = (v: number) => Math.min(1, Math.max(0, v));
const ease = (t: number) => t * t * (3 - 2 * t);
const mix = (a: Point, b: Point, t: number): Point => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
const minus = (a: Point, b: Point): Point => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const long = (a: Point) => Math.hypot(...a);
const unit = (a: Point): Point => { const l = long(a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };

/** Rounds the corners of a path, exactly as `bent` in art/house.py does for the glass. */
export function bent(points: Point[], r: number, steps = 7): Point[] {
  const out = [points[0]!];
  for (let i = 1; i < points.length - 1; i++) {
    const [a, b, c] = [points[i - 1]!, points[i]!, points[i + 1]!], u = minus(a, b), v = minus(c, b), k = Math.min(r, 0.49 * long(u), 0.49 * long(v));
    const s = mix(b, a, k / long(u)), e = mix(b, c, k / long(v));
    for (let j = 0; j <= steps; j++) { const t = j / steps; out.push(mix(mix(s, b, t), mix(b, e, t), t)); }
  }
  out.push(points.at(-1)!);
  return out;
}

class Path {
  readonly points: Point[];
  readonly length: number;
  private sums: number[] = [0];
  constructor(corners: Point[]) {
    this.points = bent(corners, H.bend);
    for (let i = 1; i < this.points.length; i++) this.sums.push(this.sums[i - 1]! + long(minus(this.points[i]!, this.points[i - 1]!)));
    this.length = this.sums.at(-1)!;
  }
  at(s: number): Pose {
    let i = 1;
    while (i < this.sums.length - 1 && this.sums[i]! < s) i++;
    const a = this.points[i - 1]!, b = this.points[i]!, from = this.sums[i - 1]!, t = clamp((s - from) / (this.sums[i]! - from || 1));
    return { at: mix(a, b, t), along: unit(minus(b, a)), size: 1.5 };
  }
}
export const PATHS = Object.fromEntries(Object.entries(T).map(([k, p]) => [k, new Path(p)])) as Record<keyof typeof T, Path>;
const { draw: DRAW, left: LEFT, right: RIGHT, down: DOWN, back: BACK, paid: PAID } = PATHS;

/** The pigeonhole of the n-th decision: time runs from left to right, and within a column from below. */
export function hole(n: number): Point {
  const col = Math.floor(n / A.rows) % A.cols, row = n % A.rows;
  return [A.left + (col + 0.5) * A.col, A.low + (row + 0.5) * A.row, A.z];
}
/** Places on the shelf next to your desk. If all are taken, the next ones stand in front of the first. */
export function shelf(n: number): Point {
  const layer = Math.floor(n / (R.cols * R.rows)), k = n % (R.cols * R.rows);
  return [R.left + ((k % R.cols) + 0.5) * R.col, R.low + (Math.floor(k / R.cols) + 0.5) * R.row, R.z + layer * 0.21];
}
/** Places on the tray on your desk, for decisions that are unclear. */
export function tray(n: number): Point {
  const t = H.tray, k = n % (t.cols * t.rows), layer = Math.floor(n / (t.cols * t.rows));
  return [t.x + ((k % t.cols) - (t.cols - 1) / 2) * t.col, t.y + layer * 0.1, t.z + (Math.floor(k / t.cols) - (t.rows - 1) / 2) * t.row];
}
const homeOf = (t: Trip) => (t.end === "back" ? hole(t.bag) : t.end === "owed" ? shelf(t.place) : tray(t.place));
const IN: Point = [0, 0, 1]; // capsules on shelves point at the viewer

const S = H.scale, PAN_Y = H.floors[1]! + S.pan + 0.05;
const pan = (side: -1 | 1): Point => [side * S.arm, PAN_Y, S.z];
const FUNNEL = H.funnel as Point, MOUTH = T.draw[0]!, SLOT = T.paid[0]!;
const JUNCTION = FUNNEL[1] - T.back[0]![1]; // so far down the last tube, the way back to the archive begins

/** A capsule that flies: along a bent line from one place to another. */
function fly(a: Point, da: Point, b: Point, db: Point, t: number, size: [number, number], axis?: [Point, Point]): Pose {
  const e = t, u = 1 - e, p1: Point = [a[0] + da[0], a[1] + da[1], a[2] + da[2]], p2: Point = [b[0] - db[0], b[1] - db[1], b[2] - db[2]];
  const w = [u * u * u, 3 * u * u * e, 3 * u * e * e, e * e * e], at = [0, 1, 2].map((k) => w[0]! * a[k]! + w[1]! * p1[k]! + w[2]! * p2[k]! + w[3]! * b[k]!) as Point;
  const v = [0, 1, 2].map((k) => 3 * u * u * (p1[k]! - a[k]!) + 6 * u * e * (p2[k]! - p1[k]!) + 3 * e * e * (b[k]! - p2[k]!)) as Point;
  let along = unit(v);
  if (axis) { // leaves and arrives with a given axis
    const s = clamp(e * 3), q = clamp((1 - e) * 3), turn = (o: Point, k: number): Point => { const sign = o[0] * along[0] + o[1] * along[1] + o[2] * along[2] < 0 ? -1 : 1; return unit(mix([o[0] * sign, o[1] * sign, o[2] * sign], along, k)); };
    along = turn(axis[0], ease(s));
    along = turn(axis[1], ease(q));
  }
  return { at, along, size: size[0] + (size[1] - size[0]) * ease(e) };
}

const flight = (a: Point, b: Point) => 0.22 + long(minus(a, b)) / 8.5; // seconds
const front = (p: Point): Point => [p[0], p[1], p[2] + 0.34];
const TO_SPLIT = DRAW.length / SPEED, TO_PAN = LEFT.length / SPEED;
const NOZZLE = 0.2, TO_FUNNEL = 0.36;
const dropOf = (end: End) => (end === "back" ? JUNCTION : FUNNEL[1] - T.down[1]![1]) / SPEED;

/** Plans the trips of a recall. One capsule after the other enters the tube, so they never overlap in it. */
export class Flow {
  trips = new Map<number, Trip>();
  end = 0;
  private next = 0; // when the mouth of the tube is free again
  private nextOut = 0;
  private count = { owed: 0, person: 0 };

  release(bag: number, end: End, now: number) {
    if (this.trips.has(bag)) return;
    const from = hole(bag), reach = SLIDE + flight(front(from), MOUTH), mouth = Math.max(now + reach, this.next), start = mouth - reach;
    this.next = mouth + GAP;
    const split = mouth + TO_SPLIT, weigh = split + TO_PAN + NOZZLE, merge = weigh + REST;
    const t: Trip = { bag, end, start, split, weigh, merge, still: 0, place: end === "back" ? 0 : this.count[end]++, out: Infinity };
    const into = merge + TO_FUNNEL + dropOf(end), home = homeOf(t);
    t.still = end === "back" ? into + (-home[0] - 0) / SPEED + flight([home[0], T.back[0]![1], T.back[0]![2]], front(home)) + SLIDE : into + flight(T.down[1]!, front(home)) + SLIDE;
    this.trips.set(bag, t);
    this.end = Math.max(this.end, t.still);
  }

  /** Approved: they go through the machine of the cashier, one by one. */
  leave(bags: number[], now: number) {
    for (const b of bags) {
      const t = this.trips.get(b);
      if (!t || t.end !== "owed" || t.out < Infinity) continue;
      t.out = Math.max(now, this.nextOut, t.still + 0.3);
      this.nextOut = t.out + 0.09;
      this.end = Math.max(this.end, this.gone(t));
    }
  }
  /** When this capsule has left the house. */
  gone(t: Trip) { return t.out + SLIDE + flight(front(homeOf(t)), SLOT) + PAID.length / SPEED; }
  /** How many have passed the cashier at this time. */
  left(now: number) { let n = 0; for (const t of this.trips.values()) if (now >= t.out + SLIDE + flight(front(homeOf(t)), SLOT) + (H.slot[0]! - SLOT[0]) / SPEED) n++; return n; }

  /** The capsule itself. Null once it has left the house. */
  pose(t: Trip, now: number): Pose | null {
    const from = hole(t.bag);
    if (now <= t.start) return { at: from, along: IN, size: 1 };
    let s = now - t.start;
    if (s < SLIDE) return { at: mix(from, front(from), ease(s / SLIDE)), along: IN, size: 1 };
    s -= SLIDE;
    const first = flight(front(from), MOUTH);
    if (s < first) return fly(front(from), [0, 0, 0.5], [MOUTH[0], MOUTH[1], MOUTH[2]], [0, 0.75, 0], s / first, [1, 1.5], [IN, [0, 1, 0]]);
    if (now < t.split) return DRAW.at((now - (t.split - TO_SPLIT)) * SPEED);
    if (now < t.merge) return this.weighed(t, now, -1);
    s = now - t.merge;
    if (s < TO_FUNNEL) return fly(pan(-1), [0.2, 0.75, -0.3], FUNNEL, [0, -0.65, 0], s / TO_FUNNEL, [1.5, 1.5], [[1, 0, 0], [0, -1, 0]]);
    s -= TO_FUNNEL;
    if (s < dropOf(t.end)) return DOWN.at(s * SPEED);
    s -= dropOf(t.end);
    const home = homeOf(t);
    if (t.end === "back") {
      const run = -home[0] / SPEED, exit: Point = [home[0], T.back[0]![1], T.back[0]![2]], fall = flight(exit, front(home));
      if (s < run) return BACK.at(s * SPEED);
      s -= run;
      if (s < fall) return fly(exit, [-0.25, 0, 0.25], front(home), [0, -0.1, -0.2], s / fall, [1.5, 1], [[-1, 0, 0], IN]);
      return { at: mix(front(home), home, ease(clamp((s - fall) / SLIDE))), along: IN, size: 1 };
    }
    const exit = T.down[1]!, fall = flight(exit, front(home));
    if (now < t.out) {
      if (s < fall) return fly(exit, [0, -0.4, 0.35], front(home), t.end === "person" ? [0, -0.5, 0] : [0, 0, -0.3], s / fall, [1.5, 1.04], [[0, -1, 0], IN]);
      return { at: mix(front(home), home, ease(clamp((s - fall) / SLIDE))), along: IN, size: 1.04 };
    }
    s = now - t.out;
    if (s < SLIDE) return { at: mix(home, front(home), ease(s / SLIDE)), along: IN, size: 1.04 };
    s -= SLIDE;
    const over = flight(front(home), SLOT);
    if (s < over) return fly(front(home), [0, 0, 0.5], SLOT, [0.8, 0, 0], s / over, [1.04, 1.5], [IN, [1, 0, 0]]);
    s = (s - over) * SPEED;
    return s < PAID.length ? PAID.at(s) : null;
  }
  /** The twin that visits the agents with the corrected text. */
  twin(t: Trip, now: number): Pose | null { return now >= t.split && now < t.merge ? this.weighed(t, now, 1) : null; }

  private weighed(t: Trip, now: number, side: -1 | 1): Pose {
    const path = side < 0 ? LEFT : RIGHT, s = now - t.split;
    if (s < TO_PAN) return path.at(s * SPEED);
    const from = path.points.at(-1)!, f = clamp((s - TO_PAN) / NOZZLE);
    return fly(from, [-side * 0.22, 0.05, 0], pan(side), [0, -0.12, 0], f, [1.5, 1.5], [[1, 0, 0], [1, 0, 0]]);
  }
}
