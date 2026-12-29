import { CanvasTexture, Mesh, MeshBasicMaterial, NoColorSpace, PlaneGeometry, SRGBColorSpace, BufferGeometry, Float32BufferAttribute, type WebGLRenderer } from "three";
import { laneX } from "./flow";
import P from "./plan.json";

const FONT = '"Archivo Variable", system-ui, sans-serif';
export type Words = { corrected: string; original: string; owed: string; person: string; out: string; hall: string };

/** What is painted on the floor: lines, arrows and stripes. Alpha says where there is paint. */
export function floorPaint(area: [number, number, number, number], phone: boolean): CanvasTexture {
  const [x0, x1, z0, z1] = area, scale = phone ? 24 : 42;
  const c = document.createElement("canvas");
  c.width = Math.round((x1 - x0) * scale);
  c.height = Math.round((z1 - z0) * scale);
  const g = c.getContext("2d")!;
  g.setTransform(scale, 0, 0, scale, -x0 * scale, -z0 * scale);
  const line = (points: [number, number][], width = 0.11, color = "#f3f1ea") => {
    g.strokeStyle = color; g.lineWidth = width; g.lineJoin = "round"; g.beginPath();
    points.forEach(([x, z], i) => (i ? g.lineTo(x, z) : g.moveTo(x, z)));
    g.stroke();
  };
  const frame = (x: number, z: number, w: number, d: number, width?: number, color?: string) => line([[x, z], [x + w, z], [x + w, z + d], [x, z + d], [x, z]], width, color);
  const stripes = (x: number, z: number, w: number, d: number) => {
    g.save(); g.beginPath(); g.rect(x, z, w, d); g.clip();
    for (let k = -d; k < w + d; k += 0.5) line([[x + k, z + d], [x + k + d, z]], 0.2, "#d8ab38");
    g.restore(); frame(x, z, w, d, 0.06, "#d8ab38");
  };
  const { owed: o, person: p, exit: e } = P;
  frame(o.left - 0.55, o.start - 0.15, o.cols * o.col + 1.1, o.rows * o.row + 0.75);
  frame(p.left - 0.55, p.start - 0.15, p.cols * p.col + 1.1, p.rows * p.row + 0.75);
  // A walkway along the front, with its arrows
  line([[-24.6, 12.55], [24.9, 12.55]]);
  line([[-9.2, 11.6], [-9.2, 4.95]], 0.09);
  line([[-24.2, 11.75], [-19.4, 11.75]], 0.09);
  for (const x of [-6, 2, 10, 18]) { line([[x, 12.02], [x + 1.3, 12.02]], 0.1); line([[x + 0.95, 11.8], [x + 1.35, 12.02], [x + 0.95, 12.24]], 0.1); }
  for (const x of [P.scan.corrected, P.scan.original]) { stripes(x - 1.5, 5.25, 3, 0.42); }
  for (const k of P.cabins) frame(k.x - 1.95, k.z - 1.5, 3.9, 3.0, 0.08, "#d8ab38");
  stripes(e.gate - 0.55, e.z + 1.2, 2.4, 0.4);
  // Behind the lanes and beside them
  line([[laneX(0) - 1.3, -18.6], [laneX(0) - 1.3, 0.1]], 0.09);
  line([[laneX(P.lanes.count - 1) + 1.3, -18.6], [laneX(P.lanes.count - 1) + 1.3, 0.1]], 0.09);
  const t = new CanvasTexture(c);
  t.colorSpace = SRGBColorSpace;
  t.anisotropy = phone ? 2 : 6;
  t.premultiplyAlpha = false;
  return t;
}

type Sign = { text: string; at: [number, number, number]; high: number; wide: number; lie?: number; face?: number; color: string; weight?: number; stretch?: string };

