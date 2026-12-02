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

test('the mascot celebrates a completed task', async ({ page }) => {
  const todos = new TodosPage(page);
  await todos.add('Water the plants');
  await expect(todos.mascot()).toHaveAttribute('data-state', 'idle');

  await todos.row('Water the plants').getByRole('checkbox').click();
  await expect(todos.mascot()).toHaveAttribute('data-state', 'joy');
  await expect(todos.mascot()).toHaveAttribute('data-state', 'idle');

  // The button coming back after the dialog closes doesn't celebrate again.
  await todos.toggle('Water the plants');
  await todos.add('Another task');
  await expect(todos.mascot()).toHaveAttribute('data-state', 'idle');
});

test('the mascot takes a trip across the screen every half minute', async ({
  page,
}) => {
  const todos = new TodosPage(page);
  await todos.add('Feed the cat');
  await page.clock.install();
  await page.reload();
  await expect(todos.mascot()).toHaveAttribute('data-state', 'idle');

  await page.clock.fastForward(30_000);
  await expect(todos.mascot()).toHaveAttribute('data-state', 'trip');
  // A task completed while it is away is celebrated after the landing
  await todos.row('Feed the cat').getByRole('checkbox').click();
  await expect(todos.row('Feed the cat').getByRole('checkbox')).toBeChecked();
  await expect(todos.mascot()).toHaveAttribute('data-state', 'trip');
  await page.clock.fastForward(3_600);
  await expect(todos.mascot()).toHaveAttribute('data-state', 'joy');
  await page.clock.fastForward(700);
  await expect(todos.mascot()).toHaveAttribute('data-state', 'idle');

  // Sweeping the screen is exactly what reduced motion switches off
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.clock.fastForward(30_000);
  // Read once: a retrying assertion would just wait for a trip to be over
  expect(await todos.mascot().getAttribute('popover')).toBeNull();
});

test('the mascot can be turned off in the settings', async ({ page, loggedIn }) => {
  const todos = new TodosPage(page);
  const menu = new UserMenu(page);
  const head = todos.mascot().locator('.head');
  await expect(head).toBeVisible();

  await menu.openSettings(loggedIn.email);
  await menu.mascot.click();
  await menu.open(loggedIn.email); // the trigger toggles: closes the menu
  await expect(head).toHaveCount(0);

  await page.reload();
  await expect(todos.addButton()).toBeVisible();
  await expect(head).toHaveCount(0);
  await todos.add('Added with the plain button');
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
