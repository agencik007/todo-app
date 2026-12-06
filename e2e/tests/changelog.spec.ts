import { expect, test } from "../fixtures/test";
import { UserMenu } from "../pages/auth.pages";
import { TodosPage } from "../pages/todos.page";
import { WhatsNew } from "../pages/whats-new.page";

test.beforeEach(async ({ page, loggedIn }) => {
  void loggedIn;
  const todos = new TodosPage(page);
  await todos.goto();
  await expect(todos.greeting()).toBeVisible();
});

test("a first visit starts from the running version without a banner", async ({
  page,
}) => {
  const whatsNew = new WhatsNew(page);

  await expect.poll(() => whatsNew.seenVersion()).toMatch(/^\d+\.\d+\.\d+$/);
  await expect(whatsNew.banner).toBeHidden();
});

test("an update shows the banner once and closing it is remembered", async ({
  page,
}) => {
  const whatsNew = new WhatsNew(page);
  await whatsNew.seeAs("0.9.0");
  const todos = new TodosPage(page);
  await expect(todos.greeting()).toBeVisible();

  await expect(whatsNew.banner).toBeVisible();
  await expect(whatsNew.banner).toContainText("What's new in Todo");
  await expect(whatsNew.banner.getByRole("listitem")).not.toHaveCount(0);

  await whatsNew.banner.getByRole("button", { name: "Close" }).click();
  await expect(whatsNew.banner).toBeHidden();
  await expect.poll(() => whatsNew.seenVersion()).not.toBe("0.9.0");

  await page.reload();
  await expect(todos.greeting()).toBeVisible();
  await expect(whatsNew.banner).toBeHidden();
});

test('"See changes" opens the history and acknowledges the version', async ({
  page,
}) => {
  const whatsNew = new WhatsNew(page);
  await whatsNew.seeAs("0.9.0");

  await whatsNew.banner.getByRole("button", { name: "See changes" }).click();

  await expect(whatsNew.dialog).toBeVisible();
  // Every release newer than the acknowledged one has its own badge
  await expect(
    whatsNew.dialog.getByText("New", { exact: true }).first(),
  ).toBeVisible();
  await expect(
    whatsNew.dialog.getByRole("heading", { name: "Earlier" }),
  ).toBeVisible();
  await expect(whatsNew.banner).toBeHidden();
  await whatsNew.closeDialog();
});

test("a version newer than the running one does not bring the banner back", async ({
  page,
}) => {
  const whatsNew = new WhatsNew(page);
  await whatsNew.seeAs("99.0.0");
  await expect(new TodosPage(page).greeting()).toBeVisible();

  await expect(whatsNew.banner).toBeHidden();
  expect(await whatsNew.seenVersion()).toBe("99.0.0");
});

test("the history is available from the settings", async ({
  page,
  loggedIn,
}) => {
  const whatsNew = new WhatsNew(page);
  const menu = new UserMenu(page);

  await menu.openSettings(loggedIn.email);
  await menu
    .settingsDialog()
    .getByRole("button", { name: "What's new" })
    .click();

  await expect(whatsNew.dialog).toBeVisible();
  await expect(menu.settingsDialog()).toBeHidden();
});
