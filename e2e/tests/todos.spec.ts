import type { Page } from '@playwright/test';
import { createTodoViaApi } from '../fixtures/api';
import { expect, test } from '../fixtures/test';
import { UserMenu } from '../pages/auth.pages';
import { TodosPage } from '../pages/todos.page';

test.beforeEach(async ({ page, loggedIn }) => {
  void loggedIn;
  const todos = new TodosPage(page);
  await todos.goto();
  await expect(todos.greeting()).toBeVisible();
});

test('a new user starts with an empty list', async ({ page }) => {
  await expect(page.getByText('No tasks')).toBeVisible();
});

test('creates, edits, completes and deletes a task', async ({ page }) => {
  const todos = new TodosPage(page);

  await todos.add('Buy milk', { description: 'Two litres' });
  await expect(todos.row('Buy milk')).toContainText('Two litres');

  await todos.rename('Buy milk', 'Buy oat milk');
  await expect(todos.row('Buy oat milk')).toBeVisible();
  await expect(todos.row('Buy milk ')).toHaveCount(0);

  await todos.toggle('Buy oat milk');
  await expect(todos.filter('Completed')).toContainText('1');

  await todos.remove('Buy oat milk');
  await expect(todos.row('Buy oat milk')).toHaveCount(0);
  await expect(page.getByText('No tasks')).toBeVisible();
});

test('a reopened add-task form does not complain about the title', async ({ page }) => {
  const todos = new TodosPage(page);
  const title = todos.dialog.getByRole('textbox', { name: /^Title/ });
  // Escape closes the form while the title has focus.
  await todos.addButton().click();
  await expect(title).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(todos.dialog).toBeHidden();

  await todos.addButton().click();
  await expect(title).toBeFocused();
  await expect(todos.dialog.getByText('Title is required')).toHaveCount(0);
});

test('a double-click on a task opens its edit dialog', async ({ page }) => {
  const todos = new TodosPage(page);
  await todos.add('Call the dentist', { description: 'Before Friday' });

  await todos.row('Call the dentist').getByText('Before Friday').dblclick();
  await expect(todos.dialog).toBeVisible();
  await expect(todos.dialog.getByRole('textbox', { name: /^Title/ })).toHaveValue(
    'Call the dentist',
  );
  await page.keyboard.press('Escape');
  await expect(todos.dialog).toBeHidden();

  // Controls inside the row keep their own behaviour.
  await todos.row('Call the dentist').getByRole('checkbox').dblclick();
  await expect(todos.dialog).toBeHidden();
});

test('the mascot acknowledges creation, completion, the last task and undo', async ({ page }) => {
  const todos = new TodosPage(page);
  await todos.add('Water the plants');
  await expect(todos.mascot()).toHaveAttribute('data-state', 'nod');
  await todos.add('Feed the cat');
  await expect(todos.mascot()).toHaveAttribute('data-state', 'idle');
  await todos.row('Water the plants').getByRole('checkbox').click();
  await expect(todos.mascot()).toHaveAttribute('data-state', 'joy');
  await todos.row('Feed the cat').getByRole('checkbox').click();
  await expect(todos.mascot()).toHaveAttribute('data-state', 'finale');
  await todos.toggle('Water the plants');
  await expect(todos.mascot()).toHaveAttribute('data-state', 'surprised');
});

test('quick completions build up to a dance, with confetti on the last task', async ({
  page, request, loggedIn,
}) => {
  const todos = new TodosPage(page);
  const reactions = ['joy', 'motivated', 'clap', 'proud', 'dance', 'finale'];
  for (const title of reactions) {
    await createTodoViaApi(request, loggedIn, { title });
  }
  await page.reload();
  for (const state of reactions) {
    await todos.row(state).getByRole('checkbox').click();
    await expect(todos.mascot()).toHaveAttribute('data-state', state);
  }
});

