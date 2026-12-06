import { expect, type Locator, type Page } from "@playwright/test";

/** The "What's new" banner above the page and the history dialog. */
export class WhatsNew {
  static readonly STORAGE_KEY = "changelog_seen_version";

  readonly banner: Locator;
  readonly dialog: Locator;

  constructor(readonly page: Page) {
    this.banner = page.getByRole("complementary", { name: "App update" });
    this.dialog = page.getByRole("dialog", { name: "What's new" });
  }

  /** The version this browser has acknowledged (`null` until the app has stored one). */
  seenVersion(): Promise<string | null> {
    return this.page.evaluate(
      (key) => localStorage.getItem(key),
      WhatsNew.STORAGE_KEY,
    );
  }

  /** Pretends the browser last saw `version`, then reloads so the app reads it. */
  async seeAs(version: string): Promise<void> {
    await this.page.evaluate(
      ([key, value]) => localStorage.setItem(key, value),
      [WhatsNew.STORAGE_KEY, version],
    );
    await this.page.reload();
  }

  async closeDialog(): Promise<void> {
    await this.dialog.getByRole("button", { name: "Close" }).click();
    await expect(this.dialog).toBeHidden();
  }
}
