import { APIRequestContext, BrowserContext, Locator, Page } from '@playwright/test';

import { createTodoViaApi, TestUser, todosViaApi } from '../fixtures/api';
import { expect, test } from '../fixtures/test';
import { urls } from '../fixtures/env';
import { weatherMock } from '../fixtures/weather';
import { GuestNav, LoginPage, UserMenu } from '../pages/auth.pages';
import { TodosPage } from '../pages/todos.page';
import { WeatherPage } from '../pages/weather.page';

// Runs in the `pwa` project, the only one with service workers allowed.

/**
 * Cuts the network for the pages *and* the service worker. In Chromium,
 * context.setOffline() alone doesn't stop the service worker's own fetches,
 * so a test could pass while the worker quietly loads files from the server.
 */
async function goOffline(context: BrowserContext): Promise<void> {
  await context.setOffline(true);
  await context.route('**/*', (route) => route.abort('internetdisconnected'));
}

async function goOnline(context: BrowserContext): Promise<void> {
  await context.unrouteAll();
  await context.setOffline(false);
}

/**
 * Back online after an offline session; waits until the app has resumed it.
 * The reconnect refresh can still hit the service worker while it aborts, and
 * the app would then wait for its 15 s health check, so the `online` event is
 * sent again until the offline banner is gone.
 */
async function reconnect(page: Page, context: BrowserContext): Promise<void> {
  await goOnline(context);
  const offlineBanner = page.getByRole('status').filter({ hasText: 'You are offline.' });
  await expect(async () => {
    await page.evaluate(() => window.dispatchEvent(new Event('online')));
    await expect(offlineBanner).toBeHidden({ timeout: 1_000 });
  }).toPass({ timeout: 10_000 });
}

/** Todo titles in the offline snapshot (IndexedDB), or null when there is none. */
function offlineTodoTitles(page: Page): Promise<string[] | null> {
  return page.evaluate(
    () =>
      new Promise<string[] | null>((resolve) => {
        const open = indexedDB.open('TodoAppDB');
        open.onsuccess = (): void => {
          const db = open.result;
          if (!db.objectStoreNames.contains('offline')) {
            db.close();
            resolve(null);
            return;
          }
          const get = db.transaction('offline').objectStore('offline').get('snapshot');
          get.onsuccess = (): void => {
            const snapshot = get.result as { todos: { title: string }[] } | undefined;
            db.close();
            resolve(snapshot ? snapshot.todos.map((todo) => todo.title) : null);
          };
        };
      }),
  );
}

/** Waits until the service worker controls the page (app shell cached). */
async function installServiceWorker(page: Page): Promise<void> {
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.reload();
  await expect.poll(() => page.evaluate(() => !!navigator.serviceWorker.controller)).toBe(true);
}

/**
 * Starts an offline session on the todo list, once the offline snapshot holds
 * `titles` (the tasks the account already has).
 */
async function startOfflineSession(
  page: Page,
  context: BrowserContext,
  titles: string[],
): Promise<void> {
  await new TodosPage(page).goto();
  await expect.poll(() => offlineTodoTitles(page)).toEqual(titles);
  await installServiceWorker(page);
  await goOffline(context);
  await page.reload();
  await expect(page.getByRole('status').filter({ hasText: 'You are offline.' })).toBeVisible();
}

/**
 * Back online; waits until the one queued change has reached the server. The
 * "Waiting to sync" icons can't tell: while the todos reload there are no rows.
 */
async function reconnectAndSync(page: Page, context: BrowserContext): Promise<void> {
  await reconnect(page, context);
  await expect(page.getByText('Changes made offline were saved (1).')).toBeVisible();
}

/**
 * Freezes the page's `Date` (timers keep running) an hour in the past, so a
 * click gets a known time that the server won't mistake for a future one, even
 * if its clock differs from the host's.
 */
async function pinClickTime(page: Page): Promise<Date> {
  const clickTime = new Date(Date.now() - 60 * 60_000);
  await page.clock.setFixedTime(clickTime);
  return clickTime;
}

/** Asserts that the user's only task is stored as completed at `time`. */
async function expectCompletedAt(
  request: APIRequestContext,
  user: TestUser,
  time: Date,
): Promise<void> {
  const [todo] = await todosViaApi(request, user);
  expect(todo.completed).toBe(true);
  expect(todo.completedAt).not.toBeNull();
  expect(new Date(todo.completedAt!)).toEqual(time);
}

