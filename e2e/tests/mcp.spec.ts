import { createApiTokenViaApi, createVerifiedUser, loginViaApi, todosViaApi } from '../fixtures/api';
import { callMcpTool, mcpRequest } from '../fixtures/mcp';
import { expect, test } from '../fixtures/test';
import { TodosPage } from '../pages/todos.page';

test("tasks added through the remote MCP server land in each token owner's list", async ({
  page,
  loggedIn,
  request,
}) => {
  const other = await createVerifiedUser(request);
  const ownToken = await createApiTokenViaApi(request, loggedIn);
  const otherToken = await createApiTokenViaApi(request, other);

  const own = await callMcpTool(request, ownToken, 'add_todo', { title: 'Added by Claude Code' });
  const others = await callMcpTool(request, otherToken, 'add_todo', { title: 'Not mine' });

  expect(own.isError).toBe(false);
  expect(own.structuredContent.title).toBe('Added by Claude Code');
  expect(others.isError).toBe(false);
  await new TodosPage(page).goto();
  await expect(page.getByText('Added by Claude Code')).toBeVisible();
  await expect(page.getByText('Not mine')).toHaveCount(0);
  expect((await todosViaApi(request, other)).map((todo) => todo.title)).toEqual(['Not mine']);
});

test('the remote MCP server answers 401 without an API token', async ({ request, user }) => {
  const sessionToken = await loginViaApi(request, user);

  for (const token of [null, sessionToken]) {
    const response = await mcpRequest(request, token, 'tools/list');
    expect(response.status()).toBe(401);
  }
});
