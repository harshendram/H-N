import {
  Color, DataTexture, DoubleSide, FrontSide, LinearFilter, LinearMipmapLinearFilter, MeshDepthMaterial, MeshStandardMaterial, NoColorSpace, RGBADepthPacking, RGBAFormat, RepeatWrapping, RGFormat, ShaderChunk, ShaderMaterial, UnsignedByteType, Vector2, Vector3,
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

/** Shared by all materials, so that a change of the light changes one place. */
export const shared = {
  uPalette: { value: [] as Vector4[] }, // colour, roughness
  uSurface: { value: [] as Vector2[] }, // metalness, what kind of structure it has
  uGlow: { value: [] as Vector3[] }, // light that a material gives off by itself
  uTop: { value: 1 },
  uAir: { value: null as Texture | null },
  uAirTop: { value: 1 },
  uArea: { value: new Vector4() }, // left, back, width, depth of the measured air
  uAround: { value: null as Texture | null },
  uAroundTop: { value: 1 },
  uGrain: { value: null as Texture | null },
  uPlan: { value: 0 }, // 1: the house is a pale drawing, and only what moves has colour
};
let names: string[] = [];
export const indexOf = (name: string) => names.indexOf(name);
const STRUCTURE: Record<string, number> = { parquet: 1, oak: 2, oakdark: 2, bark: 2, deck: 3, plaster: 4, outside: 4, cream: 4, grass: 5, path: 6, soil: 6, linen: 7, felt: 7, clay: 6 };

export function setPalette(materials: string[]) {
  names = materials;
  const all = palette as unknown as Record<string, [string, number, number]>;
  shared.uPalette.value = materials.map((m) => { const c = new Color(all[m]![0]); return new Vector4(c.r, c.g, c.b, all[m]![1]); });
  shared.uSurface.value = materials.map((m) => new Vector2(all[m]![2], STRUCTURE[m] ?? 0));
  shared.uGlow.value = materials.map(() => new Vector3());
}
/** How strongly a material shines by itself. */
export function glow(name: string, strength: number) {
  const i = indexOf(name), c = shared.uPalette.value[i]!;
  shared.uGlow.value[i]!.set(c.x, c.y, c.z).multiplyScalar(strength);
}

const LIGHT = /* glsl */ `
  irradiance += baked * PI;
  // Reflections: one look at the baked view from the middle of the house, more blurred the rougher the surface is.
  // They fade where little light arrives, or corners would shine.
  vec3 mirrored = inverseTransformDirection( reflect( - geometryViewDir, geometryNormal ), viewMatrix );
  vec3 seen = textureLod( uAround, vec2( atan( mirrored.z, mirrored.x ) * RECIPROCAL_PI2, asin( clamp( mirrored.y, -1.0, 1.0 ) ) * RECIPROCAL_PI ) + 0.5, material.roughness * 6.0 ).rgb;
  radiance += seen * seen * uAroundTop * clamp( dot( baked, vec3( 0.7 ) ) / uAirTop * 1.5, 0.06, 1.0 );
`;
// One sun with two shadow pictures: that of the house, and that of what moves.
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
  vec3 airFrom( vec2 at, float side ) { vec3 c = texture2D( uAir, vec2( at.x, ( clamp( at.y, 0.03, 0.97 ) + side ) / 12.0 ) ).rgb; return c * c * uAirTop; }
  vec3 air( vec3 n, vec3 p ) {
    vec2 at = clamp( ( p.xz - uArea.xy ) / uArea.zw, 0.01, 0.99 );
    float level = p.y < 3.62 ? 0.0 : p.y < 7.55 ? 4.0 : 8.0;
    vec3 up = airFrom( at, level ), front = airFrom( at, level + 1.0 ), left = airFrom( at, level + 2.0 ), right = airFrom( at, level + 3.0 ), q = n * n;
    return q.y * ( n.y > 0.0 ? up : 0.4 * front ) + q.z * ( n.z > 0.0 ? front : 0.45 * ( left + right ) ) + q.x * ( n.x > 0.0 ? right : left );
  }`;
/** Wood, plaster and grass, made of noise and of the place in the room. */
const STRUCTURES = /* glsl */ `
  uniform sampler2D uGrain;
  float odd( vec2 v ) { return fract( dot( v, vec2( 0.7548776662, 0.5698402910 ) ) + 0.37 ); }
  vec3 structured( float kind, vec3 p, vec3 n, vec3 tone, inout float rough ) {
    vec3 q = abs( n );
    vec2 flat_; flat_ = q.y > q.x && q.y > q.z ? p.xz : q.x > q.z ? p.zy : p.xy;
    if ( kind < 1.5 ) { // parquet in a chevron
      float w = 0.62, u = p.x / w, side = step( 0.5, fract( u ) ), across = abs( fract( u ) - 0.5 ) * w, along = p.z + across;
      float k = floor( along / 0.098 ), o = odd( vec2( k, floor( u * 2.0 ) ) );
      vec2 fine = vec2( ( side > 0.5 ? p.x - p.z : p.x + p.z ) * 0.42 + o * 5.0, along * 4.6 + o * 3.0 );
      float g = texture2D( uGrain, fine ).g, wide = fwidth( along ) * 1.2, joint = min( abs( fract( along / 0.098 ) - 0.5 ) * 0.098, min( across, 0.5 * w - across ) );
      joint = min( min( fract( along / 0.098 ), 1.0 - fract( along / 0.098 ) ) * 0.098, min( across, 0.5 * w - across ) );
      float line = 1.0 - smoothstep( 0.0, 0.0022 + wide, joint );
      float near = 1.0 - smoothstep( 0.012, 0.05, wide );
      rough = mix( rough, clamp( rough + 0.32 * ( 0.55 - g ), 0.18, 0.9 ), near );
      return tone * mix( 1.0, ( 0.86 + 0.26 * o ) * ( 0.86 + 0.28 * g ) * ( 1.0 - 0.45 * line ), max( near, 0.25 ) );
    }
    if ( kind < 2.5 ) { // sawn wood
      vec2 at = q.y > 0.7 ? vec2( p.x * 0.32, p.z * 2.7 ) : q.x > 0.7 ? vec2( p.z * 0.32, p.y * 2.7 ) : vec2( p.x * 0.32, p.y * 2.7 );
      float g = texture2D( uGrain, at ).g;
      return tone * ( 0.84 + 0.32 * g );
    }
    if ( kind < 3.5 ) { // boards of the terrace
      float k = floor( p.x / 0.145 ), o = odd( vec2( k, floor( p.z / 1.9 + odd( vec2( k, 3.0 ) ) * 1.9 ) ) ), e = min( fract( p.x / 0.145 ), 1.0 - fract( p.x / 0.145 ) ) * 0.145, wide = fwidth( p.x );
      float g = texture2D( uGrain, vec2( p.x * 3.4, p.z * 0.3 + o * 4.0 ) ).g;
      return tone * ( 0.88 + 0.22 * o ) * ( 0.86 + 0.28 * g ) * ( 1.0 - 0.5 * ( 1.0 - smoothstep( 0.002, 0.005 + wide, e ) ) * ( 1.0 - smoothstep( 0.02, 0.06, wide ) ) );
    }
    float broad = texture2D( uGrain, flat_ * 0.09 ).g, close = texture2D( uGrain, flat_ * 0.7 ).g;
    if ( kind < 4.5 ) return tone * ( 0.965 + 0.05 * broad + 0.02 * close );
    if ( kind < 5.5 ) return tone * ( 0.74 + 0.34 * broad + 0.24 * close ) * mix( vec3( 1.0 ), vec3( 1.1, 1.02, 0.78 ), smoothstep( 0.45, 0.8, broad ) );
    if ( kind < 6.5 ) return tone * ( 0.88 + 0.14 * broad + 0.12 * close );
    float weave = texture2D( uGrain, flat_ * 5.0 ).g;
    return tone * ( 0.92 + 0.16 * weave );
  }`;

type Kind = "kit" | "robot" | "capsule";
const BONES = /* glsl */ `
  attribute float aBone; uniform highp sampler2D uBones;
  mat4 bone() { int b = int( aBone + 0.5 ); return mat4( texelFetch( uBones, ivec2( 0, b ), 0 ), texelFetch( uBones, ivec2( 1, b ), 0 ), texelFetch( uBones, ivec2( 2, b ), 0 ), texelFetch( uBones, ivec2( 3, b ), 0 ) ); }`;

function make(kind: Kind, extra: Record<string, { value: unknown }> = {}): MeshStandardMaterial {
  const m = new MeshStandardMaterial({ roughness: 1, metalness: 0, shadowSide: FrontSide }); // walls throw their shadow from the outer side, so no sun creeps into the corners
  m.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, shared, extra);
    const n = names.length || 64;
    const vertexHead = /* glsl */ `
      attribute float aMat; uniform vec4 uPalette[${n}]; uniform vec2 uSurface[${n}]; uniform vec3 uGlow[${n}];
      varying vec3 vTone; varying vec3 vSurface; varying vec3 vGlow; varying vec3 vAt; varying vec3 vUp;
      ${kind === "kit" ? "attribute vec3 aLight; uniform float uTop; varying vec3 vBaked;" : "attribute float aShade; varying float vShade;"}
      ${kind === "robot" ? BONES : ""} ${kind === "capsule" ? "attribute vec4 aTint;" : ""}`;
    const body = /* glsl */ `
      int mat = int( aMat + 0.5 );
      vTone = uPalette[ mat ].rgb; vSurface = vec3( uPalette[ mat ].a, uSurface[ mat ] ); vGlow = uGlow[ mat ];
      ${kind === "kit" ? "vBaked = aLight * aLight * uTop; vAt = position; vUp = normal;" : kind === "robot" ? /* glsl */ `
        mat4 b = bone(); vec4 eyes = texelFetch( uBones, ivec2( 4, int( aBone + 0.5 ) ), 0 );
        transformed = ( b * vec4( transformed, 1.0 ) ).xyz; vShade = aShade * aShade; vAt = transformed; vUp = mat3( b ) * normal;
        if ( mat == ${indexOf("eye")} ) { vTone = eyes.rgb * 0.4; vGlow = eyes.rgb * eyes.a; }` : /* glsl */ `
        vShade = 1.0; vAt = ( instanceMatrix * vec4( transformed, 1.0 ) ).xyz; vUp = mat3( instanceMatrix ) * normal;
        if ( mat == ${indexOf("body")} ) { vTone = aTint.rgb * aTint.rgb; vGlow = vTone * aTint.a * 1.6; }`}`;
    s.vertexShader = s.vertexShader.replace("void main() {", `${vertexHead}\nvoid main() {`).replace("#include <begin_vertex>", `#include <begin_vertex>\n${body}`);
    if (kind === "robot") s.vertexShader = s.vertexShader.replace("#include <beginnormal_vertex>", "#include <beginnormal_vertex>\nobjectNormal = mat3( bone() ) * objectNormal;");

    const head = /* glsl */ `
      varying vec3 vTone; varying vec3 vSurface; varying vec3 vGlow; varying vec3 vAt; varying vec3 vUp; uniform sampler2D uAround; uniform float uAroundTop; uniform float uPlan;
      ${kind === "kit" ? `varying vec3 vBaked; uniform float uAirTop; ${STRUCTURES}` : `varying float vShade; ${AIR}`}`;
    const color = kind === "kit"
      ? "float rough = vSurface.x; vec3 tone = vSurface.z > 0.5 ? structured( vSurface.z, vAt, normalize( vUp ), vTone, rough ) : vTone; diffuseColor.rgb *= mix( tone, vec3( 0.52, 0.66, 0.72 ) * ( 0.55 + 0.45 * dot( tone, vec3( 0.33 ) ) ), uPlan * 0.86 ); vec3 baked = vBaked;"
      : "float rough = vSurface.x; diffuseColor.rgb *= vTone; vec3 baked = air( normalize( vUp ), vAt ) * vShade;";
    s.fragmentShader = s.fragmentShader
      .replace("void main() {", `${head}\nvoid main() {`)
      .replace("#include <map_fragment>", color)
      .replace("#include <roughnessmap_fragment>", "float roughnessFactor = rough;")
      .replace("#include <metalnessmap_fragment>", `float metalnessFactor = vSurface.y${kind === "kit" ? " * ( 1.0 - uPlan )" : ""};`)
      .replace("#include <emissivemap_fragment>", "totalEmissiveRadiance += vGlow;")
      .replace("#include <lights_fragment_begin>", BEGIN)
      .replace("#include <lights_fragment_maps>", LIGHT);
  };
  m.customProgramCacheKey = () => `house/${kind}`;
  return m;
}

