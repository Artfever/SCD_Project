# M1 Web UI

Owner: `TahaSohail-Goat`. Issues #12 and #23.

React and TypeScript, built with Vite and served by an unprivileged nginx. The browser talks only
to the gateway, as described under "M1 gateway" in [contracts/API.md](../../contracts/API.md).

| Screen                                               | Address                               | User actions    |
| ---------------------------------------------------- | ------------------------------------- | --------------- |
| Register and log in                                  | any, when signed out                  | U1              |
| Profile                                              | `/profile`                            | U1              |
| Validate, with live progress, questions and approval | `/validate`, `/runs/{id}`             | U3, U4, U5      |
| Validate as a chat: idea, questions, verdict         | `/chat`                               | U5              |
| Discover, ranked ideas and dropped ideas             | `/discover`, `/runs/{id}`             | U2              |
| Verdict card, challenge, what-if                     | `/runs/{id}`, `/ideas/{id}`           | U6, U7, U8, U10 |
| History, versions and comparison                     | `/history`, `/ideas/{id}`, `/compare` | U9              |
| Dashboard, drift report and run trace                | `/dashboard`                          | M13             |

## Run

```bash
npm ci
npm run dev          # http://127.0.0.1:5173, /api is proxied to GATEWAY_PROXY (default :8000)
npm test             # component tests; fixtures are checked against contracts/*.schema.json
npm run build        # type check and production build
npm run format       # Prettier; format:check verifies
```

## Gateway address

Chosen when the container starts, never at build time. `docker/40-runtime-config.sh` writes
`/config.js` and the matching Content-Security-Policy from `API_URL`.

| `API_URL`               | Use                                                  |
| ----------------------- | ---------------------------------------------------- |
| `/api` (default)        | Kubernetes: the ingress sends `/api` to the gateway  |
| `http://127.0.0.1:8000` | Compose: the gateway must allow the UI origin (CORS) |

`/health` and `/ready` are answered by nginx on port 8080.

## Notes

- The session token is kept in memory and `sessionStorage`; a 401 signs the user out.
- Live progress is read with `fetch` (EventSource cannot send the token). After repeated failures
  the page polls `GET /runs/{id}` instead.
- Evidence text is untrusted: it is only rendered as text, and only `http(s)` links are made.

## Layout

```text
src/api/          gateway client, event stream, wire types
src/auth/         session and login
src/components/   shared pieces
src/features/     one folder per screen
src/test/         fixtures and helpers
docker/           start-up script
```
