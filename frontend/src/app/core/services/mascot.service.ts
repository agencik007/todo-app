import { Injectable, signal } from '@angular/core';

const outings = ['trip', 'walk', 'pirouette'] as const;
export type MascotOuting = (typeof outings)[number];

/**
 * Whether the "Add task" button is drawn as the animated mascot. On by
 * default; the user can turn it off in the settings (it moves on its own next
 * to content that is being read), which leaves the plain "+" button.
 */
@Injectable({
  providedIn: 'root',
})
export class MascotService {
  static readonly STORAGE_KEY = 'mascot_enabled';

  readonly #enabled = signal(this.#loadEnabled());
  readonly enabled = this.#enabled.asReadonly();

  #outingIndex = 0;

  takeNextOuting(): MascotOuting {
    const outing = outings[this.#outingIndex];
    this.#outingIndex = (this.#outingIndex + 1) % outings.length;
    return outing;
  }

  setEnabled(enabled: boolean): void {
    this.#enabled.set(enabled);
    try {
      localStorage.setItem(MascotService.STORAGE_KEY, String(enabled));
    } catch {
      // Storage blocked: the choice lasts until the page is closed.
    }
  }

  #loadEnabled(): boolean {
    try {
      return localStorage.getItem(MascotService.STORAGE_KEY) !== 'false';
    } catch {
      return true;
    }
  }
}
