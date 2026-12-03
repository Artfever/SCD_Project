import { useFrame } from '@react-three/fiber';
import { useMemo, useRef } from 'react';
import {
  AdditiveBlending,
  BufferAttribute,
  BufferGeometry,
  CanvasTexture,
  Color,
  type Group,
} from 'three';
import { palette } from './palette';

// Five clusters, one colour each: the four verdicts and the accent
const CLUSTER_COLOURS = [palette.accent, palette.go, palette.pivot, palette.noGo, palette.unknown];
const POINTS = 150;

/** A small seeded generator: the scene is decoration and looks the same every time. */
function seeded(seed: number) {
  let state = seed;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

type Vec = [number, number, number];

export function buildConstellation() {
  const random = seeded(7);
  const spread = () => (random() + random() + random() - 1.5) * 1.1;
  const centres: Vec[] = CLUSTER_COLOURS.map((_, index) => [
    (index - 2) * 2.7 + (random() - 0.5) * 1.2,
    (random() - 0.5) * 3,
    (random() - 0.5) * 3,
  ]);

  const positions: number[] = [];
  const colours: number[] = [];
  const members: Vec[][] = CLUSTER_COLOURS.map(() => []);

  for (let index = 0; index < POINTS; index += 1) {
    const cluster = index % CLUSTER_COLOURS.length;
    const centre = centres[cluster] ?? [0, 0, 0];
    const point: Vec = [centre[0] + spread(), centre[1] + spread(), centre[2] + spread()];
    const colour = new Color(CLUSTER_COLOURS[cluster] ?? palette.accent);
    positions.push(...point);
    colours.push(colour.r, colour.g, colour.b);
    members[cluster]?.push(point);
  }

  // Faint lines between neighbours of the same cluster
  const lines: number[] = [];
  for (const cluster of members) {
    cluster.forEach((from, index) => {
      for (const to of [cluster[index + 1], cluster[index + 2]]) {
        if (to) lines.push(...from, ...to);
      }
    });
  }

  const points = new BufferGeometry();
  points.setAttribute('position', new BufferAttribute(new Float32Array(positions), 3));
  points.setAttribute('color', new BufferAttribute(new Float32Array(colours), 3));
  const segments = new BufferGeometry();
  segments.setAttribute('position', new BufferAttribute(new Float32Array(lines), 3));
  return { points, segments };
}

/** A soft round dot, so that points glow instead of being squares. */
function glowTexture(): CanvasTexture | null {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 64;
  const context = canvas.getContext('2d');
  if (!context) return null;
  const gradient = context.createRadialGradient(32, 32, 0, 32, 32, 32);
  gradient.addColorStop(0, 'rgba(255, 255, 255, 1)');
  gradient.addColorStop(0.3, 'rgba(255, 255, 255, 0.55)');
  gradient.addColorStop(1, 'rgba(255, 255, 255, 0)');
  context.fillStyle = gradient;
  context.fillRect(0, 0, 64, 64);
  return new CanvasTexture(canvas);
}

/** Points of light in clusters, drifting slowly; the pointer tilts the camera a little. */
export default function HeroScene() {
  const group = useRef<Group>(null);
  const { points, segments } = useMemo(buildConstellation, []);
  const glow = useMemo(glowTexture, []);

  useFrame((state, delta) => {
    if (group.current) group.current.rotation.y += delta * 0.08;
    const ease = Math.min(1, delta * 2);
    state.camera.position.x += (state.pointer.x * 0.7 - state.camera.position.x) * ease;
    state.camera.position.y += (state.pointer.y * 0.4 - state.camera.position.y) * ease;
    state.camera.lookAt(0, 0, 0);
  });

  return (
    <group ref={group}>
      <lineSegments geometry={segments}>
        <lineBasicMaterial
          color={palette.accent}
          transparent
          opacity={0.18}
          blending={AdditiveBlending}
          depthWrite={false}
        />
      </lineSegments>
      <points geometry={points}>
        <pointsMaterial
          map={glow}
          size={0.4}
          vertexColors
          sizeAttenuation
          transparent
          depthWrite={false}
          blending={AdditiveBlending}
        />
      </points>
    </group>
  );
}
