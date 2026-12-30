import {
  BufferAttribute, BufferGeometry, CanvasTexture, DynamicDrawUsage, Float32BufferAttribute, Group, InstancedBufferAttribute, InstancedMesh, Mesh, MeshBasicMaterial, PlaneGeometry, SRGBColorSpace, Vector3, type Material, type WebGLRenderer,
} from "three";
import H from "./house.json";
import { NearFirst } from "./order";
import { load, PHONE, type Pack } from "./pack";
import { glow, grain, setPalette, shared, sheet, surfaces } from "./surface";

export const STILL = 1, MOVING = 2; // layers that only the sun sees: the house, and what moves
const FONT = '"Archivo Variable", system-ui, sans-serif';

export function geometry(pack: Pack, key = ""): BufferGeometry {
  const { head, arrays } = pack, raw = arrays[`${key}pos`]!, n = raw.length / 4, low = head[`${key}low`] as number[], step = head[`${key}step`] as number;
  const pos = new Float32Array(n * 3), mat = new Uint8Array(n);
  for (let i = 0; i < n; i++) {
    for (let c = 0; c < 3; c++) pos[i * 3 + c] = low[c]! + raw[i * 4 + c]! * step;
    mat[i] = raw[i * 4 + 3]!;
  }
  const g = new BufferGeometry();
  g.setAttribute("position", new BufferAttribute(pos, 3));
  g.setAttribute("normal", new BufferAttribute(new Int8Array(arrays[`${key}nor`]!.buffer as ArrayBuffer), 3, true));
  g.setAttribute("aMat", new BufferAttribute(mat, 1));
  g.setIndex(new BufferAttribute(n < 65536 ? Uint16Array.from(arrays[`${key}idx`]!) : arrays[`${key}idx`]!, 1));
  const shade = arrays[`${key}ao`];
  if (shade) g.setAttribute("aShade", new BufferAttribute(shade, 1, true));
  return g;
}

/** Many equal things, each with its own place and colour. */
export class Things extends InstancedMesh<BufferGeometry, Material> {
  readonly tint: InstancedBufferAttribute;
  constructor(g: BufferGeometry, material: Material, most: number) {
    const tint = new InstancedBufferAttribute(new Uint8Array(most * 4), 4, true);
    g.setAttribute("aTint", tint.setUsage(DynamicDrawUsage));
    super(g, material, most);
    this.tint = tint;
    this.instanceMatrix.setUsage(DynamicDrawUsage);
    this.frustumCulled = false;
    this.count = 0;
  }
  done(n: number) {
    this.count = n;
    this.visible = n > 0;
    if (!n) return;
    for (const a of [this.instanceMatrix, this.tint]) { a.clearUpdateRanges(); a.addUpdateRange(0, n * a.itemSize); a.needsUpdate = true; }
  }
}

/** The house itself: everything that does not depend on a recall. */
export class House {
  readonly group = new Group();
  readonly boards = new Boards();
  private order: NearFirst | null = null;
  private letters: Mesh<BufferGeometry, MeshBasicMaterial> | null = null;
  private sky = new Mesh(new PlaneGeometry(2, 2), surfaces.sky());

  constructor(private renderer: WebGLRenderer, private sun: Vector3) {}