test('the mascot rests, sleeps and wakes up on activity', async ({ page }) => {
  const todos = new TodosPage(page);
  await page.clock.install();
  await page.evaluate(() => localStorage.setItem('mascot_welcome', new Date().toDateString()));
  await page.reload();
  await expect(todos.mascot()).toHaveAttribute('data-state', 'idle');
  await page.clock.fastForward(16_000);
  await expect(todos.mascot()).toHaveAttribute('data-state', 'curious');
  await page.clock.fastForward(3_000);
  await page.clock.fastForward(11_000);
  const first = await todos.mascot().getAttribute('data-state');
  expect(first).toMatch(/^(trip|walk|pirouette|stretch|balance|sneak|peek|juggle|pushUp|magic|balloon|read|coffee|yawn)$/);
  await page.clock.fastForward(13_000);
  await page.clock.fastForward(3_000);
  await expect(todos.mascot()).toHaveAttribute('data-state', 'bored');
  await page.clock.fastForward(5_000);
  await page.clock.fastForward(9_000);
  await expect(todos.mascot()).not.toHaveAttribute('data-state', first!);
  await page.clock.fastForward(14_000);
  await page.clock.fastForward(17_000);
  await expect(todos.mascot()).toHaveAttribute('data-state', 'yawn');
  await page.clock.fastForward(4_000);
  await page.clock.fastForward(26_000);
  await expect(todos.mascot()).toHaveAttribute('data-state', 'sleep');
  await page.mouse.move(80, 80);
  await expect(todos.mascot()).toHaveAttribute('data-state', 'wake');
  await todos.addButton().click();
  await expect(todos.formMascot()).toBeVisible();
});

test('the balloon leaves the viewport for three seconds and returns to the add button', async ({
  page,
}) => {
  const todos = new TodosPage(page);
  await page.clock.install({ time: new Date(2026, 11, 12, 12) });
  await page.evaluate(() => localStorage.setItem('mascot_welcome', new Date().toDateString()));
  await page.reload();
  await expect(todos.mascot()).toHaveAttribute('data-state', 'idle');
  const home = (await todos.addButton().boundingBox())!;
  await page.clock.fastForward(16_000);
  await page.clock.fastForward(3_000);
  // Pick the balloon from the daytime pool without location access.
  await page.evaluate(() => { Math.random = () => 14.5 / 17; });
  await page.clock.fastForward(11_000);
  await expect(todos.mascot()).toHaveAttribute('data-state', 'balloon');
  expect((await todos.balloonPosition(1_800)).top).toBeLessThan(home.y - 40);
  expect((await todos.balloonPosition(2_500)).bottom).toBeLessThan(0);
  expect((await todos.balloonPosition(5_499)).bottom).toBeLessThan(0);
  expect((await todos.balloonPosition(5_750)).top).toBeGreaterThan(0);
  expect((await todos.balloonPosition(6_750)).top).toBeCloseTo(home.y, 0);
  await page.clock.fastForward(7_000);
  await expect(todos.mascot()).toHaveAttribute('data-state', 'idle');
  expect(await todos.mascot().getAttribute('popover')).toBeNull();
});

test('a gesture finishes before the latest task reaction plays', async ({
  page,
  request,
  loggedIn,
}) => {
  const todos = new TodosPage(page);
  for (const title of ['First task', 'Second task']) {
    await createTodoViaApi(request, loggedIn, { title });
  }
  await page.clock.install();
  await page.evaluate(() => localStorage.setItem('mascot_welcome', new Date().toDateString()));
  await page.reload();
  await todos.addButton().hover();
  await page.clock.fastForward(3500);
  await expect(todos.mascot()).toHaveAttribute('data-state', 'shy');
  for (const title of ['First task', 'Second task']) {
    const checkbox = todos.row(title).getByRole('checkbox');
    await checkbox.click();
    await expect(checkbox).toBeChecked();
    await expect(todos.mascot()).toHaveAttribute('data-state', 'shy');
  }
  await page.clock.fastForward(2500);
  await expect(todos.mascot()).toHaveAttribute('data-state', 'finale');
  await page.clock.fastForward(3100);
  await expect(todos.mascot()).toHaveAttribute('data-state', 'idle');
});

