import { APIRequestContext, expect } from '@playwright/test';

import { urls } from './env';
import { waitForEmailLink } from './mailhog';

export interface TestUser {
  email: string;
  password: string;
  /** Interface language at sign-up; the app switches to it after login. Defaults to `en`. */
  language?: 'en' | 'pl';
}

export const VERIFY_EMAIL_PATH = /\/verify-email\/[\w-]+/;

/** A unique, valid user per call - tests never share accounts, so they can run in parallel. */
export function newUser(language?: TestUser['language']): TestUser {
  const id = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;
  return { email: `e2e-${id}@example.com`, password: `E2e-Pass-${id}!`, language };
}

export async function registerUser(request: APIRequestContext, user: TestUser): Promise<void> {
  const response = await request.post(`${urls.api}/auth/register`, { data: user });
  expect(response.status(), await response.text()).toBe(201);
}

/**
 * Registers `user` and verifies the email through the link MailHog captured.
 * The first-login onboarding is completed with no starter categories unless
 * `onboarded` is false; the app then sends the user to `/welcome`. The guided
 * tour is marked as done unless `toured` is false, so its overlay never
 * covers the page the test is about.
 */
export async function createVerifiedUser(
  request: APIRequestContext,
  user: TestUser = newUser(),
  { onboarded = true, toured = true }: { onboarded?: boolean; toured?: boolean } = {},
): Promise<TestUser> {
  await registerUser(request, user);
  const verifyPath = await waitForEmailLink(request, user.email, VERIFY_EMAIL_PATH);
  const token = verifyPath.split('/').pop();
  const response = await request.get(`${urls.api}/auth/verify-email/${token}`);
  expect(response.ok(), await response.text()).toBeTruthy();
  if (onboarded || toured) {
    // One login for both, the dev stack limits how many a minute may be.
    const token = await loginViaApi(request, user);
    if (onboarded) {
      await completeOnboardingViaApi(request, user, [], token);
    }
    if (toured) {
      await completeTourViaApi(request, user, token);
    }
  }
  return user;
}

/**
 * Logs in through the API. Pass `page.request` so the HttpOnly refresh cookie
 * lands in the browser context; the app then restores the session on load.
 */
export async function loginViaApi(request: APIRequestContext, user: TestUser): Promise<string> {
  const response = await request.post(`${urls.api}/auth/login`, {
    data: { email: user.email, password: user.password },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
  return (await response.json()).accessToken;
}

/** Finishes the first-login onboarding, creating the catalogue categories with these keys. */
export async function completeOnboardingViaApi(
  request: APIRequestContext,
  user: TestUser,
  categoryKeys: string[] = [],
  knownToken?: string,
): Promise<void> {
  const token = knownToken ?? (await loginViaApi(request, user));
  const response = await request.post(`${urls.api}/users/me/onboarding`, {
    data: { categoryKeys },
    headers: { Authorization: `Bearer ${token}` },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
}

/** Marks the guided tour as finished, so it doesn't start for this user. */
export async function completeTourViaApi(
  request: APIRequestContext,
  user: TestUser,
  knownToken?: string,
): Promise<void> {
  const token = knownToken ?? (await loginViaApi(request, user));
  const response = await request.post(`${urls.api}/users/me/tour`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
}

export interface ApiCategory {
  id: number;
  name: string;
}

/** The user's categories, read through the API. */
export async function categoriesViaApi(request: APIRequestContext, user: TestUser): Promise<ApiCategory[]> {
  const token = await loginViaApi(request, user);
  const response = await request.get(`${urls.api}/categories`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
  return response.json();
}

/** Creates a category through the API; it goes to the bottom of the list. */
export async function createCategoryViaApi(
  request: APIRequestContext,
  user: TestUser,
  name: string,
): Promise<void> {
  const token = await loginViaApi(request, user);
  const response = await request.post(`${urls.api}/categories`, {
    data: { name },
    headers: { Authorization: `Bearer ${token}` },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
}

/** Creates a todo through the API (optionally dated and/or completed) for `user`. */
export async function createTodoViaApi(
  request: APIRequestContext,
  user: TestUser,
  body: {
    title: string;
    dueDate?: string;
    dueTime?: string;
    completed?: boolean;
    completedAt?: string;
  },
): Promise<void> {
  const token = await loginViaApi(request, user);
  const response = await request.post(`${urls.api}/todos`, {
    data: body,
    headers: { Authorization: `Bearer ${token}` },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
}

export interface ApiTodo {
  title: string;
  completed: boolean;
  completedAt: string | null;
}

/** The user's todos, read through the API. */
export async function todosViaApi(request: APIRequestContext, user: TestUser): Promise<ApiTodo[]> {
  const token = await loginViaApi(request, user);
  const response = await request.get(`${urls.api}/todos`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
  return response.json();
}

/** Creates an API token (`tda_...`) for `user` through the API and returns it. */
export async function createApiTokenViaApi(
  request: APIRequestContext,
  user: TestUser,
  scopes: string[] = ['todos:read', 'todos:write'],
): Promise<string> {
  const token = await loginViaApi(request, user);
  const response = await request.post(`${urls.api}/users/me/api-tokens`, {
    data: { name: 'Claude Code', scopes },
    headers: { Authorization: `Bearer ${token}` },
  });
  expect(response.status(), await response.text()).toBe(201);
  return (await response.json()).token;
}
