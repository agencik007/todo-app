import { expect, Locator, Page } from '@playwright/test';

/** The authorize page of the fake GitHub (`e2e/fake-oauth/server.py`). */
export class FakeProviderPage {
  readonly heading: Locator;
  readonly email: Locator;
  readonly authorize: Locator;
  readonly cancel: Locator;

  constructor(readonly page: Page) {
    this.heading = page.getByRole('heading', { name: 'Fake GitHub' });
    this.email = page.getByLabel('Email');
    this.authorize = page.getByRole('button', { name: 'Authorize' });
    this.cancel = page.getByRole('button', { name: 'Cancel' });
  }

  /** Waits until the browser has arrived at the provider. */
  async expectOpen(): Promise<void> {
    await expect(this.heading).toBeVisible();
  }

  /** Signs in as the person with this email address. */
  async approve(email: string): Promise<void> {
    await this.expectOpen();
    await this.email.fill(email);
    await this.authorize.click();
  }

  /** Refuses the app access. */
  async refuse(): Promise<void> {
    await this.expectOpen();
    await this.cancel.click();
  }
}
