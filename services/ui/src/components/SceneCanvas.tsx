// The only file that imports three.js and react-three-fiber for a page: Scene loads it on demand.
import { Canvas, useFrame } from '@react-three/fiber';
import { useMemo, type ReactNode } from 'react';
import { createFpsWatch } from './fpsWatch';

interface SceneCanvasProps {
  /** False while the tab or the canvas is out of sight: nothing is drawn. */
  active: boolean;
  onSlow: () => void;
  children: ReactNode;
}

function FpsGuard({ onSlow }: { onSlow: () => void }) {
  const tick = useMemo(() => createFpsWatch(onSlow), [onSlow]);
  useFrame((_, delta) => tick(delta));
  return null;
}

export default function SceneCanvas({ active, onSlow, children }: SceneCanvasProps) {
  return (
    // Decorative: what a scene shows is always also in the page as text or a control
    <div className="scene-canvas" aria-hidden="true">
      <Canvas
        dpr={[1, 1.5]}
        frameloop={active ? 'always' : 'never'}
        gl={{ antialias: true, powerPreference: 'low-power' }}
        camera={{ position: [0, 0, 6], fov: 50 }}
      >
        <FpsGuard onSlow={onSlow} />
        {children}
      </Canvas>
    </div>
  );
}
