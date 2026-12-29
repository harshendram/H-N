import {
  Color, DataTexture, LinearFilter, LinearMipmapLinearFilter, MeshStandardMaterial, NoColorSpace, RGBAFormat, RepeatWrapping, RGFormat, ShaderChunk, UnsignedByteType, Vector2, Vector3,
  Vector4, type Texture,
} from "three";
import palette from "./palette.json";

// Only highlights are softened. The curves that come with three.js also change the dark colours, and shadows turned black.
ShaderChunk.tonemapping_pars_fragment = ShaderChunk.tonemapping_pars_fragment.replace("vec3 CustomToneMapping( vec3 color ) { return color; }", /* glsl */ `
  vec3 CustomToneMapping( vec3 color ) {
    color *= toneMappingExposure;
    float peak = max( color.r, max( color.g, color.b ) );
    if ( peak < 0.7 ) return color;
    float soft = 1.0 - 0.09 / ( peak - 0.4 );
    return mix( color * soft / peak, vec3( soft ), 1.0 - 1.0 / ( 0.18 * ( peak - soft ) + 1.0 ) );
  }`);

/** Shared by all materials, so that switching from day to night changes one place. */
export const shared = {
  uPalette: { value: [] as Vector4[] },
  uSurface: { value: [] as Vector2[] },
  uGlow: { value: [] as Vector3[] }, // light that a material gives off by itself
  uTop: { value: 1 },
  uAir: { value: null as Texture | null },
  uAirTop: { value: 1 },
  uArea: { value: new Vector4() }, // left, back, width, depth of the floor
  uAround: { value: null as Texture | null },
  uAroundTop: { value: 1 },
};
let names: string[] = [];
export const indexOf = (name: string) => names.indexOf(name);

export function setPalette(materials: string[]) {
  names = materials;
  const all = palette as unknown as Record<string, [string, number, number]>;
  shared.uPalette.value = materials.map((m) => { const c = new Color(all[m]![0]); return new Vector4(c.r, c.g, c.b, all[m]![1]); });
  shared.uSurface.value = materials.map((m) => new Vector2(all[m]![2], 0));
  shared.uGlow.value = materials.map(() => new Vector3());
}

const LIGHT = /* glsl */ `
  irradiance += baked * PI;
  // Reflections: one look at the baked view from the middle of the hall, more blurred the rougher the surface is.
  // They fade where little light arrives, or corners would shine.
  vec3 mirrored = inverseTransformDirection( reflect( - geometryViewDir, geometryNormal ), viewMatrix );
  vec3 seen = textureLod( uAround, vec2( atan( mirrored.z, mirrored.x ) * RECIPROCAL_PI2, asin( clamp( mirrored.y, -1.0, 1.0 ) ) * RECIPROCAL_PI ) + 0.5, material.roughness * 6.0 ).rgb;
  radiance += seen * seen * uAroundTop * clamp( dot( baked, vec3( 0.7 ) ) / uAirTop * 1.5, 0.06, 1.0 );
`;
// One sun with two shadow pictures: that of the hall, and that of the suitcases.
const SUN = /* glsl */ `
  #if NUM_DIR_LIGHTS > 0
    getDirectionalLightInfo( directionalLights[ 0 ], directLight );
    #if defined( USE_SHADOWMAP ) && NUM_DIR_LIGHT_SHADOWS > 1
      if ( dot( geometryNormal, directLight.direction ) > 0.0 ) {
        DirectionalLightShadow h = directionalLightShadows[ 0 ], c = directionalLightShadows[ 1 ];
        float lit = getShadow( directionalShadowMap[ 0 ], h.shadowMapSize, h.shadowIntensity, h.shadowBias, h.shadowRadius, vDirectionalShadowCoord[ 0 ] );
        if ( lit > 0.0 ) lit = min( lit, getShadow( directionalShadowMap[ 1 ], c.shadowMapSize, c.shadowIntensity, c.shadowBias, c.shadowRadius, vDirectionalShadowCoord[ 1 ] ) );
        directLight.color *= lit;
      }
    #endif
    RE_Direct( directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
  #endif
`;
const BEGIN = (() => {
  const all = ShaderChunk.lights_fragment_begin, a = all.indexOf("#if ( NUM_DIR_LIGHTS > 0 )"), b = all.indexOf("#if ( NUM_RECT_AREA_LIGHTS > 0 )");
  if (a < 0 || b < a) throw new Error("three.js has changed its light code");
  return all.slice(0, a) + SUN + all.slice(b);
})();
const AIR = /* glsl */ `
  uniform sampler2D uAir; uniform vec4 uArea; uniform float uAirTop;
  vec3 airFrom( vec2 at, float side ) { vec3 c = texture2D( uAir, vec2( at.x, ( clamp( at.y, 0.02, 0.98 ) + side ) / 4.0 ) ).rgb; return c * c * uAirTop; }
  vec3 air( vec3 n, vec3 p ) {
    vec2 at = clamp( ( p.xz - uArea.xy ) / uArea.zw, 0.01, 0.99 );
    vec3 up = airFrom( at, 0.0 ), front = airFrom( at, 1.0 ), left = airFrom( at, 2.0 ), right = airFrom( at, 3.0 ), q = n * n;
    return q.y * ( n.y > 0.0 ? up : 0.4 * front ) + q.z * ( n.z > 0.0 ? front : 0.45 * ( left + right ) ) + q.x * ( n.x > 0.0 ? right : left );
  }`;

