import {
  BufferAttribute, BufferGeometry, Color, DynamicDrawUsage, Group, InstancedBufferAttribute, InstancedMesh, Mesh, MeshBasicMaterial, PlaneGeometry, type Material, type Texture, type WebGLRenderer,
} from "three";
import { Board } from "./board";
import { grain, indexOf, materials, setPalette, shared, sheet } from "./materials";
import { floorPaint, signs, type Words } from "./paint";
import { load, PHONE, type Pack } from "./pack";

export type Time = "day" | "night";
export const STILL = 1, MOVING = 2; // layers that only the sun sees: the hall, and the suitcases

function geometry(pack: Pack, key = ""): BufferGeometry {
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

/** The thousands of rollers cast no shadows of their own, because the pan below them does. Their triangles go to the end of the list. */
function castWithout(mesh: Mesh, material: number) {
  const g = mesh.geometry, from = g.index!.array, mat = g.getAttribute("aMat").array, out = from.slice(0) as Uint32Array, late: number[] = [];
  let n = 0;
  for (let i = 0; i < from.length; i += 3) {
    if (mat[from[i]!] === material) { late.push(from[i]!, from[i + 1]!, from[i + 2]!); continue; }
    out[n++] = from[i]!; out[n++] = from[i + 1]!; out[n++] = from[i + 2]!;
  }
  out.set(late, n);
  g.setIndex(new BufferAttribute(out, 1));
  mesh.onBeforeShadow = () => g.setDrawRange(0, n);
  mesh.onAfterShadow = () => g.setDrawRange(0, Infinity);
}

/** A set of equal things with their own place, colour and strap. */
export class Things extends InstancedMesh<BufferGeometry, Material> {
  readonly tint: InstancedBufferAttribute;
  readonly strap: InstancedBufferAttribute;
  constructor(from: BufferGeometry, material: Material, most: number) {
    const g = from.clone(), tint = new InstancedBufferAttribute(new Uint8Array(most * 4), 4, true), strap = new InstancedBufferAttribute(new Uint8Array(most * 4), 4, true);
    g.setAttribute("aTint", tint.setUsage(DynamicDrawUsage));
    g.setAttribute("aStrap", strap.setUsage(DynamicDrawUsage));
    super(g, material, most);
    this.tint = tint;
    this.strap = strap;
    this.instanceMatrix.setUsage(DynamicDrawUsage);
    this.frustumCulled = false;
    this.receiveShadow = true;
    this.count = 0;
  }
  done(n: number) {
    this.count = n;
    this.visible = n > 0;
    if (!n) return;
    for (const a of [this.instanceMatrix, this.tint, this.strap]) { a.clearUpdateRanges(); a.addUpdateRange(0, n * a.itemSize); a.needsUpdate = true; }
  }
}

/** The hall itself: everything that does not depend on a recall. */
export class Hall {
  readonly group = new Group();
  readonly board = new Board();
  readonly bagMaterial = materials.bag();
  private kit!: Mesh;
  private lit = new Map<Time, Pack>();
  private floorMaps = { uFloor: { value: null as Texture | null }, uGrain: { value: null as Texture | null }, uPaint: { value: null as Texture | null }, uTone: { value: new Color("#b3b1aa") } };
  private slab!: Mesh<PlaneGeometry, MeshBasicMaterial>;
  private ground!: Mesh<PlaneGeometry, MeshBasicMaterial>;
  private lettering: Mesh<BufferGeometry, MeshBasicMaterial> | null = null;

  constructor(private renderer: WebGLRenderer) {}

  async open(time: Time, onBytes?: (n: number) => void) {
    const [hall, light] = await Promise.all([load("hall.bin", onBytes), load(`${time}.bin`, onBytes)]);
    setPalette(hall.head.materials);
    this.lit.set(time, light);
    const kit = this.kit = new Mesh(geometry(hall), materials.kit());
    kit.geometry.setAttribute("aLight", new BufferAttribute(light.arrays.kit!, 3, true));
    kit.castShadow = kit.receiveShadow = true;
    kit.layers.enable(STILL);
    castWithout(kit, indexOf("roller"));

    const area = light.head.floorArea as [number, number, number, number], [x0, x1, z0, z1] = area;
    shared.uArea.value.set(x0, z0, x1 - x0, z1 - z0);
    const plane = new PlaneGeometry(x1 - x0, z1 - z0).rotateX(-Math.PI / 2).translate((x0 + x1) / 2, 0, (z0 + z1) / 2);
    this.floorMaps.uGrain.value = grain(PHONE ? 256 : 512);
    this.floorMaps.uPaint.value = floorPaint(area, PHONE);
    const floor = new Mesh(plane, materials.floor(this.floorMaps));
    floor.receiveShadow = true;
    const slab = this.slab = new Mesh(new PlaneGeometry(x1 - x0, 0.5).translate((x0 + x1) / 2, -0.26, z1), new MeshBasicMaterial({ color: "#35534f" }));

    const [gx0, gx1, gz0, gz1] = light.head.groundArea as [number, number, number, number];
    this.ground = new Mesh(new PlaneGeometry(gx1 - gx0, gz1 - gz0).rotateX(-Math.PI / 2).translate((gx0 + gx1) / 2, -0.505, (gz0 + gz1) / 2), new MeshBasicMaterial());
    const uv = this.ground.geometry.getAttribute("uv"); // the first row of a baked picture is the back of the hall
    for (let i = 0; i < uv.count; i++) uv.setY(i, 1 - uv.getY(i));
    this.group.add(kit, floor, slab, this.ground, this.board.mesh);
    this.use(time);
  }

  /** Switches the light. Only the light of the chosen time is ever downloaded. */
  async light(time: Time) {
    if (!this.lit.has(time)) this.lit.set(time, await load(`${time}.bin`));
    this.use(time);
  }

  private use(time: Time) {
    const p = this.lit.get(time)!, { head, arrays } = p;
    this.kit.geometry.setAttribute("aLight", new BufferAttribute(arrays.kit!, 3, true));
    this.floorMaps.uFloor.value = sheet(arrays.floorLight as Uint8Array, head.floor[0], head.floor[1], 3);
    shared.uAir.value = sheet(arrays.air as Uint8Array, head.probes.nx, head.probes.nz * 4, 3);
    shared.uAirTop.value = head.air;
    shared.uTop.value = head.top;
    shared.uAround.value?.dispose();
    shared.uAround.value = sheet(arrays.aroundLight as Uint8Array, head.around[0], head.around[1], 3, true);
    shared.uAroundTop.value = head.high;
    // The ground outside is the page itself. Only the shadow of the hall is drawn on it.
    const n = arrays.groundLight!.length, shade = new Uint8Array(n);
    for (let i = 0; i < n; i++) shade[i] = Math.round(255 * Math.min(1, Math.max(0, 0.965 - (arrays.groundLight![i]! / 255) ** 2 * 1.2)));
    const map = sheet(shade, head.ground[0], head.ground[1], 1);
    this.ground.material.dispose();
    this.ground.material = new MeshBasicMaterial({ color: time === "day" ? "#20302f" : "#000000", alphaMap: map, transparent: true, opacity: time === "day" ? 0.9 : 0.8, depthWrite: false });
    this.slab.material.color.set(time === "day" ? "#35534f" : "#0d1716");
    this.glow(time);
  }

  private glow(time: Time) {
    const night = time === "night";
    this.set("lamp", night ? 5 : 0.12);
    this.set("scan_a", night ? 1.6 : 0.5);
    this.set("scan_b", night ? 1.6 : 0.5);
    this.set("screen", 0.4, "#2b6f77");
    this.set("window", 0.6);
    this.set("gate", night ? 0.8 : 0.25);
    this.set("beacon", 0);
    this.set("blue", night ? 0.5 : 0.1);
    this.board.mesh.material.uniforms.glow!.value = night ? 0.32 : 0.05;
    this.board.mesh.material.uniforms.light!.value.setScalar(night ? 0.55 : 0.8);
  }

  /** How strongly a material shines by itself. */
  set(name: string, strength: number, color?: string) {
    const i = indexOf(name), c = color ? new Color(color) : shared.uPalette.value[i]!;
    if (color) shared.uGlow.value[i]!.set((c as Color).r, (c as Color).g, (c as Color).b).multiplyScalar(strength);
    else { const v = c as { x: number; y: number; z: number }; shared.uGlow.value[i]!.set(v.x, v.y, v.z).multiplyScalar(strength); }
  }

  label(words: Words, days: string[]) {
    if (this.lettering) { this.group.remove(this.lettering); this.lettering.geometry.dispose(); this.lettering.material.map?.dispose(); this.lettering.material.dispose(); }
    this.lettering = signs(words, days, this.renderer);
    this.group.add(this.lettering);
  }
}

export type Kinds = { fine: BufferGeometry[]; light: BufferGeometry[]; tray: BufferGeometry; sizes: [number, number, number][] };
export async function kinds(name: "suitcases" | "freight", onBytes?: (n: number) => void): Promise<Kinds> {
  const p = await load(`${name}.bin`, onBytes), sizes = p.head.sizes as [number, number, number][];
  return { sizes, tray: geometry(p, "t"), fine: sizes.map((_, i) => geometry(p, `${i}a`)), light: sizes.map((_, i) => geometry(p, `${i}b`)) };
}
