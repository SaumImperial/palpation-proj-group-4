import { useEffect, useMemo, useRef } from 'react';
import * as THREE from 'three';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { ContactShadows, GizmoHelper, GizmoViewport, Html, Line, OrbitControls, OrthographicCamera } from '@react-three/drei';
import { Line2, LineGeometry, LineMaterial } from 'three-stdlib';
import { CONTACT_FORCE_N, UNDER_COLOR, DENT_RADIUS_MM, GLOW_DEPTH_MM, TRAIL_S, bandFor, dentSkirt, frameAt, toWorld } from '../lib/playback.js';
import { PALETTE } from '../lib/theme.js';

/*
 * The 3D scene of the palpation viewer, in three.js via react-three-fiber.
 * World units are millimetres in the tracker frame (see toWorld). Everything
 * that moves reads the shared playback clock (timeRef) inside useFrame, so
 * React never re-renders per frame.
 */

function sceneColors(isDark) {
  const t = isDark ? PALETTE.dark : PALETTE.light;
  return {
    base: new THREE.Color(t.model.base),
    region: new THREE.Color(t.model.region),
    palpated: new THREE.Color(t.palpated),
    glow: new THREE.Color(t.pressure.medium),
    light: new THREE.Color(t.pressure.light),
    medium: new THREE.Color(t.pressure.medium),
    deep: new THREE.Color(t.pressure.deep),
  };
}
const TRAIL_POINTS = 90;
const TIP_RADIUS = 4.5;

