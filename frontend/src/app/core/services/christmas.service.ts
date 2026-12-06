import { isPlatformBrowser } from '@angular/common';
import {
  computed,
  inject,
  Injectable,
  PLATFORM_ID,
  signal,
} from '@angular/core';
import { isChristmasSeason } from '../../shared/utils/christmas.util';

/**
 * The "Christmas" setting: a Santa hat on the mascot and falling snow behind
 * the page. Off by default and only on offer between 1 December and 6 January;
 * outside that window the saved choice is kept but has no effect, so it is
 * still on when the next season starts.
 */
@Injectable({
  providedIn: 'root',
})
export class ChristmasService {
  static readonly STORAGE_KEY = 'christmas_enabled';

  readonly #enabled = signal(this.#loadEnabled());
  readonly #inSeason = signal(isChristmasSeason(new Date()));

  readonly enabled = this.#enabled.asReadonly();
  readonly inSeason = this.#inSeason.asReadonly();
  /** The hat and the snow are shown: wanted, and the season is on. */
  readonly active = computed(() => this.#enabled() && this.#inSeason());

  constructor() {
    // A tab left open over midnight on 6 January: check again when it is back.
    if (isPlatformBrowser(inject(PLATFORM_ID))) {
      document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') {
          this.#inSeason.set(isChristmasSeason(new Date()));
        }
      });
    }
  }

  setEnabled(enabled: boolean): void {
    this.#enabled.set(enabled);
    try {
      localStorage.setItem(ChristmasService.STORAGE_KEY, String(enabled));
    } catch {
      // Storage blocked: the choice lasts until the page is closed.
    }
  }

  #loadEnabled(): boolean {
    try {
      return localStorage.getItem(ChristmasService.STORAGE_KEY) === 'true';
    } catch {
      return false;
    }
  }
}
