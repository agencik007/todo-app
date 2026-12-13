import { Page } from '@playwright/test';

import { newUser, TestUser } from '../fixtures/api';
import { waitForEmailLink } from '../fixtures/mailhog';
import { expect, test } from '../fixtures/test';
import { loginAnimation, LoginPage, UserMenu, waitForHydration } from '../pages/auth.pages';
import { FakeProviderPage } from '../pages/fake-provider.page';
import { TodosPage } from '../pages/todos.page';
import { TourPage } from '../pages/tour.page';
import { WelcomePage } from '../pages/welcome.page';

const RESET_PASSWORD_PATH = /\/reset-password\/[\w-]+/;
const DELETE_ACCOUNT_PATH = /\/delete-account\/[\w-]+/;

/** Clicks "Continue with GitHub" on the login page and approves as `email` at the fake provider. */
async function continueWithGitHub(page: Page, email: string): Promise<void> {
  const login = new LoginPage(page);
  await login.goto();
  await login.clickContinueWithGitHub();
  await new FakeProviderPage(page).approve(email);
}

/** Signs a brand-new person up with GitHub and gets past the starter category picker. */
async function signUpWithGitHub(page: Page, email: string): Promise<void> {
  await continueWithGitHub(page, email);
  await expect(page).toHaveURL(/\/welcome/);
  await new WelcomePage(page).skip.click();
  await expect(page).toHaveURL(/\/todos/);
  await expect(new TodosPage(page).greeting()).toBeVisible();
  await new TourPage(page).skipWhenItStarts();
}

test('a new person continues with GitHub, skips the welcome screen and is signed in', async ({
  page,
}) => {
  const { email } = newUser();

  await continueWithGitHub(page, email);

  await expect(page).toHaveURL(/\/welcome/);
  const welcome = new WelcomePage(page);
  await expect(welcome.heading).toBeVisible();
  await welcome.skip.click();
  await expect(page).toHaveURL(/\/todos/);
  await expect(new TodosPage(page).greeting()).toBeVisible();
  await expect(page.getByRole('button', { name: email })).toBeVisible();
});

test('signing in with GitHub plays the sign-in animation, a reload does not', async ({ page }) => {
  await continueWithGitHub(page, newUser().email);

  await expect(loginAnimation(page)).toBeVisible();
  await expect(loginAnimation(page)).toHaveCount(0);
  // Used up: this is what keeps a later load from playing it again. The count after
  // the reload alone could pass before the lazily loaded overlay had a chance to show.
  expect(await page.evaluate(() => sessionStorage.getItem('oauth_sign_in'))).toBeNull();

  await page.reload();
  await waitForHydration(page);
  await expect(new WelcomePage(page).heading).toBeVisible();
  await expect(loginAnimation(page)).toHaveCount(0);
});

test('cancelling at the provider returns to the sign-in page with a message', async ({
  page,
}) => {
  const login = new LoginPage(page);
  await login.goto();
  await login.clickContinueWithGitHub();
  await new FakeProviderPage(page).refuse();

  await expect(page).toHaveURL(/\/login/);
  await expect(login.error).toContainText('Sign-in was cancelled.');
});

test('GitHub does not sign in to an existing password account with the same email', async ({
  page,
  user,
}) => {
  await continueWithGitHub(page, user.email);

  await expect(page).toHaveURL(/\/login/);
  await expect(new LoginPage(page).error).toContainText(
    'An account with this email already exists.',
  );
});

test('a password user connects GitHub in Settings and then signs in with it', async ({
  page,
  loggedIn,
}) => {
  const todos = new TodosPage(page);
  const menu = new UserMenu(page);
  const title = `Written before connecting ${Date.now()}`;

  await todos.goto();
  await expect(todos.greeting()).toBeVisible();
  await todos.add(title);

  await menu.openSettings(loggedIn.email);
  const accounts = menu.connectedAccounts();
  await expect(accounts.section).toBeVisible();
  await expect(accounts.row('GitHub')).toContainText('Not connected');
  await accounts.connectGitHub.click();
  await new FakeProviderPage(page).approve(loggedIn.email);

  // Back in the app, Settings opens on the section with the new connection.
  await expect(page).toHaveURL(/\/todos/);
  await expect(menu.settingsDialog()).toBeVisible();
  await expect(accounts.row('GitHub')).toContainText(loggedIn.email);
  await expect(accounts.disconnectGitHub).toBeVisible();
  await menu.closeSettings();

  await menu.logout(loggedIn.email);
  await expect(page).toHaveURL(/\/login/);

  await continueWithGitHub(page, loggedIn.email);
  await expect(page).toHaveURL(/\/todos/);
  await expect(todos.row(title)).toBeVisible();
});

test('a GitHub-only user sets a password by email, which disconnects GitHub', async ({
  page,
  request,
}) => {
  const user: TestUser = newUser();
  const menu = new UserMenu(page);
  await signUpWithGitHub(page, user.email);

  await menu.openSettings(user.email);
  const accounts = menu.connectedAccounts();
  await expect(accounts.row('GitHub')).toContainText(user.email);
  await expect(accounts.row('Password')).toContainText('Not set');
  await accounts.setPasswordByEmail.click();

  // The address was never proven (GitHub is not its mailbox), so setting a
  // password drops the connection.
  const link = await waitForEmailLink(request, user.email, RESET_PASSWORD_PATH);
  await page.goto(link);
  await page.getByLabel('New password', { exact: true }).fill(user.password);
  await page.getByLabel('Confirm new password').fill(user.password);
  await page.getByRole('button', { name: 'Save new password' }).click();
  await expect(page.getByText('Password changed!')).toBeVisible();
  await expect(page.getByText('Disconnected from your account: GitHub.')).toBeVisible();

  await page.getByRole('button', { name: 'Login now' }).click();
  const login = new LoginPage(page);
  await expect(login.heading).toBeVisible();
  await login.login(user);
  await expect(page).toHaveURL(/\/todos/);
  await expect(new TodosPage(page).greeting()).toBeVisible();

  await menu.openSettings(user.email);
  await expect(accounts.row('GitHub')).toContainText('Not connected');
  await expect(accounts.row('Password')).toContainText('Set');
  await expect(accounts.row('Password')).not.toContainText('Not set');
});

test('a GitHub-only user deletes the account by an emailed link and cannot get it back', async ({
  page,
  request,
}) => {
  const { email } = newUser();
  const todos = new TodosPage(page);
  const menu = new UserMenu(page);
  const title = `Gone with the account ${Date.now()}`;

  await signUpWithGitHub(page, email);
  await todos.add(title);
  await expect(todos.row(title)).toBeVisible();

  // No password to confirm with: the dialog sends a link instead.
  await menu.open(email);
  await page.getByRole('button', { name: 'Delete account' }).click();
  const dialog = page.getByRole('dialog', { name: 'Delete account' });
  await dialog.getByRole('button', { name: 'Send link' }).click();
  await expect(dialog.getByRole('status')).toContainText('Check your email');

  const link = await waitForEmailLink(request, email, DELETE_ACCOUNT_PATH);
  await page.goto(link);
  await page.getByRole('button', { name: 'Delete permanently' }).click();
  await expect(page.getByRole('heading', { name: 'Account deleted' })).toBeVisible();

  // The same GitHub identity now makes a new, empty account.
  await continueWithGitHub(page, email);
  await expect(page).toHaveURL(/\/welcome/);
  await new WelcomePage(page).skip.click();
  await expect(page).toHaveURL(/\/todos/);
  await expect(todos.greeting()).toBeVisible();
  await expect(todos.row(title)).toHaveCount(0);
});
