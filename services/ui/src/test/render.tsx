import { render } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { ReactNode } from 'react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { vi } from 'vitest';
import type { Gateway } from '../api/gateway';
import { AuthProvider } from '../auth/AuthContext';

/** A gateway whose calls fail unless the test provides them. */
export function fakeGateway(stubs: Partial<Gateway> = {}): Gateway {
  return new Proxy(stubs, {
    get(target, name: string) {
      const key = name as keyof Gateway;
      target[key] ??= vi.fn(() => Promise.reject(new Error(`${name} is not stubbed`))) as never;
      return target[key];
    },
  }) as Gateway;
}

interface Options {
  gateway?: Gateway;
  /** The address to open and the route pattern that matches it. */
  at?: string;
  path?: string;
}

export function renderWithApp(
  ui: ReactNode,
  { gateway = fakeGateway(), at = '/', path = '*' }: Options = {},
) {
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[at]}>
      <AuthProvider gateway={gateway}>
        <Routes>
          <Route path={path} element={ui} />
          {path !== '*' && <Route path="*" element={<p>Another page</p>} />}
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
  return { ...view, user, gateway };
}