/** All lettering in the hall as one picture and one mesh. */
export function signs(words: Words, days: string[], renderer: WebGLRenderer): Mesh<BufferGeometry, MeshBasicMaterial> {
  const list: Sign[] = [], cream = "#f7f5ee", ink = "#33413f";
  const s = P.scan, up = 2.4 + 0.92;
  list.push({ text: words.corrected, at: [s.corrected, up, P.loop.near + 1.06 - 0.1 + 0.056], high: 0.62, wide: 3.1, color: cream });
  list.push({ text: words.original, at: [s.original, up, P.loop.near + 1.06 - 0.1 + 0.056], high: 0.62, wide: 3.1, color: cream });
  list.push({ text: words.owed, at: [P.owed.left + 1.9, 2.5, P.loop.near + 1.12 + 0.05], high: 0.66, wide: 3.4, color: cream });
  list.push({ text: words.person, at: [P.person.left + 2.3, 2.5, P.loop.near + 1.12 + 0.05], high: 0.66, wide: 3.4, color: cream });
  list.push({ text: words.out, at: [P.exit.gate - 0.35 - 0.12 - 0.054, 2.62, P.exit.z], high: 0.56, wide: 2.7, face: -Math.PI / 2, color: cream });
  P.cabins.forEach((c, i) => list.push({ text: `WORKER ${i + 1}`, at: [c.x + 0.62, 0.62, c.z + 1.1 + 0.05], high: 0.34, wide: 1.25, color: ink }));
  days.forEach((d, i) => d && list.push({ text: d, at: [laneX(i), 0.712, -0.42], high: 0.62, wide: 0.9, lie: -Math.PI / 2, color: ink, weight: 700 }));
  list.push({ text: words.hall, at: [P.hall.left + 0.012, 5.6, -14.9], high: 4.6, wide: 7.0, face: Math.PI / 2, color: "#4f7f78", weight: 800 });

  const rows = 1024, c = document.createElement("canvas"), g = c.getContext("2d")!;
  c.width = 2048; c.height = rows;
  let x = 0, y = 0, tall = 0;
  const pos: number[] = [], uv: number[] = [], idx: number[] = [];
  for (const q of list) {
    const px = q.high > 2 ? 60 : q.lie ? 96 : 150; // pixels per metre
    const w = Math.ceil(q.wide * px), h = Math.ceil(q.high * px);
    if (x + w > c.width) { x = 0; y += tall + 4; tall = 0; }
    tall = Math.max(tall, h);
    let size = h * 0.74;
    const set = () => { g.font = `${q.weight ?? 720} ${size}px ${FONT}`; };
    g.fontStretch = "expanded"; set();
    while (g.measureText(q.text).width > w * 0.94 && size > 8) { size *= 0.96; set(); }
    g.fillStyle = q.color; g.textAlign = "center"; g.textBaseline = "alphabetic";
    const m = g.measureText(q.text);
    g.fillText(q.text, x + w / 2, y + h / 2 + (m.actualBoundingBoxAscent - m.actualBoundingBoxDescent) / 2);
    const flat = new PlaneGeometry(q.wide, q.high);
    if (q.lie) flat.rotateX(q.lie);
    if (q.face) flat.rotateY(q.face);
    flat.translate(...q.at);
    const base = pos.length / 3, u = [x / c.width, (x + w) / c.width], v = [1 - y / rows, 1 - (y + h) / rows];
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

/** The letters of the split-flap board, 8 by 8. */
export const LETTERS = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789$.,:%'\"-/()+&?!=→×";
export function letters(): CanvasTexture {
  const cell = 128, c = document.createElement("canvas"), g = c.getContext("2d")!;
  c.width = c.height = cell * 8;
  g.fillStyle = "#fff"; g.textAlign = "center"; g.textBaseline = "alphabetic";
  g.fontStretch = "expanded"; // the cells are taller than wide
  g.font = `700 ${cell * 0.92}px ${FONT}`;
  [...LETTERS].forEach((ch, i) => g.fillText(ch, (i % 8) * cell + cell / 2, Math.floor(i / 8) * cell + cell * 0.83, cell * 0.92));
  const t = new CanvasTexture(c);
  t.colorSpace = NoColorSpace;
  t.anisotropy = 4;
  return t;
}
