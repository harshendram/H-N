import { Float32BufferAttribute, InstancedBufferAttribute, InstancedBufferGeometry, Mesh, ShaderMaterial, Vector3 } from "three";
import { LETTERS, letters } from "./paint";
import P from "./plan.json";

const B = P.board, N = B.cols * B.rows, FLIP = 0.075; // seconds for one flap

/**
 * The split-flap board. Each place is three pieces: the still upper half, the still lower half, and the flap that falls
 * from one to the other. All of it is one draw call, and the graphics chip does the turning.
 */
export class Board {
  readonly mesh: Mesh<InstancedBufferGeometry, ShaderMaterial>;
  private from = new Float32Array(N);
  private to = new Float32Array(N);
  private start = new Float32Array(N).fill(-99);
  private steps = new Float32Array(N).fill(1);
  private tone = new Float32Array(N);
  private until = 0;
  time = 0;

  constructor() {
    const w = B.cell * 0.9, h = B.line * 0.88, pos: number[] = [], uv: number[] = [], piece: number[] = [], idx: number[] = [];
    for (let k = 0; k < 4; k++) { // 0 upper, 1 lower, 2 front of the flap, 3 back of the flap
      const low = k === 1 || k === 3 ? -h / 2 : 0, base = pos.length / 3;
      pos.push(-w / 2, low, 0, w / 2, low, 0, w / 2, low + h / 2, 0, -w / 2, low + h / 2, 0);
      const v = k === 1 || k === 3 ? 0 : 0.5;
      uv.push(0, v, 1, v, 1, v + 0.5, 0, v + 0.5);
      piece.push(k, k, k, k);
      idx.push(base, base + 1, base + 2, base, base + 2, base + 3);
    }
    const g = new InstancedBufferGeometry();
    g.setAttribute("position", new Float32BufferAttribute(pos, 3));
    g.setAttribute("uv", new Float32BufferAttribute(uv, 2));
    g.setAttribute("piece", new Float32BufferAttribute(piece, 1));
    g.setIndex(idx);
    const place = new Float32Array(N * 2);
    for (let i = 0; i < N; i++) {
      place[i * 2] = ((i % B.cols) - (B.cols - 1) / 2) * B.cell;
      place[i * 2 + 1] = ((B.rows - 1) / 2 - Math.floor(i / B.cols)) * B.line;
    }
    g.setAttribute("place", new InstancedBufferAttribute(place, 2));
    g.setAttribute("from", new InstancedBufferAttribute(this.from, 1));
    g.setAttribute("to", new InstancedBufferAttribute(this.to, 1));
    g.setAttribute("start", new InstancedBufferAttribute(this.start, 1));
    g.setAttribute("steps", new InstancedBufferAttribute(this.steps, 1));
    g.setAttribute("tone", new InstancedBufferAttribute(this.tone, 1));
    g.instanceCount = N;
    const m = new ShaderMaterial({
      uniforms: { time: { value: 0 }, map: { value: letters() }, light: { value: new Vector3(0.62, 0.66, 0.7) }, glow: { value: 0 } },
      vertexShader: /* glsl */ `
        attribute float piece, from, to, start, steps, tone; attribute vec2 place;
        uniform float time; varying vec2 vUv; varying float vShade; varying float vTone; varying float vLetter; varying float vEdge;
        float other( float k ) { return floor( fract( sin( dot( place, vec2( 12.9, 78.2 ) ) + k * 3.7 ) * 4375.5 ) * 36.0 ) + 1.0; }
        float letterAt( float k ) { return k <= 0.0 ? from : k >= steps ? to : other( k ); }
        void main() {
          float p = clamp( ( time - start ) / ${FLIP.toFixed(3)}, 0.0, steps ), k = min( floor( p ), steps - 0.0001 ), f = p >= steps ? 1.0 : fract( p );
          k = floor( k );
          float now = letterAt( k ), next = letterAt( k + 1.0 );
          if ( p >= steps ) { now = to; next = to; }
          vec3 q = position; vShade = 1.0;
          if ( piece < 0.5 ) { vLetter = next; vShade = 0.96; }
          else if ( piece < 1.5 ) { vLetter = now; vShade = 0.86; }
          else {
            float a = f * f * 3.14159;
            bool front = piece < 2.5;
            vLetter = front ? now : next;
            if ( front ? a > 1.5708 : a <= 1.5708 ) q = vec3( 0.0 );
            else { float y = abs( position.y ), c = front ? cos( a ) : -cos( a ); q.y = ( front ? 1.0 : -1.0 ) * y * c; q.z = 0.012 + y * sin( a ); vShade = front ? mix( 0.55, 0.96, c ) : mix( 1.25, 0.86, c ); }
            if ( p >= steps || p <= 0.0 ) q = vec3( 0.0 );
          }
          vUv = uv; vTone = tone; vEdge = position.y;
          gl_Position = projectionMatrix * modelViewMatrix * vec4( q + vec3( place, 0.0 ), 1.0 );
        }`,
      fragmentShader: /* glsl */ `
        uniform sampler2D map; uniform vec3 light; uniform float glow; varying vec2 vUv; varying float vShade; varying float vTone; varying float vLetter; varying float vEdge;
        void main() {
          float i = floor( vLetter + 0.5 );
          vec2 cell = vec2( mod( i, 8.0 ), floor( i / 8.0 ) );
          float ink = texture2D( map, ( vec2( cell.x, 7.0 - cell.y ) + vUv ) / 8.0 ).r;
          vec3 card = vec3( 0.030, 0.033, 0.036 ), bright = vec3( 0.93, 0.92, 0.88 );
          if ( vTone > 0.5 ) bright = vec3( 1.0, 0.36, 0.30 );
          if ( vTone > 1.5 ) bright = vec3( 0.36, 0.86, 0.55 );
          if ( vTone > 2.5 ) bright = vec3( 0.98, 0.77, 0.30 );
          float seam = smoothstep( 0.0, 0.010, abs( vEdge ) );
          vec3 c = mix( card, bright, ink ) * light * vShade * mix( 0.25, 1.0, seam ) + bright * ink * glow;
          gl_FragColor = vec4( c, 1.0 );
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`,
    });
    this.mesh = new Mesh(g, m);
    this.mesh.position.set(B.x, B.y, B.z);
    this.mesh.rotation.x = B.tilt;
    this.mesh.frustumCulled = false;
  }

