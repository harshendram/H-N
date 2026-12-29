import { PerspectiveCamera, Vector3 } from "three";

/** A view of the hall: what must fit into the free part of the screen, and from where it is seen (in degrees). */
export type Shot = { at: [number, number, number]; wide: number; tall: number; side: number; up: number };
export type Free = { left: number; top: number; right: number; bottom: number }; // pixels covered by panels

const RAD = Math.PI / 180;
type State = { x: number; y: number; z: number; side: number; up: number; far: number; left: number; top: number };
const KEYS = ["x", "y", "z", "side", "up", "far", "left", "top"] as const;

/** Moves between views like a camera on a crane: every value follows its goal on a critically damped spring. */
export class Crane {
  readonly camera = new PerspectiveCamera(26, 1, 1, 260);
  private now: State | null = null;
  private goal: State = { x: 0, y: 0, z: 0, side: 0, up: 0, far: 60, left: 0, top: 0 };
  private pace: State = { x: 0, y: 0, z: 0, side: 0, up: 0, far: 0, left: 0, top: 0 };
  private shot: Shot = { at: [0, 1, -3], wide: 50, tall: 24, side: 0, up: 32 };
  private free: Free = { left: 0, top: 0, right: 0, bottom: 0 };
  private width = 1;
  private height = 1;
  private lean = { x: 0, y: 0, wantX: 0, wantY: 0 };
  private seconds = 1.5;
  private target = new Vector3();

  size(width: number, height: number, free: Free) {
    this.width = width;
    this.height = height;
    this.free = free;
    this.camera.aspect = width / height;
    this.aim();
  }

  go(shot: Shot, seconds = 1.5) {
    this.shot = shot;
    this.seconds = seconds;
    this.aim();
  }

  /** A small sideways look that follows the pointer, from -1 to 1. */
  tilt(x: number, y: number) {
    this.lean.wantX = x;
    this.lean.wantY = y;
  }

  private aim() {
    const { free: f, shot: s, width: w, height: h } = this;
    const freeW = Math.max(120, w - f.left - f.right), freeH = Math.max(120, h - f.top - f.bottom);
    const perMetre = Math.min(freeW / s.wide, freeH / s.tall); // pixels
    const far = h / perMetre / (2 * Math.tan((this.camera.fov / 2) * RAD));
    this.goal = { x: s.at[0], y: s.at[1], z: s.at[2], side: s.side, up: s.up, far, left: (f.left - f.right) / 2, top: (f.top - f.bottom) / 2 };
  }

  /** Returns false once the camera stands still. */
  step(dt: number, jump = false): boolean {
    let moving = false;
    if (jump || !this.now) {
      this.now = { ...this.goal };
      for (const k of KEYS) this.pace[k] = 0;
    } else {
      const w = 4.6 / this.seconds, fade = Math.exp(-w * dt);
      for (const k of KEYS) {
        const gap = this.now[k] - this.goal[k], v = this.pace[k], c = v + w * gap;
        this.now[k] = this.goal[k] + (gap + c * dt) * fade;
        this.pace[k] = (v - w * c * dt) * fade;
        if (Math.abs(gap) > 0.004 || Math.abs(this.pace[k]) > 0.004) moving = true;
      }
    }
    const l = this.lean, k = 1 - Math.exp(-dt * 3);
    l.x += (l.wantX - l.x) * k;
    l.y += (l.wantY - l.y) * k;
    if (Math.abs(l.wantX - l.x) + Math.abs(l.wantY - l.y) > 0.003) moving = true;

    const n = this.now, side = (n.side + l.x * 2.6) * RAD, up = (n.up - l.y * 1.4) * RAD, cam = this.camera;
    this.target.set(n.x, n.y, n.z);
    cam.position.set(n.x + n.far * Math.cos(up) * Math.sin(side), n.y + n.far * Math.sin(up), n.z + n.far * Math.cos(up) * Math.cos(side));
    cam.near = Math.max(0.5, n.far - 42);
    cam.far = n.far + 70;
    cam.setViewOffset(this.width, this.height, -n.left, -n.top, this.width, this.height);
    cam.lookAt(this.target);
    cam.updateMatrixWorld();
    return moving;
  }
}
