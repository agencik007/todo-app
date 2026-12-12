import { Injectable, Signal, computed, signal } from '@angular/core';

import { MascotScene } from './mascot-scenes';

export type MascotPreviewAction =
  | MascotScene
  | 'idle'
  | 'blink'
  | 'wander'
  | 'joy'
  | 'trip'
  | 'walk'
  | 'pirouette'
  | 'dizzy'
  | 'thinking'
  | 'jump'
  | 'form';

/** A mascot on screen, as the dev-only preview bar sees it. */
export interface MascotPreviewTarget {
  readonly state: Signal<string>;
  readonly enabled: Signal<boolean>;
  readonly animationEndsAt: Signal<number | null>;
  readonly nextTripCheckAt: Signal<number | null>;
  /** `from`: where a jump starts (a screen rect). */
  playPreview(action: MascotPreviewAction, from: DOMRect | null): void;
}

/**
 * Connects the dev-only mascot preview bar with the mascot on screen. Mascots
 * register themselves in dev mode only.
 */
@Injectable({
  providedIn: 'root',
})
export class MascotPreviewService {
  readonly #targets = signal<readonly MascotPreviewTarget[]>([]);
  /** The mascot created last, or null with none on screen. */
  readonly target = computed(() => this.#targets().at(-1) ?? null);

  /** While the bar is unfolded no trip starts on its own. */
  readonly isOpen = signal(false);

  /** Returns the function that takes the mascot off the list again. */
  register(target: MascotPreviewTarget): () => void {
    this.#targets.update((targets) => [...targets, target]);
    return () =>
      this.#targets.update((targets) =>
        targets.filter((other) => other !== target),
      );
  }
}
