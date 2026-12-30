import { FramebufferTexture, HalfFloatType, LinearFilter, Mesh, NoBlending, NormalBlending, OrthographicCamera, PlaneGeometry, ShaderMaterial, Vector2, Vector4, WebGLRenderTarget, type Texture, type WebGLRenderer } from "three";

const VERTEX = "varying vec2 vUv; uniform vec4 uBox; void main() { vUv = uv; gl_Position = vec4( mix( uBox.xy, uBox.zw, uv ) * 2.0 - 1.0, 0.0, 1.0 ); }";
const pass = (fragment: string, uniforms: Record<string, { value: unknown }>, blend = false) => new ShaderMaterial({
  vertexShader: VERTEX, fragmentShader: `varying vec2 vUv; ${fragment}`, uniforms: { uBox: { value: new Vector4(0, 0, 1, 1) }, ...uniforms }, depthTest: false, depthWrite: false, transparent: blend, blending: blend ? NormalBlending : NoBlending, toneMapped: false,
});

/**
 * Frosted glass behind the panels. The browser can blur what lies behind an element, but over a moving 3D scene that costs a second
 * pass over the whole window. The picture is already here, so it is blurred here: once, at a quarter of the size, for all panels.
 */
export class Glass {
  private seen: FramebufferTexture | null = null;
  private a = new WebGLRenderTarget(1, 1, { minFilter: LinearFilter, magFilter: LinearFilter, depthBuffer: false, type: HalfFloatType });
  private b = this.a.clone();
  private down = pass("uniform sampler2D uMap; uniform vec2 uStep; void main() { gl_FragColor = 0.25 * ( texture2D( uMap, vUv + uStep ) + texture2D( uMap, vUv - uStep ) + texture2D( uMap, vUv + uStep * vec2( 1.0, -1.0 ) ) + texture2D( uMap, vUv + uStep * vec2( -1.0, 1.0 ) ) ); }",
    { uMap: { value: null }, uStep: { value: new Vector2() } });
  private blur = pass(`uniform sampler2D uMap; uniform vec2 uStep;
    void main() {
      vec4 c = texture2D( uMap, vUv ) * 0.1963;
      c += ( texture2D( uMap, vUv + uStep * 1.411 ) + texture2D( uMap, vUv - uStep * 1.411 ) ) * 0.2969;
      c += ( texture2D( uMap, vUv + uStep * 3.294 ) + texture2D( uMap, vUv - uStep * 3.294 ) ) * 0.0945;
      c += ( texture2D( uMap, vUv + uStep * 5.176 ) + texture2D( uMap, vUv - uStep * 5.176 ) ) * 0.0104;
      gl_FragColor = c;
    }`, { uMap: { value: null }, uStep: { value: new Vector2() } });
  // Near its edge the pane bends the light, as thick glass does.
  private pane = pass(`uniform sampler2D uMap; uniform vec2 uSize; uniform vec2 uScreen; uniform float uRound; uniform vec4 uBox;
    void main() {
      vec2 p = ( vUv - 0.5 ) * uSize, q = abs( p ) - uSize * 0.5 + uRound;
      float d = length( max( q, 0.0 ) ) + min( max( q.x, q.y ), 0.0 ) - uRound;
      if ( d > 0.75 ) discard;
      vec2 out_ = sign( p ) * ( max( q.x, q.y ) > 0.0 ? normalize( max( q, 0.0 ) + 1e-4 ) : vec2( step( q.y, q.x ), step( q.x, q.y ) ) );
      float rim = smoothstep( -16.0, 0.0, d );
      vec2 at = mix( uBox.xy, uBox.zw, vUv ) + out_ * rim * rim * 26.0 / uScreen;
      vec3 c = texture2D( uMap, clamp( at, 0.002, 0.998 ) ).rgb;
      c = mix( vec3( dot( c, vec3( 0.2126, 0.7152, 0.0722 ) ) ), c, 1.6 );
      // Never darker than this, so that small grey text on the pane stays readable over any part of the scene.
      gl_FragColor = vec4( 0.3 + 0.7 * c + rim * rim * 0.1, 1.0 - smoothstep( -0.75, 0.75, d ) );
    }`, { uMap: { value: this.a.texture }, uSize: { value: new Vector2() }, uScreen: { value: new Vector2() }, uRound: { value: 0 } }, true);
  private quad = new Mesh(new PlaneGeometry(2, 2), this.down);
  private eye = new OrthographicCamera(-1, 1, 1, -1, 0, 1);
  private rounds = new WeakMap<Element, number>();

