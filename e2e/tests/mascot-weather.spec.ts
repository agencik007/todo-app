import { Locator, Page } from '@playwright/test';

import { forecastWith, weatherMock } from '../fixtures/weather';
import { expect, test } from '../fixtures/test';
import { MascotWeatherPage } from '../pages/mascot-weather.page';
import { TodosPage } from '../pages/todos.page';
import { UserMenu } from '../pages/auth.pages';

const KRAKOW = { latitude: 50.06, longitude: 19.94 };
const REPORT = 'Right now: 20°C (feels like 19°C), clear sky.';
const TIP_UV = 'Strong sun today – use sunscreen.';

/**
 * Winds the fake clock on, a second at a time, until the bubble opens. The
 * first report comes 8 s after the list opens, but the forecast may still be
 * on its way then (the app tries again 2 s later), and the clock can't know.
 */
async function waitForBubble(page: Page, bubble: Locator): Promise<void> {
  await expect(async () => {
    await page.clock.fastForward(1_000);
    await expect(bubble).toBeVisible({ timeout: 300 });
  }).toPass({ timeout: 20_000 });
}

test.describe('with location access', () => {
  test.use({ geolocation: KRAKOW, permissions: ['geolocation'] });

  test('in rain the mascot holds an umbrella under a cloud, until the switch is turned off', async ({
    page,
    loggedIn,
  }) => {
    await page.route('https://api.open-meteo.com/**', (route) =>
      route.fulfill({ json: forecastWith(63) }),
    );
    const todos = new TodosPage(page);
    const weather = new MascotWeatherPage(page);
    const menu = new UserMenu(page);
    await todos.goto();

    await expect(todos.mascot()).toHaveAttribute('data-weather', 'rain');
    await expect(weather.umbrella(todos.mascot()).locator('.canopy')).toBeVisible();
    await expect(weather.umbrella(todos.mascot())).toHaveCSS('opacity', '1');
    await expect(todos.mascot().locator('.cloud')).toHaveCSS('opacity', '1');

    await menu.openSettings(loggedIn.email);
    await weather.toggle.click();
    await menu.closeSettings();
    await expect(todos.mascot()).not.toHaveAttribute('data-weather', /.+/);
    await expect(weather.umbrella(todos.mascot())).toHaveCSS('opacity', '0');

    // Kept after a reload
    await page.reload();
    await expect(todos.addButton()).toBeVisible();
    await expect(todos.mascot()).not.toHaveAttribute('data-weather', /.+/);
  });

  test('both pupils stay in view when looking up in snow at larger scales', async ({
    page, loggedIn,
  }) => {
    const todos = new TodosPage(page);
    await page.clock.setFixedTime(new Date('2026-12-12T12:00:00Z'));
    await page.addInitScript(() => {
      localStorage.setItem('christmas_enabled', 'true');
      localStorage.setItem('mascot_welcome', new Date().toDateString());
    });
    await page.route('https://api.open-meteo.com/**', (route) =>
      route.fulfill({ json: forecastWith(73) }),
    );
    await todos.goto();
    await expect(todos.mascot()).toHaveAttribute('data-weather', 'snow');
    await expect(todos.santaHat()).toBeVisible();
    for (const scale of [1, 2]) {
      await todos.addButton().evaluate((el, factor) => {
        el.style.transformOrigin = 'bottom right';
        el.style.transform = 'scale(' + factor + ')';
        el.style.transition = 'none';
      }, scale);
      const box = (await todos.addButton().boundingBox())!;
      // Cross the vertical axis of both eyes just above the hat, then stop.
      const center = box.x + box.width / 2;
      for (const distance of [0.1, 0.45, 0.8]) {
        const y = box.y - box.height * distance;
        await page.mouse.move(center - box.width / 2, y);
        await page.mouse.move(center + box.width / 2, y, { steps: 6 });
        await page.mouse.move(center, y, { steps: 4 });
        await expect.poll(async () => {
          const eyes = await todos.pupilOffsets();
          return eyes.length === 2 && eyes.every((eye) =>
            eye.visible && Math.abs(eye.x) < 0.04 && eye.y < -0.02 && eye.y > -0.09,
          );
        }).toBe(true);
      }
      await page.mouse.move(center, 1);
      await expect.poll(async () => {
        const offsets = await todos.pupilOffsets();
        return offsets.length === 2 && offsets.every(({ y }) => y < -0.09 && y > -0.19);
      }).toBe(true);
      await page.mouse.move(1, box.y + box.height / 2);
      await expect.poll(async () => {
        const offsets = await todos.pupilOffsets();
        return offsets.length === 2 && offsets.every(({ x }) => x < -0.12 && x > -0.22);
      }).toBe(true);
    }
  });

  test('snow and storm have their own scenes, and cloudy weather has none', async ({
    page,
    loggedIn,
  }) => {
    const todos = new TodosPage(page);
    let code = 73;
    await page.route('https://api.open-meteo.com/**', (route) =>
      route.fulfill({ json: forecastWith(code) }),
    );
    await todos.goto();
    await expect(todos.mascot()).toHaveAttribute('data-weather', 'snow');

    code = 95;
    await page.reload();
    await expect(todos.mascot()).toHaveAttribute('data-weather', 'storm');

    code = 3;
    await page.reload();
    await expect(todos.addButton()).toBeVisible();
    await expect(todos.mascot()).not.toHaveAttribute('data-weather', /.+/);
  });

  test('every 5 minutes the mascot says the weather, and in the sun it puts on shades', async ({
    page,
    loggedIn,
  }) => {
    const todos = new TodosPage(page);
    const weather = new MascotWeatherPage(page);
    await page.clock.install();
    await todos.goto();
    await expect(todos.mascot()).toHaveAttribute('data-state', 'idle');
    await expect(weather.bubble()).toBeHidden();

    // The first report comes soon after the list opens
    await waitForBubble(page, weather.bubble());
    await expect(weather.bubble()).toContainText(REPORT);
    await expect(weather.bubble()).toContainText(TIP_UV);
    await expect(weather.announcement()).toHaveText(`${REPORT} ${TIP_UV}`);
    await expect(todos.mascot()).toHaveAttribute('data-state', 'sun');

    // The bubble goes by itself, and the scene ends (4 s)
    await page.clock.fastForward(7_000);
    await expect(weather.bubble()).toBeHidden();
    await expect(weather.announcement()).toHaveText('');
    await expect(todos.mascot()).toHaveAttribute('data-state', 'idle');

    // The next one is five minutes after the first
    await page.clock.fastForward(4 * 60_000 + 30_000);
    await expect(weather.bubble()).toBeHidden();
    await waitForBubble(page, weather.bubble());
    await expect(weather.bubble()).toContainText(REPORT);
  });

  test('a hot, sunny day makes the mascot sweat', async ({ page, loggedIn }) => {
    await page.route('https://api.open-meteo.com/**', (route) =>
      route.fulfill({ json: forecastWith(0, { feelsLike: 29 }) }),
    );
    const todos = new TodosPage(page);
    await page.clock.install();
    await todos.goto();
    await expect(todos.mascot()).toHaveAttribute('data-state', 'idle');
    await waitForBubble(page, new MascotWeatherPage(page).bubble());
    await expect(todos.mascot()).toHaveAttribute('data-state', 'sun');
    await expect(todos.mascot()).toHaveClass(/is-sweating/);
  });

  test('with the switch off there is no bubble and no forecast request, and turning it on loads one', async ({
    page,
    loggedIn,
  }) => {
    const todos = new TodosPage(page);
    const weather = new MascotWeatherPage(page);
    const menu = new UserMenu(page);
    await page.addInitScript(() => localStorage.setItem('weather_effects_enabled', 'false'));
    let forecastRequests = 0;
    await page.route('https://api.open-meteo.com/**', (route) => {
      forecastRequests++;
      return route.fulfill({ json: weatherMock.forecast });
    });
    await todos.goto();
    await expect(todos.addButton()).toBeVisible();
    // Past the first report (8 s) with a real clock: nothing is said or asked
    await page.waitForTimeout(9_000);
    await expect(weather.bubble()).toBeHidden();
    expect(forecastRequests).toBe(0);

    // Turning it on asks for the forecast right away
    await menu.openSettings(loggedIn.email);
    await weather.toggle.click();
    await menu.closeSettings();
    await expect.poll(() => forecastRequests).toBeGreaterThan(0);
    // ...and the first bubble follows 8 s after the switch, not 5 minutes
    await expect(weather.bubble()).toContainText(REPORT, { timeout: 15_000 });
  });

  test('without the character the bubble still speaks, and there are no props', async ({
    page,
    loggedIn,
  }) => {
    await page.route('https://api.open-meteo.com/**', (route) =>
      route.fulfill({ json: forecastWith(63) }),
    );
    await page.addInitScript(() => localStorage.setItem('mascot_enabled', 'false'));
    const todos = new TodosPage(page);
    const weather = new MascotWeatherPage(page);
    await page.clock.install();
    await todos.goto();
    await expect(todos.addButton()).toBeVisible();

    await waitForBubble(page, weather.bubble());
    await expect(weather.bubble()).toContainText('rain');
    await expect(weather.bubble()).toContainText('Take an umbrella.');
    // The forecast has come, yet the plain button has no weather scene
    await expect(todos.mascot()).not.toHaveAttribute('data-weather', /.+/);
    await expect(weather.umbrella(todos.mascot())).toHaveCount(0);
  });

  test('with reduced motion the bubble speaks but the sun scene is skipped', async ({
    page,
    loggedIn,
  }) => {
    await page.emulateMedia({ reducedMotion: 'reduce' });
    const todos = new TodosPage(page);
    const weather = new MascotWeatherPage(page);
    await page.clock.install();
    await todos.goto();
    await waitForBubble(page, weather.bubble());
    await expect(weather.bubble()).toContainText(REPORT);
    await expect(todos.mascot()).toHaveAttribute('data-state', 'idle');
  });

  test('the bubble keeps quiet while the task form is open', async ({ page, loggedIn }) => {
    const todos = new TodosPage(page);
    const weather = new MascotWeatherPage(page);
    const forecast = page.waitForResponse('https://api.open-meteo.com/**');
    await page.clock.install();
    await todos.goto();
    await (await forecast).finished();
    await todos.addButton().click();
    await expect(todos.dialog).toBeVisible();
    await page.clock.fastForward(8_000);
    await expect(weather.bubble()).toBeHidden();
    await expect(weather.announcement()).toHaveText('');
  });
});

