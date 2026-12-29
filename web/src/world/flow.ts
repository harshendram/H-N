import P from "./plan.json";

/** Where every suitcase is at any moment. All of it is calculated, so the same recall always looks the same. */

export type End = "back" | "owed" | "person";
export type Spot = { lane: number; row: number; side: 0 | 1 };
export type Pose = { x: number; y: number; z: number; turn: number };
export type Trip = {
  bag: number; end: End; spot: Spot;
  lift: number; // leaves its place
  on: number; // lands on the tray
  off: number; // leaves the tray
  still: number; // stands at its new place
  scanned: number; // has passed both scanners
  track: 0 | 1; from: number; to: number; // places along the loop
  col: number; row: number;
};

const { half, near, far, height, slots, side, speed } = P.loop;
const R = (near - far) / 2, MID = (near + far) / 2, RUN = 2 * half, ARC = Math.PI * R;
export const LENGTH = 2 * RUN + 2 * ARC;
const PITCH = LENGTH / slots;
const mod = (a: number, b: number) => ((a % b) + b) % b;
const clamp = (v: number) => Math.min(1, Math.max(0, v));
const ease = (t: number) => t * t * (3 - 2 * t);
const glide = (t: number) => 1 - (1 - t) * (1 - t); // fast at first, then rolls to a stop

export const laneX = (lane: number) => (lane - (P.lanes.count - 1) / 2) * P.lanes.pitch;

export function spotPose({ lane, row, side: s }: Spot): Pose {
  const deep = (row + 0.5) * P.lanes.row;
  return { x: laneX(lane) + (s ? P.lanes.side : -P.lanes.side), y: P.lanes.low + (P.lanes.rise * deep) / (P.lanes.rows * P.lanes.row), z: P.lanes.front - deep, turn: 0 };
}

/** The loop runs right along the lanes, turns, and comes back through the scanners. */
export function loopPose(s: number, track: 0 | 1 | null): Pose {
  const d = mod(s, LENGTH), out = track === null ? 0 : track ? side : -side; // positive: towards the outside of the loop
  if (d < RUN) return { x: -half + d, y: height, z: far - out, turn: 0 };
  if (d < RUN + ARC) {
    const a = (d - RUN) / R;
    return { x: half + Math.sin(a) * (R + out), y: height, z: MID - Math.cos(a) * (R + out), turn: -a };
  }
  if (d < 2 * RUN + ARC) return { x: half - (d - RUN - ARC), y: height, z: near + out, turn: -Math.PI };
  const a = (d - 2 * RUN - ARC) / R;
  return { x: -half - Math.sin(a) * (R + out), y: height, z: MID + Math.cos(a) * (R + out), turn: -Math.PI - a };
}
const farAt = (x: number) => x + half;
const nearAt = (x: number) => RUN + ARC + (half - x);
const SCANNED = nearAt(P.scan.original - 0.9);

export function bedPose(end: "owed" | "person", col: number, row: number): Pose {
  const b = P[end], layer = Math.floor(row / b.rows); // if all places are taken, the next ones stand on top
  const deep = b.row * (b.rows - 0.5 - (row % b.rows)); // row 0 is the one nearest to the viewer
  return { x: b.left + (col + 0.5) * b.col, y: b.high + ((b.low - b.high) * deep) / (b.row * b.rows) + layer * 0.88, z: b.start + deep, turn: -2 * Math.PI };
}

/** Plans the trips. Trays never carry two suitcases on one side, and a suitcase waits until a free tray comes by. */
export class Flow {
  trips = new Map<number, Trip>();
  end = 0;
  private leaving = new Map<number, { from: number; belt: number; gate: number }>();
  private gateFree = 0;
  private busy: [number, number][][] = Array.from({ length: slots * 2 }, () => []);
  private stood = { owed: 0, person: 0 };

  release(bag: number, spot: Spot, end: End, now: number): Trip {
    const x = laneX(spot.lane), from = farAt(x);
    const place = end === "back" ? { col: 0, row: 0 } : this.place(end);
    const to = end === "back" ? from + LENGTH : nearAt(P[end].left + (place.col + 0.5) * P[end].col);
    const lifting = 0.45 + (spot.row * P.lanes.row) / 9;
    const ride = (to - from) / speed;
    // The first tray that reaches this lane after the suitcase could be there.
    const ready = now + lifting;
    const first = Math.floor(mod(from - speed * ready, LENGTH) / PITCH);
    let on = ready, seat = 0;
    search: for (let n = 0; ; n++) {
      const slot = mod(first - n, slots);
      on = ready + mod(from - slot * PITCH - speed * ready, LENGTH) / speed + (LENGTH / speed) * Math.floor(n / slots);
      for (const track of [spot.side, 1 - spot.side]) {
        seat = slot * 2 + track;
        if (this.busy[seat]!.every(([a, b]) => on + ride < a || on > b)) break search;
      }
    }
    const off = on + ride;
    this.busy[seat]!.push([on, off + 0.05]);
    const still = off + (end === "back" ? lifting : 0.35 + Math.max(1, P[end].rows - place.row) * 0.17);
    const trip: Trip = { bag, end, spot, lift: on - lifting, on, off, still, scanned: on + (SCANNED - from) / speed, track: (seat % 2) as 0 | 1, from, to, ...place };
    this.trips.set(bag, trip);
    this.end = Math.max(this.end, still);
    return trip;
  }

