import { useEffect, type ReactNode } from 'react';

interface PageProps {
  title: string;
  intro?: ReactNode;
  actions?: ReactNode;
  narrow?: boolean;
  children: ReactNode;
}

export function Page({ title, intro, actions, narrow, children }: PageProps) {
  useEffect(() => {
    document.title = `${title} · Idea Go / No-Go`;
  }, [title]);

  return (
    <div className={narrow ? 'page narrow' : 'page'}>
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
