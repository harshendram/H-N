import { BufferAttribute, type BufferGeometry, type Vector3 } from "three";

/** The triangles from near to far for a viewer who looks in this direction. Sorted into drawers, so it takes a few milliseconds. */
export function nearFirst(index: Uint16Array | Uint32Array, at: ArrayLike<number>, dx: number, dz: number, drawers = 1024): Uint16Array | Uint32Array {
  const n = index.length / 3, far = new Float32Array(n);
  let low = Infinity, high = -Infinity;
  for (let i = 0; i < n; i++) {
    let nearest = Infinity;
    for (let k = 0; k < 3; k++) { const v = index[i * 3 + k]! * 3; nearest = Math.min(nearest, at[v]! * dx + at[v + 2]! * dz); }
    far[i] = nearest;
    low = Math.min(low, far[i]!); high = Math.max(high, far[i]!); // as stored, because rounding could otherwise lead below the first drawer
  }
  const start = new Uint32Array(drawers + 1), step = (drawers - 1) / (high - low || 1), out = index.slice();
  for (let i = 0; i < n; i++) start[Math.floor((far[i]! - low) * step) + 1]!++;
  for (let d = 1; d <= drawers; d++) start[d]! += start[d - 1]!;
  for (let i = 0; i < n; i++) { const to = start[Math.floor((far[i]! - low) * step)]!++ * 3; for (let k = 0; k < 3; k++) out[to + k] = index[i * 3 + k]!; }
  return out;
}

/** The nearest of the prepared directions. It changes only when another one is clearly nearer, so nothing flips back and forth. */
export function facing(x: number, z: number, now: number, sides: number): number {
  const turn = (Math.atan2(x, -z) / (2 * Math.PI)) * sides, off = Math.abs(((turn - now + sides * 1.5) % sides) - sides / 2);
  return now >= 0 && off < 0.62 ? now : (Math.round(turn) + sides) % sides;
}

/** Draws near things first, so that what stands behind them is never painted. This saves about a quarter of the work for the house. */
export class NearFirst {
  private orders: (BufferAttribute | undefined)[] = [];
  private now = -1;
  private plain: Uint16Array | Uint32Array;
  constructor(private geometry: BufferGeometry, private sides = 8) { this.plain = geometry.index!.array as Uint16Array | Uint32Array; }
  look(d: Vector3) {
    if (Math.abs(d.x) + Math.abs(d.z) < 0.05) return;
    const k = facing(d.x, d.z, this.now, this.sides);
    if (k === this.now) return;
    this.now = k;
    const a = (k / this.sides) * 2 * Math.PI;
    this.geometry.setIndex(this.orders[k] ??= new BufferAttribute(nearFirst(this.plain, this.geometry.getAttribute("position").array, Math.sin(a), -Math.cos(a)), 1));
  }
}
