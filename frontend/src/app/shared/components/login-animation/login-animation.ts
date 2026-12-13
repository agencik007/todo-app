import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  effect,
  ElementRef,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { TranslatePipe } from '@ngx-translate/core';
import { LoginAnimationService } from '../../../core/services/login-animation.service';
import { AppLogoComponent } from '../../ui/app-logo/app-logo';

type AnimationPhase = 'idle' | 'in' | 'out';

interface FlightTarget {
  x: number;
  y: number;
  scale: number;
}

/**
 * Plays once after signing in: the app mark settles in the middle, its three
 * ticks draw themselves, then the mark flies into the mascot (bottom right).
 */
@Component({
  selector: 'app-login-animation',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './login-animation.html',
  styleUrl: './login-animation.scss',
  imports: [TranslatePipe, AppLogoComponent],
})
export class LoginAnimationComponent {
  readonly #animationService = inject(LoginAnimationService);
  readonly #destroyRef = inject(DestroyRef);

  /** Time the mark stays in the middle, then how long the flight takes. */
  static readonly HOLD_MS = 2200;
  static readonly OUT_MS = 600;
  /** Fallback target: roughly the centre of the "Add task" button. */
  static readonly CORNER_INSET_PX = 56;

  /** One tick for about every two messages, slightly speeding up. */
  static readonly TICK_DELAYS = [560, 1100, 1560] as const;

  /** Shown one after another in the same spot; the last one stays. */
  static readonly MESSAGES = [
    'LOGIN_ANIMATION.LOADING_TODOS',
    'LOGIN_ANIMATION.LOADING_SETTINGS',
    'LOGIN_ANIMATION.LOADING_CATEGORIES',
    'LOGIN_ANIMATION.LOADING_NOTIFICATIONS',
    'LOGIN_ANIMATION.LOADING_STATISTICS',
    'LOGIN_ANIMATION.FINALIZING',
  ] as const;

  /** Message `i` comes in at START + i × STEP (`$message-duration` in the SCSS is a bit longer). */
  static readonly MESSAGE_START_MS = 300;
  static readonly MESSAGE_STEP_MS = 300;

  readonly overlay = viewChild<ElementRef<HTMLElement>>('overlay');

  readonly isAnimating = this.#animationService.isAnimating;
  readonly phase = signal<AnimationPhase>('idle');
  readonly targetPosition = signal<FlightTarget>({ x: 0, y: -240, scale: 0.4 });

  readonly tickDelays = LoginAnimationComponent.TICK_DELAYS;
  readonly messages = LoginAnimationComponent.MESSAGES;
  readonly messageStartMs = LoginAnimationComponent.MESSAGE_START_MS;
  readonly messageStepMs = LoginAnimationComponent.MESSAGE_STEP_MS;

  readonly #timeouts: number[] = [];

  constructor() {
    effect(() => {
      if (this.isAnimating()) {
        this.#start();
      }
    });

    this.#destroyRef.onDestroy(() => this.#clearTimers());
  }

  /**
   * Where the mark has to travel to land on the mascot (the "Add task" button,
   * bottom right), from its own centre. Without a mascot on screen it heads for
   * the bottom-right corner, where the button would be.
   */
  #measureTarget(): void {
    const mark = this.overlay()?.nativeElement.querySelector(
      '.login-animation__flight',
    );
    if (!mark) return;

    const from = mark.getBoundingClientRect();
    const mascot = document
      .querySelector('app-todo-mascot')
      ?.getBoundingClientRect();
    const to =
      mascot && mascot.width > 0
        ? mascot
        : new DOMRect(
            window.innerWidth - LoginAnimationComponent.CORNER_INSET_PX,
            window.innerHeight - LoginAnimationComponent.CORNER_INSET_PX,
            0,
            0,
          );

    this.targetPosition.set({
      x: to.left + to.width / 2 - (from.left + from.width / 2),
      y: to.top + to.height / 2 - (from.top + from.height / 2),
      scale: to.width > 0 ? Math.max(0.2, to.width / from.width) : 0.4,
    });
  }

  #start(): void {
    this.#clearTimers();
    this.phase.set('in');

    this.#queue(LoginAnimationComponent.HOLD_MS, () => {
      // Measured late: the task list has rendered the mascot by now.
      this.#measureTarget();
      this.phase.set('out');

      this.#queue(LoginAnimationComponent.OUT_MS, () => {
        this.#animationService.done();
        this.phase.set('idle');
      });
    });
  }

  #queue(delayMs: number, callback: () => void): void {
    this.#timeouts.push(window.setTimeout(callback, delayMs));
  }

  #clearTimers(): void {
    this.#timeouts.forEach((id) => window.clearTimeout(id));
    this.#timeouts.length = 0;
  }
}
