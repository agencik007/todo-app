import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  effect,
  inject,
  input,
  signal,
  untracked,
} from '@angular/core';

export type MascotState = 'idle' | 'joy';

/**
 * The character drawn on the "Add task" button: the button is its belly, with
 * a head, arms and legs around it. Decorative only — the surrounding button
 * keeps the accessible name and the click. The parent button can steer the
 * look through the `--mascot-*` custom properties (see the stylesheet).
 */
@Component({
  selector: 'app-todo-mascot',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './todo-mascot.html',
  styleUrl: './todo-mascot.scss',
  host: {
    'aria-hidden': 'true',
    '[attr.data-state]': 'state()',
    '[class.is-plain]': '!enabled()',
  },
})
export class TodoMascotComponent {
  readonly #destroyRef = inject(DestroyRef);

  /** Matches the length of the joy keyframes in the stylesheet. */
  static readonly JOY_MS = 700;

  /** Every change after creation makes the mascot celebrate. */
  readonly celebrationTick = input.required<number>();
  /** False: only the plain "+" button, without the character. */
  readonly enabled = input(true);

  readonly state = signal<MascotState>('idle');
  /** Keys the drawing, so a new celebration restarts its animations. */
  readonly run = signal(0);

  /**
   * The value found on creation: the button is rendered anew after the dialog
   * closes and must not celebrate the same task again.
   */
  #seenTick: number | null = null;
  #timer: ReturnType<typeof setTimeout> | null = null;

  constructor() {
    effect(() => {
      const tick = this.celebrationTick();
      const changed = this.#seenTick !== null && tick !== this.#seenTick;
      this.#seenTick = tick;
      if (changed && untracked(this.enabled)) {
        untracked(() => this.#celebrate());
      }
    });
    this.#destroyRef.onDestroy(() => this.#clearTimer());
  }

  #celebrate(): void {
    this.#clearTimer();
    this.run.update((n) => n + 1);
    this.state.set('joy');
    this.#timer = setTimeout(
      () => this.state.set('idle'),
      TodoMascotComponent.JOY_MS,
    );
  }

  #clearTimer(): void {
    if (this.#timer !== null) {
      clearTimeout(this.#timer);
      this.#timer = null;
    }
  }
}