test('the mascot gets shy on hover and reduced motion cancels the scene', async ({ page }) => {
  const todos = new TodosPage(page);
  await page.clock.install();
  await page.evaluate(() => localStorage.setItem('mascot_welcome', new Date().toDateString()));
  await page.reload();
  await todos.addButton().hover();
  await page.clock.fastForward(3500);
  await expect(todos.mascot()).toHaveAttribute('data-state', 'shy');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect(todos.mascot()).toHaveAttribute('data-state', 'idle');
  await page.clock.fastForward(125_000);
  expect(await todos.mascot().getAttribute('data-state')).toBe('idle');
  await todos.addButton().click();
  await expect(todos.formMascot()).toHaveAttribute('data-state', 'idle');
});

test('a hold can be cancelled or released to open the form', async ({ page }) => {
  const todos = new TodosPage(page);
  await page.clock.install();
  await page.evaluate(() => localStorage.setItem('mascot_welcome', new Date().toDateString()));
  await page.reload();
  await todos.addButton().hover();
  await page.clock.fastForward(1400);
  await expect(todos.mascot()).toHaveAttribute('data-state', 'curious');
  await page.mouse.down();
  await page.clock.fastForward(4000);
  await expect(todos.mascot()).toHaveAttribute('data-state', 'press');
  await page.mouse.move(80, 80);
  await page.mouse.up();
  await expect(todos.mascot()).toHaveAttribute('data-state', 'idle');
  await expect(todos.dialog).toBeHidden();

  await todos.addButton().hover();
  await page.mouse.down();
  await expect(todos.mascot()).toHaveAttribute('data-state', 'press');
  await page.mouse.up();
  await expect(todos.dialog).toBeVisible();
  await expect(todos.formMascot()).toHaveAttribute('data-state', 'idle');
});

test('reduced motion cancels the hold without disabling the button', async ({ page }) => {
  const todos = new TodosPage(page);
  await todos.addButton().hover();
  await page.mouse.down();
  await expect(todos.mascot()).toHaveAttribute('data-state', 'press');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect(todos.mascot()).toHaveAttribute('data-state', 'idle');
  expect(await todos.mascotAnimation(todos.mascot(), '.arm--left')).toBe('none');
  await page.mouse.up();
  await expect(todos.formMascot()).toHaveAttribute('data-state', 'idle');
});

test("the mascot's eyes follow the pointer", async ({ page }) => {
  const todos = new TodosPage(page);
  await expect(todos.mascotEye()).toBeVisible();
  const button = await todos.addButton().boundingBox();
  if (!button) throw new Error('The add button has no box');
  const level = button.y + button.height / 2;

  await page.mouse.move(5, level);
  await expect.poll(() => todos.mascotLookX()).toBeLessThan(0);
  await page.mouse.move(page.viewportSize()!.width - 2, level);
  await expect.poll(() => todos.mascotLookX()).toBeGreaterThan(0);

  // Following the pointer is motion too
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.mouse.move(5, level);
  await expect.poll(() => todos.mascotLookX()).toBe(0);
});

test('the mascot jumps onto the form and reads the title', async ({ page }) => {
  const todos = new TodosPage(page);
  await expect(todos.mascotEye()).toBeVisible();

  await todos.addButton().click();
  await expect(todos.formMascot()).toHaveAttribute('data-state', 'idle'); // landed
  await expect(todos.mascot()).toHaveCount(0);
  const title = todos.dialog.getByRole('textbox', { name: /^Title/ });
  await expect(title).toBeFocused();
  const atStart = await todos.mascotLookX(todos.formMascot());
  await title.fill('A long title for the eyes to read along');
  await expect.poll(() => todos.mascotLookX(todos.formMascot())).toBeGreaterThan(atStart);

  // And back onto the button
  await page.keyboard.press('Escape');
  await expect(todos.formMascot()).toHaveCount(0);
  await expect(todos.mascot()).toHaveAttribute('data-state', 'idle');
});

