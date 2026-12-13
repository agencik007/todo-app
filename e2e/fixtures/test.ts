import { test as base } from '@playwright/test';

import { createVerifiedUser, loginViaApi, newUser, TestUser } from './api';
import { weatherMock } from './weather';

interface Options {
  /** Language of the `user` fixture's account (`test.use({ language: 'pl' })`). */
  language: 'en' | 'pl';
  /** Whether the `user` fixture has finished the first-login onboarding. */
  onboarded: boolean;
  /** Whether the `user` fixture has finished the guided tour (false: it starts on `/todos`). */
  toured: boolean;
}

interface Fixtures {
  /** A fresh, verified user (not logged in). */
  user: TestUser;
  /** `user`, already logged in in this page's browser context. */
  loggedIn: TestUser;
}

export const test = base.extend<Options & Fixtures>({
  language: ['en', { option: true }],
  onboarded: [true, { option: true }],
  toured: [true, { option: true }],
  page: async ({ page }, use) => {
    // The mascot's weather calls third-party APIs; keep tests hermetic.
    await page.route('https://api.open-meteo.com/**', (route) =>
      route.fulfill({ json: weatherMock.forecast }),
    );
    await page.route('https://geocoding-api.open-meteo.com/**', (route) =>
      route.fulfill({ json: weatherMock.cities }),
    );
    await page.route('https://api.bigdatacloud.net/**', (route) =>
      route.fulfill({ json: weatherMock.place }),
    );
    await use(page);
  },
  user: async ({ request, language, onboarded, toured }, use) => {
    await use(await createVerifiedUser(request, newUser(language), { onboarded, toured }));
  },
  loggedIn: async ({ page, user }, use) => {
    await loginViaApi(page.request, user);
    await use(user);
  },
});

export { expect } from '@playwright/test';