function modelFrame(geom) {
  const { wx, wy, wz } = geom;
  const lo = [Infinity, Infinity, Infinity];
  const hi = [-Infinity, -Infinity, -Infinity];
  for (let v = 0; v < wx.length; v += 1) {
    lo[0] = Math.min(lo[0], wx[v]);
    hi[0] = Math.max(hi[0], wx[v]);
    lo[1] = Math.min(lo[1], wy[v]);
    hi[1] = Math.max(hi[1], wy[v]);
    lo[2] = Math.min(lo[2], wz[v]);
    hi[2] = Math.max(hi[2], wz[v]);
  }
  const center = new THREE.Vector3((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2);
  const radius = Math.max(hi[0] - lo[0], hi[2] - lo[2]) / 2;
  return { center, radius, floorY: lo[1] };
}

/** Presses at time t: [x, y, z] world positions of fingertips above the contact force. */
function pressesAt(paths, time) {
  const out = [];
  paths.forEach((d) => {
    const i = frameAt(d.timestamps_s, time);
    if (d.force_n[i] >= CONTACT_FORCE_N) {
      const band = bandFor(d.force_n[i], d.pressure_bands) || 'light';
      out.push([...toWorld(d.x_mm[i], d.y_mm[i], d.z_mm[i]), band]);
    }
  });
  return out;
}

function TissueModel({ geom, paths, timeRef, dent, paint, opacity, isDark }) {
  const COLORS = useMemo(() => sceneColors(isDark), [isDark]);
  const { geometry, pos, col } = useMemo(() => {
    const n = geom.wx.length;
    const positions = new Float32Array(n * 3);
    const colors = new Float32Array(n * 3);
    for (let v = 0; v < n; v += 1) {
      positions[3 * v] = geom.wx[v];
      positions[3 * v + 1] = geom.wy[v];
      positions[3 * v + 2] = geom.wz[v];
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    g.setAttribute('color', new THREE.BufferAttribute(colors, 3));
    g.setIndex(new THREE.BufferAttribute(geom.index, 1));
    g.computeVertexNormals();
    g.computeBoundingSphere();
    return { geometry: g, pos: g.attributes.position, col: g.attributes.color };
  }, [geom]);

  const last = useRef({ time: NaN, pressed: false, key: '' });

  useFrame(() => {
    const time = timeRef.current;
    const key = `${dent}|${paint}|${isDark}`;
    const presses = dent ? pressesAt(paths, time) : [];
    const changed = time !== last.current.time || key !== last.current.key;
    if (!changed && !presses.length && !last.current.pressed) return;
    last.current = { time, pressed: presses.length > 0, key };

    const { wx, wy, wz, firstContact, region } = geom;
    const p = pos.array;
    const c = col.array;
    const n = wx.length;
    const tmp = new THREE.Color();
    for (let v = 0; v < n; v += 1) {
      p[3 * v + 1] = wy[v];
      const base = paint && firstContact[v] <= time ? COLORS.palpated : region && region[v] ? COLORS.region : COLORS.base;
      c[3 * v] = base.r;
      c[3 * v + 1] = base.g;
      c[3 * v + 2] = base.b;
    }
    const R2 = DENT_RADIUS_MM * DENT_RADIUS_MM;
    for (const [fx, fy, fz, band] of presses) {
      const bandColor = COLORS[band] || COLORS.glow;
      for (let v = 0; v < n; v += 1) {
        const dx = wx[v] - fx;
        const dz = wz[v] - fz;
        const d2 = dx * dx + dz * dz;
        if (d2 >= R2 || wy[v] <= fy) continue;
        const allowed = fy + (wy[v] - fy) * dentSkirt(Math.sqrt(d2));
        if (allowed < p[3 * v + 1]) p[3 * v + 1] = allowed;
        // band colour carries the pressure level; depth only modulates how solid it is
        const glow = 0.55 + 0.45 * Math.min(1, (wy[v] - allowed) / GLOW_DEPTH_MM);
        tmp.setRGB(c[3 * v], c[3 * v + 1], c[3 * v + 2]).lerp(bandColor, glow);
        c[3 * v] = tmp.r;
        c[3 * v + 1] = tmp.g;
        c[3 * v + 2] = tmp.b;
      }
    }
    pos.needsUpdate = true;
    col.needsUpdate = true;
    geometry.computeVertexNormals();
  });

  return (
    <mesh geometry={geometry} castShadow receiveShadow>
      <meshPhysicalMaterial
        vertexColors
        roughness={0.74}
        metalness={0}
        clearcoat={0.05}
        clearcoatRoughness={0.8}
        sheen={0.3}
        sheenRoughness={0.9}
        sheenColor="#dfe6ee"
        transparent={opacity < 1}
        opacity={opacity}
        depthWrite={opacity >= 1}
        side={opacity < 1 ? THREE.FrontSide : THREE.FrontSide}
      />
    </mesh>
  );
}

function FingerActor({ path, color, timeRef, surface, shape = 'sphere' }) {
  const { size } = useThree();
  const tipRef = useRef();
  const matRef = useRef();
  const last = useRef(NaN);
  const bg = useMemo(() => new THREE.Color(surface), [surface]);
  const colorObj = useMemo(() => new THREE.Color(color), [color]);
  const underObj = useMemo(() => new THREE.Color(UNDER_COLOR), []);
  const wasUnder = useRef(false);

  const trail = useMemo(() => {
    const g = new LineGeometry();
    g.setPositions(new Float32Array(TRAIL_POINTS * 3));
    g.setColors(new Float32Array(TRAIL_POINTS * 3));
    const m = new LineMaterial({ linewidth: 2.2, vertexColors: true, transparent: true, opacity: 0.92, depthWrite: false });
    const l = new Line2(g, m);
    l.frustumCulled = false;
    return l;
  }, []);

  useEffect(() => {
    trail.material.resolution.set(size.width, size.height);
  }, [trail, size.width, size.height]);

  useEffect(() => () => {
    trail.geometry.dispose();
    trail.material.dispose();
  }, [trail]);

  useFrame(() => {
    const time = timeRef.current;
    if (time === last.current) return;
    last.current = time;
    const i = frameAt(path.timestamps_s, time);
    const i0 = frameAt(path.timestamps_s, time - TRAIL_S);
    const [tx, ty, tz] = toWorld(path.x_mm[i], path.y_mm[i], path.z_mm[i]);
    if (tipRef.current) tipRef.current.position.set(tx, ty, tz);
    const pressing = path.force_n[i] >= CONTACT_FORCE_N;
    const under = pressing && !!(path.under_mound && path.under_mound[i]);
    if (matRef.current) {
      matRef.current.emissiveIntensity = pressing ? 0.75 : 0.12;
      if (under !== wasUnder.current) {
        // under the lifted breast: purple tip, drawn through the rigid model
        matRef.current.color.copy(under ? underObj : colorObj);
        matRef.current.emissive.copy(under ? underObj : colorObj);
        matRef.current.depthTest = !under;
        matRef.current.needsUpdate = true;
        if (tipRef.current) tipRef.current.renderOrder = under ? 10 : 0;
        wasUnder.current = under;
      }
    }
    if (tipRef.current) tipRef.current.scale.setScalar(pressing ? 1.3 : 1);

    // Resample the last TRAIL_S seconds onto TRAIL_POINTS points, fading towards the background.
    const span = Math.max(1, i - i0);
    const posBuf = trail.geometry.attributes.instanceStart.data;
    const colBuf = trail.geometry.attributes.instanceColorStart.data;
    const P = posBuf.array;
    const C = colBuf.array;
    for (let k = 0; k < TRAIL_POINTS - 1; k += 1) {
      const a = i0 + Math.floor((span * k) / (TRAIL_POINTS - 1));
      const b = i0 + Math.floor((span * (k + 1)) / (TRAIL_POINTS - 1));
      const [ax, ay, az] = toWorld(path.x_mm[a], path.y_mm[a], path.z_mm[a]);
      const [bx, by, bz] = toWorld(path.x_mm[b], path.y_mm[b], path.z_mm[b]);
      P[6 * k] = ax;
      P[6 * k + 1] = ay;
      P[6 * k + 2] = az;
      P[6 * k + 3] = bx;
      P[6 * k + 4] = by;
      P[6 * k + 5] = bz;
      const fa = (k / (TRAIL_POINTS - 1)) ** 1.5;
      const fb = ((k + 1) / (TRAIL_POINTS - 1)) ** 1.5;
      const ca = bg.clone().lerp(colorObj, fa);
      const cb = bg.clone().lerp(colorObj, fb);
      C[6 * k] = ca.r;
      C[6 * k + 1] = ca.g;
      C[6 * k + 2] = ca.b;
      C[6 * k + 3] = cb.r;
      C[6 * k + 4] = cb.g;
      C[6 * k + 5] = cb.b;
    }
    posBuf.needsUpdate = true;
    colBuf.needsUpdate = true;
  });

  return (
    <>
      <primitive object={trail} />
      <mesh ref={tipRef} castShadow>
        {shape === 'cube' ? <boxGeometry args={[TIP_RADIUS * 1.7, TIP_RADIUS * 1.7, TIP_RADIUS * 1.7]} /> : <sphereGeometry args={[TIP_RADIUS, 24, 24]} />}
        <meshStandardMaterial ref={matRef} color={color} emissive={color} emissiveIntensity={0.12} roughness={0.3} metalness={0.05} />
      </mesh>
    </>
  );
}

function StaticPaths({ paths, colors, showContacts, showPaths = true }) {
  const items = useMemo(
    () =>
      paths.map((d, idx) => {
        const pts = [];
        const contacts = [];
        const under = [];
        for (let i = 0; i < d.x_mm.length; i += 1) {
          const w = toWorld(d.x_mm[i], d.y_mm[i], d.z_mm[i]);
          pts.push(w);
          if (d.force_n[i] >= CONTACT_FORCE_N) {
            if (d.under_mound && d.under_mound[i]) under.push(...w);
            else contacts.push(...w);
          }
        }
        return { pts, contacts: new Float32Array(contacts), under: new Float32Array(under), color: colors[idx] };
      }),
    [paths, colors.join()],
  );
  return items.map((it, idx) => (
    <group key={idx}>
      {showPaths && <Line points={it.pts} color={it.color} lineWidth={1} transparent opacity={0.13} depthWrite={false} />}
      {showContacts && it.contacts.length > 0 && (
        <points>
          <bufferGeometry>
            <bufferAttribute attach="attributes-position" array={it.contacts} count={it.contacts.length / 3} itemSize={3} />
          </bufferGeometry>
          <pointsMaterial color={it.color} size={2.5} sizeAttenuation transparent opacity={0.6} depthWrite={false} />
        </points>
      )}
      {it.under.length > 0 && (
        <points renderOrder={10}>
          <bufferGeometry>
            <bufferAttribute attach="attributes-position" array={it.under} count={it.under.length / 3} itemSize={3} />
          </bufferGeometry>
          <pointsMaterial color={UNDER_COLOR} size={4} sizeAttenuation transparent opacity={0.9} depthWrite={false} depthTest={false} />
        </points>
      )}
    </group>
  ));
}

const MAX_SITES = 600;

/** The search pattern as it unfolds: visited sites as small discs (band colour) joined in order. */
function PatternSoFar({ sites, timeRef, surface, isDark }) {
  const bandCol = useMemo(() => (isDark ? PALETTE.dark : PALETTE.light).pressure, [isDark]);
  const meshRef = useRef();
  const last = useRef(-1);
  const world = useMemo(() => sites.map((s) => ({ p: toWorld(s.x_mm, s.y_mm + 1.5, s.z_mm), t: s.t_start, band: s.band || 'light' })), [sites]);
  const line = useMemo(() => {
    const g = new LineGeometry();
    g.setPositions(new Float32Array(Math.max(2, MAX_SITES) * 3));
    const m = new LineMaterial({ color: new THREE.Color(surface).lerp(new THREE.Color('#808080'), 0.6).getHex(), linewidth: 1.5, transparent: true, opacity: 0.9, dashed: false, depthWrite: false });
    const l = new Line2(g, m);
    l.frustumCulled = false;
    return l;
  }, [surface]);
  const { size } = useThree();
  useEffect(() => {
    line.material.resolution.set(size.width, size.height);
  }, [line, size.width, size.height]);
  const dummy = useMemo(() => new THREE.Object3D(), []);
  const colorTmp = useMemo(() => new THREE.Color(), []);

  useFrame(() => {
    const time = timeRef.current;
    let n = 0;
    while (n < world.length && world[n].t <= time) n += 1;
    if (n === last.current) return;
    last.current = n;
    const inst = meshRef.current;
    if (inst) {
      for (let i = 0; i < Math.min(n, MAX_SITES); i += 1) {
        const w = world[i];
        dummy.position.set(w.p[0], w.p[1], w.p[2]);
        dummy.scale.setScalar(i === n - 1 ? 1.4 : 1);
        dummy.updateMatrix();
        inst.setMatrixAt(i, dummy.matrix);
        inst.setColorAt(i, colorTmp.set(bandCol[w.band] || bandCol.light));
      }
      inst.count = Math.min(n, MAX_SITES);
      inst.instanceMatrix.needsUpdate = true;
      if (inst.instanceColor) inst.instanceColor.needsUpdate = true;
    }
    const buf = line.geometry.attributes.instanceStart.data;
    const P = buf.array;
    const segs = P.length / 6;
    const m = Math.min(n, MAX_SITES);
    for (let k = 0; k < segs; k += 1) {
      const a = world[Math.min(k, Math.max(m - 1, 0))];
      const b = world[Math.min(k + 1, Math.max(m - 1, 0))];
      if (!a) break;
      P[6 * k] = a.p[0];
      P[6 * k + 1] = a.p[1];
      P[6 * k + 2] = a.p[2];
      P[6 * k + 3] = b.p[0];
      P[6 * k + 4] = b.p[1];
      P[6 * k + 5] = b.p[2];
    }
    buf.needsUpdate = true;
    line.visible = m > 1;
  });

  return (
    <group>
      <primitive object={line} />
      <instancedMesh ref={meshRef} args={[undefined, undefined, MAX_SITES]} frustumCulled={false}>
        <sphereGeometry args={[3.2, 12, 12]} />
        <meshStandardMaterial roughness={0.5} metalness={0} />
      </instancedMesh>
    </group>
  );
}

function OrientationLabels({ frame }) {
  const { center, radius, floorY } = frame;
  return (
    <>
      <Html position={[center.x - radius * 0.92, floorY + 2, center.z]} center zIndexRange={[5, 0]} style={{ pointerEvents: 'none' }}>
        <span className="viewer-label">head</span>
      </Html>
      <Html position={[center.x + radius * 1.02, floorY + 2, center.z + radius * 0.22]} center zIndexRange={[5, 0]} style={{ pointerEvents: 'none' }}>
        <span className="viewer-label">feet</span>
      </Html>
    </>
  );
}

function Navel({ position }) {
  return (
    <group position={position}>
      <mesh rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[4, 6, 32]} />
        <meshBasicMaterial color="#dfe7f0" transparent opacity={0.9} side={THREE.DoubleSide} />
      </mesh>
      <Html position={[0, 0, -26]} center zIndexRange={[5, 0]} style={{ pointerEvents: 'none' }}>
        <span className="viewer-label">navel</span>
      </Html>
    </group>
  );
}

const PRESETS = {
  // examiner's view: from above, slightly towards the feet so the head sits at the top
  front: { dir: [0.03, 1, 0] },
  oblique: { dir: [0.6, 0.8, 0.7] },
  side: { dir: [0.05, 0.22, 1] },
};

function CameraRig({ preset, zoomReq, frame }) {
  const { camera, size, controls } = useThree();
  const applied = useRef(null);
  useEffect(() => {
    const { center, radius } = frame;
    const d = new THREE.Vector3(...PRESETS[preset].dir).normalize().multiplyScalar(radius * 4);
    camera.position.copy(center).add(d);
    camera.up.set(0, 1, 0);
    camera.lookAt(center);
    camera.zoom = Math.min(size.width, size.height) / (radius * 2.25);
    camera.near = 1;
    camera.far = radius * 20;
    camera.updateProjectionMatrix();
    if (controls) {
      controls.target.copy(center);
      controls.update();
    }
    applied.current = preset;
  }, [preset, frame, camera, controls]);
  useEffect(() => {
    if (!zoomReq.n) return;
    camera.zoom *= zoomReq.factor;
    camera.updateProjectionMatrix();
  }, [zoomReq]);
  return null;
}

export default function Viewer3D({ geom, paths, colors, navel, timeRef, showMesh, showPaths = true, dent, paint, showContacts, preset, zoomReq, opacity = 1, isDark = false, sites = null }) {
  const surface = isDark ? '#0d131b' : '#eef1f5'; // stage background mid-tone (styles.css --stage)
  const frame = useMemo(() => (geom ? modelFrame(geom) : { center: new THREE.Vector3(0, 80, 0), radius: 220, floorY: -5 }), [geom]);
  const navelWorld = useMemo(() => toWorld(navel[0], navel[1], navel[2]), [navel.join()]);
  return (
    <Canvas
      shadows
      gl={{ alpha: true, antialias: true, toneMapping: THREE.ACESFilmicToneMapping, toneMappingExposure: 1.0 }}
      style={{ background: 'transparent' }}
      dpr={[1, 2]}
    >
      <OrthographicCamera makeDefault position={[0, 800, 0]} near={1} far={5000} zoom={1.5} />
      <CameraRig preset={preset} zoomReq={zoomReq} frame={frame} />
      <OrbitControls makeDefault enableZoom={false} enablePan enableDamping dampingFactor={0.12} minPolarAngle={0} maxPolarAngle={Math.PI * 0.95} />

      <hemisphereLight args={isDark ? ['#dfe8f2', '#0b1118', 0.55] : ['#ffffff', '#b8c0c8', 0.85]} />
      <directionalLight position={[250, 700, 350]} intensity={isDark ? 1.15 : 1.6} castShadow shadow-mapSize={[2048, 2048]} shadow-bias={-0.0004} shadow-camera-left={-380} shadow-camera-right={380} shadow-camera-top={380} shadow-camera-bottom={-380} shadow-camera-near={50} shadow-camera-far={2000} />
      <directionalLight position={[-400, 300, -300]} intensity={0.4} color="#cfe0ff" />
      <directionalLight position={[0, 120, -600]} intensity={isDark ? 0.55 : 0.2} color="#7fb4ff" />

      {geom && showMesh && <TissueModel geom={geom} paths={paths} timeRef={timeRef} dent={dent} paint={paint} opacity={opacity} isDark={isDark} />}
      <StaticPaths paths={paths} colors={colors} showContacts={showContacts} showPaths={showPaths} />
      {paths.map((d, idx) => (
        <FingerActor key={`${d.finger}-${colors[idx]}`} path={d} color={colors[idx]} timeRef={timeRef} surface={surface} shape={d.finger === 'right' ? 'cube' : 'sphere'} />
      ))}
      {sites && sites.length > 0 && <PatternSoFar sites={sites} timeRef={timeRef} surface={surface} isDark={isDark} />}
      <Navel position={navelWorld} />
      {geom && <OrientationLabels frame={frame} />}
      <ContactShadows position={[frame.center.x, frame.floorY - 1, frame.center.z]} scale={frame.radius * 3.2} blur={2.4} far={160} opacity={isDark ? 0.55 : 0.35} frames={1} resolution={512} />
      <GizmoHelper alignment="bottom-right" margin={[52, 56]}>
        <GizmoViewport axisColors={['#c9647a', '#5fae78', '#5b8fd6']} labelColor={isDark ? '#e8edf3' : '#0f1419'} hideNegativeAxes axisHeadScale={0.8} />
      </GizmoHelper>
    </Canvas>
  );
}