  constructor() { this.quad.frustumCulled = false; }

  /** Draws all panels of the page into the picture that has just been drawn. Without `fresh`, they show what was blurred a frame ago. */
  draw(renderer: WebGLRenderer, canvas: HTMLCanvasElement, fresh = true) {
    const panels = document.querySelectorAll("[data-glass]");
    if (!panels.length) return;
    const size = renderer.getDrawingBufferSize(new Vector2()), box = canvas.getBoundingClientRect();
    if (!this.seen || this.seen.image.width !== size.x || this.seen.image.height !== size.y) {
      this.seen?.dispose();
      this.seen = new FramebufferTexture(size.x, size.y);
      this.seen.minFilter = this.seen.magFilter = LinearFilter;
      const w = Math.max(1, Math.round(box.width / 4)), h = Math.max(1, Math.round(box.height / 4));
      this.a.setSize(w, h);
      this.b.setSize(w, h);
      fresh = true;
    }
    if (fresh) renderer.copyFramebufferToTexture(this.seen);
    const { width: w, height: h } = this.a, clear = renderer.autoClear, auto = renderer.info.autoReset, shadows = renderer.shadowMap.needsUpdate;
    renderer.autoClear = renderer.info.autoReset = false;
    renderer.shadowMap.needsUpdate = false;
    if (fresh) this.run(renderer, this.down, this.seen, 1 / w / 4, 1 / h / 4, this.b);
    if (fresh) for (const wide of [1, 1.7]) {
      this.run(renderer, this.blur, this.b.texture, wide / w, 0, this.a);
      this.run(renderer, this.blur, this.a.texture, 0, wide / h, this.b);
    }
    const u = this.pane.uniforms;
    u.uMap!.value = this.b.texture;
    (u.uScreen!.value as Vector2).set(box.width, box.height);
    renderer.setRenderTarget(null);
    this.quad.material = this.pane;
    for (const el of panels) {
      const r = el.getBoundingClientRect();
      if (!r.width || el.classList.contains("away") || r.bottom < box.top || r.top > box.bottom || r.right < box.left || r.left > box.right) continue;
      let round = this.rounds.get(el);
      if (round === undefined) this.rounds.set(el, round = parseFloat(getComputedStyle(el).borderTopLeftRadius) || 0);
      (u.uBox!.value as Vector4).set((r.left - box.left) / box.width, 1 - (r.bottom - box.top) / box.height, (r.right - box.left) / box.width, 1 - (r.top - box.top) / box.height);
      (u.uSize!.value as Vector2).set(r.width, r.height);
      u.uRound!.value = Math.min(round, r.height / 2);
      renderer.render(this.quad, this.eye);
    }
    renderer.autoClear = clear;
    renderer.info.autoReset = auto;
    renderer.shadowMap.needsUpdate = shadows;
  }

  private run(renderer: WebGLRenderer, m: ShaderMaterial, from: Texture, x: number, y: number, to: WebGLRenderTarget) {
    m.uniforms.uMap!.value = from;
    (m.uniforms.uStep!.value as Vector2).set(x, y);
    this.quad.material = m;
    renderer.setRenderTarget(to);
    renderer.render(this.quad, this.eye);
  }

  dispose() {
    this.seen?.dispose();
    for (const x of [this.a, this.b, this.down, this.blur, this.pane, this.quad.geometry]) x.dispose();
  }
}
