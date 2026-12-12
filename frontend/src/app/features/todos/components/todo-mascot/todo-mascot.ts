import {
  afterNextRender,
  afterRenderEffect,
  booleanAttribute,
  ChangeDetectionStrategy,
  Component,
  computed,
  DestroyRef,
  effect,
  ElementRef,
  inject,
  input,
  isDevMode,
  OnInit,
  signal,
  untracked,
} from '@angular/core';
import { ChristmasService } from '../../../../core/services/christmas.service';
import {
  MascotPreviewAction,
  MascotPreviewService,
  MascotPreviewTarget,
} from '../../../../core/services/mascot-preview.service';
import { MascotReaction } from '../../../../core/services/mascot-scenes';
import { MascotWeatherService } from '../../../../core/services/mascot-weather.service';
import { MascotService } from '../../../../core/services/mascot.service';
import { MascotIdle } from './mascot-idle';

import { MascotFlight } from './mascot-flight';
import { MascotGaze } from './mascot-gaze';
import { FormPose, MascotState, Motion, motionDuration } from './mascot-state';
/**
 * The character drawn on the "Add task" button: the button is its body, with
 * two eyes that follow the pointer and two arms. Decorative only — the
 * surrounding button keeps the accessible name and the click. The parent
 * button can steer the look through the `--mascot-*` custom properties (see
 * the stylesheet).
 *
 * With `guide` set it is the guide on the task form instead: it looks at the
 * caret in that field and points at it. `jumpIn()` brings it from where it
 * was (the button or the form) with a somersault.
 *
 * On the button it also keeps up the weather (`MascotWeatherService`): a
 * cloud and an umbrella in rain, a cloud with snow, and now and then a sun
 * scene when it is sunny.
 */
@Component({
  selector: 'app-todo-mascot',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './todo-mascot.html',
  styleUrls: [
    './todo-mascot.scss',
    './mascot-weather.scss',
    './mascot-expressions.scss',
    './mascot-props.scss',
    './mascot-balloon.scss',
  ],
  host: {
    'aria-hidden': 'true',
    '[attr.data-state]': 'state()',
    '[class.is-night]': 'night()',
    '[attr.data-cheer]': "state() === 'joy' ? cheer() : null",
    '[style.--scene-ms]': 'duration()',
    '[class.is-plain]': '!enabled()',
    '[class.is-guide]': '!!guide()',
    '[class.has-hat]': 'hat()',
    '[class.is-sweating]': 'sweating()',
    '[attr.data-weather]': 'scene()',
  },
})
export class TodoMascotComponent implements OnInit, MascotPreviewTarget {
  readonly #destroyRef = inject(DestroyRef);
  readonly #christmas = inject(ChristmasService);
  readonly #host: HTMLElement = inject(ElementRef).nativeElement;
  readonly #mascot = inject(MascotService);
  readonly #preview = inject(MascotPreviewService);
  readonly #weather = inject(MascotWeatherService);

  static readonly TRIP_EVERY_MS = 30000;
  readonly overdue = input(false);
  readonly night = signal(false);
  readonly cheer = signal('leap');
  /** False: only the plain "+" button, without the character. */
  readonly enabled = input(true);
  /**
   * A text field to guide to: the eyes follow its caret instead of the
   * pointer, the left arm points at it, and there are no trips.
   */
  readonly guide = input<HTMLInputElement | null>(null);
  /** Hidden until `jumpIn()` brings it. */
  readonly arriving = input(false, { transform: booleanAttribute });

