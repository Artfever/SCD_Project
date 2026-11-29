// HTTP access to the gateway. Everything the UI knows about transport is here.

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

export interface ClientOptions {
  baseUrl: string;
  getToken: () => string | null;
  onUnauthorized: () => void;
  fetchImpl?: typeof fetch;
}

export interface Client {
  get<T>(path: string, signal?: AbortSignal): Promise<T>;
  post<T>(path: string, body?: unknown): Promise<T>;
  put<T>(path: string, body: unknown): Promise<T>;
  stream(path: string, signal: AbortSignal): Promise<ReadableStream<Uint8Array>>;
}

declare global {
  interface Window {
    __APP_CONFIG__?: { apiUrl?: string };
  }
}

/** The gateway address chosen when the container started, never at build time. */
export function apiBaseUrl(): string {
  return (window.__APP_CONFIG__?.apiUrl || '/api').replace(/\/+$/, '');
}

/** FastAPI sends `detail` as text, or as a list of validation errors. */
function describe(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item: { loc?: unknown[]; msg?: string }) => {
        const field = item.loc?.filter((part) => part !== 'body').join('.');
        return field ? `${field}: ${item.msg}` : (item.msg ?? 'invalid input');
      })
      .join('; ');
  }
  if (status === 429) return 'Too many requests. Wait a moment and try again.';
  return `Request failed (${status})`;
}

export function createClient(options: ClientOptions): Client {
  async function send(path: string, init: RequestInit): Promise<Response> {
    const headers = new Headers(init.headers);
    const token = options.getToken();
    if (token) headers.set('Authorization', `Bearer ${token}`);
    let response: Response;
    try {
      const fetchImpl = options.fetchImpl ?? fetch;
      response = await fetchImpl(`${options.baseUrl}${path}`, { ...init, headers });
    } catch (error) {
      if (init.signal?.aborted) throw error;
      throw new ApiError(0, 'The server cannot be reached.');
    }
    if (response.ok) return response;
    // A wrong password is also 401, but it must not end a session
    if (response.status === 401 && token && !path.startsWith('/auth/')) options.onUnauthorized();
    const body: unknown = await response.json().catch(() => null);
    throw new ApiError(response.status, describe(response.status, body));
  }

  async function json<T>(path: string, method: string, body?: unknown, signal?: AbortSignal) {
    const init: RequestInit = { method, signal: signal ?? null };
    if (body !== undefined) {
      init.headers = { 'Content-Type': 'application/json' };
      init.body = JSON.stringify(body);
    }
    const response = await send(path, init);
    return (response.status === 204 ? undefined : await response.json()) as T;
  }

  return {
    get: (path, signal) => json(path, 'GET', undefined, signal),
    post: (path, body) => json(path, 'POST', body),
    put: (path, body) => json(path, 'PUT', body),
    async stream(path, signal) {
      const response = await send(path, { headers: { Accept: 'text/event-stream' }, signal });
      if (!response.body) throw new ApiError(response.status, 'Streaming is not supported.');
      return response.body;
    },
  };
}
