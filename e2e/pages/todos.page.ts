import { expect, Locator, Page } from '@playwright/test';

/** A preset time button in the due panel (English account). */
export type DueTime = '9:00 AM' | '2:00 PM' | '7:00 PM';

export class TodosPage {
  readonly dialog: Locator;

  constructor(readonly page: Page) {
    this.dialog = page.getByRole('dialog');
  }

  async goto(): Promise<void> {
    await this.page.goto('/todos');
  }

  greeting(): Locator {
    return this.page.getByRole('heading', { name: /^Hello/ });
  }

  row(title: string): Locator {
    return this.page.getByRole('listitem').filter({ hasText: title });
  }

  /** The floating "Add task" button. */
  addButton(): Locator {
    return this.page.getByRole('button', { name: 'Add task' }).last();
  }

  /** The character drawn on the "Add task" button (decorative, so no role). */
  mascot(): Locator {
    return this.page.locator('.fab app-todo-mascot');
  }

  /** The Santa hat of the Christmas setting, on the button's character. */
  santaHat(): Locator {
    return this.mascot().locator('.hat');
  }

  /** The falling snow behind the page (Christmas setting). */
  snow(): Locator {
    return this.page.locator('app-christmas-snow');
  }

  /** The same character sitting on the open task form. */
  formMascot(): Locator {
    return this.dialog.locator('app-todo-mascot');
  }

  /** Freezes the form mascot's jump part way (0 is the take-off, 1 the landing). */
  async holdFormMascotJump(progress: number): Promise<void> {
    await this.formMascot()
      .locator('.rig')
      .evaluate((rig, at) => {
        const spin = rig.querySelector('.spin')!;
        for (const animation of [...rig.getAnimations(), ...spin.getAnimations()]) {
          animation.pause();
          animation.currentTime = Number(animation.effect!.getComputedTiming().duration) * at;
        }
      }, progress);
  }

  /** Where the form mascot's seat is; waits for the page to react to a layout change. */
  async formMascotSeatTop(): Promise<number> {
    return this.formMascot().evaluate(async (mascot) => {
      await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
      return mascot.parentElement!.getBoundingClientRect().top;
    });
  }

  /** How far (px) the form mascot is drawn from its seat on the form. */
  async formMascotOffSeat(): Promise<number> {
    return this.formMascot()
      .locator('.rig')
      .evaluate((rig) => {
        const drawn = rig.getBoundingClientRect();
        const seat = rig.closest('app-todo-mascot')!.parentElement!.getBoundingClientRect();
        return Math.hypot(
          drawn.x + drawn.width / 2 - (seat.x + seat.width / 2),
          drawn.y + drawn.height / 2 - (seat.y + seat.height / 2),
        );
      });
  }

  /** The mascot's left eye (on the button unless another mascot is given). */
  mascotEye(mascot = this.mascot()): Locator {
    return mascot.locator('.eye').first();
  }

  /** 1 means the arm points straight at the centre of the target. */
  async armAlignment(side: 'left' | 'right', target: Locator): Promise<number> {
    const box = await target.boundingBox();
    if (!box) throw new Error('The target has no box');
    return this.formMascot().locator('.arm--' + side).evaluate((arm, targetBox) => {
      const rect = arm.getBoundingClientRect();
      const matrix = new DOMMatrix(getComputedStyle(arm).transform);
      const dx = targetBox.x + targetBox.width / 2 - (rect.x + rect.width / 2);
      const dy = targetBox.y + targetBox.height / 2 - (rect.y + rect.height / 2);
      return (-matrix.b * dx + matrix.a * dy) / Math.hypot(dx, dy);
    }, box);
  }

  /** The CSS animation running on a part of a mascot (`none` when still). */
  async mascotAnimation(mascot: Locator, part: string): Promise<string> {
    return mascot
      .locator(part)
      .first()
      .evaluate((el) => getComputedStyle(el).animationName);
  }

  /**
   * The horizontal component of the left eye's gaze: negative is to the
   * left. The component aims it with the `--look-x` custom property.
   */
  async mascotLookX(mascot = this.mascot()): Promise<number> {
    return this.mascotEye(mascot).evaluate(
      (eye: HTMLElement) => parseFloat(eye.style.getPropertyValue('--look-x')) || 0,
    );
  }

  /** Inspect the running flight without waiting for wall-clock animation frames. */
  async balloonPosition(ms: number): Promise<{ top: number; bottom: number }> {
    return this.mascot().locator('.rig').evaluate((rig, time) => {
      for (const animation of rig.getAnimations()) {
        if (animation instanceof CSSAnimation) {
          animation.pause();
          animation.currentTime = time;
        }
      }
      const { top, bottom } = rig.getBoundingClientRect();
      return { top, bottom };
    }, ms);
  }

