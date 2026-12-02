import { useFrame, type ThreeEvent } from '@react-three/fiber';
import { useEffect, useMemo, useRef, useState } from 'react';
import type { Mesh } from 'three';
import type { Niche } from '../api/types';
import { palette, statusColour } from './palette';

const GOLDEN_ANGLE = 2.399963;

export interface Placed {
  niche: Niche;
  position: [number, number, number];
  radius: number;
}

/**
 * One sphere per niche on a sunflower spiral, the biggest niches nearest the middle if the list is
 * sorted that way. The sphere grows with the number of cards. The spacing shrinks as niches are added
 * so that 30 of them still fit on the stage, and grows (up to twice) when there are only a few.
 */
export function layoutNiches(niches: Niche[]): Placed[] {
  const largest = Math.max(1, ...niches.map((niche) => niche.size));
  const unit = Math.min(2, 2.4 / Math.sqrt(Math.max(1, niches.length)));
  return niches.map((niche, index) => {
    const distance = 0.85 * unit * Math.sqrt(index);
    const angle = index * GOLDEN_ANGLE;
    return {
      niche,
      // Stretched sideways: the stage is wider than it is tall
      position: [Math.cos(angle) * distance * 1.7, Math.sin(angle) * distance, 0],
      radius: (0.16 + 0.34 * Math.sqrt(niche.size / largest)) * unit,
    };
  });
}

interface BubbleProps extends Placed {
  selected: boolean;
  hovered: boolean;
  onSelect: () => void;
  onHover: (over: boolean) => void;
}

function Bubble({ niche, position, radius, selected, hovered, onSelect, onHover }: BubbleProps) {
  const mesh = useRef<Mesh>(null);
  const colour = statusColour(niche.status);

  useFrame((_, delta) => {
    const target = selected ? 1.25 : hovered ? 1.15 : 1;
    const current = mesh.current;
    if (current)
      current.scale.setScalar(
        current.scale.x + (target - current.scale.x) * Math.min(1, delta * 8),
      );
  });

  const over = (event: ThreeEvent<PointerEvent>) => {
    event.stopPropagation();
    document.body.style.cursor = 'pointer';
    onHover(true);
  };
  const out = () => {
    document.body.style.cursor = '';
    onHover(false);
  };

  return (
    <group position={position}>
      <mesh
        ref={mesh}
        onClick={(event) => {
          event.stopPropagation();
          onSelect();
        }}
        onPointerOver={over}
        onPointerOut={out}
      >
        <sphereGeometry args={[radius, 24, 16]} />
        <meshStandardMaterial
          color={colour}
          emissive={colour}
          emissiveIntensity={selected ? 0.9 : 0.35}
          roughness={0.45}
        />
      </mesh>
      {selected && (
        <mesh>
          <torusGeometry args={[radius * 1.55, 0.025, 8, 48]} />
          <meshBasicMaterial color={palette.accent} />
        </mesh>
      )}
    </group>
  );
}

interface NicheSceneProps {
  niches: Niche[];
  /** The chosen niche id, or an empty string for "any niche". */
  value: string;
  onSelect: (id: string) => void;
  /** Called with the niche under the pointer, or null. */
  onHover: (niche: Niche | null) => void;
}

export default function NicheScene({ niches, value, onSelect, onHover }: NicheSceneProps) {
  const placed = useMemo(() => layoutNiches(niches), [niches]);
  const [hover, setHover] = useState<string | null>(null);

  // Do not leave the pointer cursor behind when the scene goes away
  useEffect(
    () => () => {
      document.body.style.cursor = '';
    },
    [],
  );

  return (
    <>
      <ambientLight intensity={0.8} />
      <pointLight position={[3, 4, 7]} intensity={90} />
      {placed.map((item) => (
        <Bubble
          key={item.niche.id}
          {...item}
          selected={item.niche.id === value}
          hovered={item.niche.id === hover}
          onSelect={() => onSelect(item.niche.id === value ? '' : item.niche.id)}
          onHover={(over) => {
            setHover(over ? item.niche.id : null);
            onHover(over ? item.niche : null);
          }}
        />
      ))}
    </>
  );
}
