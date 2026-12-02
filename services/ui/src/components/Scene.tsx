import { Component, lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react';
import type { ReactNode, RefObject } from 'react';
import { webglAvailable } from './capabilities';
import { useReducedMotion } from './useReducedMotion';

// three.js is a separate chunk: pages that never show a scene never download it
const SceneCanvas = lazy(() => import('./SceneCanvas'));

interface SceneProps {
  /** What is shown instead of the scene. It must carry the same information. */
  fallback: ReactNode;
  /** The scene itself: react-three-fiber elements, loaded lazily by the page. */
  children: ReactNode;
  /** Shown under the scene, but only when the scene itself is shown (not with the fallback). */
  caption?: ReactNode;
  className?: string;
}

/** Shows the fallback if the scene fails to load or the browser cannot create a WebGL context. */
class SceneBoundary extends Component<
  { fallback: ReactNode; children: ReactNode },
  { failed: boolean }
> {
  override state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  override render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

function useVisibility(target: RefObject<HTMLElement | null>): boolean {
  const [onScreen, setOnScreen] = useState(true);
  const [tabVisible, setTabVisible] = useState(() => document.visibilityState !== 'hidden');

  useEffect(() => {
    const element = target.current;
    if (!element || typeof IntersectionObserver === 'undefined') return;
    const observer = new IntersectionObserver(([entry]) =>
      setOnScreen(entry?.isIntersecting ?? true),
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, [target]);

  useEffect(() => {
    const update = () => setTabVisible(document.visibilityState !== 'hidden');
    document.addEventListener('visibilitychange', update);
    return () => document.removeEventListener('visibilitychange', update);
  }, []);

  return onScreen && tabVisible;
}

export function Scene({ fallback, children, caption, className = '' }: SceneProps) {
  const reduced = useReducedMotion();
  const [slow, setSlow] = useState(false);
  const container = useRef<HTMLDivElement>(null);
  const active = useVisibility(container);
  const onSlow = useCallback(() => setSlow(true), []);
  const show = !reduced && !slow && webglAvailable();

  return (
    <div ref={container} className={`scene ${className}`.trim()}>
      {show ? (
        <>
          <SceneBoundary fallback={fallback}>
            <Suspense fallback={fallback}>
              <SceneCanvas active={active} onSlow={onSlow}>
                {children}
              </SceneCanvas>
            </Suspense>
          </SceneBoundary>
          {caption}
        </>
      ) : (
        fallback
      )}
    </div>
  );
}