  async pupilOffsets(): Promise<{ x: number; y: number; visible: boolean }[]> {
    return this.mascot().locator('.eye').evaluateAll((eyes) =>
      eyes.map((eye) => {
        const box = eye.getBoundingClientRect();
        const pupil = eye.querySelector('.pupil')!.getBoundingClientRect();
        return {
          visible: pupil.top > eye.querySelector('.lid--upper')!.getBoundingClientRect().bottom
            && pupil.bottom < eye.querySelector('.lid--lower')!.getBoundingClientRect().top,
          x: (pupil.left + pupil.width / 2 - box.left) / box.width - 0.5,
          y: (pupil.top + pupil.height / 2 - box.top) / box.height - 0.5,
        };
      }),
    );
  }

  filter(name: 'All' | 'To do' | 'Completed'): Locator {
    // Accessible name is the label plus the count, e.g. "To do 3".
    return this.page.getByRole('button', { name: new RegExp(`^${name} \\d+$`) });
  }

  async add(
    title: string,
    {
      description,
      due,
      reminder,
    }: {
      description?: string;
      due?: { date: 'Today' | 'Tomorrow'; time?: DueTime };
      /** Label of a reminder option; needs a due date. */
      reminder?: string;
    } = {},
  ): Promise<void> {
    await this.page.getByRole('button', { name: 'Add task' }).click();
    await this.dialog.getByRole('textbox', { name: /^Title/ }).fill(title);
    if (description) {
      await this.dialog.getByRole('textbox', { name: 'Description' }).fill(description);
    }
    if (due) {
      await this.dialog.getByRole('button', { name: due.date, exact: true }).click();
      if (due.time) {
        await this.setTime(due.time);
      }
    }
    if (reminder) {
      await this.pickReminder(reminder);
    }
    await this.dialog.getByRole('button', { name: 'Add task' }).click();
    await expect(this.dialog).toBeHidden();
  }

  /** The dialog's Reminder select (shown once a due date is set). */
  reminderSelect(): Locator {
    return this.dialog.locator('#reminder');
  }

  /** Opens the Reminder select and returns its option labels. */
  async reminderOptions(): Promise<string[]> {
    await this.reminderSelect().click();
    const options = this.page.getByRole('option');
    await expect(options.first()).toBeVisible();
    const labels = await options.allTextContents();
    await this.page.keyboard.press('Escape');
    await expect(options.first()).toBeHidden();
    return labels.map((label) => label.trim());
  }

  /** The bell on a task's due chip, shown when the task has a reminder. */
  reminderBell(title: string): Locator {
    return this.dueChip(title).locator('.pi-bell');
  }

  /** The "Due date" field of the open dialog; it opens the due panel. */
  dueField(): Locator {
    return this.dialog.locator('button#dueDate');
  }

  /** The calendar and time panel; it is drawn outside the dialog. */
  duePanel(): Locator {
    return this.page.getByTestId('due-panel');
  }

