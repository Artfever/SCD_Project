import { lazy, useState } from 'react';
import type { Niche } from '../../api/types';
import { Scene } from '../../components/Scene';

const NicheScene = lazy(() => import('../../scenes/NicheScene'));

interface NicheMapProps {
  niches: Niche[];
  /** The chosen niche id; an empty string means any niche. */
  value: string;
  onChange: (id: string) => void;
}

const describe = (niche: Niche) => `${niche.name} (${niche.status}, ${niche.size} cards)`;

/** The niches as buttons, biggest first: what is shown instead of the map, and just as usable. */
function NicheList({ niches, value, onChange }: NicheMapProps) {
  return (
    <ul className="chips" aria-label="Niches">
      {[...niches]
        .sort((a, b) => b.size - a.size || a.name.localeCompare(b.name))
        .map((niche) => (
          <li key={niche.id}>
            <button
              type="button"
              className="button small"
              aria-pressed={niche.id === value}
              onClick={() => onChange(niche.id === value ? '' : niche.id)}
            >
              {describe(niche)}
            </button>
          </li>
        ))}
    </ul>
  );
}

/**
 * The niches as spheres: size is the number of cards, colour is rising, flat or saturated. Choosing
 * one here sets the same niche as the drop-down of the form, which stays as the keyboard alternative.
 */
export function NicheMap(props: NicheMapProps) {
  const { niches, value, onChange } = props;
  const [hovered, setHovered] = useState<Niche | null>(null);
  if (niches.length === 0) return null;

  return (
    <section className="card stack niche-map" aria-labelledby="niche-map-heading">
      <h2 id="niche-map-heading">Niche map</h2>
      <Scene
        fallback={<NicheList {...props} />}
        caption={
          <p className="muted niche-caption">
            {hovered
              ? describe(hovered)
              : 'Size is the number of cards. Green is rising, blue flat, amber saturated, grey declining. Click a sphere to choose a niche, or use the list in the form.'}
          </p>
        }
      >
        <NicheScene niches={niches} value={value} onSelect={onChange} onHover={setHovered} />
      </Scene>
    </section>
  );
}
