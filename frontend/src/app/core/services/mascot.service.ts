import { Injectable, signal } from '@angular/core';

import { MascotScene } from './mascot-scenes';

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

  #recent: (MascotOuting | MascotScene)[] = [];
  #welcomed = '';

  welcomeToday(): boolean {
    const today = new Date().toDateString();
    if (this.#welcomed === today) return false;
    this.#welcomed = today;
    try {
      if (localStorage.getItem('mascot_welcome') === today) return false;
      localStorage.setItem('mascot_welcome', today);
    } catch {
      /* Storage is optional. */
    }
    return true;
  }

  takeNextOuting(weather: MascotScene | null): MascotOuting | MascotScene {
    const hour = new Date().getHours();
    const pool: (MascotOuting | MascotScene)[] = [
      ...outings,
      ...outings,
      'stretch',
      'stretch',
      'balance',
      'sneak',
      'peek',
      'juggle',
      'pushUp',
      'magic',
      'balloon',
      'read',
      'coffee',
    ];
    if (hour >= 5 && hour < 11) pool.push('coffee', 'stretch', 'coffee');
    if (hour >= 20 || hour < 5) pool.push('yawn', 'yawn');
    if (weather) pool.push(weather, weather, weather, weather);
    const choices = pool.filter((x) => !this.#recent.includes(x));
    const outing = choices[Math.floor(Math.random() * choices.length)];
    this.#recent = [outing, ...this.#recent.slice(0, 2)];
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
