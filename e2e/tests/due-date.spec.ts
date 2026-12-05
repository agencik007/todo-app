import { createTodoViaApi } from '../fixtures/api';
import { expect, test } from '../fixtures/test';
import { TodosPage } from '../pages/todos.page';

/** `YYYY-MM-DD` of the local day `offset` days from today (local getters, as the app does). */
function localDate(offset: number): string {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

test.describe('due dates', () => {
  test.beforeEach(async ({ page, loggedIn }) => {
    void loggedIn;
    const todos = new TodosPage(page);
    await todos.goto();
    await expect(todos.greeting()).toBeVisible();
  });

  test('adds a due date and time with quick picks', async ({ page }) => {
    const todos = new TodosPage(page);
    await todos.add('Pay rent');
    await todos.setDue('Pay rent', { date: 'Tomorrow', time: '2:00 PM' });
    await expect(todos.dueChip('Pay rent')).toHaveText('Tomorrow, 2:00 PM');

    await page.reload();
    await expect(todos.dueChip('Pay rent')).toHaveText('Tomorrow, 2:00 PM');
  });

  test('clearing the date removes the chip', async ({ page, user, request }) => {
    const todos = new TodosPage(page);
    await createTodoViaApi(request, user, {
      title: 'Dated task',
      dueDate: localDate(3),
      dueTime: '09:00',
    });
    await page.reload();
    await expect(todos.dueChip('Dated task')).toBeVisible();

    await todos.setDue('Dated task', { date: null });
    await expect(todos.dueChip('Dated task')).toBeHidden();

    await page.reload();
    await expect(todos.row('Dated task')).toBeVisible();
    await expect(todos.dueChip('Dated task')).toBeHidden();
  });

  test('marks overdue tasks but not completed ones', async ({ page, user, request }) => {
    test.skip(
      new Date().getHours() === 0 && new Date().getMinutes() < 5,
      'a task due at 00:00 is not yet overdue right after midnight',
    );
    const todos = new TodosPage(page);
    await createTodoViaApi(request, user, { title: 'Two days late', dueDate: localDate(-2) });
    await createTodoViaApi(request, user, {
      title: 'Due at midnight',
      dueDate: localDate(0),
      dueTime: '00:00',
    });
    await createTodoViaApi(request, user, {
      title: 'Done and late',
      dueDate: localDate(-2),
      completed: true,
    });
    await page.reload();

    await expect(todos.dueChip('Two days late')).toHaveClass(/is-overdue/);
    await expect(todos.dueChip('Due at midnight')).toHaveClass(/is-overdue/);
    await expect(todos.dueChip('Done and late')).toBeVisible();
    await expect(todos.dueChip('Done and late')).not.toHaveClass(/is-overdue/);
  });
});

test.describe('due field', () => {
  test.beforeEach(async ({ page, loggedIn }) => {
    void loggedIn;
    const todos = new TodosPage(page);
    await todos.goto();
    await expect(todos.greeting()).toBeVisible();
  });

  /** Opens the create form with a title typed in. */
  async function openForm(todos: TodosPage, title: string): Promise<void> {
    await todos.addButton().click();
    await todos.dialog.getByRole('textbox', { name: /^Title/ }).fill(title);
  }

  test('picks a day and a time in one panel', async ({ page }) => {
    const todos = new TodosPage(page);
    await openForm(todos, 'One panel');
    await expect(todos.dueField()).toContainText('No due date');

    await todos.openDue();
    await expect(todos.timeButton('2:00 PM')).toBeDisabled();

    // Changing the month and picking a day keep the panel open.
    await todos.pickDayNextMonth(15);
    await expect(todos.duePanel()).toBeVisible();
    await expect(todos.timeButton('No time')).toHaveAttribute('aria-pressed', 'true');
    await expect(todos.dueField()).not.toContainText(':');

    await todos.timeButton('2:00 PM').click();
    await expect(todos.timeButton('2:00 PM')).toHaveAttribute('aria-pressed', 'true');
    await todos.closeDue();
    await expect(todos.dueField()).toContainText('15');
    await expect(todos.dueField()).toContainText('2:00 PM');

    await todos.dialog.getByRole('button', { name: 'Add task' }).click();
    await expect(todos.dialog).toBeHidden();
    await page.reload();
    await expect(todos.dueChip('One panel')).toContainText('2:00 PM');
  });

  test('Esc closes only the panel', async ({ page }) => {
    const todos = new TodosPage(page);
    await openForm(todos, 'Escape task');
    await todos.openDue();
    await todos.pickDayNextMonth(10);

    await page.keyboard.press('Escape');

    await expect(todos.duePanel()).toBeHidden();
    await expect(todos.dialog.getByRole('textbox', { name: /^Title/ })).toHaveValue('Escape task');
    await expect(todos.dueField()).toBeFocused();
  });

  test('keeps a custom time when editing', async ({ page, user, request }) => {
    const todos = new TodosPage(page);
    await createTodoViaApi(request, user, {
      title: 'Odd hour',
      dueDate: localDate(3),
      dueTime: '08:15',
    });
    await page.reload();

    await todos.openEdit('Odd hour');
    await todos.openDue();
    await expect(todos.duePanel().getByTestId('due-custom-time')).toBeVisible();
    await expect(todos.timeButton('Other…')).toHaveAttribute('aria-pressed', 'true');
    await todos.closeDue();
    await todos.dialog.getByRole('button', { name: 'Save changes' }).click();
    await expect(todos.dialog).toBeHidden();

    await page.reload();
    await expect(todos.dueChip('Odd hour')).toContainText('8:15 AM');
  });

  test('clearing the field removes date, time and reminder', async ({ page }) => {
    const todos = new TodosPage(page);
    await openForm(todos, 'Cleared');
    await todos.dialog.getByRole('button', { name: 'Tomorrow', exact: true }).click();
    await todos.setTime('9:00 AM');
    await todos.pickReminder('At the time');

    await todos.clearDueButton().click();

    await expect(todos.dueField()).toContainText('No due date');
    await expect(todos.reminderSelect()).toBeHidden();
    // A new date starts without the old time and reminder.
    await todos.dialog.getByRole('button', { name: 'Today', exact: true }).click();
    await expect(todos.dueField()).not.toContainText(':');
    await expect(todos.reminderSelect()).toContainText('No reminder');
  });

  for (const [screen, width, height] of [
    ['a phone screen', 360, 640],
    ['a desktop window', 1440, 1000],
  ] as const) {
    test(`the panel fits ${screen}`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      const todos = new TodosPage(page);
      await openForm(todos, 'Screen size');
      await todos.dialog.getByRole('button', { name: 'Today', exact: true }).click();
      await todos.openDue();
      await todos.timeButton('Other…').click();
      await expect(todos.duePanel().getByTestId('due-custom-time')).toBeVisible();

      // Measure the panel where it comes to rest, not while it animates in.
      await todos.duePanel().evaluate(async (el) => {
        const running = el.closest('.p-popover')!.getAnimations();
        await Promise.allSettled(running.map((animation) => animation.finished));
      });
      await expect(async () => {
        const box = (await todos.duePanel().boundingBox())!;
        expect(box.x).toBeGreaterThanOrEqual(0);
        expect(box.y).toBeGreaterThanOrEqual(0);
        expect(box.x + box.width).toBeLessThanOrEqual(width);
        expect(box.y + box.height).toBeLessThanOrEqual(height);
      }).toPass({ timeout: 5000 });
      await todos.closeDue();
    });
  }

  test('a day and a time can be picked with the keyboard', async ({ page }) => {
    const todos = new TodosPage(page);
    await openForm(todos, 'Keyboard');
    // The dialog focuses its title once it has opened; start after that.
    await todos.dialog.evaluate(async (el) => {
      await Promise.allSettled(el.getAnimations().map((animation) => animation.finished));
    });
    await todos.dueField().focus();
    await page.keyboard.press('Enter');
    await expect(todos.duePanel()).toBeVisible();

    // The focus starts on today in the calendar; one step right is tomorrow.
    await expect(todos.duePanel().locator('.p-datepicker-today .p-datepicker-day')).toBeFocused();
    await page.keyboard.press('ArrowRight');
    await page.keyboard.press('Enter');
    await expect(todos.dueField()).toContainText('Tomorrow');
    await expect(todos.duePanel()).toBeVisible();

    // Tab stays inside the panel.
    for (let i = 0; i < 20; i++) {
      await page.keyboard.press('Tab');
      expect(await todos.duePanel().evaluate((el) => el.contains(document.activeElement))).toBe(true);
    }
    await todos.timeButton('7:00 PM').press('Enter');
    await expect(todos.dueField()).toContainText('Tomorrow, 7:00 PM');

    await todos.timeButton('Other…').press('Enter');
    await todos.duePanel().getByRole('button', { name: 'Next hour' }).press('Enter');
    await expect(todos.dueField()).toContainText('Tomorrow, 8:00 PM');
  });
});