  /** The Santa hat: the Christmas setting is on, and there is a character. */
  readonly hat = computed(() => this.enabled() && this.#christmas.active());

  /** The weather to keep up (rain, storm or snow); none on the form. */
  readonly scene = computed(() =>
    this.enabled() && !this.guide() ? this.#weather.ambient() : null,
  );
  /** The sun scene is a hot one: the mascot sweats and wipes its brow. */
  readonly sweating = signal(false);

  readonly formPose = input<FormPose>('idle');
  readonly submitTarget = input<HTMLElement | null>(null);

  readonly #motion = new MascotState((name) => this.#render(name));
  readonly animationEndsAt = this.#motion.endsAt;
  readonly nextTripCheckAt = signal<number | null>(null);
  readonly state = computed(() => {
    const active = this.#motion.motion();
    return active === 'idle' ? this.formPose() : active;
  });
  readonly run = signal(0);
  readonly rays = Array.from({ length: 28 }, (_, index) => index);
  readonly duration = computed(() => {
    const name = this.#motion.motion();
    if (name === 'idle' || !motionDuration[name]) return null;
    return motionDuration[name] + 'ms';
  });
  readonly #flight = new MascotFlight(this.#host);
  readonly #gaze = new MascotGaze(this.#host, this, () =>
    this.#reducedMotion(),
  );
  readonly #idle = new MascotIdle();
  #seenSunId = this.#weather.sun()?.id ?? null;
  #tripTimer: ReturnType<typeof setTimeout> | null = null;
  #reducedMotionQuery: MediaQueryList | null = null;
  constructor() {
    effect(() => {
      const sun = this.#weather.sun();
      if (sun && sun.id !== this.#seenSunId) {
        this.#seenSunId = sun.id;
        untracked(() => {
          if (this.#canAnimate() && this.#motion.weather('sun'))
            this.sweating.set(sun.sweat);
        });
      }
    });
    effect(() => {
      if (!this.#preview.isOpen()) untracked(() => this.#motion.closePreview());
    });
    afterRenderEffect((cleanup) => {
      const enabled = this.enabled();
      if (!enabled) {
        untracked(() => this.#reset());
        return;
      }
      this.#gaze.start();
      cleanup(() => this.#gaze.stop());
      if (this.arriving() || this.guide()) return;

      this.#idle.activity();
      this.#scheduleTrip();
      const ticker = setInterval(() => this.#idleTick(), 1000);

      cleanup(() => {
        clearInterval(ticker);
        this.#clearTripTimer();
        this.nextTripCheckAt.set(null);
      });
    });
    // Typing, moving the caret or resizing re-aims the eyes and the arm
    effect((onCleanup) => {
      this.state();
      const field = this.guide();
      if (!field) {
        return;
      }
      const aim = (): void => this.#gaze.request();
      const events = ['input', 'keyup', 'select', 'pointerup', 'focus'];
      for (const name of events) {
        field.addEventListener(name, aim);
      }
      window.addEventListener('resize', aim);
      aim();
      onCleanup(() => {
        for (const name of events) {
          field.removeEventListener(name, aim);
        }
        window.removeEventListener('resize', aim);
      });
    });

    afterNextRender(() => {
      this.#watchActivity();
      if (isDevMode()) this.#destroyRef.onDestroy(this.#preview.register(this));
    });
    this.#destroyRef.onDestroy(() => {
      this.#motion.dispose();
      this.#flight.reset();
    });
  }
  ngOnInit(): void {
    if (this.arriving() && this.enabled()) this.#motion.waitForJump();
  }

  #reset(): void {
    this.#idle.leave();
    this.#idle.activity();
    this.#motion.reset();
  }

  #render(name: Motion | 'idle'): void {
    this.#gaze.cancelBlink();
    this.#flight.reset();
    this.sweating.set(false);
    const hour = new Date().getHours();
    this.night.set(
      name === 'night' || (name === 'sleep' && (hour >= 21 || hour < 6)),
    );
    switch (name) {
      case 'joy':
        this.cheer.set(this.#mascot.nextCheer());
        this.run.update((n) => n + 1);
        break;
      case 'trip':
      case 'walk':
      case 'pirouette':
        this.#flight.outing(name);
        break;
      case 'balloon':
        this.#flight.balloon();
        break;
    }
    if (this.enabled()) this.#gaze.request();
  }

  #idleTick(): void {
    if (this.#preview.isOpen() || !this.#canAnimate()) return;
    if (this.#motion.canStart('interaction') && this.#idle.takeHover()) {
      this.#motion.interact('shy');
      return;
    }
    if (!this.#motion.canStart('ambient')) return;
    if (this.#idle.inspectHover()) {
      this.#motion.ambient('curious');
      return;
    }
    if (this.#mascot.welcomeToday()) {
      this.#motion.ambient('welcome');
      return;
    }
    const scene = this.#idle.next(this.overdue());
    if (scene === 'blink') this.#gaze.blink();
    else if (scene) this.#motion.ambient(scene);
  }

  #activity(): void {
    this.#idle.activity();
    if (this.#preview.isOpen() || !this.enabled() || this.#reducedMotion())
      return;
    this.#motion.activity();
  }

  #scheduleTrip(): void {
    this.#clearTripTimer();
    const delay = TodoMascotComponent.TRIP_EVERY_MS;
    this.nextTripCheckAt.set(Date.now() + delay);
    this.#tripTimer = setTimeout(() => {
      if (
        this.#idle.canTravel &&
        !this.#preview.isOpen() &&
        this.#flight.supported &&
        this.#canAnimate() &&
        this.#motion.canStart('ambient')
      ) {
        const weather = this.#weather.gesture();
        const scene = this.#mascot.takeNextOuting(weather);
        if (scene === weather) this.#motion.weather(scene);
        else this.#motion.ambient(scene);
      }
      this.#scheduleTrip();
    }, delay);
  }
  #clearTripTimer(): void {
    if (this.#tripTimer !== null) {
      clearTimeout(this.#tripTimer);
      this.#tripTimer = null;
    }
  }

