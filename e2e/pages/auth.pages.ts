import { expect, Locator, Page } from '@playwright/test';

import { TestUser } from '../fixtures/api';

/**
 * Waits until Angular has hydrated the server-rendered page; it removes the
 * `ngh` attribute from each component as it takes it over. Text typed into the
 * SSR markup before that is overwritten with the empty form model, and the app
 * only bootstraps after its initializers (e.g. the `/auth/refresh` call) finish.
 */
export async function waitForHydration(page: Page): Promise<void> {
  await page.waitForFunction(() => !document.querySelector('[ngh]'));
}

/** The overlay shown right after signing in. It is `aria-hidden`, hence the test id. */
export function loginAnimation(page: Page): Locator {
  return page.getByTestId('login-animation');
}

export class LoginPage {
  readonly heading: Locator;
  readonly error: Locator;

  constructor(readonly page: Page) {
    this.heading = page.getByRole('heading', { name: 'Login' });
    // The inline form message; the same text also appears in a toast outside <main>.
    this.error = page.getByRole('main').getByRole('alert');
  }

  async goto(): Promise<void> {
    await this.page.goto('/login');
  }

  async login({ email, password }: TestUser): Promise<void> {
    await waitForHydration(this.page);
    await this.page.getByLabel('E-mail').fill(email);
    await this.page.getByLabel('Password', { exact: true }).fill(password);
    await this.page.getByRole('button', { name: 'Login', exact: true }).click();
  }

  /** The "Continue with GitHub" button; it appears once the server reports the provider. */
  continueWithGitHub(): Locator {
    return this.page.getByRole('button', { name: 'Continue with GitHub' });
  }

  async clickContinueWithGitHub(): Promise<void> {
    await expect(this.continueWithGitHub()).toBeVisible();
    await waitForHydration(this.page);
    await this.continueWithGitHub().click();
  }
}

export class RegisterPage {
  constructor(readonly page: Page) {}

  async goto(): Promise<void> {
    await this.page.goto('/register');
  }

  async register({ email, password }: TestUser): Promise<void> {
    await waitForHydration(this.page);
    await this.page.getByLabel('E-mail').fill(email);
    await this.page.getByLabel('Password', { exact: true }).fill(password);
    await this.page.getByLabel('Confirm password').fill(password);
    await this.page.getByRole('button', { name: 'Register', exact: true }).click();
  }
}

/** Guest part of the top bar: the language switch and the login/register buttons. */
export class GuestNav {
  readonly login: Locator;
  readonly register: Locator;
  readonly language: Locator;
  readonly search: Locator;

  constructor(readonly page: Page) {
    this.login = page.getByRole('button', { name: 'Login', exact: true });
    this.register = page.getByRole('button', { name: 'Register', exact: true });
    this.language = page.getByRole('combobox', { name: 'English' });
    this.search = page.getByRole('button', { name: 'Search' });
  }

  /** Picks a language by its name in the switch, e.g. `Polski`. */
  async switchLanguage(name: string): Promise<void> {
    await this.language.click();
    await this.page.getByRole('option', { name }).click();
  }
}

export class UserMenu {
  readonly installApp: Locator;
  /** In the settings dialog; shown only in the installed app with the App Badging API. */
  readonly appBadge: Locator;
  /** In the settings dialog. */
  readonly mascot: Locator;
  /** In the settings dialog; offered from 1 December to 6 January only. */
  readonly christmas: Locator;

  constructor(readonly page: Page) {
    this.installApp = page.getByRole('button', { name: 'Install app' });
    this.appBadge = page.getByRole('switch', { name: 'App icon badge' });
    this.mascot = page.getByRole('switch', { name: 'Mascot', exact: true });
    this.christmas = page.getByRole('switch', { name: 'Christmas' });
  }

  async open(email: string): Promise<void> {
    await this.page.getByRole('button', { name: email }).click();
  }

  /** The settings dialog (opened from the menu's "Settings" item). */
  settingsDialog(): Locator {
    return this.page.getByRole('dialog', { name: 'Settings' });
  }

  async openSettings(email: string): Promise<void> {
    await this.open(email);
    await this.page.getByRole('button', { name: 'Settings' }).click();
    await expect(this.settingsDialog()).toBeVisible();
  }

  async closeSettings(): Promise<void> {
    await this.settingsDialog().getByRole('button', { name: 'Close' }).click();
    await expect(this.settingsDialog()).toBeHidden();
  }

  /** The "Connected accounts" section of the settings dialog. */
  connectedAccounts(): ConnectedAccounts {
    return new ConnectedAccounts(this.settingsDialog());
  }

  /** The "API tokens" section of the settings dialog. */
  apiTokens(): ApiTokens {
    return new ApiTokens(this.page, this.settingsDialog());
  }

  async logout(email: string): Promise<void> {
    await this.open(email);
    await this.page.getByRole('button', { name: 'Logout' }).click();
  }

  async deleteAccount({ email, password }: TestUser): Promise<void> {
    await this.open(email);
    await this.page.getByRole('button', { name: 'Delete account' }).click();
    const dialog = this.page.getByRole('dialog', { name: 'Delete account' });
    await dialog.getByLabel('Confirm with your password').fill(password);
    await dialog.getByRole('button', { name: 'Delete permanently' }).click();
  }
}

/** The "Connected accounts" section of the settings dialog (GitHub only in the e2e stack). */
export class ConnectedAccounts {
  readonly section: Locator;
  readonly connectGitHub: Locator;
  readonly disconnectGitHub: Locator;
  readonly setPasswordByEmail: Locator;

  constructor(dialog: Locator) {
    this.section = dialog.getByRole('region', { name: 'Connected accounts' });
    this.connectGitHub = this.section.getByRole('button', { name: 'Connect GitHub' });
    this.disconnectGitHub = this.section.getByRole('button', { name: 'Disconnect GitHub' });
    this.setPasswordByEmail = this.section.getByRole('button', { name: 'Set by email' });
  }

  /** A row of the section by its label (`GitHub`, `Password`). */
  row(name: string): Locator {
    return this.section.locator('.setting-row').filter({ hasText: name });
  }
}

/** The "API tokens" section of the settings dialog and its create dialog. */
export class ApiTokens {
  readonly section: Locator;
  readonly newToken: Locator;

  constructor(
    readonly page: Page,
    dialog: Locator,
  ) {
    this.section = dialog.getByRole('region', { name: 'API tokens' });
    this.newToken = this.section.getByRole('button', { name: 'New token' });
  }

  /** A token's row by its name. */
  row(name: string): Locator {
    return this.section.locator('.setting-row').filter({ hasText: name });
  }

  /** Creates a token through the dialog and returns its value, shown once. */
  async create(name: string, access?: 'Read tasks'): Promise<string> {
    await this.newToken.click();
    const dialog = this.page.getByRole('dialog', { name: 'New API token' });
    await dialog.getByLabel('Name').fill(name);
    if (access) {
      await dialog.locator('#api-token-access').click();
      await this.page.getByRole('option', { name: access }).click();
    }
    await dialog.getByRole('button', { name: 'Create token' }).click();

    const created = this.page.getByRole('dialog', { name: 'Token created' });
    const value = await created.getByLabel('Your token').inputValue();
    await created.getByRole('button', { name: 'Done' }).click();
    await expect(created).toBeHidden();
    return value;
  }

  async revoke(name: string): Promise<void> {
    await this.section.getByRole('button', { name: `Revoke the token “${name}”` }).click();
    await this.page.getByRole('alertdialog').getByRole('button', { name: 'Revoke' }).click();
  }
}