  async open(onBytes?: (n: number) => void) {
    const [house, light] = await Promise.all([load("house.bin", onBytes), load("morning.bin", onBytes)]), { head, arrays } = light;
    setPalette(house.head.materials);
    const { nx, nz, area, levels } = head.probes as { nx: number; nz: number; area: [number, number, number, number]; levels: number[] };
    shared.uArea.value.set(area[0], area[2], area[1] - area[0], area[3] - area[2]);
    shared.uAir.value = sheet(arrays.air as Uint8Array, nx, nz * 4 * levels.length, 3);
    shared.uAirTop.value = head.air;
    shared.uTop.value = head.top;
    shared.uAround.value = sheet(arrays.aroundLight as Uint8Array, head.around[0], head.around[1], 3, true);
    shared.uAroundTop.value = head.high;
    shared.uGrain.value = grain(PHONE ? 256 : 512);

    const kit = new Mesh(geometry(house), surfaces.kit());
    kit.geometry.setAttribute("aLight", new BufferAttribute(arrays.kit!, 3, true));
    kit.castShadow = kit.receiveShadow = true;
    kit.layers.enable(STILL);
    this.order = new NearFirst(kit.geometry);
    const glass = new Mesh(geometry(house, "g"), surfaces.glass(this.sun));
    glass.renderOrder = 5;

    // The ground outside is the sky's own colour. Only the soft shadow of the garden is drawn on it.
    const [x0, x1, z0, z1] = head.groundArea as [number, number, number, number], n = arrays.groundLight!.length, shade = new Uint8Array(n);
    for (let i = 0; i < n; i++) shade[i] = Math.round(255 * Math.min(1, Math.max(0, 0.97 - (arrays.groundLight![i]! / 255) ** 2 * 1.2)));
    const ground = new Mesh(new PlaneGeometry(x1 - x0, z1 - z0).rotateX(-Math.PI / 2).translate((x0 + x1) / 2, -1.06, (z0 + z1) / 2),
      new MeshBasicMaterial({ color: "#5d6a5c", alphaMap: sheet(shade, head.ground[0], head.ground[1], 1), transparent: true, opacity: 0.62, depthWrite: false }));
    const uv = ground.geometry.getAttribute("uv"); // the first row of a baked picture is the back
    for (let i = 0; i < uv.count; i++) uv.setY(i, 1 - uv.getY(i));
    this.sky.material.uniforms.uSun!.value.copy(this.sun);
    this.sky.frustumCulled = false;
    this.sky.renderOrder = -10;
    this.group.add(this.sky, ground, kit, glass, ...this.boards.meshes);
    glow("lamp", 0.9);
    for (const s of ["screen_a", "screen_b"]) glow(s, 0.7);
    glow("light_a", 0.25);
    glow("light_b", 0.25);
  }

  /** Lettering that stays: names of rooms and agents, and the dates below the archive. */
  label(rooms: Record<RoomName, string>, agents: string[], days: { text: string; col: number }[]) {
    if (this.letters) { this.group.remove(this.letters); this.letters.geometry.dispose(); this.letters.material.map?.dispose(); this.letters.material.dispose(); }
    this.letters = lettering(rooms, agents, days, this.renderer);
    this.group.add(this.letters);
  }
  /** Call when the viewer turns. */
  look(d: Vector3) { this.order?.look(d); }
  setLetters(strength: number) { if (this.letters) this.letters.material.color.setScalar(strength); }
}

export type RoomName = "original" | "scales" | "corrected" | "archive" | "desk" | "cashier";
export const ROOMS: Record<RoomName, { x: number; from: number; to: number; floor: 0 | 1 }> = {
  original: { x: -5.3, from: -H.side, to: -H.mid, floor: 1 }, scales: { x: 0, from: -H.mid, to: H.mid, floor: 1 }, corrected: { x: 5.3, from: H.mid, to: H.side, floor: 1 },
  archive: { x: -5.3, from: -H.side, to: -H.mid, floor: 0 }, desk: { x: 0, from: -H.mid, to: H.mid, floor: 0 }, cashier: { x: 5.3, from: H.mid, to: H.side, floor: 0 },
};

type Sign = { text: string; at: [number, number, number]; high: number; wide: number; color: string; weight?: number; left?: boolean; tip?: number };

