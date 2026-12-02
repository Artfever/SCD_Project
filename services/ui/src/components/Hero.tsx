import { lazy } from 'react';
import { Scene } from './Scene';

const HeroScene = lazy(() => import('../scenes/HeroScene'));

/**
 * A moving 3D constellation of ideas above the first form. It carries no data: the caption says what
 * the product does, and the same caption sits under the static gradient when there is no scene.
 */
export function Hero() {
  return (
    <section className="hero" aria-label="About this tool">
      <Scene fallback={<div className="hero-fallback" />}>
        <HeroScene />
      </Scene>
      <p className="hero-caption">
        Ideas collected from Hacker News, GitHub and DEV.to, scored with evidence and judged by
        fixed rules.
      </p>
    </section>
  );
}
