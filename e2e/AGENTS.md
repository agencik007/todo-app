# Agent Guidelines — E2E tests (Playwright)

> Rules for work inside `e2e/`. Read them together with the root [`AGENTS.md`](../AGENTS.md) (commands, workflow, Git, README rules), which always applies.

---

## Running the tests

- Playwright lives in `e2e/` and tests the running stack from `docker/docker-compose.e2e.yml` (production images, throwaway DB, MailHog, `TESTING=1`). `make test-e2e` starts it, runs everything and tears it down; `make e2e-up` / `make e2e-down` keep it running while you iterate with `cd e2e && npx playwright test`.
- Stop the dev stack first — both stacks use the same ports (4200, 8000, 8001 for the MCP server, 8025, plus 9400 for the fake provider below).
- **Exception to Docker-first:** Playwright runs on the host (Node 22) because the frontend calls the API at `http://localhost:8000` — the browser must reach both on `localhost`.
- CI runs the suite against the production Docker images on every PR.

---

## Writing tests

- Layout: `fixtures/` (API, MailHog and MCP helpers, test fixtures), `pages/` (page objects), `tests/` (specs). `tests/mcp.spec.ts` talks JSON-RPC to the remote MCP server (`fixtures/mcp.ts`, `urls.mcp`) the way Claude Code does, with tokens from `createApiTokenViaApi`.
- Every test gets its own user from the `user` / `loggedIn` fixtures in `e2e/fixtures/test.ts` (registered and verified through the API + MailHog). Never share accounts between tests.
- The `user` fixture has finished the first-sign-in onboarding with no categories, so it lands on `/todos`. `test.use({ onboarded: false })` keeps it on `/welcome` (then `completeOnboardingViaApi(request, user, keys)` creates starter categories); `test.use({ language: 'pl' })` makes a Polish account, whose UI and catalogue category names are Polish.
- The `user` fixture has also finished the guided tour, whose overlay would block every click: `test.use({ toured: false })` leaves it for a spec about the tour (`pages/tour.page.ts`). A brand-new account made through the UI (registering, social login) gets the tour on its first visit to `/todos`, so a test that goes on to use the page calls `new TourPage(page).skipWhenItStarts()` first.
- The stack runs the real embedding model for category suggestions; `fixtures/global-setup.ts` loads it before the tests. Wait for suggestions with auto-waiting `expect`s, never fixed sleeps, and mock `**/todos/suggest-category` with `page.route()` for the answers the model can't give on demand.
- Service workers are blocked in the default `chromium` project, so `page.route()` mocks see every request. PWA tests go in `tests/pwa.spec.ts`, which runs in the `pwa` project with service workers allowed. To go offline there, also abort the requests with `context.route()`: `context.setOffline()` alone doesn't stop the service worker's own fetches in Chromium.
- The `pwa` project runs Chromium with `channel: 'chromium'` (new headless mode): the default headless shell reports `Notification.permission` as `denied` even after `context.grantPermissions(['notifications'], { origin })`. Even so, Chromium under Playwright cannot create a push subscription, so `enables notifications` is `test.fixme` (it also needs `VAPID_*` exported before `make e2e-up`); the push flow is checked by hand in Firefox, see the README.
- Offline-mode tests (`tests/pwa.spec.ts`) read the offline snapshot straight from IndexedDB (`offlineTodoTitles`) to wait until it is saved, and `goOnline()` lifts both the routes and the offline flag; after an offline session use `reconnect()`, which also waits until the app has resumed it (the first reconnect request can still be aborted). To lose just one response (the request reaches the server, the answer never reaches the app), `route.fetch()` then `route.abort()` in a `context.route(..., { times: 1 })`; dispatching `online` on `window` then brings the app back without waiting for its health check.
- Locate elements by role and accessible name (`getByRole`, `getByLabel`), in English (`locale: 'en-US'`), except in specs that use a Polish account (`language: 'pl'`), which locate by the Polish text. Keep selectors in page objects under `e2e/pages/`. Add `data-testid` to a template only when there is no accessible way to reach an element.

---

## Fake OAuth provider

- `fake-oauth/server.py` is a stateless fake GitHub (Python standard library only), run by the `fake-oauth` service of the e2e compose file on port 9400. Its authorize page asks for an email and has "Authorize" and "Cancel" buttons; the code it hands back is also the access token and encodes that email, so `/token`, `/user` and `/user/emails` need no stored state. `pages/fake-provider.page.ts` wraps the page; `tests/social-login.spec.ts` uses it.
- The backend reaches it through `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `OAUTH_REDIRECT_BASE_URL`, `GITHUB_AUTHORIZE_URL` (opened by the browser, `localhost:9400`), `GITHUB_TOKEN_URL` and `GITHUB_API_URL` (called by the backend, `fake-oauth:9400`), set only in `docker-compose.e2e.yml`. `AUTHLIB_INSECURE_TRANSPORT=1` there lets Authlib talk to plain http: never set it in the dev or prod stack or an `.env` file.
- Providers other than GitHub are not covered by e2e: Google stays off in this stack, and its claim rules are tested in the backend suite.
- What this suite cannot prove (the app, the API and the fake are all same-site on `localhost` over http, and the fake accepts anything):
  - cross-site cookie behaviour: the Lax `oauth_state` cookie on a cross-site return, the Strict refresh cookie after the redirect chain and `Secure` cookies;
  - PKCE, the client secret and the registered `redirect_uri` (the fake ignores them), and GitHub's real token response format and `Accept` handling (the fake always answers JSON);
  - everything about Google: discovery, nonce, `hd` and its button;
  - the `returnUrl` round trip, the installed PWA and the production proxy routing of `/auth/<provider>/callback`.

  These are checked by hand in the production checklist in the README's "Social login" section (step 3).

---

## Before you finish an e2e change

1. `npm run typecheck` in `e2e/` (CI runs it too).
2. `make test-e2e` passes.