function lettering(rooms: Record<RoomName, string>, agents: string[], days: { text: string; col: number }[], renderer: WebGLRenderer): Mesh<BufferGeometry, MeshBasicMaterial> {
  const list: Sign[] = [], cream = "#fdf3df", ink = "#17414c", A = H.racks.archive;
  for (const [name, r] of Object.entries(ROOMS)) list.push({ text: rooms[name as RoomName], at: [r.x, r.floor ? 3.655 : -0.145, H.front + 0.003], high: 0.27, wide: r.to - r.from - 0.4, color: cream, weight: 700 });
  for (const side of [-1, 1]) agents.forEach((a, i) => list.push({ text: a, at: [side * H.agents.at[i]!, H.floors[1]! + 0.44, H.counter.front + 0.037], high: 0.125, wide: 0.73, color: ink, weight: 700 }));
  [-1, 1].forEach((s, i) => list.push({ text: `Worker ${i + 1}`, at: [(s * H.cabin.side) / 2, H.roof + 0.48, H.cabin.front + 0.049], high: 0.22, wide: 1.05, color: ink, weight: 700 }));
  for (const d of days) list.push({ text: d.text, at: [A.left + d.col * A.col + 0.32, 0.17, A.z + 0.1], high: 0.2, wide: 0.66, color: "#fbeed3", weight: 660, left: true });
  list.push({ text: "Questions a minute", at: [4.45, H.roof + 0.93, 1.02], high: 0.12, wide: 0.7, color: ink, weight: 660 });

  const rows = 1024, c = document.createElement("canvas"), g = c.getContext("2d")!;
  c.width = 2048; c.height = rows;
  let x = 0, y = 0, tall = 0;
  const pos: number[] = [], uv: number[] = [], idx: number[] = [];
  for (const q of list) {
    const px = q.wide > 2 ? 230 : 300, w = Math.ceil(q.wide * px), h = Math.ceil(q.high * px); // pixels per metre
    if (x + w > c.width) { x = 0; y += tall + 4; tall = 0; }
    tall = Math.max(tall, h);
    let size = h * 0.74;
    const set = () => { g.font = `${q.weight ?? 700} ${size}px ${FONT}`; };
    g.fontStretch = q.wide > 2 ? "expanded" : "normal"; set();
    while (g.measureText(q.text).width > w * 0.96 && size > 8) { size *= 0.96; set(); }
    g.fillStyle = q.color; g.textAlign = q.left ? "left" : "center"; g.textBaseline = "alphabetic";
    g.fillText(q.text, q.left ? x + 2 : x + w / 2, y + h * 0.5 + size * 0.34);
    const flat = new PlaneGeometry(q.wide, q.high).translate(...q.at), base = pos.length / 3, u = [x / c.width, (x + w) / c.width], v = [1 - y / rows, 1 - (y + h) / rows];
    pos.push(...flat.getAttribute("position").array);
    uv.push(u[0]!, v[0]!, u[1]!, v[0]!, u[0]!, v[1]!, u[1]!, v[1]!);
    idx.push(base, base + 2, base + 1, base + 2, base + 3, base + 1);
    x += w + 4;
  }
  const geo = new BufferGeometry();
  geo.setAttribute("position", new Float32BufferAttribute(pos, 3));
  geo.setAttribute("uv", new Float32BufferAttribute(uv, 2));
  geo.setIndex(idx);
  const map = new CanvasTexture(c);
  map.colorSpace = SRGBColorSpace;
  map.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  const mesh = new Mesh(geo, new MeshBasicMaterial({ map, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }));
  mesh.renderOrder = 2;
  return mesh;
}

// The boards on the walls

export type BoardName = keyof typeof H.boards;
/** Text in pieces. Tone 1 is what was wrong, 2 what is right, 3 is only quieter. */
export type Piece = [text: string, tone?: 0 | 1 | 2 | 3];
export type Face = { title?: string; text?: Piece[]; numbers?: { n: string; text: string; color?: string }[] };

class Boards {
  readonly meshes: Mesh<PlaneGeometry, MeshBasicMaterial>[] = [];
  private canvas = {} as Record<BoardName, CanvasRenderingContext2D>;
  private shown = {} as Record<BoardName, string>;
  private by = {} as Record<BoardName, Mesh<PlaneGeometry, MeshBasicMaterial>>;

  constructor() {
    for (const [name, b] of Object.entries(H.boards) as [BoardName, (typeof H.boards)[BoardName]][]) {
      const c = document.createElement("canvas"), px = PHONE ? 220 : 340;
      c.width = Math.round(b.wide * px); c.height = Math.round(b.high * px);
      const map = new CanvasTexture(c);
      map.colorSpace = SRGBColorSpace;
      map.anisotropy = 8;
      const mesh = new Mesh(new PlaneGeometry(b.wide, b.high), new MeshBasicMaterial({ map, color: "#f6efe2" }));
      mesh.position.set(b.x, b.y, H.back + 0.033);
      this.meshes.push(mesh);
      this.by[name] = mesh;
      this.canvas[name] = c.getContext("2d")!;
      this.show(name, {});
    }
  }

