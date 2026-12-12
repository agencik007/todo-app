import { expect, Locator, Page } from '@playwright/test';

/** The guided tour's popover (driver.js, themed with `.app-tour`). */
export class TourPage {
  readonly popover: Locator;
  readonly title: Locator;
  readonly progress: Locator;
  readonly next: Locator;
  readonly done: Locator;
  readonly skip: Locator;
  readonly close: Locator;

  constructor(readonly page: Page) {
    this.popover = page.locator('.driver-popover.app-tour');
    this.title = this.popover.locator('.driver-popover-title');
    this.progress = this.popover.locator('.driver-popover-progress-text');
    this.next = this.popover.getByRole('button', { name: 'Next' });
    this.done = this.popover.getByRole('button', { name: 'Done' });
    this.skip = this.popover.getByRole('button', { name: 'Skip', exact: true });
    this.close = this.popover.getByRole('button', { name: 'Close tour' });
  }

  /**
   * Ends the tour a brand-new account gets on its first visit to `/todos`
   * (an account made through the UI, unlike the fixtures' users). It starts a
   * moment after the page renders and its overlay blocks every click, so a
   * test that goes on to use the page waits for it first.
   */
  async skipWhenItStarts(): Promise<void> {
    await expect(this.popover).toBeVisible();
    await this.skip.click();
    await expect(this.popover).toBeHidden();
  }

  /** The titles of every step, read by clicking through to the last one. */
  async titles(): Promise<string[]> {
    const titles: string[] = [];
    for (;;) {
      const step = (await this.progress.innerText()).trim();
      const [current, total] = step.split(' / ');
      titles.push((await this.title.innerText()).trim());
      if (current === total) {
        return titles;
      }
      await this.next.click();
      // The popover is redrawn for the next step: wait for it before reading.
      await expect(this.progress).not.toHaveText(step);
    }
  }
}
