import { APIRequestContext } from '@playwright/test';

import { urls } from '../fixtures/env';
import { expect, test } from '../fixtures/test';
import { UserMenu } from '../pages/auth.pages';
import { TodosPage } from '../pages/todos.page';

function todosWithToken(request: APIRequestContext, token: string) {
  return request.get(`${urls.api}/todos`, {
    headers: { Authorization: `Bearer ${token}` },
  });
}

test('a token created in the settings adds tasks until it is revoked', async ({
  page,
  loggedIn,
}) => {
  await new TodosPage(page).goto();
  const menu = new UserMenu(page);
  await menu.openSettings(loggedIn.email);
  const tokens = menu.apiTokens();

  const token = await tokens.create('Claude Desktop');
  expect(token).toMatch(/^tda_/);
  await expect(tokens.row('Claude Desktop')).toContainText('Read and change tasks');
  await expect(tokens.row('Claude Desktop')).toContainText('never used');

  const created = await page.request.post(`${urls.api}/todos`, {
    headers: { Authorization: `Bearer ${token}` },
    data: { title: 'Added by Claude' },
  });
  expect(created.status(), await created.text()).toBe(201);
  await menu.closeSettings();
  await page.reload();
  await expect(page.getByText('Added by Claude')).toBeVisible();

  await menu.openSettings(loggedIn.email);
  await expect(tokens.row('Claude Desktop')).toContainText('last used');
  await tokens.revoke('Claude Desktop');
  await expect(tokens.row('Claude Desktop')).toHaveCount(0);
  expect((await todosWithToken(page.request, token)).status()).toBe(401);
});

test('a read-only token cannot add tasks', async ({ page, loggedIn }) => {
  await new TodosPage(page).goto();
  const menu = new UserMenu(page);
  await menu.openSettings(loggedIn.email);

  const token = await menu.apiTokens().create('Report script', 'Read tasks');

  expect((await todosWithToken(page.request, token)).status()).toBe(200);
  const created = await page.request.post(`${urls.api}/todos`, {
    headers: { Authorization: `Bearer ${token}` },
    data: { title: 'Not allowed' },
  });
  expect(created.status()).toBe(403);
});
