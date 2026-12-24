# Todo App – frontend

The Angular 22 frontend of the Todo App (SSR, zoneless, PrimeNG). It normally runs in Docker with the rest of the stack: `make dev` in the project root serves it at http://localhost:4200.

- Setup, configuration, running without Docker and deployment: the root [README](../README.md)
- Coding rules (components, styling, forms, PWA, i18n): [AGENTS.md](AGENTS.md)
- End-to-end tests: [`e2e/`](../e2e/AGENTS.md). There is no unit test runner, so `ng test` fails.

## Scripts

Run them in `frontend/`:

| Command                      | What it does                                                                                   |
| ---------------------------- | ---------------------------------------------------------------------------------------------- |
| `npm start`                  | Dev server with hot-reload (`ng serve`)                                                        |
| `npm run build`              | Production build (SSR + prerender) into `dist/`                                                |
| `npm run serve:ssr`          | Serve that build with the SSR server                                                           |
| `npm run lint`               | ESLint                                                                                         |
| `npm run format:check`       | Prettier check (fix with `npx prettier --write .`)                                             |
| `npm run generate-api`       | Regenerate the API client in `src/libs/generated-api/` (needs Python, `backend/.env` and Java) |
| `npm run generate-icons`     | Regenerate the app icons and iOS launch screens from the master SVGs                           |
| `npm run generate-changelog` | Regenerate the root `CHANGELOG.md` from `releases.json`                                        |
| `npm run check-releases`     | Validate `releases.json` and check that `CHANGELOG.md` is up to date                           |
