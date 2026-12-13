import { APIRequestContext } from '@playwright/test';

import { createCategoryViaApi, TestUser } from '../fixtures/api';
import { expect, test } from '../fixtures/test';
import { CategoryList } from '../pages/category-list.page';
import { sidebarCategories, TodoForm, TodosPage } from '../pages/todos.page';

async function seed(request: APIRequestContext, user: TestUser, names: string[]): Promise<void> {
  for (const name of names) {
    await createCategoryViaApi(request, user, name);
  }
}

test.beforeEach(async ({ loggedIn, page, request }) => {
  await seed(request, loggedIn, ['Home', 'Work', 'Garden']);
  await new TodosPage(page).goto();
  await expect(sidebarCategories(page)).toHaveText(['Home', 'Work', 'Garden']);
});

test('dragging a category keeps its new place after a reload', async ({ page }) => {
  const categories = new CategoryList(page);

  await categories.drag('Home', 'Garden');
  await expect(sidebarCategories(page)).toHaveText(['Work', 'Garden', 'Home']);

  await page.reload();
  await expect(sidebarCategories(page)).toHaveText(['Work', 'Garden', 'Home']);
});

test('the arrow keys move a category and keep the focus on it', async ({ page }) => {
  const handle = new CategoryList(page).handle('Garden');

  await handle.focus();
  await page.keyboard.press('ArrowUp');
  await expect(sidebarCategories(page)).toHaveText(['Home', 'Garden', 'Work']);
  await expect(handle).toBeFocused();
  await page.keyboard.press('ArrowUp');
  await expect(sidebarCategories(page)).toHaveText(['Garden', 'Home', 'Work']);

  await page.reload();
  await expect(sidebarCategories(page)).toHaveText(['Garden', 'Home', 'Work']);
});

test('the plus on a category adds a task in it, every time', async ({ page }) => {
  const categories = new CategoryList(page);
  const todos = new TodosPage(page);
  const form = new TodoForm(page);
  const suggestions: string[] = [];
  page.on('request', (request) => {
    if (request.url().endsWith('/todos/suggest-category')) suggestions.push(request.url());
  });

  // Twice in the same category: closing the form clears it in between.
  for (const title of ['Cut the grass', 'Water the tomatoes']) {
    await categories.addTask('Garden');
    await expect(form.category).toHaveText('Garden');
    await form.title.fill(title);
    await form.submit.click();
    await expect(form.dialog).toBeHidden();
    await expect(todos.row(title)).toContainText('Garden');
  }
  // The category was picked, so nothing was asked of the suggestions.
  expect(suggestions).toEqual([]);

  await todos.addButton().click();
  await expect(form.category).not.toContainText('Garden');
});

test('the plus on a category adds it to a filter that would hide the task', async ({ page }) => {
  const categories = new CategoryList(page);
  const todos = new TodosPage(page);
  const form = new TodoForm(page);
  await categories.checkbox('Work').click();

  // Cancelling leaves the filter alone.
  await categories.addTask('Home');
  // Wait for the form first: a hidden dialog passes while it is still opening.
  await expect(form.category).toHaveText('Home');
  await form.dialog.getByRole('button', { name: 'Close' }).click();
  await expect(form.dialog).toBeHidden();
  await expect(categories.checkbox('Home')).not.toBeChecked();

  await categories.addTask('Home');
  await form.title.fill('Fix the tap');
  await form.submit.click();

  await expect(todos.row('Fix the tap')).toBeVisible();
  await expect(categories.checkbox('Home')).toBeChecked();
  await expect(categories.checkbox('Work')).toBeChecked();
});
