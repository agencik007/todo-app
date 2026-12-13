import { Locator, Page } from '@playwright/test';

/** The sidebar's categories and what each row offers (English account). */
export class CategoryList {
  readonly menu: Locator;

  constructor(readonly page: Page) {
    this.menu = page.getByRole('menu', { name: 'Task categories' });
  }

  row(name: string): Locator {
    return this.menu.locator('.category-item').filter({ hasText: name });
  }

  checkbox(name: string): Locator {
    return this.row(name).getByRole('checkbox');
  }

  /** The drag handle; it shows on hover and takes the arrow keys. */
  handle(name: string): Locator {
    return this.menu.getByRole('button', { name: new RegExp(`^Drag to move ${name} `) });
  }

  async addTask(name: string): Promise<void> {
    await this.row(name).hover();
    await this.menu.getByRole('button', { name: `New task in ${name}`, exact: true }).click();
  }

  /** Drags with the mouse in steps: the CDK ignores a single jump. */
  async drag(name: string, onto: string): Promise<void> {
    await this.row(name).hover();
    const from = await this.handle(name).boundingBox();
    const to = await this.row(onto).boundingBox();
    if (!from || !to) throw new Error('A category row has no box');
    await this.page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
    await this.page.mouse.down();
    await this.page.mouse.move(from.x + from.width / 2, to.y + to.height - 2, { steps: 20 });
    await this.page.mouse.up();
  }
}
