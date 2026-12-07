import { Locator, Page } from '@playwright/test';

/** The mascot's weather: its speech bubble, the location row in Settings and the dialog behind it. */
export class MascotWeatherPage {
  /** In the settings dialog: the bubble and the scenes (one switch). */
  readonly toggle: Locator;
  /** In the settings dialog. */
  readonly locationRow: Locator;
  readonly locationDialog: Locator;

  constructor(readonly page: Page) {
    this.toggle = page.getByRole('switch', { name: 'Weather from the mascot' });
    this.locationRow = page.getByRole('button', { name: /^Weather location/ });
    this.locationDialog = page.getByRole('dialog', {
      name: 'Weather location',
    });
  }

  /** What a screen reader hears: the bubble's polite live region. */
  announcement(): Locator {
    return this.page.locator('app-mascot-bubble [role="status"]');
  }

  /** The bubble itself, only while it is open. */
  bubble(): Locator {
    return this.page.locator('app-mascot-bubble .bubble[data-open]');
  }

  /** The umbrella the mascot holds in rain and storm. */
  umbrella(mascot: Locator): Locator {
    return mascot.locator('.umbrella');
  }

  citySearch(): Locator {
    return this.locationDialog.getByRole('combobox', {
      name: 'Search for a city',
    });
  }

  async chooseCity(query: string, option: string): Promise<void> {
    await this.citySearch().fill(query);
    await this.page.getByRole('option', { name: option }).click();
  }

  useMyLocationButton(): Locator {
    return this.locationDialog.getByRole('button', { name: 'Use my location' });
  }
}