for (const width of [390, 1280]) {
  test(`the form mascot thinks and points at the submit button at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    const todos = new TodosPage(page);
    const mascot = todos.formMascot();
    const title = todos.dialog.getByRole('textbox', { name: /^Title/ });
    const description = todos.dialog.getByRole('textbox', { name: 'Description' });
    await todos.addButton().click();
    await expect(title).toBeFocused();
    await page.keyboard.press('Tab');
    await expect(description).toBeFocused();
    await expect(mascot).toHaveAttribute('data-state', 'thinking');
    await page.keyboard.press('Tab');
    await expect(mascot).toHaveAttribute('data-state', 'idle');
    await title.fill('Watch the mascot');
    for (const label of ['Add task', 'Save changes']) {
      // The dialog focuses the title only once it has entered, and would take the
      // focus back from a field clicked before that.
      await expect(title).toBeFocused();
      await description.click();
      await expect(mascot).toHaveAttribute('data-state', 'thinking');
      await page.keyboard.press('Tab');
      await expect(mascot).toHaveAttribute('data-state', 'urging');
      const submit = todos.dialog.getByRole('button', { name: label });
      for (const side of ['left', 'right'] as const) {
        await expect.poll(() => todos.armAlignment(side, submit)).toBeGreaterThan(0.95);
      }
      await title.focus();
      await expect(mascot).toHaveAttribute('data-state', 'idle');
      await submit.click();
      await expect(todos.dialog).toBeHidden();
      if (label === 'Add task') {
        const row = todos.row('Watch the mascot');
        await row.hover();
        await row.getByRole('button', { name: 'Edit task' }).click();
      }
    }
  });
}

test('with reduced motion the mascot keeps still, on the form too', async ({ page }) => {
  const todos = new TodosPage(page);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.reload();
  await expect(todos.mascotEye()).toBeVisible();
  expect(await todos.mascotAnimation(todos.mascot(), '.breath')).toBe('none');
  expect(await todos.mascotAnimation(todos.mascot(), '.lid--upper')).toBe('none');

  // No jump: it is simply on the form, pointing without poking
  await todos.addButton().click();
  await expect(todos.formMascot()).toHaveAttribute('data-state', 'idle');
  await expect(todos.mascotEye(todos.formMascot())).toBeVisible();
  expect(await todos.mascotAnimation(todos.formMascot(), '.arm--left')).toBe('none');
  await todos.dialog.getByRole('textbox', { name: /^Title/ }).fill('Quiet task');
  await todos.dialog.getByRole('textbox', { name: 'Description' }).focus();
  await expect(todos.formMascot()).toHaveAttribute('data-state', 'thinking');
  expect(await todos.mascotAnimation(todos.formMascot(), '.thought span')).toBe('none');
  await page.keyboard.press('Tab');
  await expect(todos.formMascot()).toHaveAttribute('data-state', 'urging');
  expect(await todos.mascotAnimation(todos.formMascot(), '.arm--right')).toBe('none');
});

test('the user menu and settings scroll on a short window', async ({ page, loggedIn }) => {
  // Wide enough for the menu button to show the email (its accessible name).
  await page.setViewportSize({ width: 1024, height: 360 });
  const menu = new UserMenu(page);

  // The account menu is taller than the window: the last item is reached by scrolling.
  await menu.open(loggedIn.email);
  const logout = page.getByRole('button', { name: 'Logout' });
  await logout.scrollIntoViewIfNeeded();
  await expect(logout).toBeInViewport();

  // So is the last setting.
  await page.getByRole('button', { name: 'Settings' }).click();
  await expect(menu.settingsDialog()).toBeVisible();
  const privacy = menu.settingsDialog().getByRole('link', { name: 'Privacy policy' });
  await expect(privacy).not.toBeInViewport();
  await privacy.scrollIntoViewIfNeeded();
  await expect(privacy).toBeInViewport();
});

test('the mascot can be turned off in the settings', async ({ page, loggedIn }) => {
  const todos = new TodosPage(page);
  const menu = new UserMenu(page);
  const eye = todos.mascotEye();
  await expect(eye).toBeVisible();

  await menu.openSettings(loggedIn.email);
  await menu.mascot.click();
  await menu.closeSettings();
  await expect(eye).toHaveCount(0);

  await page.reload();
  await expect(todos.addButton()).toBeVisible();
  await expect(eye).toHaveCount(0);
  // Nor does one sit on the form
  await todos.addButton().click();
  await expect(todos.dialog).toBeVisible();
  await expect(todos.formMascot()).toHaveCount(0);
  await page.keyboard.press('Escape');
  // While it closes, the form's own "Add task" button is still on the page
  await expect(todos.dialog).toBeHidden();
  await todos.add('Added with the plain button');
});

/** Reloads the page as if it were `date`, so the season window can be tested. */
async function reloadAt(page: Page, date: string): Promise<void> {
  await page.clock.setFixedTime(new Date(date));
  await page.reload();
}

test('Christmas adds a Santa hat and snow, and is kept after a reload', async ({
  page,
  loggedIn,
}) => {
  const todos = new TodosPage(page);
  const menu = new UserMenu(page);
  await reloadAt(page, '2026-12-15T12:00:00');
  await expect(todos.addButton()).toBeVisible();
  // Off until it is chosen
  await expect(todos.santaHat()).toHaveCount(0);
  await expect(todos.snow()).toHaveCount(0);

  await menu.openSettings(loggedIn.email);
  await menu.christmas.click();
  await menu.closeSettings();
  await expect(todos.santaHat()).toBeVisible();
  await expect(todos.snow()).toBeVisible();

  await page.reload();
  await expect(todos.santaHat()).toBeVisible();
  await expect(todos.snow()).toBeVisible();

  await menu.openSettings(loggedIn.email);
  await menu.christmas.click();
  await menu.closeSettings();
  await expect(todos.santaHat()).toHaveCount(0);
  await expect(todos.snow()).toHaveCount(0);
});

test('Christmas is on offer until 6 January only', async ({ page, loggedIn }) => {
  const todos = new TodosPage(page);
  const menu = new UserMenu(page);
  await page.evaluate(() => localStorage.setItem('christmas_enabled', 'true'));

  await reloadAt(page, '2027-01-06T23:30:00');
  await expect(todos.santaHat()).toBeVisible();
  await menu.openSettings(loggedIn.email);
  await expect(menu.christmas).toBeVisible();
  await menu.closeSettings();

  // The choice is kept, but the hat, the snow and the switch are gone
  await reloadAt(page, '2027-01-07T00:30:00');
  await expect(todos.addButton()).toBeVisible();
  await expect(todos.santaHat()).toHaveCount(0);
  await expect(todos.snow()).toHaveCount(0);
  await menu.openSettings(loggedIn.email);
  await expect(menu.christmas).toHaveCount(0);
});

test('Christmas keeps the snow still for reduced motion and without the mascot', async ({
  page,
}) => {
  const todos = new TodosPage(page);
  await page.evaluate(() => localStorage.setItem('christmas_enabled', 'true'));

  await page.emulateMedia({ reducedMotion: 'reduce' });
  await reloadAt(page, '2026-12-24T18:00:00');
  await expect(todos.santaHat()).toBeVisible();
  await expect(todos.snow()).toBeHidden();

  // No mascot, no hat, but the snow still falls
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.evaluate(() => localStorage.setItem('mascot_enabled', 'false'));
  await page.reload();
  await expect(todos.addButton()).toBeVisible();
  await expect(todos.santaHat()).toHaveCount(0);
  await expect(todos.snow()).toBeVisible();
});

test('tasks persist after a reload', async ({ page }) => {
  const todos = new TodosPage(page);
  await todos.add('Persisted task');

  await page.reload();
  await expect(todos.row('Persisted task')).toBeVisible();
});

test('status filters show pending and completed tasks separately', async ({ page }) => {
  const todos = new TodosPage(page);
  await todos.add('Pending task');
  await todos.add('Done task');
  await todos.toggle('Done task');
  await expect(todos.filter('Completed')).toContainText('1');

  await todos.filter('To do').click();
  await expect(todos.row('Pending task')).toBeVisible();
  await expect(todos.row('Done task')).toHaveCount(0);

  await todos.filter('Completed').click();
  await expect(todos.row('Done task')).toBeVisible();
  await expect(todos.row('Pending task')).toHaveCount(0);

  await todos.filter('All').click();
  await expect(todos.row('Pending task')).toBeVisible();
  await expect(todos.row('Done task')).toBeVisible();
});

test('shows when a task was completed', async ({ page }) => {
  const todos = new TodosPage(page);
  await todos.add('Pay the rent');
  await expect(todos.completedAt('Pay the rent')).toBeHidden();

  await todos.toggle('Pay the rent');
  const label = /^Completed today, \d{1,2}:\d{2}\s[AP]M$/;
  await expect(todos.completedAt('Pay the rent')).toHaveText(label);

  await page.reload();
  await expect(todos.completedAt('Pay the rent')).toHaveText(label);

  await todos.toggle('Pay the rent');
  await expect(todos.completedAt('Pay the rent')).toBeHidden();
});

test('shows an older completion with its date', async ({ page, request, loggedIn }) => {
  const todos = new TodosPage(page);
  await createTodoViaApi(request, loggedIn, {
    title: 'Old chore',
    completed: true,
    completedAt: '2025-11-28T12:00:00Z',
  });
  await page.reload();

  const completed = todos.completedAt('Old chore');
  await expect(completed).toContainText('Completed');
  await expect(completed).toContainText('28');
  await expect(completed).toContainText('2025');
});

test('hides the edited item on a completed task', async ({ page }) => {
  const todos = new TodosPage(page);
  await todos.add('Sweep the floor');

  await todos.toggle('Sweep the floor');
  await expect(todos.completedAt('Sweep the floor')).toBeVisible();
  await expect(todos.editedItem('Sweep the floor')).toHaveCount(0);

  // Undone, the task counts as edited again.
  await todos.toggle('Sweep the floor');
  await expect(todos.editedItem('Sweep the floor')).toBeVisible();
});

test('closing the form gives focus back to the button that opened it', async ({ page }) => {
  const todos = new TodosPage(page);
  await todos.add('Focus task');
  await expect(todos.addButton()).toBeFocused();

  const edit = todos.row('Focus task').getByRole('button', { name: 'Edit task' });
  await edit.focus();
  await page.keyboard.press('Enter');
  await expect(todos.dialog).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(todos.dialog).toBeHidden();
  await expect(edit).toBeFocused();
});

// On a phone the form's title field takes the focus while the mascot is still in
// the air, and the on-screen keyboard pushes the form up.
test.describe('the mascot jumping onto the form on a phone', () => {
  test.use({ viewport: { width: 412, height: 840 }, hasTouch: true, isMobile: true });

  const keyboards: [string, (page: Page) => Promise<void>][] = [
    ['shrinks the window', (page) => page.setViewportSize({ width: 412, height: 560 })],
    [
      'moves the form without a resize',
      (page) =>
        page.getByRole('dialog').evaluate((dialog) => {
          dialog.style.position = 'relative';
          dialog.style.top = '-120px';
        }),
    ],
  ];

  for (const [name, openKeyboard] of keyboards) {
    test(`lands on its seat when the keyboard ${name}`, async ({ page }) => {
      const todos = new TodosPage(page);
      await todos.addButton().tap();
      await expect(todos.formMascot()).toHaveAttribute('data-state', 'jump');
      // Held mid-air, after the dialog's opening zoom would be over
      await todos.holdFormMascotJump(0.5);
      await expect(todos.dialog).toHaveCSS('transform', /none|matrix\(1, 0, 0, 1, 0, 0\)/);

      const seatTop = await todos.formMascotSeatTop();
      await openKeyboard(page);
      await expect.poll(() => todos.formMascotSeatTop()).toBeLessThan(seatTop - 60);

      // Still flying, and heading for where the form is now
      await expect(todos.formMascot()).toHaveAttribute('data-state', 'jump');
      await todos.holdFormMascotJump(0.999);
      await expect.poll(() => todos.formMascotOffSeat()).toBeLessThan(4);
    });
  }
});
