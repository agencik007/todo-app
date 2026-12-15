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

  /**
   * Clicks through every step to the last one, calling `onStep` with each
   * step's title (and the arrow check below) before moving on.
   */
  async walk(onStep: (title: string) => Promise<void> = async () => {}): Promise<string[]> {
    const titles: string[] = [];
    for (;;) {
      const step = (await this.progress.innerText()).trim();
      const [current, total] = step.split(' / ');
      const title = (await this.title.innerText()).trim();
      titles.push(title);
      await onStep(title);
      if (current === total) {
        return titles;
      }
      await this.next.click();
      // The popover is redrawn for the next step: wait for it before reading.
      await expect(this.progress).not.toHaveText(step);
    }
  }

  /** Clicks forward to the step with this title. */
  async goTo(title: string): Promise<void> {
    while ((await this.title.innerText()).trim() !== title) {
      const step = (await this.progress.innerText()).trim();
      await this.next.click();
      // As in `walk`: the old title is still readable until the redraw.
      await expect(this.progress).not.toHaveText(step);
    }
  }

  /** The titles of every step. */
  titles(): Promise<string[]> {
    return this.walk();
  }

  /**
   * How far (in px) the arrow's tip is from the middle of the highlighted
   * element along the popover's edge; `null` when the step has no element
   * (the welcome step) and so no arrow. The element's visible part counts,
   * and the arrow can't go closer than the popover's corners allow.
   */
  async arrowMissBy(): Promise<number | null> {
    return this.page.evaluate(() => {
      const arrow = document.querySelector('.driver-popover.app-tour .driver-popover-arrow');
      const popover = document.querySelector('.driver-popover.app-tour');
      const target = document.querySelector('.driver-active-element');
      if (!arrow || !popover || !target || getComputedStyle(arrow).display === 'none') {
        return null;
      }
      const vertical = /driver-popover-arrow-side-(left|right)/.test(arrow.className);
      const a = arrow.getBoundingClientRect();
      const t = target.getBoundingClientRect();
      const p = popover.getBoundingClientRect();
      const [tStart, tEnd, screen] = vertical
        ? [t.top, t.bottom, window.innerHeight]
        : [t.left, t.right, window.innerWidth];
      const [pStart, pEnd] = vertical ? [p.top, p.bottom] : [p.left, p.right];
      const [aMid] = vertical ? [a.top + a.height / 2] : [a.left + a.width / 2];
      // Where the tip should be: the element's centre, kept inside the popover's edge.
      const wanted = Math.min(
        Math.max((Math.max(tStart, 0) + Math.min(tEnd, screen)) / 2, pStart + 20),
        pEnd - 20,
      );
      return Math.abs(aMid - wanted);
    });
  }
}
