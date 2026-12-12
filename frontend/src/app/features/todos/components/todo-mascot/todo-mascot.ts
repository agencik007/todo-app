import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  OnInit,
  afterNextRender,
  booleanAttribute,
  computed,
  effect,
  inject,
  input,
  isDevMode,
  signal,
  untracked,
} from '@angular/core';
import { ChristmasService } from '../../../../core/services/christmas.service';
import {
  MascotPreviewAction,
  MascotPreviewService,
  MascotPreviewTarget,
} from '../../../../core/services/mascot-preview.service';
import {
  MascotReaction,
  MascotScene,
  sceneDuration,
} from '../../../../core/services/mascot-scenes';
import { MascotWeatherService } from '../../../../core/services/mascot-weather.service';
import {
  MascotOuting,
  MascotService,
} from '../../../../core/services/mascot.service';
import { MascotIdle } from './mascot-idle';

/**
 * `away`: hidden until `jumpIn()`; `jump`: flying there; `sun`: the sunny
 * weather scene (shades, and wiping the brow when it is hot).
 */
export type MascotState =
  'idle' | MascotReaction | MascotOuting | 'dizzy' | 'away' | 'jump' | 'sun';

/** A point on the screen in client coordinates. */
interface Point {
  x: number;
  y: number;
}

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
  ],
  host: {
    'aria-hidden': 'true',
    '[attr.data-state]': 'state()',
    '[class.is-night]': 'night()',
    '[class.is-alt]': 'variant()',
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

  /** Matches the length of the joy keyframes in the stylesheet. */
  static readonly JOY_MS = 700;
  /** From the start of one trip across the screen to the start of the next. */
  static readonly TRIP_EVERY_MS = 30_000;
  /** Matches the length of the trip keyframes in the stylesheet. */
  static readonly OUTING_MS = { trip: 3600, walk: 12_000, pirouette: 3000 };
  static readonly DIZZY_MS = 2000;
  /** Matches the length of the sun keyframes in the stylesheet. */
  static readonly SUN_MS = 4000;
  /** How far past the screen edge it goes, so spinning arms are gone too. */
  static readonly OFFSCREEN_PX = 48;
  /** A jump: the flight with its somersault, then the landing. */
  static readonly JUMP_MS = 820;
  /** How far the jump rises above a straight line from start to landing. */
  static readonly JUMP_ARC_PX = 90;
  /**
   * How far in front of the screen the eyes sit, in px: the smaller, the
   * sooner they turn all the way, and the more they cross when the pointer is
   * right in front of them.
   */
  static readonly GAZE_DEPTH_PX = 70;
  /** How far the iris can move from the middle, as a share of the eye width. */
  static readonly GAZE_REACH = 0.26;
  /** With no pointer, focus or touch for this long, the eyes look around. */
  static readonly WANDER_AFTER_MS = 4000;
  /** The guide points this far into the field, where its text starts. */
  static readonly POINT_INTO_FIELD_PX = 28;

  readonly overdue = input(false);
  readonly night = signal(false);
  readonly variant = signal(false);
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

  readonly formPose = input<'idle' | 'thinking' | 'urging'>('idle');
  readonly submitTarget = input<HTMLElement | null>(null);
  readonly #motion = signal<MascotState | 'thinking'>('idle');
  readonly animationEndsAt = signal<number | null>(null);
  readonly nextTripCheckAt = signal<number | null>(null);
  readonly state = computed(() =>
    this.#motion() === 'idle' ? this.formPose() : this.#motion(),
  );
  /** Keys the drawing, so a new celebration restarts its animations. */
  readonly run = signal(0);
  readonly duration = computed(() => {
    const state = this.state();
    return state in sceneDuration
      ? (sceneDuration[state as MascotScene] || 4000) + 'ms'
      : null;
  });

  readonly #idle = new MascotIdle();
  #pending: MascotReaction | null = null;
  #blinks: Animation[] = [];
  /** The latest sun scene seen on creation, so it doesn't replay. */
  #seenSunId: number | null = this.#weather.sun()?.id ?? null;
  /** Ends the current joy or trip. */
  #timer: ReturnType<typeof setTimeout> | null = null;
  #tripTimer: ReturnType<typeof setTimeout> | null = null;
  /** The running jump. */
  #flight: Animation[] = [];
  /** Where the eyes look; null is straight ahead, at the user. */
  #gazeTarget: Point | null = null;
  #gazeFrame = 0;
  /** When the pointer, a touch or the focus last gave the eyes a target. */
  #lastLookAt = 0;
  #wanderTimer: ReturnType<typeof setTimeout> | null = null;
  #reducedMotionQuery: MediaQueryList | null = null;
  /** Measures the text before the caret in the guided field. */
  #textMeasure: CanvasRenderingContext2D | null = null;

  constructor() {
    effect(() => {
      const sun = this.#weather.sun();
      if (sun && sun.id !== this.#seenSunId) {
        this.#seenSunId = sun.id;
        untracked(() => this.#startSun(sun.sweat));
      }
    });
    effect(() => {
      if (!this.enabled()) {
        untracked(() => {
          this.#pending = null;
          this.#stop();
        });
      }
    });
    // Typing, moving the caret or resizing re-aims the eyes and the arm
    effect((onCleanup) => {
      this.state();
      const field = this.guide();
      if (!field) {
        return;
      }
      const aim = (): void => this.#requestGaze();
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
      this.#scheduleTrip();
      this.#watchGaze();
      if (!this.guide()) {
        this.#idle.activity();
        const ticker = setInterval(() => this.#idleTick(), 1000);
        this.#destroyRef.onDestroy(() => clearInterval(ticker));
      }
      if (isDevMode()) {
        this.#destroyRef.onDestroy(this.#preview.register(this));
      }
    });
    this.#destroyRef.onDestroy(() => {
      this.#clearTimer();
      this.#clearTripTimer();
      this.#clearWanderTimer();
      this.#cancelBlink();
      this.#cancelFlight();
      cancelAnimationFrame(this.#gazeFrame);
    });
  }

  ngOnInit(): void {
    if (this.arriving()) {
      this.#motion.set('away');
    }
  }

  react(reaction: MascotReaction): void {
    if (!this.enabled() || document.hidden) return;
    if (this.state() === 'jump' || this.state() === 'away') {
      this.#pending = reaction;
      return;
    }
    if (this.#reducedMotion()) {
      if (!['confused', 'surprised'].includes(reaction)) this.#celebrate();
      return;
    }
    this.#play(reaction);
  }

  #play(scene: MascotReaction): void {
    this.#stop();
    if (scene === 'joy') {
      this.#celebrate();
      return;
    }
    this.#motion.set(scene);
    const hour = new Date().getHours();
    this.night.set(
      scene === 'night' || (scene === 'sleep' && (hour >= 21 || hour < 6)),
    );
    const duration = sceneDuration[scene];
    if (duration) this.#timeAnimation(() => this.#land(), duration);
  }

  #idleTick(): void {
    if (this.#preview.isOpen() || !this.#canPlayScene()) return;
    if (this.#mascot.welcomeToday()) {
      this.#play('welcome');
      return;
    }
    const scene = this.#idle.next(this.overdue());
    if (scene === 'blink') this.#blink();
    else if (scene) this.#play(scene);
  }

  #cancelBlink(): void {
    for (const blink of this.#blinks) blink.cancel();
    this.#blinks = [];
  }
  #blink(): void {
    this.#cancelBlink();
    const twice = Math.random() < 0.27;
    for (const lid of this.#host.querySelectorAll('.lid--upper')) {
      this.#blinks.push(
        lid.animate(
          [
            { transform: 'translateY(-84%)' },
            { offset: 0.18, transform: 'translateY(0)' },
            { offset: 0.68, transform: 'translateY(-84%)' },
            { transform: 'translateY(-84%)' },
          ],
          { duration: 320, iterations: twice ? 2 : 1 },
        ),
      );
    }
  }

  #activity(): void {
    this.#idle.activity();
    if (!this.#preview.isOpen() && this.enabled() && !this.#reducedMotion()) {
      if (this.state() === 'sleep' || this.state() === 'yawn')
        this.#play('wake');
      else if (this.state() === 'bored' || this.state() === 'curious')
        this.#stop();
    }
  }

  #celebrate(): void {
    this.variant.set(!this.variant());
    this.#clearTimer();
    this.run.update((n) => n + 1);
    this.#motion.set('joy');
    // The drawing (and its eyes) was just made anew
    this.#requestGaze();
    this.#timeAnimation(
      () => this.#motion.set('idle'),
      TodoMascotComponent.JOY_MS,
    );
  }

  #scheduleTrip(delay = TodoMascotComponent.TRIP_EVERY_MS): void {
    this.#clearTripTimer();
    this.nextTripCheckAt.set(this.arriving() ? null : Date.now() + delay);
    this.#tripTimer = setTimeout(() => {
      if (this.#canTravel()) {
        const choice = this.#mascot.takeNextOuting(this.#weather.gesture());
        if (choice === 'trip' || choice === 'pirouette' || choice === 'walk')
          this.#startTrip(choice);
        else this.#play(choice);
      }
      this.#scheduleTrip();
    }, delay);
  }

  #canTravel(): boolean {
    return (
      this.#canPlayScene() &&
      !this.#preview.isOpen() &&
      this.#idle.canTravel &&
      typeof this.#host.showPopover === 'function'
    );
  }

  /** Standing on the button, seen and free for a scene or a trip. */
  #canPlayScene(): boolean {
    return (
      this.enabled() &&
      !this.guide() &&
      this.state() === 'idle' &&
      !document.hidden &&
      !this.#reducedMotion() &&
      !this.#isDisabled() &&
      // A trip's top layer would put it above an open dialog; a scene would
      // play behind its mask
      !document.querySelector('.p-dialog-mask, .p-overlay-mask')
    );
  }

  /** Puts on the shades: the stylesheet plays the scene for `SUN_MS`. */
  #startSun(sweat: boolean): void {
    if (!this.#canPlayScene()) {
      return;
    }
    this.sweating.set(sweat);
    this.#motion.set('sun');
    this.#requestGaze();
    this.#timeAnimation(() => this.#land(), TodoMascotComponent.SUN_MS);
  }

  #isDisabled(): boolean {
    return !!this.#host.closest('button')?.disabled;
  }

  #reducedMotion(): boolean {
    this.#reducedMotionQuery ??= matchMedia('(prefers-reduced-motion: reduce)');
    return this.#reducedMotionQuery.matches;
  }

  /**
   * Lifts the drawing into the browser's top layer (as a popover), pinned
   * over `rect`: out of the list column, which clips its content, and above
   * the dialog's mask.
   */
  #pin(rect: DOMRect): void {
    const vars = {
      '--pin-left': rect.left,
      '--pin-top': rect.top,
      '--pin-width': rect.width,
      '--pin-height': rect.height,
    };
    for (const [name, px] of Object.entries(vars)) {
      this.#host.style.setProperty(name, `${px}px`);
    }
    this.#host.setAttribute('popover', 'manual');
    this.#host.showPopover();
  }

  #startTrip(outing: MascotOuting | 'dizzy'): void {
    const rect = this.#host.getBoundingClientRect();
    const margin = TodoMascotComponent.OFFSCREEN_PX;
    const width = document.documentElement.clientWidth;
    this.#host.style.setProperty('--trip-exit', `${-(rect.right + margin)}px`);
    this.#host.style.setProperty(
      '--trip-entry',
      `${width - rect.left + margin}px`,
    );
    this.#pin(rect);

    if (outing === 'dizzy') {
      this.#startDizzy();
      return;
    }
    if (outing === 'walk') {
      const exit = rect.right + margin;
      const entry = width - rect.left + margin;
      const crossing = exit / (exit + entry);
      const rig = this.#host.querySelector<HTMLElement>('.rig');
      if (rig) {
        this.#flight = [
          rig.animate(
            [
              { transform: 'translateX(0)' },
              { offset: crossing, transform: `translateX(-${exit}px)` },
              { offset: crossing, transform: `translateX(${entry}px)` },
              { transform: 'translateX(0)' },
            ],
            TodoMascotComponent.OUTING_MS.walk,
          ),
        ];
      }
    }
    this.#motion.set(outing);
    this.#requestGaze();
    this.#timeAnimation(
      () =>
        outing === 'walk' || this.#reducedMotion()
          ? this.#land()
          : this.#startDizzy(),
      TodoMascotComponent.OUTING_MS[outing],
    );
  }

  #startDizzy(): void {
    this.#motion.set('dizzy');
    this.#timeAnimation(() => this.#land(), TodoMascotComponent.DIZZY_MS);
  }

  #land(): void {
    this.#stop();
    this.#resumeReaction();
    this.#requestGaze();
  }

  #resumeReaction(): void {
    const pending = this.#pending;
    this.#pending = null;
    if (pending) this.react(pending);
  }

  /** Back in place, standing still. */
  #stop(): void {
    this.#cancelBlink();
    this.#clearTimer();
    this.#cancelFlight();
    // Removing the attribute also closes the popover
    this.#host.removeAttribute('popover');
    this.sweating.set(false);
    this.night.set(false);
    this.#motion.set('idle');
  }

  #cancelFlight(): void {
    for (const animation of this.#flight) {
      animation.cancel();
    }
    this.#flight = [];
  }

  /**
   * The eyes follow the pointer, a touch or the focused element, and look
   * around on their own when nothing happens for a while. The aim is written
   * straight to the eyes' custom properties, once per frame, without signals:
   * following the pointer must not run change detection.
   */
  #watchGaze(): void {
    const activity = (): void => this.#activity();
    const onPointer = (event: PointerEvent): void => {
      activity();
      if (
        !this.guide() &&
        this.enabled() &&
        !this.#reducedMotion() &&
        !this.#preview.isOpen() &&
        event.pointerType === 'mouse' &&
        this.#idle.pointer(event, this.#host.getBoundingClientRect()) &&
        this.#canPlayScene()
      )
        this.#startDizzy();
      this.#lookAt({ x: event.clientX, y: event.clientY });
    };
    const visibility = (): void => {
      this.#idle.leave();
      if (document.hidden) {
        this.#pending = null;
        this.#stop();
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
      if (event.target instanceof Element) {
        const rect = event.target.getBoundingClientRect();
        this.#lookAt({
          x: rect.left + rect.width / 2,
          y: rect.top + rect.height / 2,
        });
      }
    };
    // A lifted finger "leaves" too; the eyes keep looking where it touched
    const onLeave = (event: PointerEvent): void => {
      if (event.pointerType === 'mouse') {
        this.#idle.leave();
        this.#lookAt(null);
      }
    };
    const motion = matchMedia('(prefers-reduced-motion: reduce)');
    this.#reducedMotionQuery = motion;
    const onMotionChange = (): void => {
      if (motion.matches) {
        this.#idle.leave();
        this.#cancelBlink();
        this.#pending = null;
        this.#land();
      }
      this.#requestGaze();
    };
    motion.addEventListener('change', onMotionChange);
    // A trip or a jump is pinned to screen coordinates measured when it began.
    // Resizing, zooming or switching device emulation makes them stale, so it
    // lands back in its place (which the layout has already moved).
    const onResize = (): void => {
      if (this.#host.hasAttribute('popover')) {
        this.#land();
      }
      this.#requestGaze();
    };
    window.addEventListener('resize', onResize);
    const root = document.documentElement;

    document.addEventListener('pointermove', onPointer, { passive: true });
    document.addEventListener('pointerdown', onPointer, { passive: true });
    document.addEventListener('focusin', onFocus);
    root.addEventListener('pointerleave', onLeave);
    this.#destroyRef.onDestroy(() => {
      motion.removeEventListener('change', onMotionChange);
      window.removeEventListener('resize', onResize);
      document.removeEventListener('pointermove', onPointer);
      document.removeEventListener('pointerdown', onPointer);
      document.removeEventListener('focusin', onFocus);
      root.removeEventListener('pointerleave', onLeave);
    });
    this.#scheduleWander();
  }

  #lookAt(target: Point | null): void {
    this.#gazeTarget = target;
    this.#lastLookAt = performance.now();
    // A guide only has eyes for its field
    if (!this.guide()) {
      this.#requestGaze();
    }
  }

  #requestGaze(): void {
    if (!this.#gazeFrame) {
      this.#gazeFrame = requestAnimationFrame(() => this.#aimEyes());
    }
  }

  #aimEyes(): void {
    this.#gazeFrame = 0;
    const field = this.guide();
    const eyes = Array.from(this.#host.querySelectorAll<HTMLElement>('.eye'));
    const flying = this.state() === 'trip' || this.state() === 'jump';

    // All reads before any write, so the frame lays out once
    const button =
      this.state() === 'urging'
        ? this.submitTarget()?.getBoundingClientRect()
        : null;
    const target = button
      ? { x: button.left + button.width / 2, y: button.top + button.height / 2 }
      : field
        ? this.#caretPoint(field)
        : this.#gazeTarget;
    const rects =
      !target ||
      flying ||
      (!button && this.#reducedMotion()) ||
      this.#isDisabled()
        ? []
        : eyes.map((eye) => eye.getBoundingClientRect());
    if (!field && this.state() === 'idle' && this.enabled()) {
      const rect = this.#host.getBoundingClientRect();
      const dx = target ? target.x - rect.left - rect.width / 2 : 0;
      const dy = target ? target.y - rect.top - rect.height / 2 : 0;
      const near = target && !this.#reducedMotion() && Math.hypot(dx, dy) < 120;
      this.#host.style.setProperty(
        '--lean',
        near ? Math.sign(dx) * Math.min(7, Math.abs(dx) / 10) + 'deg' : '0deg',
      );
      this.#host.style.setProperty('--reach', near ? '76deg' : '38deg');
      this.#host.style.setProperty('--interest', near ? '1.16' : '1');
    }
    if (button && target) {
      const host = this.#host.getBoundingClientRect();
      for (const [side, x] of [
        ['left', host.left],
        ['right', host.right],
      ] as const) {
        const angle = Math.atan2(x - target.x, target.y - (host.top + 25));
        this.#host.style.setProperty(`--urge-${side}`, `${angle}rad`);
      }
    }
    const pointTurn = field && !flying ? this.#pointTurn(field) : null;

    if (pointTurn !== null) {
      this.#host.style.setProperty('--point-turn', `${pointTurn}deg`);
    }
    eyes.forEach((eye, i) => {
      const rect = rects[i];
      if (!target || !rect) {
        for (const name of [
          '--look-x',
          '--look-y',
          '--look-turn',
          '--look-squash',
        ]) {
          eye.style.removeProperty(name);
        }
        return;
      }
      const dx = target.x - (rect.left + rect.width / 2);
      const dy = target.y - (rect.top + rect.height / 2);
      const distance = Math.hypot(dx, dy);
      // The eyeball turns towards a point GAZE_DEPTH_PX in front of the screen
      const slant = Math.hypot(distance, TodoMascotComponent.GAZE_DEPTH_PX);
      const sin = distance / slant;
      const cos = TodoMascotComponent.GAZE_DEPTH_PX / slant;
      const reach = rect.width * TodoMascotComponent.GAZE_REACH * sin;
      const unit = distance ? 1 / distance : 0;

      eye.style.setProperty('--look-x', `${dx * unit * reach}px`);
      eye.style.setProperty('--look-y', `${dy * unit * reach}px`);
      // A turned iris is seen at an angle: narrower along the turn. Axis only,
      // so -90..90deg is enough and avoids spinning through 180deg.
      eye.style.setProperty(
        '--look-turn',
        `${dx ? (Math.atan(dy / dx) * 180) / Math.PI : 90}deg`,
      );
      eye.style.setProperty('--look-squash', `${0.45 + 0.55 * cos}`);
    });
  }

  /** Where the caret is in a text field (its end when it isn't focused). */
  #caretPoint(field: HTMLInputElement): Point {
    const rect = field.getBoundingClientRect();
    const style = getComputedStyle(field);
    let x =
      rect.left +
      parseFloat(style.borderLeftWidth) +
      parseFloat(style.paddingLeft) -
      field.scrollLeft;
    this.#textMeasure ??= document.createElement('canvas').getContext('2d');
    if (this.#textMeasure) {
      // The `font` shorthand isn't computed in every browser
      this.#textMeasure.font = `${style.fontStyle} ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
      const caret = field.selectionEnd ?? field.value.length;
      x += this.#textMeasure.measureText(field.value.slice(0, caret)).width;
    }
    return {
      x: Math.min(Math.max(x, rect.left), rect.right),
      y: rect.top + rect.height / 2,
    };
  }

  /**
   * The left arm's turn, in deg, to point at the start of the field: 0 hangs
   * straight down, more swings it out to the left.
   */
  #pointTurn(field: HTMLInputElement): number {
    const host = this.#host.getBoundingClientRect();
    const rect = field.getBoundingClientRect();
    // The shoulder: the arm's pivot (see .arm in the stylesheet)
    const dx =
      rect.left + TodoMascotComponent.POINT_INTO_FIELD_PX - (host.left - 1);
    const dy = rect.top + rect.height / 2 - (host.top + 25);
    const turn = (Math.atan2(-dx, dy) * 180) / Math.PI;
    return Math.min(Math.max(turn, 0), 170);
  }

  /** Quick glances around the screen, now and then back at the user. */
  #scheduleWander(delay = TodoMascotComponent.WANDER_AFTER_MS): void {
    this.#clearWanderTimer();
    this.#wanderTimer = setTimeout(() => {
      const quiet = performance.now() - this.#lastLookAt;
      if (quiet < TodoMascotComponent.WANDER_AFTER_MS) {
        this.#scheduleWander(TodoMascotComponent.WANDER_AFTER_MS - quiet);
        return;
      }
      if (!document.hidden && !this.guide()) {
        this.#gazeTarget =
          Math.random() < 0.3
            ? null
            : {
                x: Math.random() * innerWidth,
                y: Math.random() * innerHeight,
              };
        this.#requestGaze();
      }
      this.#scheduleWander(1200 + Math.random() * 2800);
    }, delay);
  }

  #clearWanderTimer(): void {
    if (this.#wanderTimer !== null) {
      clearTimeout(this.#wanderTimer);
      this.#wanderTimer = null;
    }
  }

  #clearTripTimer(): void {
    if (this.#tripTimer !== null) {
      clearTimeout(this.#tripTimer);
      this.#tripTimer = null;
    }
  }

  #timeAnimation(finish: () => void, duration: number): void {
    this.animationEndsAt.set(Date.now() + duration);
    this.#timer = setTimeout(() => {
      this.animationEndsAt.set(null);
      finish();
    }, duration);
  }

  #clearTimer(): void {
    this.animationEndsAt.set(null);
    if (this.#timer !== null) {
      clearTimeout(this.#timer);
      this.#timer = null;
    }
  }

  /**
   * Plays a state on demand, for the dev-only preview bar. It interrupts
   * whatever is running.
   */
  playPreview(action: MascotPreviewAction, from: DOMRect | null): void {
    if (!this.enabled()) {
      return;
    }
    if (action === 'form') {
      this.#host.closest('button')?.click();
      return;
    }
    this.#stop();
    this.#pending = null;
    // The next outing comes a full interval after the previewed one
    this.#scheduleTrip();

    if (action in sceneDuration) {
      this.run.update((n) => n + 1);
      if (!this.#reducedMotion()) this.#play(action as MascotScene);
      return;
    }
    switch (action) {
      case 'joy':
        this.#celebrate();
        break;
      case 'trip':
      case 'walk':
      case 'pirouette':
      case 'dizzy':
        if (
          !this.#reducedMotion() &&
          typeof this.#host.showPopover === 'function'
        ) {
          this.run.update((n) => n + 1);
          this.#startTrip(action);
        }
        break;
      case 'jump':
        // No new drawing here: jumpIn() animates the one on screen
        this.jumpIn(from);
        break;
      case 'thinking':
        this.#motion.set('thinking');
        this.#timeAnimation(() => this.#land(), 4000);
        break;
      case 'wander':
        this.#gazeTarget = {
          x: Math.random() * innerWidth,
          y: Math.random() * innerHeight,
        };
        this.#requestGaze();
        this.#scheduleWander();
        break;
      case 'idle':
        this.run.update((n) => n + 1);
        this.#requestGaze();
        break;
      case 'blink':
        this.#blink();
        break;
    }
  }

  /**
   * Jumps here with a somersault from `from` (a screen rect: where the
   * mascot was), landing on `to` (default: where it is now; pass it when a
   * parent is still being scaled in). Without `from` it drops in from above.
   * With reduced motion it is simply here.
   */
  jumpIn(
    from: DOMRect | null,
    to: DOMRect = this.#host.getBoundingClientRect(),
  ): void {
    if (!this.enabled()) {
      return;
    }
    this.#stop();
    const rig = this.#host.querySelector<HTMLElement>('.rig');
    const spin = this.#host.querySelector<HTMLElement>('.spin');
    if (
      this.#reducedMotion() ||
      !rig ||
      !spin ||
      typeof this.#host.showPopover !== 'function'
    ) {
      this.#requestGaze();
      return;
    }

    const start = from ?? new DOMRect(to.x, to.y - 120, to.width, to.height);
    const dx = start.x + start.width / 2 - (to.x + to.width / 2);
    const dy = start.y + start.height / 2 - (to.y + to.height / 2);
    const arc = TodoMascotComponent.JUMP_ARC_PX;
    // A ballistic arc: even speed sideways, a parabola up and down
    const path: Keyframe[] = [
      { offset: 0, transform: `translate(${dx}px,${dy}px)` },
      { offset: 0.08, transform: `translate(${dx}px,${dy}px) scale(1.09,.88)` },
    ];
    for (let i = 0; i <= 12; i++) {
      const t = i / 12;
      const x = dx * (1 - t);
      const y = dy * (1 - t) - arc * 4 * t * (1 - t);
      path.push({
        offset: 0.1 + t * 0.7,
        transform: `translate(${x}px, ${y}px) scale(${1 - 0.07 * Math.cos(t * Math.PI)},${1 + 0.08 * Math.cos(t * Math.PI)})`,
      });
    }
    path.push(
      { offset: 0.87, transform: 'scale(1.12, 0.86)' },
      { offset: 0.95, transform: 'scale(.98,1.03)' },
      { offset: 1, transform: 'none' },
    );
    // Rolls the way it flies
    const roll = dx > 0 ? -360 : 360;
    const options = { duration: TodoMascotComponent.JUMP_MS };

    this.#pin(to);
    this.#motion.set('jump');
    this.animationEndsAt.set(Date.now() + options.duration);
    this.#requestGaze();
    this.#flight = [
      rig.animate(path, options),
      spin.animate(
        [
          { transform: 'none', easing: 'ease-in-out' },
          { offset: 0.8, transform: `rotate(${roll}deg)` },
          { transform: `rotate(${roll}deg)` },
        ],
        options,
      ),
    ];
    this.#flight[0].onfinish = (): void => this.#land();
  }
}
