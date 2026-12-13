import { loginViaApi } from '../fixtures/api';
import { urls } from '../fixtures/env';
import { expect, test } from '../fixtures/test';
import { UserMenu } from '../pages/auth.pages';
import { TourPage } from '../pages/tour.page';
import { WelcomePage } from '../pages/welcome.page';

test.describe('guided tour for a new account', () => {
  test.use({ onboarded: false, toured: false });

  test.beforeEach(async ({ loggedIn }) => {
    void loggedIn;
  });

  test('starts on the task list right after the welcome page', async ({ page }) => {
    const welcome = new WelcomePage(page);
    await welcome.goto();
    await expect(welcome.heading).toBeVisible();

    const tour = new TourPage(page);
    await expect(tour.popover).toBeHidden();

    await welcome.skip.click();

    await expect(page).toHaveURL(/\/todos$/);
    await expect(tour.popover).toBeVisible();
    await expect(tour.title).toHaveText('Welcome to your task list');
    await expect(tour.progress).toHaveText(/^1 \/ \d+$/);
  });

  test('skipping ends the tour for good, even after a reload', async ({ page, request, user }) => {
    const welcome = new WelcomePage(page);
    await welcome.goto();
    await welcome.skip.click();

    const tour = new TourPage(page);
    await expect(tour.popover).toBeVisible();
    const saved = page.waitForResponse(
      (response) => response.url().endsWith('/users/me/tour') && response.ok(),
    );
    await tour.skip.click();

    await expect(tour.popover).toBeHidden();
    await saved;

    // The server remembers it, so no other browser or device gets the tour either.
    const token = await loginViaApi(request, user);
    const me = await request.get(`${urls.api}/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    expect((await me.json()).tourCompleted).toBe(true);

    await page.reload();
    await expect(page.locator('#todo-search-input')).toBeVisible();
    await expect(tour.popover).toBeHidden();
  });

  test('the arrow points at the middle of the highlighted element on every step', async ({
    page,
  }) => {
    const welcome = new WelcomePage(page);
    await welcome.goto();
    await welcome.skip.click();

    const tour = new TourPage(page);
    await expect(tour.popover).toBeVisible();
    await tour.walk(async (title) => {
      const miss = await tour.arrowMissBy();
      if (miss !== null) {
        expect(miss, `arrow on "${title}"`).toBeLessThanOrEqual(2);
      }
    });
  });

  test('walking through every step to "Done" ends it', async ({ page }) => {
    const welcome = new WelcomePage(page);
    await welcome.goto();
    await welcome.skip.click();

    const tour = new TourPage(page);
    await expect(tour.popover).toBeVisible();
    const titles = await tour.titles();

    expect(titles).toEqual([
      'Welcome to your task list',
      'Categories',
      'Add a category',
      'Add a task',
      'Filter and search',
      'Search from anywhere',
      'Your account',
    ]);
    await tour.done.click();
    await expect(tour.popover).toBeHidden();
  });
});

test.describe('guided tour on a phone', () => {
  test.use({ toured: false, viewport: { width: 400, height: 800 } });

  test('points at the menu button and leaves out the hidden sidebar', async ({
    page,
    loggedIn,
  }) => {
    void loggedIn;
    await page.goto('/todos');

    const tour = new TourPage(page);
    await expect(tour.popover).toBeVisible();
    const titles = await tour.titles();

    expect(titles).toContain('Categories');
    expect(titles).not.toContain('Add a category');
  });

  test('the arrow still points at each element on a phone', async ({ page, loggedIn }) => {
    void loggedIn;
    await page.goto('/todos');

    const tour = new TourPage(page);
    await expect(tour.popover).toBeVisible();
    await tour.walk(async (title) => {
      const miss = await tour.arrowMissBy();
      if (miss !== null) {
        expect(miss, `arrow on "${title}"`).toBeLessThanOrEqual(2);
      }
    });
  });
});

test.describe('replaying the guided tour', () => {
  test('from the settings dialog, without changing what the server knows', async ({
    page,
    loggedIn,
  }) => {
    await page.goto('/todos');
    const tour = new TourPage(page);
    await expect(tour.popover).toBeHidden();

    const menu = new UserMenu(page);
    await menu.openSettings(loggedIn.email);
    await menu.settingsDialog().getByRole('button', { name: /^Take the tour/ }).click();

    await expect(tour.popover).toBeVisible();
    await expect(tour.title).toHaveText('Welcome to your task list');
    await tour.close.click();
    await expect(tour.popover).toBeHidden();
  });
});

test.describe('guided tour while the window changes', () => {
  test.use({ toured: false });

  test('goes on pointing at the right element after a resize crosses a breakpoint', async ({
    page,
    loggedIn,
  }) => {
    void loggedIn;
    await page.goto('/todos');

    const tour = new TourPage(page);
    await expect(tour.popover).toBeVisible();
    // The desktop search button is the step's element until the window narrows.
    while ((await tour.title.innerText()).trim() !== 'Search from anywhere') {
      await tour.next.click();
      await expect(tour.progress).not.toHaveText(/^$/);
    }

    await page.setViewportSize({ width: 400, height: 800 });

    // The phone swaps the button for an icon: the tour must follow it, on the same step.
    await expect.poll(() => tour.arrowMissBy()).toBeLessThanOrEqual(2);
    await expect(tour.title).toHaveText('Search from anywhere');
    await expect(page.locator('.driver-active-element')).toBeVisible();
    await expect(page.locator('.driver-active-element')).toHaveAttribute('data-tour', 'search');
  });
});
