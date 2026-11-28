import { MutableRefObject, useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { ContactShadows, GizmoHelper, GizmoViewport, Html, Line, OrbitControls, OrthographicCamera } from "@react-three/drei";
import { Line2, LineGeometry, LineMaterial } from "three-stdlib";
import type { OrbitControls as OrbitControlsImpl } from "three-stdlib";
import type { Settings } from "../../lib/api";
import { UNDER_COLOUR } from "../../lib/draw/paths";
import { forceLevel } from "../../lib/timeline";

/*
 * The 3D scene, from Carla's prototype (react-three-fiber). World units are millimetres in the
 * tracker frame (see toWorld). Everything that moves reads `timeRef` inside useFrame, so React does
 * not re-render on every frame.
 */

/** One finger's path: time (s), position (mm, tracker frame) and force (N) per sample; `under` marks
 *  samples estimated to be under a breast (api/analysis/under.py), when the backend has the model. */
export interface FingerPath { hand: number; t: number[]; x: number[]; y: number[]; z: number[]; f: number[]; under?: boolean[] }
export { UNDER_COLOUR };
/** A press as a point of the search pattern. */
export interface Site { t: number; x: number; y: number; z: number; peak: number; hand: number }
/** The model in world coordinates, with the time each vertex was first palpated. */
export interface ModelGeometry {
  wx: Float32Array; wy: Float32Array; wz: Float32Array; index: Uint32Array;
  firstContact: Float32Array; region: number[] | null; regionIdx: number[];
}
export type Preset = "front" | "oblique" | "side";

/** Tracker frame (x head→feet, y up, z across) → three.js world. z is mirrored so that, seen from
 *  above with the head at the top, the lab's z axis runs to the right as in its coordinate figure. */
export const toWorld = (x: number, y: number, z: number): [number, number, number] => [x, y, -z];

/** Index of the last time <= t. */
export function frameAt(times: number[], t: number): number {
  let lo = 0, hi = times.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (times[mid] <= t) lo = mid; else hi = mid - 1;
  }
  return lo;
}

const TRAIL_POINTS = 90;
const TIP_RADIUS = 4.5;
const MAX_SITES = 600;
const BASE = new THREE.Color("#e9d6c8");
const REGION = new THREE.Color("#e2c6b4");
const PALPATED = new THREE.Color("#9fd3b0");
const STAGE = "#eef1f5";

function dentSkirt(d: number, core: number, radius: number): number {
  const s = (d - core) / (radius - core);
  if (s <= 0) return 0;
  if (s >= 1) return 1;
  return s * s * (3 - 2 * s);
}

