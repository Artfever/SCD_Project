import { afterEach, expect, test, vi } from 'vitest';
import { apiBaseUrl, ApiError, createClient } from './client';

const respond = (status: number, body: unknown) =>
  vi.fn<typeof fetch>(() => Promise.resolve(new Response(JSON.stringify(body), { status })));

function client(fetchImpl: typeof fetch, token: string | null = 'token-1') {
  const onUnauthorized = vi.fn();
  const api = createClient({
    baseUrl: '/api',
    getToken: () => token,
    onUnauthorized,
    fetchImpl,
  });
  return { api, onUnauthorized };
}

afterEach(() => {
  delete window.__APP_CONFIG__;
});

test('takes the gateway address from the runtime configuration', () => {
  expect(apiBaseUrl()).toBe('/api');
  window.__APP_CONFIG__ = { apiUrl: 'https://gateway.example/' };
  expect(apiBaseUrl()).toBe('https://gateway.example');
});

test('sends the token and the JSON body', async () => {
  const fetchImpl = respond(202, { run_id: 'run_1' });
  await expect(client(fetchImpl).api.post('/validate', { text: 'idea' })).resolves.toEqual({
    run_id: 'run_1',
  });
  const [url, init] = fetchImpl.mock.calls[0]!;
  expect(url).toBe('/api/validate');
  expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer token-1');
  expect(init?.body).toBe('{"text":"idea"}');
});

test('ends the session on 401, but not for a wrong password', async () => {
  const expired = client(respond(401, { detail: 'expired' }));
  await expect(expired.api.get('/ideas')).rejects.toMatchObject({ status: 401 });
  expect(expired.onUnauthorized).toHaveBeenCalledOnce();

  const wrong = client(respond(401, { detail: 'wrong email or password' }), null);
  await expect(wrong.api.post('/auth/login', {})).rejects.toThrow('wrong email or password');
  expect(wrong.onUnauthorized).not.toHaveBeenCalled();
});

test.each([
  [429, {}, 'Too many requests. Wait a moment and try again.'],
  [422, { detail: [{ loc: ['body', 'text'], msg: 'too short' }] }, 'text: too short'],
  [502, 'not an object', 'Request failed (502)'],
])('explains a %i answer', async (status, body, message) => {
  const request = client(respond(status, body)).api.get('/runs/1');
  await expect(request).rejects.toThrow(message);
});

test('reports an unreachable server', async () => {
  const offline = vi.fn<typeof fetch>(() => Promise.reject(new TypeError('failed to fetch')));
  await expect(client(offline).api.get('/ideas')).rejects.toBeInstanceOf(ApiError);
});