/** Whether a modal's mask is the topmost element in the middle of `element`. */
async function maskCovers(page: Page, element: Locator): Promise<boolean> {
  const box = await element.boundingBox();
  if (!box) return false;
  return page.evaluate(
    ([x, y]) => !!document.elementFromPoint(x, y)?.closest('.p-overlay-mask'),
    [box.x + box.width / 2, box.y + box.height / 2],
  );
}

/** Whether `element` itself is the topmost element in its middle. */
async function isOnTop(page: Page, element: Locator): Promise<boolean> {
  const handle = await element.elementHandle();
  const box = await element.boundingBox();
  if (!handle || !box) return false;
  return page.evaluate(
    ([target, x, y]) => {
      const top = document.elementFromPoint(x as number, y as number);
      return !!top && (target as Element).contains(top);
    },
    [handle, box.x + box.width / 2, box.y + box.height / 2] as const,
  );
}

test('the web app manifest is linked and its icons load', async ({ page, request }) => {
  await page.goto('/login');
  const href = await page.locator('link[rel="manifest"]').getAttribute('href');
  expect(href).toBe('manifest.webmanifest');

  const response = await request.get(`/${href}`);
  expect(response.ok()).toBe(true);
  expect(response.headers()['content-type']).toContain('application/manifest+json');

  const manifest = await response.json();
  expect(manifest).toMatchObject({
    name: 'Todo App',
    start_url: '/todos?source=pwa',
    display: 'standalone',
  });
  const purposes = manifest.icons.map((icon: { purpose: string }) => icon.purpose);
  expect(purposes).toEqual(expect.arrayContaining(['any', 'maskable']));
  expect(manifest.display_override).toEqual(['window-controls-overlay']);
  expect(manifest.shortcuts).toEqual([
    expect.objectContaining({ name: 'New task', url: '/todos?action=new' }),
  ]);
  const formFactors = manifest.screenshots.map((shot: { form_factor: string }) => shot.form_factor);
  expect(formFactors).toEqual(expect.arrayContaining(['narrow', 'wide']));

  const images: { src: string }[] = [
    ...manifest.icons,
    ...manifest.shortcuts.flatMap((shortcut: { icons: { src: string }[] }) => shortcut.icons),
    ...manifest.screenshots,
  ];
  for (const image of images) {
    expect((await request.get(`/${image.src}`)).ok(), image.src).toBe(true);
  }
});

test('iOS launch screens are linked and load', async ({ page, request }) => {
  await page.goto('/login');
  const hrefs = await page
    .locator('link[rel="apple-touch-startup-image"]')
    .evaluateAll((links) => links.map((link) => link.getAttribute('href') ?? ''));
  expect(hrefs.length).toBeGreaterThan(0);
  for (const href of hrefs) {
    expect((await request.get(`/${href}`)).ok(), href).toBe(true);
  }
});

test('the "New task" shortcut opens the form once', async ({ page, loggedIn }) => {
  void loggedIn;
  const todos = new TodosPage(page);
  await page.goto('/todos?action=new');
  await expect(todos.dialog.getByRole('textbox', { name: /^Title/ })).toBeVisible();
  // The parameter is dropped, so a reload doesn't open the form again.
  await expect(page).toHaveURL(/\/todos$/);
  await todos.dialog.getByRole('textbox', { name: /^Title/ }).fill('From the shortcut');
  await todos.dialog.getByRole('button', { name: 'Add task' }).click();
  await expect(todos.row('From the shortcut')).toBeVisible();

  await page.reload();
  await expect(todos.row('From the shortcut')).toBeVisible();
  await expect(todos.dialog).toBeHidden();
});

test('the app icon shows the number of open tasks once turned on', async ({ page, loggedIn }) => {
  // Headless Chromium has no installed app to badge: pretend to run as one
  // (the setting is hidden in a browser tab) and record the calls instead.
  await page.addInitScript(() => {
    const calls: (number | null)[] = [];
    Object.assign(window, { badgeCalls: calls });
    Object.assign(navigator, {
      standalone: true,
      setAppBadge: async (count: number) => void calls.push(count),
      clearAppBadge: async () => void calls.push(null),
    });
  });
  const lastBadge = (): Promise<number | null | undefined> =>
    page.evaluate(() => (window as unknown as { badgeCalls: (number | null)[] }).badgeCalls.at(-1));

  const todos = new TodosPage(page);
  await todos.goto();
  await todos.add('First open task');
  await todos.add('Second open task');
  // Off by default.
  await expect.poll(lastBadge).toBeNull();

  const menu = new UserMenu(page);
  await menu.openSettings(loggedIn.email);
  await menu.appBadge.click();
  await expect.poll(lastBadge).toBe(2);
  await menu.open(loggedIn.email); // the trigger toggles: closes the menu

  await todos.toggle('First open task');
  await expect.poll(lastBadge).toBe(1);

  // Logging out clears it.
  await new UserMenu(page).logout(loggedIn.email);
  await expect.poll(lastBadge).toBeNull();
});