  async openDue(): Promise<void> {
    // The panel closes on any scroll of the form, and a scroll event arrives a
    // frame late. So scroll first (once the dialog stands still) and let the
    // event pass before clicking.
    await this.dueField().scrollIntoViewIfNeeded();
    await this.page.evaluate(
      () => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))),
    );
    await this.dueField().click();
    await expect(this.duePanel()).toBeVisible();
  }

  async closeDue(): Promise<void> {
    await this.duePanel().getByRole('button', { name: 'Done', exact: true }).click();
    await expect(this.duePanel()).toBeHidden();
  }

  /** A button in the open due panel: "No time", a preset or "Other…". */
  timeButton(name: DueTime | 'No time' | 'Other…'): Locator {
    return this.duePanel().getByRole('button', { name, exact: true });
  }

  /** Picks a day of the next month in the open due panel. */
  async pickDayNextMonth(day: number): Promise<void> {
    await this.duePanel().getByRole('button', { name: 'Next Month' }).click();
    await this.duePanel()
      .locator('td:not(.p-datepicker-other-month) .p-datepicker-day')
      .getByText(String(day), { exact: true })
      .click();
  }

  /** Opens the due panel, picks the time and closes the panel. */
  async setTime(name: DueTime | 'No time'): Promise<void> {
    await this.openDue();
    await this.timeButton(name).click();
    await this.closeDue();
  }

  /** The clear button of the due field (date, time and reminder go). */
  clearDueButton(): Locator {
    return this.dialog.getByRole('button', { name: 'Clear due date' });
  }

  /** Removes the time in the due panel (the date stays). */
  async clearDueTime(): Promise<void> {
    await this.setTime('No time');
  }

  async pickReminder(label: string): Promise<void> {
    await this.reminderSelect().click();
    await this.page.getByRole('option', { name: label, exact: true }).click();
    await expect(this.page.getByRole('option').first()).toBeHidden();
  }

  async rename(title: string, newTitle: string): Promise<void> {
    const row = this.row(title);
    await row.hover();
    await row.getByRole('button', { name: 'Edit task' }).click();
    await this.dialog.getByRole('textbox', { name: /^Title/ }).fill(newTitle);
    await this.dialog.getByRole('button', { name: 'Save changes' }).click();
    await expect(this.dialog).toBeHidden();
  }

  /** The due date chip in a task's row. */
  dueChip(title: string): Locator {
    return this.row(title).getByTestId('due-chip');
  }

  /** The "Completed …" item in a task's row. */
  completedAt(title: string): Locator {
    return this.row(title).getByTestId('completed-at');
  }

  /** The "edited" item in a task's row (not the pencil of the edit button). */
  editedItem(title: string): Locator {
    return this.row(title).locator('.meta-item .pi-pencil');
  }

  /**
   * Opens the edit dialog and sets the due date with the quick buttons (and a
   * preset time in the due panel), or clears it, then saves.
   */
  async setDue(
    title: string,
    due: { date: 'Today' | 'Tomorrow' | null; time?: DueTime },
  ): Promise<void> {
    await this.openEdit(title);
    if (due.date === null) {
      await this.clearDueButton().click();
      await expect(this.clearDueButton()).toBeHidden();
    } else {
      await this.dialog.getByRole('button', { name: due.date, exact: true }).click();
      if (due.time) {
        await this.setTime(due.time);
      }
    }
    await this.dialog.getByRole('button', { name: 'Save changes' }).click();
    await expect(this.dialog).toBeHidden();
  }

  async openEdit(title: string): Promise<void> {
    const row = this.row(title);
    await row.hover();
    await row.getByRole('button', { name: 'Edit task' }).click();
  }

  async toggle(title: string): Promise<void> {
    const checkbox = this.row(title).getByRole('checkbox');
    const wasChecked = await checkbox.isChecked();
    await checkbox.click();
    await expect(checkbox).toBeChecked({ checked: !wasChecked });
  }

  async remove(title: string): Promise<void> {
    const row = this.row(title);
    await row.hover();
    await row.getByRole('button', { name: 'Delete task' }).click();
    await this.page.getByRole('alertdialog').getByRole('button', { name: 'Yes, delete' }).click();
  }
}

/** The category list in the sidebar. */
export function sidebarCategories(page: Page): Locator {
  return page
    .getByRole('menu', { name: /^(Task categories|Kategorie zadań)$/ })
    .locator('.category-name');
}

/**
 * The create-todo dialog with its AI category suggestions. Labels match both
 * languages, as the suggestion specs run with a Polish account.
 */
export class TodoForm {
  readonly dialog: Locator;
  readonly title: Locator;
  /** The category select; its text is the selected category's name. */
  readonly category: Locator;
  readonly aiHint: Locator;
  readonly undo: Locator;
  /** Medium confidence: one of the user's categories, with "Use". */
  readonly chip: Locator;
  readonly use: Locator;
  /** A catalogue category the user doesn't have yet. */
  readonly newCategoryChip: Locator;
  readonly createAndAssign: Locator;
  readonly submit: Locator;

  constructor(readonly page: Page) {
    this.dialog = page.getByRole('dialog');
    this.title = this.dialog.getByRole('textbox', { name: /^(Tytuł|Title)/ });
    this.category = this.dialog.locator('#category');
    this.aiHint = this.dialog.getByTestId('ai-category-hint');
    this.undo = this.aiHint.getByRole('button', { name: /^(Cofnij|Undo)$/ });
    this.chip = this.dialog.getByTestId('ai-category-chip');
    this.use = this.chip.getByRole('button', { name: /^(Użyj|Use)$/ });
    this.newCategoryChip = this.dialog.getByTestId('ai-new-category-chip');
    this.createAndAssign = this.newCategoryChip.getByRole('button', {
      name: /^(Utwórz i przypisz|Create and assign)$/,
    });
    this.submit = this.dialog.getByRole('button', { name: /(Dodaj zadanie|Add task)$/ });
  }

  async open(): Promise<void> {
    await this.page
      .getByRole('button', { name: /(Dodaj zadanie|Add task)$/ })
      .first()
      .click();
    await expect(this.dialog).toBeVisible();
  }

  /** Picks a category by hand from the select. */
  async pickCategory(name: string): Promise<void> {
    await this.category.click();
    await this.page.getByRole('option', { name, exact: true }).click();
  }
}