  private place(end: "owed" | "person") {
    const n = this.stood[end]++, { cols } = P[end];
    return { col: (n * 7) % cols, row: Math.floor(n / cols) }; // 7 spreads each row over the whole width
  }

  /** All results at once, for people who do not want to wait. */
  static still(trip: Trip): Pose {
    return trip.end === "back" ? spotPose(trip.spot) : bedPose(trip.end, trip.col, trip.row);
  }

  /** Approved payments: the suitcases leave their place, front rows first, and ride out through the gate. */
  leave(bags: number[], now: number) {
    const e = P.exit, going = bags.filter((b) => this.trips.has(b) && !this.leaving.has(b)).map((b) => this.trips.get(b)!);
    going.sort((a, b) => a.row - b.row || Flow.still(b).x - Flow.still(a).x);
    for (const t of going) {
      const p = Flow.still(t), slide = 0.25 + (e.z - p.z) / 3.2, ride = (e.gate - p.x) / e.speed;
      const start = Math.max(now, t.still) + t.row * 0.16;
      const gate = Math.max(start + slide + ride, this.gateFree);
      this.gateFree = gate + 0.7 / e.speed;
      this.leaving.set(t.bag, { from: gate - ride - slide, belt: gate - ride, gate });
      this.end = Math.max(this.end, gate + 0.4);
    }
  }
  left(now: number): number {
    let n = 0;
    for (const l of this.leaving.values()) if (now >= l.gate) n++;
    return n;
  }

  /** Nothing is returned for a suitcase that has left the hall. */
  pose(trip: Trip, now: number): Pose | null {
    const l = this.leaving.get(trip.bag);
    if (l && now > l.from) {
      const e = P.exit, p = Flow.still(trip);
      if (now > l.gate + 0.3) return null;
      if (now > l.belt) return { x: p.x + (now - l.belt) * e.speed, y: e.height, z: e.z, turn: 0 };
      const t = (now - l.from) / (l.belt - l.from), up = Math.sin(Math.PI * clamp(t * 1.4 - 0.4)) * 0.3;
      return { x: p.x, y: p.y + (e.height - p.y) * t + up, z: p.z + (e.z - p.z) * ease(t), turn: 0 };
    }
    if (now <= trip.lift) return spotPose(trip.spot);
    if (now >= trip.still) return Flow.still(trip);
    if (now < trip.on) return hop(spotPose(trip.spot), loopPose(trip.from, trip.track), clamp((now - trip.lift) / (trip.on - trip.lift)));
    if (now < trip.off) return loopPose(trip.from + (now - trip.on) * speed, trip.track);
    const t = clamp((now - trip.off) / (trip.still - trip.off));
    if (trip.end === "back") return hop(spotPose(trip.spot), loopPose(trip.to, trip.track), 1 - t);
    const a = loopPose(trip.to, trip.track), b = bedPose(trip.end, trip.col, trip.row), g = glide(t);
    return { x: a.x, y: a.y + (b.y - a.y) * g, z: a.z + (b.z - a.z) * g, turn: a.turn + (b.turn - a.turn) * ease(clamp(t * 1.5)) };
  }
}

/** Up over the suitcases in front, forward, and down onto the tray. */
function hop(a: Pose, b: Pose, t: number): Pose {
  const up = ease(clamp(Math.min(t, 1 - t) * 4.2)), g = ease(t);
  return { x: a.x + (b.x - a.x) * ease(clamp(t * 1.6 - 0.6)), y: a.y + (b.y - a.y) * g + up * 1.05, z: a.z + (b.z - a.z) * g, turn: b.turn * g };
}

/** Day by day into the lanes. Up to 31 different days; the first row stands at the front. */
export function lanes(days: string[]): { spots: Spot[]; names: string[] } {
  const names = [...new Set(days)].sort();
  const first = names[0] ? Date.parse(names[0]) : 0, span = names.length ? (Date.parse(names.at(-1)!) - first) / 864e5 + 1 : 0;
  const month = names[0]?.slice(0, 7);
  const oneMonth = names.every((d) => d.slice(0, 7) === month);
  const laneOf = (d: string) => (oneMonth ? Number(d.slice(8)) - 1 : span <= P.lanes.count ? (Date.parse(d) - first) / 864e5 : names.indexOf(d));
  const filled = new Map<number, number>();
  const spots = days.map((d) => {
    const lane = Math.min(P.lanes.count - 1, laneOf(d)), n = filled.get(lane) ?? 0;
    filled.set(lane, n + 1);
    return { lane, row: Math.floor(n / 2), side: (n % 2) as 0 | 1 };
  });
  return { spots, names };
}

export const trayPose = (slot: number, now: number): Pose => loopPose(slot * PITCH + speed * now, null);
export const TRAYS = slots;