test('service worker files are never cached by the browser', async ({ request }) => {
  // A long-cached ngsw.json or worker script would block updates and the
  // kill switch (deleting ngsw.json), see docs/pwa-plan.md.
  for (const file of ['ngsw-worker.js', 'ngsw.json', 'manifest.webmanifest']) {
    const response = await request.get(`/${file}`);
    expect(response.ok(), file).toBe(true);
    expect(response.headers()['cache-control'], file).toBe('no-cache');
  }
});

test('the app shell loads offline once the service worker is installed', async ({
  page,
  context,
}) => {
  const login = new LoginPage(page);
  await login.goto();
  await expect(login.heading).toBeVisible();

  // Registration waits until the app is stable (registerWhenStable:30000).
  await installServiceWorker(page);

  await goOffline(context);
  await page.reload();

  // Rendered from the cached shell, with translations (not raw keys).
  await expect(login.heading).toBeVisible();
  await expect(page.getByRole('link', { name: 'Forgot password?' })).toBeVisible();

  // A language never loaded online comes from the precache too, although the
  // app requests it with a cache-busting query (pl.json?v=2).
  await new GuestNav(page).switchLanguage('Polski');
  await expect(page.getByRole('heading', { name: 'Zaloguj się' })).toBeVisible();
});

test('the user menu offers to install the app when the browser allows it', async ({
  page,
  loggedIn,
}) => {
  await page.goto('/todos');
  await expect(page.getByRole('heading', { name: /^Hello/ })).toBeVisible();
  const menu = new UserMenu(page);

  // No install prompt from the browser yet: nothing to offer.
  await menu.open(loggedIn.email);
  await expect(menu.installApp).toBeHidden();
  await menu.open(loggedIn.email); // the trigger toggles: closes the menu

  // Headless Chromium never fires beforeinstallprompt by itself, so fire one
  // whose prompt() records the call.
  await page.evaluate(() => {
    const event = Object.assign(new Event('beforeinstallprompt', { cancelable: true }), {
      prompt: async () => {
        (window as unknown as { installPrompted: boolean }).installPrompted = true;
      },
      userChoice: Promise.resolve({ outcome: 'accepted' }),
    });
    window.dispatchEvent(event);
  });

  await menu.open(loggedIn.email);
  await menu.installApp.click();
  const installPrompted = (): Promise<boolean | undefined> =>
    page.evaluate(() => (window as unknown as { installPrompted?: boolean }).installPrompted);
  await expect.poll(installPrompted).toBe(true);

  // The browser's prompt can be shown only once.
  await menu.open(loggedIn.email);
  await expect(menu.installApp).toBeHidden();
});

