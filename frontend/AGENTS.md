# Agent Guidelines — Frontend (Angular)

> Rules for work inside `frontend/`. Read them together with the root [`AGENTS.md`](../AGENTS.md) (commands, workflow, Git, OpenAPI, README rules), which always applies.

---

## Framework

Angular 22 with PrimeNG UI and signal-based stores (see [State management](#state-management)).

PrimeNG 22 is commercial software with a free Community License and needs a license key: `environment.primeUiLicense`, filled from `PRIMEUI_LICENSE` — the build arg in production, `ng serve --define` in `make dev` (see the README). Never commit a key. Without one PrimeNG shows an "Invalid PrimeUI License" banner. Custom templates for PrimeNG components use template references (`<ng-template #header>`), not `pTemplate`, and selectors are kebab-case (`p-progress-spinner`, `p-confirm-dialog`). `p-card`, `p-message`, `p-datepicker`, `p-toggleswitch` and `p-progress-spinner` have no `styleClass` input — use `class`. A static attribute a component doesn't declare is ignored without a build error, so check styling in the browser.

---

## Components

- All components are **standalone by default**. Do **NOT** add `standalone: true` to `@Component` decorators — Angular handles it.
- Do **NOT** import `CommonModule`. Use the built-in control flow: `@if`, `@for`, `@switch`.

---

## Change detection and performance

The app is **zoneless** (no zone.js) and every component uses `ChangeDetectionStrategy.OnPush`.

- Set `changeDetection: ChangeDetectionStrategy.OnPush` on every new component.
- Anything a template reads that can change is a signal (or an input). A plain field, `Date.now()` or `translate.currentLang` won't refresh the view: use a signal, the component's own clock signal or `LanguageService.currentLang()`.
- A `computed` that calls `translate.instant()` must also read `LanguageService.currentLang()`.
- Templates don't call methods that format or build values. Build list rows in a `computed` (see `rows` in `TodoListComponent`) and create `Intl` formatters through `shared/utils/intl.util.ts`, which caches them.
- UI that is always mounted but not needed for the first paint goes in a `@defer` block (see `app.html`).
- Animations that run continuously change only `transform` and `opacity`, with no live `filter` or `backdrop-filter` on or above the moving layers; `background-position` repaints on every frame. Reduced-motion rules must cover `::before` / `::after` too.

---

## Imports

Preferred order: 1) Angular core/common, 2) third-party libraries, 3) shared/core services, 4) local models/components.

---

## Class structure and order

```typescript
@Component({...})
export class ExampleComponent {
  // 1. Injects (readonly #private)
  readonly #http = inject(HttpClient);
  readonly #store = inject(Store);

  // 2. Static constants
  static readonly CONSTANT = 'value';

  // 3. input() decorators
  data = input.required<Data>();
  config = input<Config | null>();

  // 4. output() decorators
  save = output<TodoCreate>();

  // 5. viewChild / viewChildren
  searchInput = viewChild<ElementRef<HTMLInputElement>>('searchInput');

  // 6. Signals (always readonly)
  readonly items = signal<string[]>([]);
  readonly status = signal<'active' | 'inactive'>('active');

  // 7. Readonly variables
  readonly componentName = 'ExampleComponent';

  // 8. Private variables (use # prefix)
  #internalCounter: number;

  // 9. Public variables
  publicData: any;

  // 10. Constructor
  constructor() { }

  // 11. Lifecycle methods
  ngOnInit(): void { }
  ngOnDestroy(): void { }

  // 12. Private methods (use # prefix)
  #privateMethod(): void { }

  // 13. Public methods
  publicMethod(): void { }

  // 14. Event handlers (use 'on' prefix)
  onSubmit(): void { }

  // 15. Getters and setters
  get value(): string { return this.#internalValue; }
}
```

### Rules and best practices

- **Private fields:** use the `#` prefix for private fields and methods (native private syntax). Never use the `private` keyword.
- **Signals:** signals must always be `readonly`.
- **Injects:** place `inject()` calls at the very top of the class as `readonly #private` fields.
- **Event handlers:** use the `on` prefix (`onSubmit()`, `onDelete()`, not `handleSubmit()`).
- **Access modifiers:** within each section, keep order `public` → `protected` → `private`.
- **Grouping & readability:** group functionally related elements together; add empty lines between sections.

---

## Naming