type Kind = "kit" | "bag" | "floor";

function make(kind: Kind, extra: Record<string, { value: unknown }> = {}): MeshStandardMaterial {
  const m = new MeshStandardMaterial({ roughness: 1, metalness: 0 });
  m.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, shared, extra);
    const n = names.length || 32;
    const vertexHead = kind === "floor" ? "varying vec3 vAt;" : /* glsl */ `
      attribute float aMat; uniform vec4 uPalette[${n}]; uniform vec2 uSurface[${n}]; uniform vec3 uGlow[${n}];
      varying vec3 vTone; varying vec2 vSurface; varying vec3 vGlow; varying vec3 vAt; varying vec3 vUp;
      ${kind === "kit" ? "attribute vec3 aLight; uniform float uTop; varying vec3 vBaked;" : "attribute float aShade; attribute vec4 aTint; attribute vec4 aStrap; varying float vShade; varying float vPick;"}`;
    const body = kind === "floor" ? "vAt = position;" : /* glsl */ `
      int mat = int( aMat + 0.5 );
      vTone = uPalette[ mat ].rgb; vSurface = vec2( uPalette[ mat ].a, uSurface[ mat ].x ); vGlow = uGlow[ mat ];
      ${kind === "kit" ? "vBaked = aLight * aLight * uTop; vAt = position; vUp = normal;" : /* glsl */ `
        vShade = aShade * aShade; vPick = aTint.a;
        if ( mat == ${indexOf("body")} ) vTone *= aTint.rgb * aTint.rgb;
        if ( mat == ${indexOf("strap")} ) { vTone = aStrap.rgb * aStrap.rgb; vGlow = vTone * 0.16; if ( aStrap.a < 0.5 ) transformed = vec3( 0.0, 0.2, 0.0 ); }
        #ifdef USE_INSTANCING
          vAt = ( instanceMatrix * vec4( transformed, 1.0 ) ).xyz; vUp = mat3( instanceMatrix ) * normal;
        #else
          vAt = transformed; vUp = normal;
        #endif`}`;
    s.vertexShader = s.vertexShader.replace("void main() {", `${vertexHead}\nvoid main() {`).replace("#include <begin_vertex>", `#include <begin_vertex>\n${body}`);

    const head = kind === "floor" ? /* glsl */ `
      varying vec3 vAt; uniform sampler2D uFloor; uniform sampler2D uGrain; uniform sampler2D uPaint; uniform float uTop; uniform sampler2D uAround; uniform float uAroundTop; uniform vec3 uTone;
      uniform vec4 uArea; uniform float uAirTop;` : /* glsl */ `
      varying vec3 vTone; varying vec2 vSurface; varying vec3 vGlow; varying vec3 vAt; varying vec3 vUp; uniform sampler2D uAround; uniform float uAroundTop;
      ${kind === "kit" ? "varying vec3 vBaked; uniform float uAirTop;" : `varying float vShade; varying float vPick; ${AIR}`}`;
    const color = kind === "floor" ? /* glsl */ `
      vec2 spot = ( vAt.xz - uArea.xy ) / uArea.zw;
      vec4 grain = texture2D( uGrain, vAt.xz / 5.2 );
      float broad = texture2D( uGrain, vAt.zx / 23.0 ).g;
      vec4 paint = texture2D( uPaint, vec2( spot.x, 1.0 - spot.y ) );
      vec2 slab = abs( fract( vAt.xz / 5.0 + vec2( 0.0, 0.3 ) ) - 0.5 );
      vec2 wide = fwidth( vAt.xz / 5.0 );
      float joint = max( smoothstep( 0.5 - 0.0024 - wide.x, 0.5, slab.x ), smoothstep( 0.5 - 0.0024 - wide.y, 0.5, slab.y ) );
      vec3 tone = uTone * ( 0.84 + 0.32 * grain.g ) * ( 0.9 + 0.2 * broad ) * ( 1.0 - 0.38 * joint );
      float worn = paint.a * smoothstep( 0.2, 0.42, grain.g + 0.12 );
      tone = mix( tone, paint.rgb * ( 0.8 + 0.4 * grain.g ), worn * 0.92 );
      diffuseColor.rgb *= tone;
      vec3 stored = texture2D( uFloor, spot ).rgb;
      vec3 baked = stored * stored * uTop;` : kind === "kit" ? "diffuseColor.rgb *= vTone; vec3 baked = vBaked;" : "diffuseColor.rgb *= vTone; vec3 baked = air( normalize( vUp ), vAt ) * vShade;";
    const rough = kind === "floor" ? "float roughnessFactor = clamp( 0.34 + 0.5 * ( 1.0 - grain.g ) + 0.12 * joint, 0.2, 1.0 ); " : "float roughnessFactor = vSurface.x;";
    s.fragmentShader = s.fragmentShader
      .replace("void main() {", `${head}\nvoid main() {`)
      .replace("#include <map_fragment>", color)
      .replace("#include <roughnessmap_fragment>", rough)
      .replace("#include <metalnessmap_fragment>", kind === "floor" ? "float metalnessFactor = 0.0;" : "float metalnessFactor = vSurface.y;")
      .replace("#include <emissivemap_fragment>", kind === "floor" ? "" : kind === "bag" ? "totalEmissiveRadiance += vGlow + vTone * vPick * 0.5;" : "totalEmissiveRadiance += vGlow;")
      .replace("#include <lights_fragment_begin>", BEGIN)
      .replace("#include <lights_fragment_maps>", LIGHT);
  };
  m.customProgramCacheKey = () => kind;
  return m;
}