  /** Tones: 0 plain, 1 wrong, 2 right, 3 important. A line can be given as pieces of different tone. */
  show(lines: (string | [string, number][])[], quick = false) {
    let longest = 0;
    for (let r = 0; r < B.rows; r++) {
      const line = lines[r] ?? "", parts: [string, number][] = typeof line === "string" ? [[line, 0]] : line;
      const all = parts.flatMap(([t, tone]) => [...t.toUpperCase()].map((ch) => [ch, tone] as const));
      for (let c = 0; c < B.cols; c++) {
        const i = r * B.cols + c, [ch, tone] = all[c] ?? [" ", 0], letter = Math.max(0, LETTERS.indexOf(ch));
        if (this.to[i] === letter && this.tone[i] === tone) continue;
        const same = this.to[i] === letter;
        this.from[i] = this.to[i]!;
        this.to[i] = letter;
        this.tone[i] = tone;
        this.steps[i] = same ? 1 : 2 + ((i * 7 + letter) % 5);
        this.start[i] = quick ? -99 : this.time + c * 0.018 + r * 0.05;
        if (!quick) longest = Math.max(longest, c * 0.018 + r * 0.05 + this.steps[i]! * FLIP);
      }
    }
    for (const k of ["from", "to", "start", "steps", "tone"]) this.mesh.geometry.getAttribute(k).needsUpdate = true;
    this.until = Math.max(this.until, this.time + longest + 0.05);
  }

  /** Returns false once every flap has come to rest. */
  step(dt: number): boolean {
    const busy = this.time < this.until;
    if (busy) this.time += dt;
    this.mesh.material.uniforms.time!.value = this.time;
    return busy;
  }
}