- Components / services / classes: `PascalCase`.
- Variables / methods: `camelCase`.
- Interfaces / models files: suffix with `.model.ts`.

---

## Data models

Use auto-generated OpenAPI models from `@api` (`src/libs/generated-api/`). Do **NOT** manually define interfaces for API resources, and never edit the generated files by hand — regenerate them ([OpenAPI](../AGENTS.md#openapi) in the root file).

---

## Styling

Use SCSS partials in `src/app/shared/global-styling`.

**Design system** (details in the README's _Design System_ section):

- Use design tokens from `_tokens.scss` (`--app-space-*`, `--app-radius-*`, `--app-text-*`, `--app-shadow-*`, `--app-transition-*`) instead of hardcoded values. Colors come from the PrimeUIX theme (`--p-*` variables) — never hardcode hex colors.
- Reuse the primitives in `src/app/shared/ui/` (`button[appIconButton]`, `app-badge`, `app-empty-state`, `app-form-field`, `app-logo`) before creating ad-hoc equivalents. Add a new primitive only when a pattern repeats in at least two features.
- App icons are the one place with literal colors (images can't read CSS variables). They draw the same mark as `app-logo` (its paths at 62 % of the tile, in the default Ocean Depth cyan) — change both together. Edit the masters `public/icons/icon.svg`, `scripts/icons/icon-maskable.svg` (keep the mark inside the central 80 %) and `scripts/icons/shortcut-new.svg`, then run `npm run generate-icons` and commit the regenerated `favicon.ico`, PNGs, iOS launch screens (`public/icons/splash/`) and the `apple-touch-startup-image` block it rewrites in `src/index.html` (never edit that block by hand).
- The install dialog's screenshots (`public/screenshots/`, listed in the manifest) are taken from the running app: 1280×720 at 1.5× (`wide`) and 360×640 at 3× (`narrow`), saved as WebP. Retake them when the todo list's look changes noticeably.

---

## Formatting

Single quotes, 2-space indentation (`frontend/.prettierrc`, also used for SCSS, HTML and JSON; `.editorconfig` matches), 100-character line limit for HTML templates. Everything outside Python uses 2 spaces. CI fails on unformatted files — run `npx prettier --write .` in `frontend/`.

---

## Accessibility

Use PrimeNG accessibility features. Remember about `tabindex` and keyboard navigation when creating clickable containers.

---

## State management

Signal-based stores (`AuthStore`, `TodoStore`, `CategoryStore`): plain `@Injectable({ providedIn: 'root' })` classes with private writable signals, exposed through `asReadonly()` and `computed`, and changed only by the store's methods. No NgRx: `@ngrx/signals` is in `package.json`, but nothing imports it.

---

## Translations

Use `ngx-translate`. Add every text to both `src/assets/i18n/en.json` and `pl.json`: backend message codes under `API_MESSAGES`, UI texts under their feature's block (`TODOS`, `CATEGORIES`, `SETTINGS`, …).

### Copy & terminology

Every user-facing text (templates, `aria-label`s, tooltips, toasts) comes from the i18n files — never hardcode it, not even as a fallback. Delete keys once nothing uses them.

- **PrimeNG strings:** PrimeNG's own component strings (datepicker month and day names, first day of week, date format, picker aria labels) live under the top-level `PRIMENG` block in both i18n files, use PrimeNG's own key names (camelCase) and are applied by `LanguageService` on every language switch. Add every key to both languages.
- **Voice:** address the user directly (EN "you", PL "ty"); never speak as "we" ("życzymy", "wysłaliśmy"). Friendly but plain, no slang ("usera" → "użytkownika").
- **Terms** — one word per concept, in both languages:

  | Concept                 | EN        | PL           |
  | ----------------------- | --------- | ------------ |
  | todo item               | task      | zadanie      |
  | not completed (pending) | To do     | Do zrobienia |
  | completed               | Completed | Ukończone    |
  | category                | category  | kategoria    |

- **Capitalization:** sentence case everywhere, including EN buttons, tooltips and dialog titles ("Edit task", not "Edit Task").
- **Punctuation:** ellipsis `…` (not `...`), dash `–` with spaces (not `-`), quotes EN “…”, PL „…”. Commas PL grammar requires (vocative "Witaj, Jan", before "aby", "że", "który").
- **Required fields:** mark them with `app-form-field`'s `required` input, never with `*` in the label text.

---

## PWA (service worker)

- The Angular service worker is registered only in the production build (`environment.serviceWorker`); `ng serve` runs without it, and `AppUpdateService` unregisters a worker that a production build (the e2e stack, same `localhost:4200`) left behind. Check PWA behaviour (offline shell, update toast) on `make prod` or the e2e stack.
- `ngsw-config.json` caches the app shell only. Never add `dataGroups` for API URLs: the cache is keyed by URL, not by user, so it would serve one user's data to the next one on a shared device (see `docs/pwa-plan.md`, decision D2).
- Requests to third-party APIs (weather, place names) bypass the service worker: `serviceWorkerBypassInterceptor` adds `ngsw-bypass=true` to every absolute URL outside `API_URL`. The worker fetches what it handles under the CSP it was installed with and keeps it until its script changes, so without the bypass a host newly added to `connect-src` stays blocked for installed clients (the worker answers 504). Call third-party APIs through `HttpClient`/`httpResource` so they get it, and add their host to the CSP in `src/server.ts`.
- A new backend-only path that users can open by navigation (a link, a bookmark) must be excluded in `navigationUrls`, or the service worker answers it with the app shell.
- `AppUpdateService` (`core/services/app-update.service.ts`) shows the reload toast when a new version is ready; its texts live under `PWA` in the i18n files. `PwaInstallService` keeps the browser's install prompt for the user menu's "Install app" item.
- **Offline mode.** `OfflineDataService` keeps one snapshot (user, todos, categories) in IndexedDB; `AuthStore` starts an _offline session_ from it when the API can't be reached at startup and wipes it in `clearUser()` (logout, expired session, deleted account). Save only data the server confirmed, and never share it through the service worker cache.
- **Offline todo changes.** `OfflineDataService.pendingChanges` is the queue (outbox) of todo creates/updates/deletes made offline, stored right away in IndexedDB with its owner's id. `TodoStore` shows `applyPendingChanges(serverTodos, queue)` and sends the queue in order when `canWrite` turns true; the queue rules (one change per todo, temporary negative ids, never rewriting the change in flight, and never folding edits or a delete into a create that was already sent once — `attempted` — because the server may have it and ignores a repeated create's fields) live in `features/todos/utils/pending-changes.util.ts`. While anything is queued, new changes queue too, so they reach the server in order. An expired session calls `clearUser({ keepPendingChanges: true })` so the queue waits for the same user's next sign-in; logout, account deletion and another user's sign-in delete it. Requests the queue sends set `SILENT_NOTIFICATIONS` and report one summary toast instead.
- Offline is "the API can't be reached": `isServerUnreachable()` (`core/utils/network-error.util.ts`) — status 0, or 502/503/504 without an API message code (the API's own 503s, e.g. `SUGGESTIONS_UNAVAILABLE`, mean it is reachable), because the service worker answers a failed fetch with a synthetic **504**. Don't test for `status === 0` alone.
- Anything that changes data needs the server: gate it on `AuthStore.canWrite` (signed in _and_ online). The exception is creating, editing, toggling and deleting a todo, which goes through the queue above and is gated on `hasSession` (online or offline session) — also the gate for what a signed-in user may see. Reordering stays on `canWrite` with an empty queue, since the new index is the server's.
- **Installed-app extras.** The manifest shortcut opens `/todos?action=new`; `TodoListComponent` opens the create form and drops the parameter. `AppBadgeService` puts the number of open tasks on the app icon (off by default, toggled in the user menu's settings — shown only inside the installed app, since Chrome exposes the API in a tab where it does nothing — stored in `localStorage`); `TodoStore` feeds it and it is cleared without a session. With `display_override: window-controls-overlay` the nav bar is the title bar on desktop installs: `_window-controls-overlay.scss` keeps it beside the window buttons and makes its empty part draggable — anything clickable added to the nav must be `app-region: no-drag` (buttons, links and inputs already are).
- `index.html` uses `viewport-fit=cover`, so on notched phones the page reaches under the notch and the home indicator. `.app-shell` pads itself with the `--app-safe-*` tokens; anything `position: fixed` that sits below the nav or at the screen edge must add them too (e.g. `top: calc(50px + var(--app-safe-top))`).

---

## Guided tour

A new account gets a short tour on the task list right after `/welcome`. `GuidedTourService` (`core/services/guided-tour.service.ts`) is the only place that imports `driver.js` (always through `import('driver.js')`, so it stays out of the main bundle).

- **When it starts:** `App` watches the route and the user; the service starts it once per page load for `currentUser().tourCompleted === false` while `canWrite()` (a user without the flag, e.g. an offline snapshot from an older frontend, gets none). Finishing, "Skip", `Esc` and the close button call `POST /users/me/tour` and then `AuthStore.setUser`; a failed save is silent. Replay (`start()`, from the settings dialog and the `tour-start` palette command) never writes.
- **Steps:** `core/services/guided-tour.steps.ts` lists them. To add one: put `data-tour="…"` on the element, add it to `TOUR_STEPS` and add `TOUR.STEPS.<KEY>.TITLE|DESCRIPTION` to both i18n files. A step whose anchors are all hidden or off screen is dropped at start (the phone's sidebar); `keyByAnchor` gives an anchor its own wording (the menu button).
- **Look:** `shared/global-styling/_guided-tour.scss`, scoped to the `app-tour` popover class and the overlay, tokens only. The library's own CSS is imported before it in `styles.scss`. The arrow is a bordered diamond (`--app-tour-arrow`), and `aimArrow` (`guided-tour.arrow.ts`, called from `onPopoverPositioned`) slides it to the centre of the highlighted element instead of the library's centre of the overlap; popovers are centred on their element unless a step sets `align`. The page is not dimmed and the element has no frame (the overlay is transparent and only catches clicks): the arrow alone shows where a step points.
- **Dev toolbox:** in `ng serve` the toolbox's "Guided tour" section starts the tour at any step (`GuidedTourService.start({ stepKey })`) and outlines every `data-tour` element, to check where each step points.
- Tests: see the guided tour notes in [`e2e/AGENTS.md`](../e2e/AGENTS.md) (the overlay blocks clicks, so fixture users have it done).

---

## Release notes and app version

`core/changelog/releases.json` is the single source of the app version and of the "What's new" texts; the rules for adding a release live in step 6 of the root [`AGENTS.md`](../AGENTS.md#workflow--before-you-finish-a-task). How it works:

- `ChangelogService` exposes the bundled notes and decides whether the update banner shows: the running version (newest release) against the last acknowledged one in `localStorage` (`changelog_seen_version`). It reads storage only in `init()`, called from `App` in `afterNextRender`, so nothing differs between the server and the first browser render. A first visit (nothing stored) records the running version without a banner; a stored version newer than the running one is never lowered.
- `WhatsNewBannerComponent` (non-modal, never takes focus) and `WhatsNewDialogComponent` (history, mounted in `app.html` with `@defer`) read the service; the settings dialog's "What's new" row opens the history. Texts come from the catalog (`pl`/`en`), the UI chrome from the `CHANGELOG` i18n block.
- Versions are compared numerically per component (`compareVersions`), never as strings.

---

## SSR

Remember to register parameterized routes in `app.routes.server.ts`.

---

## Error handling

Use `catchError` and `handleError`. Toasts are handled by `notificationInterceptor`.

---

## Forms

All forms use the **Signal Forms API** (`@angular/forms/signals`, stable since Angular 22) — do not add `ReactiveFormsModule` or template-driven forms. Follow the existing forms (e.g. `features/auth/components/login/`) and the rules in `.claude/commands/edit-forms.md`; the slash command `/edit-forms` re-applies that style across all forms.

Exception: PrimeNG form components (`p-select` and others built on its `BaseInput`) can't take `[formField]` yet — their string `pattern` input clashes with the `RegExp[]` Signal Forms binds, and the build fails. Bind them with `[ngModel]` + an `on…Change` method that updates the form model, as `features/todos/components/todo-form/` does. `p-password` is bound with a cast, `[formField]="$any(form.password)"`, as in the login form.

---

## Before you finish a frontend change

There is no unit test runner yet (`angular.json` has no `test` target), so these are the checks:

1. `make lint-frontend`.
2. `npm run format:check` in `frontend/` (fix with `npx prettier --write .`).
3. `ng build` passes.
4. `npm run check-releases` (release notes valid, `CHANGELOG.md` up to date — CI runs it).
5. Changed a user-facing flow → run and update the e2e tests ([`e2e/AGENTS.md`](../e2e/AGENTS.md)).