interface Frame { center: THREE.Vector3; radius: number; floorY: number }
function modelFrame(geom: ModelGeometry | null): Frame {
  if (!geom) return { center: new THREE.Vector3(0, 80, 0), radius: 220, floorY: -5 };
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  for (let v = 0; v < geom.wx.length; v += 1) {
    const p = [geom.wx[v], geom.wy[v], geom.wz[v]];
    for (let k = 0; k < 3; k += 1) { lo[k] = Math.min(lo[k], p[k]); hi[k] = Math.max(hi[k], p[k]); }
  }
  return {
    center: new THREE.Vector3((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2),
    radius: Math.max(hi[0] - lo[0], hi[2] - lo[2]) / 2, floorY: lo[1],
  };
}

function TissueModel({ geom, paths, timeRef, dent, paint, opacity, settings }: {
  geom: ModelGeometry; paths: FingerPath[]; timeRef: MutableRefObject<number>; dent: boolean; paint: boolean;
  opacity: number; settings: Settings;
}) {
  const v = settings.viewer;
  const levels = useMemo(() => ({
    light: new THREE.Color(settings.levelColours.light), medium: new THREE.Color(settings.levelColours.medium),
    deep: new THREE.Color(settings.levelColours.deep),
  }), [settings]);
  const { geometry, pos, col } = useMemo(() => {
    const n = geom.wx.length;
    const positions = new Float32Array(n * 3);
    for (let i = 0; i < n; i += 1) {
      positions[3 * i] = geom.wx[i]; positions[3 * i + 1] = geom.wy[i]; positions[3 * i + 2] = geom.wz[i];
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    g.setAttribute("color", new THREE.BufferAttribute(new Float32Array(n * 3), 3));
    g.setIndex(new THREE.BufferAttribute(geom.index, 1));
    g.computeVertexNormals();
    g.computeBoundingSphere();
    return { geometry: g, pos: g.attributes.position as THREE.BufferAttribute, col: g.attributes.color as THREE.BufferAttribute };
  }, [geom]);
  useEffect(() => () => geometry.dispose(), [geometry]);
  const last = useRef({ time: NaN, pressed: false, key: "" });

  useFrame(() => {
    const time = timeRef.current;
    const key = `${dent}|${paint}`;
    const presses: [number, number, number, keyof typeof levels][] = [];
    if (dent) {
      for (const d of paths) {
        const i = frameAt(d.t, time);
        const level = forceLevel(d.f[i], settings);
        if (level !== "none") presses.push([...toWorld(d.x[i], d.y[i], d.z[i]), level]);
      }
    }
    if (time === last.current.time && key === last.current.key && !presses.length && !last.current.pressed) return;
    last.current = { time, pressed: presses.length > 0, key };

    const { wx, wy, wz, firstContact, region } = geom;
    const p = pos.array as Float32Array, c = col.array as Float32Array, n = wx.length;
    const tmp = new THREE.Color();
    for (let i = 0; i < n; i += 1) {
      p[3 * i + 1] = wy[i];
      const base = paint && firstContact[i] <= time ? PALPATED : region && region[i] ? REGION : BASE;
      c[3 * i] = base.r; c[3 * i + 1] = base.g; c[3 * i + 2] = base.b;
    }
    const r2 = v.dentRadius * v.dentRadius;
    for (const [fx, fy, fz, level] of presses) {
      for (let i = 0; i < n; i += 1) {
        const dx = wx[i] - fx, dz = wz[i] - fz, d2 = dx * dx + dz * dz;
        if (d2 >= r2 || wy[i] <= fy) continue;
        const allowed = fy + (wy[i] - fy) * dentSkirt(Math.sqrt(d2), v.dentCore, v.dentRadius);
        if (allowed < p[3 * i + 1]) p[3 * i + 1] = allowed;
        // the colour carries the pressure level; depth only changes how solid it is
        const glow = 0.55 + 0.45 * Math.min(1, (wy[i] - allowed) / v.glowDepth);
        tmp.setRGB(c[3 * i], c[3 * i + 1], c[3 * i + 2]).lerp(levels[level], glow);
        c[3 * i] = tmp.r; c[3 * i + 1] = tmp.g; c[3 * i + 2] = tmp.b;
      }
    }
    pos.needsUpdate = true;
    col.needsUpdate = true;
    geometry.computeVertexNormals();
  });

  return (
    <mesh geometry={geometry} castShadow receiveShadow>
      <meshPhysicalMaterial vertexColors roughness={0.74} metalness={0} clearcoat={0.05} clearcoatRoughness={0.8}
        sheen={0.3} sheenRoughness={0.9} sheenColor="#dfe6ee" transparent={opacity < 1} opacity={opacity}
        depthWrite={opacity >= 1} />
    </mesh>
  );
}

function FingerActor({ path, colour, timeRef, settings, cube }: {
  path: FingerPath; colour: string; timeRef: MutableRefObject<number>; settings: Settings; cube: boolean;
}) {
  const { size } = useThree();
  const tip = useRef<THREE.Mesh>(null);
  const material = useRef<THREE.MeshStandardMaterial>(null);
  const last = useRef(NaN);
  const background = useMemo(() => new THREE.Color(STAGE), []);
  const colourObj = useMemo(() => new THREE.Color(colour), [colour]);
  const underObj = useMemo(() => new THREE.Color(UNDER_COLOUR), []);

  const trail = useMemo(() => {
    const g = new LineGeometry();
    g.setPositions(new Float32Array(TRAIL_POINTS * 3));
    g.setColors(new Float32Array(TRAIL_POINTS * 3));
    const m = new LineMaterial({ linewidth: 2.2, vertexColors: true, transparent: true, opacity: 0.92, depthWrite: false });
    const l = new Line2(g, m);
    l.frustumCulled = false;
    return l;
  }, []);
  useEffect(() => { trail.material.resolution.set(size.width, size.height); }, [trail, size.width, size.height]);
  useEffect(() => () => { trail.geometry.dispose(); trail.material.dispose(); }, [trail]);

  useFrame(() => {
    const time = timeRef.current;
    if (time === last.current) return;
    last.current = time;
    const i = frameAt(path.t, time), i0 = frameAt(path.t, time - settings.viewer.trailSeconds);
    tip.current?.position.set(...toWorld(path.x[i], path.y[i], path.z[i]));
    const pressing = path.f[i] >= settings.contactForce;
    if (material.current) {
      // the tip takes the "under the breast" colour while the estimate says it is beneath the lifted breast
      const c = path.under?.[i] ? underObj : colourObj;
      material.current.color.copy(c);
      material.current.emissive.copy(c);
      material.current.emissiveIntensity = pressing ? 0.75 : 0.12;
    }
    tip.current?.scale.setScalar(pressing ? 1.3 : 1);

    // the last few seconds, resampled onto TRAIL_POINTS points, fading into the background
    const span = Math.max(1, i - i0);
    const posBuf = (trail.geometry.attributes.instanceStart as THREE.InterleavedBufferAttribute).data;
    const colBuf = (trail.geometry.attributes.instanceColorStart as THREE.InterleavedBufferAttribute).data;
    const P = posBuf.array as Float32Array, C = colBuf.array as Float32Array;
    for (let k = 0; k < TRAIL_POINTS - 1; k += 1) {
      const a = i0 + Math.floor((span * k) / (TRAIL_POINTS - 1));
      const b = i0 + Math.floor((span * (k + 1)) / (TRAIL_POINTS - 1));
      const pa = toWorld(path.x[a], path.y[a], path.z[a]), pb = toWorld(path.x[b], path.y[b], path.z[b]);
      P.set([...pa, ...pb], 6 * k);
      const ca = background.clone().lerp(colourObj, (k / (TRAIL_POINTS - 1)) ** 1.5);
      const cb = background.clone().lerp(colourObj, ((k + 1) / (TRAIL_POINTS - 1)) ** 1.5);
      C.set([ca.r, ca.g, ca.b, cb.r, cb.g, cb.b], 6 * k);
    }
    posBuf.needsUpdate = true;
    colBuf.needsUpdate = true;
  });

  return (
    <>
      <primitive object={trail} />
      <mesh ref={tip} castShadow>
        {cube ? <boxGeometry args={[TIP_RADIUS * 1.7, TIP_RADIUS * 1.7, TIP_RADIUS * 1.7]} /> : <sphereGeometry args={[TIP_RADIUS, 24, 24]} />}
        <meshStandardMaterial ref={material} color={colour} emissive={colour} emissiveIntensity={0.12} roughness={0.3} metalness={0.05} />
      </mesh>
    </>
  );
}

/** The whole path of each finger (faint), every sample where it was touching (dots), and the samples
 *  estimated to be under a breast (magenta dots). */
function StaticPaths({ paths, colours, showPaths, showContacts, showUnder, contactForce }: {
  paths: FingerPath[]; colours: string[]; showPaths: boolean; showContacts: boolean; showUnder: boolean; contactForce: number;
}) {
  const items = useMemo(() => paths.map((d, k) => {
    const pts: [number, number, number][] = [], contacts: number[] = [], under: number[] = [];
    for (let i = 0; i < d.t.length; i += 1) {
      const w = toWorld(d.x[i], d.y[i], d.z[i]);
      pts.push(w);
      if (d.f[i] >= contactForce) contacts.push(...w);
      if (d.under?.[i]) under.push(...w);
    }
    return { pts, contacts: new Float32Array(contacts), under: new Float32Array(under), colour: colours[k] };
  }), [paths, colours, contactForce]);
  return (
    <>
      {items.map((it, k) => (
        <group key={k}>
          {showPaths && it.pts.length > 1 && <Line points={it.pts} color={it.colour} lineWidth={1} transparent opacity={0.13} depthWrite={false} />}
          {showContacts && it.contacts.length > 0 && (
            <points>
              <bufferGeometry>
                <bufferAttribute attach="attributes-position" array={it.contacts} count={it.contacts.length / 3} itemSize={3} />
              </bufferGeometry>
              <pointsMaterial color={it.colour} size={2.5} sizeAttenuation transparent opacity={0.6} depthWrite={false} />
            </points>
          )}
          {showUnder && it.under.length > 0 && (
            <points>
              <bufferGeometry>
                <bufferAttribute attach="attributes-position" array={it.under} count={it.under.length / 3} itemSize={3} />
              </bufferGeometry>
              <pointsMaterial color={UNDER_COLOUR} size={4} sizeAttenuation depthTest={false} />
            </points>
          )}
        </group>
      ))}
    </>
  );
}

/** The search pattern as it unfolds: each press so far as a small ball (pressure colour), joined in order. */
function PatternSoFar({ sites, timeRef, settings }: { sites: Site[]; timeRef: MutableRefObject<number>; settings: Settings }) {
  const mesh = useRef<THREE.InstancedMesh>(null);
  const last = useRef(-1);
  const { size } = useThree();
  const world = useMemo(() => sites.slice(0, MAX_SITES).map((s) => ({
    p: toWorld(s.x, s.y + 1.5, s.z), t: s.t, colour: settings.levelColours[forceLevel(s.peak, settings)] ?? settings.levelColours.light,
  })), [sites, settings]);
  const line = useMemo(() => {
    const g = new LineGeometry();
    g.setPositions(new Float32Array(MAX_SITES * 3));
    const m = new LineMaterial({ color: 0x9aa1ab, linewidth: 1.5, transparent: true, opacity: 0.9, depthWrite: false });
    const l = new Line2(g, m);
    l.frustumCulled = false;
    return l;
  }, []);
  useEffect(() => { line.material.resolution.set(size.width, size.height); }, [line, size.width, size.height]);
  useEffect(() => () => { line.geometry.dispose(); line.material.dispose(); }, [line]);
  const dummy = useMemo(() => new THREE.Object3D(), []);
  const colour = useMemo(() => new THREE.Color(), []);

  useFrame(() => {
    const time = timeRef.current;
    let n = 0;
    while (n < world.length && world[n].t <= time) n += 1;
    if (n === last.current) return;
    last.current = n;
    const inst = mesh.current;
    if (inst) {
      for (let i = 0; i < n; i += 1) {
        dummy.position.set(...world[i].p);
        dummy.scale.setScalar(i === n - 1 ? 1.4 : 1);
        dummy.updateMatrix();
        inst.setMatrixAt(i, dummy.matrix);
        inst.setColorAt(i, colour.set(world[i].colour));
      }
      inst.count = n;
      inst.instanceMatrix.needsUpdate = true;
      if (inst.instanceColor) inst.instanceColor.needsUpdate = true;
    }
    const buf = (line.geometry.attributes.instanceStart as THREE.InterleavedBufferAttribute).data;
    const P = buf.array as Float32Array;
    for (let k = 0; k < P.length / 6; k += 1) {
      const a = world[Math.min(k, Math.max(n - 1, 0))], b = world[Math.min(k + 1, Math.max(n - 1, 0))];
      if (!a) break;
      P.set([...a.p, ...b.p], 6 * k);
    }
    buf.needsUpdate = true;
    line.visible = n > 1;
  });

  return (
    <group>
      <primitive object={line} />
      <instancedMesh ref={mesh} args={[undefined, undefined, MAX_SITES]} frustumCulled={false}>
        <sphereGeometry args={[3.2, 12, 12]} />
        <meshStandardMaterial roughness={0.5} metalness={0} />
      </instancedMesh>
    </group>
  );
}

function Labels({ frame, navel }: { frame: Frame; navel: [number, number, number] }) {
  const { center, radius, floorY } = frame;
  return (
    <>
      <Html position={[center.x - radius * 0.92, floorY + 2, center.z]} center style={{ pointerEvents: "none" }}>
        <span className="viewer-label">head</span>
      </Html>
      <Html position={[center.x + radius * 0.92, floorY + 2, center.z]} center style={{ pointerEvents: "none" }}>
        <span className="viewer-label">feet</span>
      </Html>
      <group position={navel}>
        <mesh rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[4, 6, 32]} />
          <meshBasicMaterial color="#5f6b7a" transparent opacity={0.8} side={THREE.DoubleSide} />
        </mesh>
        <Html position={[0, 0, 10]} center style={{ pointerEvents: "none" }}><span className="viewer-label">navel</span></Html>
      </group>
    </>
  );
}

const PRESETS: Record<Preset, [number, number, number]> = {
  front: [0.03, 1, 0],        // the examiner's view: from above, head at the top
  oblique: [0.6, 0.8, 0.7],
  side: [0.05, 0.22, 1],
};

function CameraRig({ preset, zoom, frame }: { preset: Preset; zoom: { n: number; factor: number }; frame: Frame }) {
  const { camera, size, controls } = useThree();
  useEffect(() => {
    const { center, radius } = frame;
    const cam = camera as THREE.OrthographicCamera;
    cam.position.copy(center).add(new THREE.Vector3(...PRESETS[preset]).normalize().multiplyScalar(radius * 4));
    cam.up.set(0, 1, 0);
    cam.lookAt(center);
    cam.zoom = Math.min(size.width, size.height) / (radius * 2.25);
    cam.near = 1;
    cam.far = radius * 20;
    cam.updateProjectionMatrix();
    const orbit = controls as unknown as OrbitControlsImpl | null;
    if (orbit) { orbit.target.copy(center); orbit.update(); }
  }, [preset, frame, camera, controls, size.width, size.height]);
  useEffect(() => {
    if (!zoom.n) return;
    const cam = camera as THREE.OrthographicCamera;
    cam.zoom *= zoom.factor;
    cam.updateProjectionMatrix();
  }, [zoom, camera]);
  return null;
}

export default function Viewer3D({ geom, paths, colours, navel, timeRef, settings, showModel, opacity, showPaths, showContacts,
  showUnder = false, dent, paint, sites, preset, zoom }: {
  geom: ModelGeometry | null; paths: FingerPath[]; colours: string[]; navel: number[]; timeRef: MutableRefObject<number>;
  settings: Settings; showModel: boolean; opacity: number; showPaths: boolean; showContacts: boolean; showUnder?: boolean; dent: boolean;
  paint: boolean; sites: Site[] | null; preset: Preset; zoom: { n: number; factor: number };
}) {
  const frame = useMemo(() => modelFrame(geom), [geom]);
  const navelWorld = useMemo(() => toWorld(navel[0], navel[1], navel[2]), [navel]);
  return (
    <Canvas shadows dpr={[1, 2]} style={{ background: "transparent" }}
      gl={{ alpha: true, antialias: true, toneMapping: THREE.ACESFilmicToneMapping, toneMappingExposure: 1.0 }}>
      <OrthographicCamera makeDefault position={[0, 800, 0]} near={1} far={5000} zoom={1.5} />
      <CameraRig preset={preset} zoom={zoom} frame={frame} />
      <OrbitControls makeDefault enableZoom={false} enablePan enableDamping dampingFactor={0.12} minPolarAngle={0} maxPolarAngle={Math.PI * 0.95} />

      <hemisphereLight args={["#ffffff", "#b8c0c8", 0.85]} />
      <directionalLight position={[250, 700, 350]} intensity={1.6} castShadow shadow-mapSize={[2048, 2048]} shadow-bias={-0.0004}
        shadow-camera-left={-380} shadow-camera-right={380} shadow-camera-top={380} shadow-camera-bottom={-380}
        shadow-camera-near={50} shadow-camera-far={2000} />
      <directionalLight position={[-400, 300, -300]} intensity={0.4} color="#cfe0ff" />
      <directionalLight position={[0, 120, -600]} intensity={0.2} color="#7fb4ff" />

      {geom && showModel && <TissueModel geom={geom} paths={paths} timeRef={timeRef} dent={dent} paint={paint} opacity={opacity} settings={settings} />}
      {(showPaths || showContacts || showUnder) && <StaticPaths paths={paths} colours={colours} showPaths={showPaths}
        showContacts={showContacts} showUnder={showUnder} contactForce={settings.contactForce} />}
      {paths.map((d, k) => (
        <FingerActor key={`${d.hand}-${colours[k]}`} path={d} colour={colours[k]} timeRef={timeRef} settings={settings} cube={d.hand === 2} />
      ))}
      {sites && sites.length > 0 && <PatternSoFar sites={sites} timeRef={timeRef} settings={settings} />}
      <Labels frame={frame} navel={navelWorld} />
      <ContactShadows position={[frame.center.x, frame.floorY - 1, frame.center.z]} scale={frame.radius * 3.2} blur={2.4}
        far={160} opacity={0.35} frames={1} resolution={512} />
      <GizmoHelper alignment="bottom-right" margin={[52, 56]}>
        <GizmoViewport axisColors={["#c9647a", "#5fae78", "#5b8fd6"]} labelColor="#0f1419" hideNegativeAxes axisHeadScale={0.8} />
      </GizmoHelper>
    </Canvas>
  );
}