export const materials = {
  kit: () => make("kit"),
  bag: () => make("bag"),
  floor: (maps: { uFloor: { value: Texture | null }; uGrain: { value: Texture | null }; uPaint: { value: Texture | null }; uTone: { value: Color } }) => make("floor", maps),
};

/** 8-bit values stored as square roots, as a texture. */
export function sheet(data: Uint8Array, width: number, height: number, channels: 1 | 3, blurred = false): DataTexture {
  const out = new Uint8Array(width * height * 4);
  for (let i = 0; i < width * height; i++) {
    for (let c = 0; c < 3; c++) out[i * 4 + c] = data[i * channels + (channels === 3 ? c : 0)]!;
    out[i * 4 + 3] = 255;
  }
  const t = new DataTexture(out, width, height, RGBAFormat, UnsignedByteType);
  t.minFilter = t.magFilter = LinearFilter;
  if (blurred) { t.generateMipmaps = true; t.minFilter = LinearMipmapLinearFilter; t.wrapS = RepeatWrapping; }
  t.colorSpace = NoColorSpace;
  t.needsUpdate = true;
  return t;
}

/** Fine structure of concrete, made of noise that repeats without a seam. */
export function grain(size = 512): DataTexture {
  const field = new Float32Array(size * size);
  let seed = 7;
  const random = () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;
  for (const [cells, weight] of [[4, 0.9], [8, 0.8], [16, 0.7], [32, 0.65], [64, 0.6], [128, 0.55], [256, 0.5]] as const) {
    const g = Float32Array.from({ length: cells * cells }, random);
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
      const u = (x / size) * cells, v = (y / size) * cells, x0 = Math.floor(u), y0 = Math.floor(v);
      const f = u - x0, k = v - y0, a = f * f * (3 - 2 * f), b = k * k * (3 - 2 * k), at = (i: number, j: number) => g[(j % cells) * cells + (i % cells)]!;
      field[y * size + x]! += weight * ((at(x0, y0) * (1 - a) + at(x0 + 1, y0) * a) * (1 - b) + (at(x0, y0 + 1) * (1 - a) + at(x0 + 1, y0 + 1) * a) * b);
    }
  }
  let low = Infinity, high = -Infinity;
  for (const v of field) { low = Math.min(low, v); high = Math.max(high, v); }
  const out = new Uint8Array(size * size * 2);
  field.forEach((v, i) => { out[i * 2] = out[i * 2 + 1] = Math.max(0, Math.min(255, 128 + ((v - low) / (high - low) - 0.5) * 380)); });
  const t = new DataTexture(out, size, size, RGFormat, UnsignedByteType);
  t.wrapS = t.wrapT = RepeatWrapping;
  t.minFilter = LinearMipmapLinearFilter;
  t.magFilter = LinearFilter;
  t.generateMipmaps = true;
  t.anisotropy = 4;
  t.needsUpdate = true;
  return t;
}