test('tasks changed offline are kept and sent once the connection is back', async ({
  page,
  context,
  loggedIn,
}) => {
  void loggedIn;
  const todos = new TodosPage(page);
  const offlineBanner = page.getByRole('status').filter({ hasText: 'You are offline.' });
  await todos.goto();
  await todos.add('Rename me');
  await todos.add('Finish me');
  await todos.add('Remove me');
  await expect
    .poll(() => offlineTodoTitles(page))
    .toEqual(['Rename me', 'Finish me', 'Remove me']);
  await installServiceWorker(page);

  await goOffline(context);
  await page.reload();
  await expect(offlineBanner).toBeVisible();

  // Every kind of change works offline; each todo keeps one queued change.
  await todos.add('Written offline');
  await todos.rename('Written offline', 'Written and edited offline');
  await todos.rename('Rename me', 'Renamed offline');
  await todos.toggle('Finish me');
  await todos.remove('Remove me');
  await expect(todos.row('Remove me')).toBeHidden();
  await expect(offlineBanner).toContainText('Waiting to sync: 4');
  await expect(todos.row('Renamed offline').getByRole('img', { name: 'Waiting to sync' })).toBeVisible();
  // Reordering needs the server.
  await expect(todos.row('Finish me').getByRole('button', { name: 'Drag to reorder' })).toBeHidden();

  // The queue survives a reload (it lives in IndexedDB).
  await page.reload();
  await expect(offlineBanner).toContainText('Waiting to sync: 4');
  await expect(todos.row('Written and edited offline')).toBeVisible();

  // Back online: the queue is sent and the server has every change.
  await reconnect(page, context);
  await expect(page.getByText('Changes made offline were saved (4).')).toBeVisible();
  await expect(page.getByRole('img', { name: 'Waiting to sync' })).toHaveCount(0);

  await page.reload();
  await expect(todos.row('Written and edited offline')).toBeVisible();
  await expect(todos.row('Renamed offline')).toBeVisible();
  await expect(todos.row('Finish me').getByRole('checkbox')).toBeChecked();
  await expect(todos.row('Remove me')).toBeHidden();
  await expect(todos.row('Rename me')).toBeHidden();
});

test('a due date set offline is sent once the connection is back', async ({
  page,
  context,
  loggedIn,
}) => {
  void loggedIn;
  const todos = new TodosPage(page);
  const offlineBanner = page.getByRole('status').filter({ hasText: 'You are offline.' });
  await todos.goto();
  await todos.add('Seed task');
  await expect.poll(() => offlineTodoTitles(page)).toEqual(['Seed task']);
  await installServiceWorker(page);

  await goOffline(context);
  await page.reload();
  await expect(offlineBanner).toBeVisible();

  await todos.add('Dated offline', { due: { date: 'Tomorrow' } });
  await expect(todos.dueChip('Dated offline')).toHaveText('Tomorrow');
  await expect(offlineBanner).toContainText('Waiting to sync: 1');

  await reconnect(page, context);
  await expect(page.getByRole('img', { name: 'Waiting to sync' })).toHaveCount(0);

  await page.reload();
  await expect(todos.dueChip('Dated offline')).toHaveText('Tomorrow');
});

test('keeps the click time of a completion made offline', async ({
  page,
  context,
  request,
  loggedIn,
}) => {
  await createTodoViaApi(request, loggedIn, { title: 'Finish me offline' });
  const todos = new TodosPage(page);
  await startOfflineSession(page, context, ['Finish me offline']);

  const clickTime = await pinClickTime(page);
  await todos.toggle('Finish me offline');

  await reconnectAndSync(page, context);
  await expectCompletedAt(request, loggedIn, clickTime);
});

test('a task created and completed offline keeps its click time', async ({
  page,
  context,
  request,
  loggedIn,
}) => {
  const todos = new TodosPage(page);
  await startOfflineSession(page, context, []);

  await todos.add('Born offline');
  const clickTime = await pinClickTime(page);
  await todos.toggle('Born offline');

  await reconnectAndSync(page, context);
  await expectCompletedAt(request, loggedIn, clickTime);
});

test('undoing offline leaves no completion time', async ({ page, context, request, loggedIn }) => {
  await createTodoViaApi(request, loggedIn, { title: 'Undo me offline', completed: true });
  const [seeded] = await todosViaApi(request, loggedIn);
  expect(seeded.completedAt).not.toBeNull();
  const todos = new TodosPage(page);
  await startOfflineSession(page, context, ['Undo me offline']);

  await todos.toggle('Undo me offline');

  await reconnectAndSync(page, context);
  const [todo] = await todosViaApi(request, loggedIn);
  expect(todo.completed).toBe(false);
  expect(todo.completedAt).toBeNull();
});

test('a create whose response was lost is retried without a duplicate', async ({
  page,
  context,
  loggedIn,
}) => {
  void loggedIn;
  const todos = new TodosPage(page);
  await todos.goto();
  await expect(todos.addButton()).toBeEnabled();

  // The server creates the todo, but the connection drops before the answer.
  await context.route(
    '**/todos',
    async (route) => {
      await route.fetch();
      await route.abort('internetdisconnected');
    },
    { times: 1 },
  );
  await todos.add('Sent twice');
  await expect(page.getByRole('status').filter({ hasText: 'You are offline.' })).toBeVisible();
  await expect(todos.row('Sent twice').getByRole('img', { name: 'Waiting to sync' })).toBeVisible();

  // Online again: the retry carries the same clientId and gets the same todo.
  // The reconnect refresh can hit the service worker while it still aborts; the event retries.
  await page.evaluate(() => window.dispatchEvent(new Event('online')));
  await expect(todos.row('Sent twice').getByRole('img', { name: 'Waiting to sync' })).toBeHidden();
  await page.reload();
  await expect(todos.row('Sent twice')).toHaveCount(1);
});

