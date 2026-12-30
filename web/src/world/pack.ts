/** Reads the files made by art/bake.py: gzipped, with a JSON head and plain number arrays. */

type Numbers = Uint8Array | Uint16Array | Uint32Array;
export type Pack = { head: Record<string, any>; arrays: Record<string, Numbers> };

// The build gives every file a name with a hash of its content, so browsers can keep it and never mix two bakes.
const files = import.meta.glob<string>("./made/*.bin", { query: "?url", import: "default", eager: true });

const small = matchMedia("(max-width: 700px)").matches;
export const PHONE = small || matchMedia("(pointer: coarse) and (max-width: 1000px)").matches;

/** Starts downloads before the code of the house has arrived. */
const early = new Map<string, Promise<Response | null>>();
export function prepare(...names: string[]) {
  for (const n of names) early.set(n, fetch(files[`./made/${n}`]!).catch(() => null));
}

export async function load(name: string, onBytes?: (n: number) => void): Promise<Pack> {
  const started = early.get(name);
  early.delete(name); // a reply can be read only once
  const ahead = await started;
  const reply = ahead?.ok ? ahead : await fetch(files[`./made/${name}`]!);
  if (!reply.ok || !reply.body) throw new Error(`${name}: ${reply.status}`);
  const counted = reply.body.pipeThrough(new TransformStream<Uint8Array, Uint8Array>({
    transform(chunk, out) { onBytes?.(chunk.byteLength); out.enqueue(chunk); },
  }));
  const plain = new Uint8Array(await new Response(counted.pipeThrough(new DecompressionStream("gzip") as unknown as TransformStream<Uint8Array, Uint8Array>)).arrayBuffer());
  const length = new DataView(plain.buffer).getUint32(0, true);
  const head = JSON.parse(new TextDecoder().decode(plain.subarray(4, 4 + length)));
  const arrays: Pack["arrays"] = {};
  for (const [key, a] of Object.entries(head.arrays as Record<string, { at: number; n: number; k: number; bytes: 1 | 2 | 4 }>)) {
    arrays[key] = unshuffle(plain.subarray(4 + length + a.at), a.n, a.k, a.bytes);
  }
  return { head, arrays };
}

/** Undoes `shuffled` in art/bake.py: column by column, high and low bytes apart, each number as the difference to the one before. */
function unshuffle(from: Uint8Array, n: number, k: number, bytes: 1 | 2 | 4): Numbers {
  const total = n * k;
  const out = bytes === 1 ? new Uint8Array(total) : bytes === 2 ? new Uint16Array(total) : new Uint32Array(total);
  let at = 0;
  for (let c = 0; c < k; c++) {
    let sum = 0;
    for (let i = 0; i < n; i++, at++) {
      let d = 0;
      for (let b = 0; b < bytes; b++) d |= from[b * total + at]! << (8 * b);
      out[i * k + c] = sum += d; // typed arrays wrap around, as the packer expects
    }
  }
  return out;
}