  /** Draws only if something is new. Returns whether it did. */
  show(name: BoardName, face: Face): boolean {
    const key = JSON.stringify(face);
    if (this.shown[name] === key) return false;
    this.shown[name] = key;
    const g = this.canvas[name], { width: w, height: h } = g.canvas, u = h / H.boards[name].high; // pixels of one metre
    g.fillStyle = "#fffaf0"; g.fillRect(0, 0, w, h);
    const left = 0.14 * u, wide = w - 2 * left;
    g.textAlign = "left"; g.textBaseline = "alphabetic"; g.fontStretch = "normal";
    let y = 0.1 * u;
    if (face.title) {
      const size = Math.min(0.155 * u, h * 0.28);
      g.font = `640 ${size}px ${FONT}`; g.fillStyle = "#5b737b";
      y += size;
      g.fillText(face.title, left, y, wide);
      y += 0.05 * u;
    }
    if (face.text?.length) this.words(g, face.text, left, y, wide, h - y - 0.08 * u, u);
    if (face.numbers?.length) {
      // Every number gets the width that it needs. If all together are too wide, all become smaller, so no digit is squeezed.
      const room = h - y - 0.06 * u, large = `720 100px ${FONT}`, fine = `560 100px ${FONT}`;
      const need = (big: number, small: number) => face.numbers!.map((q) => { g.font = large; const a = (g.measureText(q.n).width * big) / 100; g.font = fine; return Math.max(a, (g.measureText(q.text).width * small) / 100); });
      let big = Math.min(room * 0.62, 0.52 * u), small = Math.min(room * 0.24, 0.15 * u);
      const gap = 0.2 * u, sum = (w: number[]) => w.reduce((a, b) => a + b, 0) + gap * (w.length - 1), least = small * 0.8;
      while (big > 8 && sum(need(big, small)) > wide) { big *= 0.97; small = Math.max(least, small * 0.97); }
      const widths = need(big, small), rest = Math.max(0, Math.min(0.3 * u, (wide - sum(widths)) / Math.max(1, widths.length - 1))), top = y + (room - big * 0.86 - small * 1.28) * 0.3;
      let x = left;
      face.numbers.forEach((q, i) => {
        g.font = `720 ${big}px ${FONT}`; g.fillStyle = q.color ?? "#0f2f38";
        g.fillText(q.n, x, top + big * 0.86);
        g.font = `560 ${small}px ${FONT}`; g.fillStyle = "#33505a";
        g.fillText(q.text, x, top + big * 0.86 + small * 1.28);
        x += widths[i]! + gap + rest;
      });
    }
    this.by[name].material.map!.needsUpdate = true;
    return true;
  }

  /** Writes a text as large as the place allows, with marked words. */
  private words(g: CanvasRenderingContext2D, pieces: Piece[], x: number, y: number, wide: number, high: number, u: number) {
    const words = pieces.flatMap(([t, tone = 0]) => t.split(/\s+/).filter(Boolean).map((w) => ({ w, tone })));
    let size = 0.27 * u, lines: { w: string; tone: number; x: number }[][] = [];
    for (; size > 8; size *= 0.94) {
      g.font = `600 ${size}px ${FONT}`;
      const space = g.measureText(" ").width;
      lines = [[]];
      let at = 0;
      for (const q of words) {
        const l = g.measureText(q.w).width;
        if (at && at + l > wide) { lines.push([]); at = 0; }
        lines.at(-1)!.push({ ...q, x: at });
        at += l + space;
      }
      if (lines.length * size * 1.24 <= high) break;
    }
    y += Math.max(0, (high - lines.length * size * 1.24) / 2) * 0.7;
    for (const line of lines) {
      y += size * 1.24;
      const base = y - size * 0.28;
      line.forEach((q, i) => {
        const l = g.measureText(q.w).width, next = line[i + 1];
        if (q.tone === 1 || q.tone === 2) {
          g.fillStyle = q.tone === 1 ? "#ffd0c2" : "#bfe9cd";
          const end = next && next.tone === q.tone ? next.x + 1 : q.x + l + size * 0.1;
          g.fillRect(x + q.x - size * 0.1, base - size * 0.84, end - q.x + size * 0.1, size * 1.08);
        }
        g.fillStyle = q.tone === 1 ? "#a2301c" : q.tone === 2 ? "#0f6a43" : q.tone === 3 ? "#5b737b" : "#0f2f38";
        g.fillText(q.w, x + q.x, base);
      });
    }
  }
}
