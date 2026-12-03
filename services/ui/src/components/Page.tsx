import { useEffect, type ReactNode } from 'react';
import { Breadcrumbs, type Crumb } from './Breadcrumbs';

interface PageProps {
  title: string;
  intro?: ReactNode;
  actions?: ReactNode;
  narrow?: boolean;
  /** The way back from a detail page, ending with the page itself. */
  crumbs?: Crumb[];
  children: ReactNode;
}

export function Page({ title, intro, actions, narrow, crumbs, children }: PageProps) {
  useEffect(() => {
    document.title = `${title} · Idea Go / No-Go`;
  }, [title]);

  return (
    <div className={narrow ? 'page narrow' : 'page'}>
      {crumbs && <Breadcrumbs items={crumbs} />}
      <header className="page-header">
        <div>
          <h1>{title}</h1>
          {intro && <p className="muted">{intro}</p>}
        </div>
        {actions}
      </header>
      {children}
    </div>
  );
}