  #canAnimate(): boolean {
    return (
      this.enabled() &&
      !this.guide() &&
      !this.arriving() &&
      !document.hidden &&
      !this.#reducedMotion() &&
      !this.#isDisabled() &&
      // A trip's top layer would put it above an open dialog; a scene would
      // play behind its mask
      !document.querySelector('.p-dialog-mask, .p-overlay-mask')
    );
  }

  #isDisabled(): boolean {
    return !!this.#host.closest('button')?.disabled;
  }

  #reducedMotion(): boolean {
    this.#reducedMotionQuery ??= matchMedia('(prefers-reduced-motion: reduce)');
    return this.#reducedMotionQuery.matches;
  }

  #watchActivity(): void {
    const activity = (): void => this.#activity();
    const button = this.#host.closest('button');
    const onPress = (event: PointerEvent): void => {
      if (
        event.isPrimary &&
        event.button === 0 &&
        this.#canAnimate() &&
        !this.#preview.isOpen()
      ) {
        this.#idle.leave();
        this.#motion.press();
      }
    };
    const release = (event: Event): void => {
      if (event instanceof PointerEvent && !event.isPrimary) return;
      this.#motion.release();
    };
    button?.addEventListener('pointerdown', onPress);
    document.addEventListener('pointerup', release, true);
    document.addEventListener('pointercancel', release, true);
    window.addEventListener('blur', release);
    const onPointer = (event: PointerEvent): void => {
      if (!this.enabled()) return;
      activity();
      if (
        !this.guide() &&
        !this.#reducedMotion() &&
        !this.#preview.isOpen() &&
        event.pointerType === 'mouse' &&
        !event.buttons &&
        this.#idle.pointer(event, this.#gaze.bounds()) &&
        this.#canAnimate()
      )
        this.#motion.interact('dizzy');
      this.#gaze.lookAt({ x: event.clientX, y: event.clientY });
    };
    const visibility = (): void => {
      this.#idle.leave();
      if (document.hidden) {
        this.#reset();
      } else activity();
    };
    document.addEventListener('keydown', activity);
    document.addEventListener('scroll', activity, true);
    document.addEventListener('visibilitychange', visibility);
    this.#destroyRef.onDestroy(() => {
      document.removeEventListener('keydown', activity);
      document.removeEventListener('scroll', activity, true);
      document.removeEventListener('visibilitychange', visibility);
    });
    const onFocus = (event: FocusEvent): void => {
      if (this.enabled() && event.target instanceof Element) {
        const rect = event.target.getBoundingClientRect();
        this.#gaze.lookAt({
          x: rect.left + rect.width / 2,
          y: rect.top + rect.height / 2,
        });
      }
    };
    // A lifted finger "leaves" too; the eyes keep looking where it touched
    const onLeave = (event: PointerEvent): void => {
      if (event.pointerType === 'mouse') {
        this.#idle.leave();
        this.#gaze.lookAt(null);
      }
    };
    const motion = matchMedia('(prefers-reduced-motion: reduce)');
    this.#reducedMotionQuery = motion;
    const onMotionChange = (): void => {
      if (motion.matches) this.#reset();
      else {
        this.#idle.leave();
        this.#idle.activity();
      }
      this.#gaze.request();
    };
    motion.addEventListener('change', onMotionChange);
    // A trip is pinned to screen coordinates measured when it began. Resizing,
    // zooming or switching device emulation makes them stale, so it lands back
    // in its place (which the layout has already moved). A jump follows its
    // seat instead: the on-screen keyboard resizes the window mid-air.
    const onResize = (): void => {
      if (this.#flight.pinned) {
        this.#motion.land();
      }
      this.#gaze.request();
    };
    window.addEventListener('resize', onResize);
    const root = document.documentElement;

    document.addEventListener('pointermove', onPointer, { passive: true });
    document.addEventListener('pointerdown', onPointer, { passive: true });
    document.addEventListener('focusin', onFocus);
    root.addEventListener('pointerleave', onLeave);
    this.#destroyRef.onDestroy(() => {
      button?.removeEventListener('pointerdown', onPress);
      document.removeEventListener('pointerup', release, true);
      document.removeEventListener('pointercancel', release, true);
      window.removeEventListener('blur', release);
      motion.removeEventListener('change', onMotionChange);
      window.removeEventListener('resize', onResize);
      document.removeEventListener('pointermove', onPointer);
      document.removeEventListener('pointerdown', onPointer);
      document.removeEventListener('focusin', onFocus);
      root.removeEventListener('pointerleave', onLeave);
    });
  }

  react(reaction: MascotReaction): void {
    if (!this.enabled() || document.hidden) return;
    if (this.arriving() && reaction !== 'confused') return;
    if (this.#reducedMotion()) {
      if (reaction !== 'confused' && reaction !== 'surprised')
        this.#motion.task('joy');
      return;
    }
    this.#motion.task(reaction);
  }

  playPreview(action: MascotPreviewAction, from: DOMRect | null): void {
    if (!this.enabled() || document.hidden) return;
    if (action === 'form') {
      this.#host.closest('button')?.click();
      return;
    }
    this.#reset();
    if (!this.arriving() && !this.guide()) this.#scheduleTrip();
    if (this.#reducedMotion() && !['idle', 'joy', 'thinking'].includes(action))
      return;
    switch (action) {
      case 'idle':
        this.run.update((n) => n + 1);
        break;
      case 'blink':
        this.#gaze.blink();
        break;
      case 'wander':
        this.#gaze.wander();
        break;
      case 'jump':
        this.jumpIn(from);
        break;
      default:
        if (
          ['trip', 'pirouette', 'walk', 'balloon'].includes(action) &&
          (!this.#flight.supported || this.arriving())
        )
          return;
        // A walk animates the existing rig. Replacing it would discard the animation.
        if (action !== 'walk' && action !== 'joy')
          this.run.update((n) => n + 1);
        this.#motion.preview(action);
    }
  }
  jumpIn(
    from: DOMRect | null,
    seat: () => DOMRect = () =>
      (this.#host.parentElement ?? this.#host).getBoundingClientRect(),
  ): void {
    if (
      !this.enabled() ||
      document.hidden ||
      this.#reducedMotion() ||
      !this.#flight.supported
    ) {
      this.#reset();
      return;
    }
    const finish = this.#motion.jump();
    this.#flight.jump(from, seat, finish);
  }
}
