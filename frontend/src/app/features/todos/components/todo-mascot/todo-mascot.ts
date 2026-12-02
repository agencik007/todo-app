import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  afterNextRender,
  effect,
  inject,
  input,
  signal,
  untracked,
} from '@angular/core';

export type MascotState = 'idle' | 'joy' | 'trip';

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
  readonly #host: HTMLElement = inject(ElementRef).nativeElement;

  /** Matches the length of the joy keyframes in the stylesheet. */
  static readonly JOY_MS = 700;
  /** From the start of one trip across the screen to the start of the next. */
  static readonly TRIP_EVERY_MS = 30_000;
  /** Matches the length of the trip keyframes in the stylesheet. */
  static readonly TRIP_MS = 3600;
  /** How far past the screen edge it goes, so spinning limbs are gone too. */
  static readonly OFFSCREEN_PX = 48;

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
  /** A task was completed during a trip: celebrate once it is back. */
  #owesJoy = false;
  /** Ends the current joy or trip. */
  #timer: ReturnType<typeof setTimeout> | null = null;
  #tripTimer: ReturnType<typeof setTimeout> | null = null;

  constructor() {
    effect(() => {
      const tick = this.celebrationTick();
      const changed = this.#seenTick !== null && tick !== this.#seenTick;
      this.#seenTick = tick;
      if (changed && untracked(this.enabled)) {
        untracked(() => this.#onTaskCompleted());
      }
    });
    effect(() => {
      if (!this.enabled()) {
        untracked(() => this.#stop());
      }
    });
    afterNextRender(() => this.#scheduleTrip());
    this.#destroyRef.onDestroy(() => {
      this.#clearTimer();
      this.#clearTripTimer();
    });
  }

  #onTaskCompleted(): void {
    if (this.state() === 'trip') {
      this.#owesJoy = true;
    } else {
      this.#celebrate();
    }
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

  #scheduleTrip(delay = TodoMascotComponent.TRIP_EVERY_MS): void {
    this.#clearTripTimer();
    this.#tripTimer = setTimeout(() => {
      if (this.#canTravel()) {
        this.#startTrip();
      } else {
        this.#scheduleTrip();
      }
    }, delay);
  }

  #canTravel(): boolean {
    return (
      this.enabled() &&
      this.state() === 'idle' &&
      !document.hidden &&
      !matchMedia('(prefers-reduced-motion: reduce)').matches &&
      !this.#host.closest('button')?.disabled &&
      // The top layer would put it above an open dialog
      !document.querySelector('.p-dialog-mask, .p-overlay-mask') &&
      typeof this.#host.showPopover === 'function'
    );
  }

  /**
   * The list column clips its content, so for the trip the drawing moves to
   * the browser's top layer (as a popover), pinned where the button is.
   */
  #startTrip(): void {
    const rect = this.#host.getBoundingClientRect();
    const margin = TodoMascotComponent.OFFSCREEN_PX;
    const width = document.documentElement.clientWidth;
    const vars = {
      '--trip-left': rect.left,
      '--trip-top': rect.top,
      '--trip-width': rect.width,
      '--trip-height': rect.height,
      '--trip-exit': -(rect.right + margin),
      '--trip-entry': width - rect.left + margin,
    };
    for (const [name, px] of Object.entries(vars)) {
      this.#host.style.setProperty(name, `${px}px`);
    }
    this.#host.setAttribute('popover', 'manual');
    this.#host.showPopover();

    this.state.set('trip');
    this.#timer = setTimeout(() => this.#land(), TodoMascotComponent.TRIP_MS);
  }

  #land(): void {
    this.#stop();
    if (this.#owesJoy) {
      this.#owesJoy = false;
      this.#celebrate();
    }
    this.#scheduleTrip(
      TodoMascotComponent.TRIP_EVERY_MS - TodoMascotComponent.TRIP_MS,
    );
  }

  /** Back on the button, standing still. */
  #stop(): void {
    this.#clearTimer();
    // Removing the attribute also closes the popover
    this.#host.removeAttribute('popover');
    this.state.set('idle');
  }

  #clearTripTimer(): void {
    if (this.#tripTimer !== null) {
      clearTimeout(this.#tripTimer);
      this.#tripTimer = null;
    }
  }

  #clearTimer(): void {
    if (this.#timer !== null) {
      clearTimeout(this.#timer);
      this.#timer = null;
    }
  }
}