const toEye = /* glsl */ `varying vec3 vN; varying vec3 vP; void main() { vec4 p = modelMatrix * vec4( position, 1.0 ); vP = p.xyz; vN = normal; gl_Position = projectionMatrix * viewMatrix * p; }`;
export const surfaces = {
  kit: () => make("kit"),
  robot: (bones: Texture) => make("robot", { uBones: { value: bones } }),
  capsule: () => make("capsule"),
  /** The same turning and moving for the shadow of the robots. */
  robotShadow(bones: Texture) {
    const m = new MeshDepthMaterial({ depthPacking: RGBADepthPacking });
    m.onBeforeCompile = (s) => {
      s.uniforms.uBones = { value: bones };
      s.vertexShader = s.vertexShader.replace("void main() {", `${BONES}\nvoid main() {`).replace("#include <begin_vertex>", "#include <begin_vertex>\ntransformed = ( bone() * vec4( transformed, 1.0 ) ).xyz;");
    };
    m.customProgramCacheKey = () => "house/robot-shadow";
    return m;
  },
  /** Clear glass: almost nothing where you look straight through, bright where the surface turns away. */
  glass: (sun: Vector3) => new ShaderMaterial({
    uniforms: { ...shared, uSun: { value: sun } }, transparent: true, depthWrite: false, side: DoubleSide, vertexShader: toEye,
    fragmentShader: /* glsl */ `
      uniform sampler2D uAround; uniform float uAroundTop; uniform vec3 uSun; uniform float uPlan; varying vec3 vN; varying vec3 vP;
      void main() {
        vec3 v = normalize( cameraPosition - vP ), n = normalize( vN );
        if ( dot( n, v ) < 0.0 ) n = -n;
        float edge = pow( 1.0 - max( dot( n, v ), 0.0 ), 2.6 );
        vec3 r = reflect( -v, n );
        vec3 seen = textureLod( uAround, vec2( atan( r.z, r.x ) * 0.15915494, asin( clamp( r.y, -1.0, 1.0 ) ) * 0.31830989 ) + 0.5, 1.0 ).rgb;
        float spark = pow( max( dot( r, uSun ), 0.0 ), 260.0 );
        vec3 c = mix( vec3( 0.80, 0.93, 0.95 ), seen * seen * uAroundTop, 0.45 ) + spark * vec3( 1.0, 0.9, 0.72 ) * 3.0;
        c = mix( c, vec3( 0.05, 0.42, 0.52 ), uPlan * 0.8 );
        gl_FragColor = vec4( c, clamp( 0.045 + 0.62 * edge + spark + uPlan * 0.3, 0.0, 0.95 ) );
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  }),
  /** The morning sky, behind everything. */
  sky: () => new ShaderMaterial({
    depthTest: false, depthWrite: false, toneMapped: false, uniforms: { uBack: { value: null }, uSun: { value: new Vector3() } },
    vertexShader: "varying vec3 vDir; void main() { vec4 far = inverse( projectionMatrix ) * vec4( position.xy, 1.0, 1.0 ); vDir = mat3( inverse( viewMatrix ) ) * ( far.xyz / far.w ); gl_Position = vec4( position.xy, 1.0, 1.0 ); }",
    fragmentShader: /* glsl */ `
      varying vec3 vDir; uniform vec3 uSun;
      void main() {
        vec3 d = normalize( vDir );
        vec3 c = mix( vec3( 0.965, 0.937, 0.886 ), vec3( 0.905, 0.920, 0.910 ), smoothstep( -0.42, -0.12, d.y ) );
        c = mix( c, vec3( 0.780, 0.872, 0.918 ), smoothstep( -0.16, 0.16, d.y ) );
        c = mix( c, vec3( 0.600, 0.760, 0.860 ), smoothstep( 0.1, 0.9, d.y ) );
        c += vec3( 0.10, 0.065, 0.02 ) * pow( max( dot( d, uSun ), 0.0 ), 5.0 );
        c += ( fract( sin( dot( gl_FragCoord.xy, vec2( 12.9898, 78.233 ) ) ) * 43758.5453 ) - 0.5 ) / 255.0;
        gl_FragColor = vec4( c, 1.0 );
      }`,
  }),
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

/** Noise that repeats without a seam. */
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
