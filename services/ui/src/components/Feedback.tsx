import { Link } from 'react-router-dom';

export function ErrorMessage({ message }: { message?: string | null }) {
  if (!message) return null;
  // The gateway answers with this exact detail when a run needs a profile first
  const needsProfile = message === 'profile required';
  return (
    <p className="alert error" role="alert">
      {needsProfile ? (
        <>
          Save your profile first. <Link to="/profile">Go to profile</Link>
        </>
      ) : (
        message
      )}
    </p>
  );
}

/** A small turning circle inside a busy button; the button's own text stays its name. */
export function Spinner() {
  return <span className="spinner" aria-hidden="true" />;
}

// [height in rem, width in percent] of each placeholder bar
const SHAPES = {
  lines: [
    [1, 100],
    [1, 92],
    [1, 96],
    [1, 58],
  ],
  tiles: [
    [4.5, 100],
    [4.5, 100],
    [4.5, 100],
    [4.5, 100],
  ],
  table: [
    [1.5, 100],
    [2.5, 100],
    [2.5, 100],
    [2.5, 100],
    [2.5, 100],
  ],
  card: [
    [1.6, 40],
    [7, 100],
    [1, 90],
    [1, 70],
    [1, 80],
  ],
} as const;

export type LoadingShape = keyof typeof SHAPES;

/** Says that something is loading, and shows placeholders of the shape of what will appear. */
export function Loading({
  label = 'Loading',
  shape = 'lines',
}: {
  label?: string;
  shape?: LoadingShape;
}) {
  return (
    <div className="loading" role="status">
      <p className="muted">{label}…</p>
      <div className={`skeleton skeleton-${shape}`} aria-hidden="true">
        {SHAPES[shape].map(([height, width], index) => (
          <span key={index} style={{ height: `${height}rem`, width: `${width}%` }} />
        ))}
      </div>
    </div>
  );
}