test.describe('due field in Polish', () => {
  test.use({ language: 'pl' });

  test('the calendar week starts on Monday', async ({ page, loggedIn }) => {
    void loggedIn;
    await page.goto('/todos');
    await page.getByRole('button', { name: 'Dodaj zadanie' }).first().click();
    await page.getByRole('dialog').locator('button#dueDate').click();

    const weekdays = page.getByTestId('due-panel').locator('th');
    await expect(weekdays.first()).toHaveText('Pn');
    await expect(weekdays.last()).toHaveText('Nd');
  });
});

test.describe('east of UTC', () => {
  test.use({ timezoneId: 'Pacific/Auckland' });

  test('quick picks keep the local day east of UTC', async ({ page, loggedIn }) => {
    void loggedIn;
    // Pin the clock (timers keep running) to 20:00 UTC of the previous day, when
    // Auckland (UTC+12/+13) is already on the next calendar day. Without that, a
    // UTC-based "today" in the app would only differ for part of the real day.
    // A past instant keeps the server-issued access token valid.
    const instant = new Date();
    instant.setUTCDate(instant.getUTCDate() - 1);
    instant.setUTCHours(20, 0, 0, 0);
    const aucklandDate = new Intl.DateTimeFormat('en-CA', {
      timeZone: 'Pacific/Auckland',
    }).format(instant);
    expect(aucklandDate).not.toBe(instant.toISOString().slice(0, 10));
    await page.clock.install({ time: instant });

    const todos = new TodosPage(page);
    await todos.goto();
    await expect(todos.greeting()).toBeVisible();

    await todos.add('Due today', { due: { date: 'Today' } });
    await todos.add('Due tomorrow', { due: { date: 'Tomorrow' } });
    await expect(todos.dueChip('Due today')).toHaveText('Today');
    await expect(todos.dueChip('Due tomorrow')).toHaveText('Tomorrow');

    await page.reload();
    await expect(todos.dueChip('Due today')).toHaveText('Today');
    await expect(todos.dueChip('Due tomorrow')).toHaveText('Tomorrow');
  });
});
