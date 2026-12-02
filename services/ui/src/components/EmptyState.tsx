import type { ReactNode } from 'react';
import { Illustration } from './icons';

/** A page or section with nothing to show yet: a picture, what is missing and the next step. */
export function EmptyState({ symbol = '+', children }: { symbol?: string; children: ReactNode }) {
  return (
    <div className="card stack empty">
      <Illustration symbol={symbol} />
      {children}
    </div>
  );
}