test.describe('without location access', () => {
  test.beforeEach(async ({ page }) => {
    // Playwright can only grant permissions; without a grant the request
    // waits for an answer forever. Answer the way a denied prompt does.
    await page.addInitScript(() => {
      navigator.geolocation.getCurrentPosition = (_success, error) =>
        error?.({
          code: 1,
          message: 'User denied Geolocation',
        } as GeolocationPositionError);
    });
  });

  test('the mascot asks for a city once, and the chosen city is remembered', async ({
    page,
    loggedIn,
  }) => {
    const todos = new TodosPage(page);
    const weather = new MascotWeatherPage(page);
    const menu = new UserMenu(page);
    await page.clock.install();
    await todos.goto();
    await expect(todos.addButton()).toBeVisible();

    await waitForBubble(page, weather.bubble());
    await expect(weather.bubble()).toContainText('Set your city in Settings');
    await page.clock.fastForward(7_000);
    await expect(weather.bubble()).toBeHidden();
    // Once per visit, not every five minutes
    await page.clock.fastForward(5 * 60_000);
    await expect(weather.bubble()).toBeHidden();

    await menu.openSettings(loggedIn.email);
    await expect(weather.locationRow).toContainText('Not set');
    await weather.locationRow.click();
    await expect(weather.locationDialog).toContainText('Location access is off');
    await expect(weather.citySearch()).toBeFocused();

    const search = page.waitForRequest('https://geocoding-api.open-meteo.com/**');
    const forecast = page.waitForRequest('https://api.open-meteo.com/**');
    await weather.chooseCity('Gda', 'Gdańsk, Pomerania, Poland');
    const params = new URL((await search).url()).searchParams;
    expect(params.get('name')).toBe('Gda');
    expect(params.get('language')).toBe('en');
    expect(new URL((await forecast).url()).searchParams.get('latitude')).toBe('54.35');
    await expect(weather.locationDialog).toBeHidden();
    await expect(weather.locationRow).toContainText('Gdańsk');

    // Remembered on the device: no geolocation needed after a reload
    const reloaded = page.waitForRequest('https://api.open-meteo.com/**');
    await page.reload();
    expect(new URL((await reloaded).url()).searchParams.get('latitude')).toBe('54.35');
  });
});