/** Creates a task whose response is lost: the server has it, the app still queues the create. */
async function createWithLostResponse(
  page: Page,
  context: BrowserContext,
  title: string,
): Promise<TodosPage> {
  const todos = new TodosPage(page);
  await todos.goto();
  await expect(todos.addButton()).toBeEnabled();
  await context.route(
    '**/todos',
    async (route) => {
      await route.fetch();
      await route.abort('internetdisconnected');
    },
    { times: 1 },
  );
  await todos.add(title);
  await expect(todos.row(title).getByRole('img', { name: 'Waiting to sync' })).toBeVisible();
  return todos;
}

test('a completion made after a lost create response is not lost', async ({
  page,
  context,
  request,
  loggedIn,
}) => {
  const todos = await createWithLostResponse(page, context, 'Done before sync');
  await todos.toggle('Done before sync');

  await page.evaluate(() => window.dispatchEvent(new Event('online')));
  await expect
    .poll(async () => (await todosViaApi(request, loggedIn)).map((t) => t.completed))
    .toEqual([true]);
  const [todo] = await todosViaApi(request, loggedIn);
  expect(todo.completedAt).not.toBeNull();
});

test('an edit made after a lost create response is not lost', async ({
  page,
  context,
  request,
  loggedIn,
}) => {
  const todos = await createWithLostResponse(page, context, 'Before edit');
  await todos.rename('Before edit', 'After edit');

  await page.evaluate(() => window.dispatchEvent(new Event('online')));
  await expect
    .poll(async () => (await todosViaApi(request, loggedIn)).map((t) => t.title))
    .toEqual(['After edit']);
});

test('a delete made after a lost create response removes the task', async ({
  page,
  context,
  request,
  loggedIn,
}) => {
  const todos = await createWithLostResponse(page, context, 'Gone before sync');
  await todos.remove('Gone before sync');

  await page.evaluate(() => window.dispatchEvent(new Event('online')));
  await expect.poll(async () => (await todosViaApi(request, loggedIn)).length).toBe(0);
  // The create was sent first and reached the server; the delete must have followed it.
  await page.reload();
  await expect(todos.row('Gone before sync')).toHaveCount(0);
});

test('logging out deletes the offline copy of the tasks', async ({ page, context, loggedIn }) => {
  const todos = new TodosPage(page);
  await todos.goto();
  await todos.add('Private task');
  await expect.poll(() => offlineTodoTitles(page)).toEqual(['Private task']);
  await installServiceWorker(page);

  await new UserMenu(page).logout(loggedIn.email);
  await expect(page).toHaveURL(/\/login$/);
  await expect.poll(() => offlineTodoTitles(page)).toBeNull();

  // Offline after logout: no session to restore, so no tasks to show.
  await goOffline(context);
  await page.goto('/todos');
  await expect(new LoginPage(page).heading).toBeVisible();
  await expect(page.getByText('Private task')).toBeHidden();
});

test('weather requests go past the service worker', async ({ page, context, loggedIn }) => {
  void loggedIn;
  // The worker fetches what it handles under the CSP it was installed with,
  // and keeps that CSP until its script changes: a host added to connect-src
  // later stays blocked there (the worker answers 504). Third-party requests
  // must therefore reach the network directly, under the page's current CSP.
  // With a worker in control, page.route() mocks miss its requests, so the
  // mocks here cover the whole context.
  await context.route('https://api.open-meteo.com/**', (route) =>
    route.fulfill({ json: weatherMock.forecast }),
  );
  await context.route('https://api.bigdatacloud.net/**', (route) =>
    route.fulfill({ json: weatherMock.place }),
  );
  await context.grantPermissions(['geolocation']);
  await context.setGeolocation({ latitude: 50.06, longitude: 19.94 });
  const weather = new WeatherPage(page);
  await new TodosPage(page).goto();
  await installServiceWorker(page);
  // The reload above looks the place up; once it shows, it is cached and no
  // lookup is left in flight to write the cache back after we clear it.
  await expect(weather.widget).toHaveAccessibleName(/^Kraków/);

  // The place name is cached on the device; look it up again.
  await page.evaluate(() => localStorage.removeItem('weather_place'));
  const forecast = page.waitForResponse('https://api.open-meteo.com/**');
  const place = page.waitForResponse('https://api.bigdatacloud.net/**');
  await page.reload();
  expect((await forecast).fromServiceWorker()).toBe(false);
  expect((await place).fromServiceWorker()).toBe(false);
  await expect(weather.widget).toHaveAccessibleName(/^Kraków – Clear sky/);
});

