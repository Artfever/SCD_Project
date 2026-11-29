// Evidence names and quotes come from outside sources: they are only ever rendered as text.
import type { EvidenceItem, EvidenceRef } from '../../api/types';
import { safeUrl } from '../../components/format';

/** A live run knows the quote and name; a stored verdict only knows where it came from. */
export type KnownEvidence = EvidenceRef & Partial<EvidenceItem>;

interface EvidenceLinksProps {
  ids: string[];
  evidence: Map<string, KnownEvidence>;
}

export function EvidenceLinks({ ids, evidence }: EvidenceLinksProps) {
  if (ids.length === 0) return null;
  return (
    <details>
      <summary>
        Evidence ({ids.length}): <span className="muted">{ids.join(', ')}</span>
      </summary>
      <ul className="evidence">
        {ids.map((id) => {
          const item = evidence.get(id);
          const url = item && safeUrl(item.url);
          return (
            <li key={id}>
              <code>{id}</code>
              {item && (
                <>
                  {' '}
                  {url ? (
                    <a href={url} target="_blank" rel="noopener noreferrer">
                      {item.name || url}
                    </a>
                  ) : (
                    <span>{item.name}</span>
                  )}{' '}
                  <span className="tag">{item.source}</span>
                  {item.quote && <blockquote>{item.quote}</blockquote>}
                </>
              )}
            </li>
          );
        })}
      </ul>
    </details>
  );
}