for (const viewport of [
  { name: 'desktop', size: { width: 1280, height: 720 } },
  { name: 'mobile', size: { width: 375, height: 812 } },
]) {
  test(`modals stack above the offline banner (${viewport.name})`, async ({
    page,
    context,
    loggedIn,
  }) => {
    void loggedIn;
    await page.setViewportSize(viewport.size);
    const todos = new TodosPage(page);
    const offlineBanner = page.getByRole('status').filter({ hasText: 'You are offline.' });
    await todos.goto();
    await todos.add('Layered task');

    await goOffline(context);
    await expect(offlineBanner).toBeVisible();

    // The delete confirmation.
    const row = todos.row('Layered task');
    await row.hover();
    await row.getByRole('button', { name: 'Delete task' }).click();
    const confirm = page.getByRole('alertdialog', { name: 'Confirm deletion' });
    await expect(confirm).toBeVisible();
    expect(await maskCovers(page, offlineBanner)).toBe(true);
    await confirm.getByRole('button', { name: 'Cancel' }).click();
    await expect(confirm).toBeHidden();

    // The command palette.
    await page.keyboard.press('Control+k');
    const palette = page.getByRole('dialog');
    await expect(palette).toBeVisible();
    expect(await maskCovers(page, offlineBanner)).toBe(true);
    await page.keyboard.press('Escape');
    await expect(palette).toBeHidden();

    // Last, as Escape doesn't close it reliably once its select was open:
    // the todo form, and the group select opened from it.
    await todos.addButton().click();
    await expect(todos.dialog).toBeVisible();
    expect(await maskCovers(page, offlineBanner)).toBe(true);
    await expect(todos.dialog.getByRole('button', { name: 'Close' })).toBeVisible();
    await todos.dialog.locator('#group').click();
    // The test user has no groups, so the overlay holds only PrimeNG's "No
    // results found" text; the listbox is what is always there.
    const options = page.getByRole('listbox', { name: 'Option List' });
    await expect(options).toBeVisible();
    expect(await isOnTop(page, options)).toBe(true);
  });
}

// fixme: Playwright's headless Chromium can't create a push subscription
// (pushManager.subscribe() rejects with "Registration failed - permission
// denied": there is no push service to register with), so the toggle never
// reaches the POST /push/subscriptions call. Run it by hand against a real
// browser (the Firefox check in the PR test plan) or enable it where a push
// service is reachable. The test is otherwise complete; it also needs VAPID
// keys on the stack and skips without them.
test.fixme('enables notifications', async ({ page, context, loggedIn }) => {
  // Push needs VAPID keys on the stack (VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY /
  // VAPID_SUBJECT exported before `make e2e-up`) and a reachable push service
  // (FCM) for the browser; CI has neither, so the test skips there.
  await context.grantPermissions(['notifications'], { origin: urls.app });
  const todos = new TodosPage(page);
  const configResponse = page.waitForResponse((response) =>
    response.url().endsWith('/push/config'),
  );
  await todos.goto();
  const { enabled } = (await (await configResponse).json()) as {
    enabled: boolean;
  };
  test.skip(!enabled, 'the e2e stack has no VAPID keys; export them before `make e2e-up`');
  await expect(todos.greeting()).toBeVisible();
  await installServiceWorker(page);

  const menu = new UserMenu(page);
  await menu.openSettings(loggedIn.email);
  const toggle = page.getByRole('switch', { name: 'Browser notifications' });
  await expect(toggle).toBeEnabled();

  const subscribed = page.waitForRequest(
    (request) => request.url().endsWith('/push/subscriptions') && request.method() === 'POST',
  );
  await toggle.click();
  await subscribed;
  await expect(toggle).toBeChecked();
  await expect(page.getByText('Reminders appear on this device.')).toBeVisible();
});
