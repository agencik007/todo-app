import type { Signal } from '@angular/core';

/** A point on the screen in client coordinates. */
interface Point {
  x: number;
  y: number;
}

interface GazeTarget {
  state: Signal<string>;
  enabled: Signal<boolean>;
  guide: Signal<HTMLInputElement | null>;
  submitTarget: Signal<HTMLElement | null>;
}

/** DOM measurements and eye movements stay outside Angular change detection. */
export class MascotGaze {
  readonly #host: HTMLElement;
  readonly #view: GazeTarget;
  readonly #reducedMotion: () => boolean;
  /** Scale the virtual viewing distance with the face, including browser zoom. */
  static readonly GAZE_DEPTH_IN_EYE_HEIGHTS = 2.8;
  /** With no pointer, focus or touch for this long, the eyes look around. */
  static readonly WANDER_AFTER_MS = 4000;
  /** The guide points this far into the field, where its text starts. */
  static readonly POINT_INTO_FIELD_PX = 28;

  #blinks: Animation[] = [];
  /** Where the eyes look; null is straight ahead, at the user. */
  #gazeTarget: Point | null = null;
  #gazeFrame = 0;
  #lastSample: Point | null = null;
  #sampleTime = 0;
  #bounds: DOMRect | null = null;
  /** When the pointer, a touch or the focus last gave the eyes a target. */
  #lastLookAt = 0;
  #wanderTimer: ReturnType<typeof setTimeout> | null = null;

  /** Measures the text before the caret in the guided field. */
  #textMeasure: CanvasRenderingContext2D | null = null;

  constructor(
    host: HTMLElement,
    view: GazeTarget,
    reducedMotion: () => boolean,
  ) {
    this.#host = host;
    this.#view = view;
    this.#reducedMotion = reducedMotion;
  }

  stop(): void {
    this.#clearWanderTimer();
    this.cancelBlink();
    cancelAnimationFrame(this.#gazeFrame);
    this.#gazeFrame = 0;
    this.#gazeTarget = null;
    this.#lastSample = null;
    this.#bounds = null;
  }
  start(): void {
    this.request();
    if (!this.#view.guide()) this.#scheduleWander();
  }
  wander(): void {
    this.#gazeTarget = {
      x: Math.random() * innerWidth,
      y: Math.random() * innerHeight,
    };
    this.request();
    this.#scheduleWander();
  }
  cancelBlink(): void {
    for (const blink of this.#blinks) blink.cancel();
    this.#blinks = [];
  }
  blink(): void {
    this.cancelBlink();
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

  lookAt(target: Point | null): void {
    this.#gazeTarget = target;
    this.#lastLookAt = performance.now();
    // A guide only has eyes for its field
    if (!this.#view.guide()) {
      this.request();
    }
  }

  bounds(): DOMRect {
    return (this.#bounds ??= this.#host.getBoundingClientRect());
  }

  request(): void {
    if (this.#view.enabled() && !this.#gazeFrame) {
      this.#gazeFrame = requestAnimationFrame(() => {
        this.#aimEyes();
        this.#bounds = null;
      });
    }
  }

  #aimEyes(): void {
    this.#gazeFrame = 0;
    const field = this.#view.guide();
    const eyes = Array.from(this.#host.querySelectorAll<HTMLElement>('.eye'));
    const flying =
      this.#view.state() === 'trip' || this.#view.state() === 'jump';

    // All reads before any write, so the frame lays out once
    const button =
      this.#view.state() === 'urging'
        ? this.#view.submitTarget()?.getBoundingClientRect()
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
      this.#host.closest('button')?.disabled
        ? []
        : eyes.map((eye) => eye.getBoundingClientRect());
    if (!field && this.#view.state() === 'idle' && this.#view.enabled()) {
      const rect = this.bounds();
      const dx = target ? target.x - rect.left - rect.width / 2 : 0;
      const dy = target ? target.y - rect.top - rect.height / 2 : 0;
      const proximity =
        target && !this.#reducedMotion()
          ? Math.max(0, 1 - Math.hypot(dx, dy) / (rect.width * 2.2 || 1))
          : 0;
      // Measure one sample per rendered frame. Fast passes near the face
      // raise the hands sooner, while the irises keep their fixed travel limits.
      const now = performance.now();
      const elapsed = now - this.#sampleTime;
      const speed =
        this.#lastSample && target && elapsed > 0 && elapsed < 100
          ? Math.hypot(
              target.x - this.#lastSample.x,
              target.y - this.#lastSample.y,
            ) / elapsed
          : 0;
      this.#lastSample = target;
      this.#sampleTime = now;
      const alert = proximity * Math.min(speed / 1.6, 1);
      this.#host.style.setProperty('--reaction-time', 185 - alert * 105 + 'ms');
      this.#host.style.setProperty(
        '--lean',
        `${((proximity * dx) / (rect.width || 1)) * 9}deg`,
      );
      this.#host.style.setProperty(
        '--reach',
        `${38 + proximity * 26 + alert * 18}deg`,
      );
      this.#host.style.setProperty(
        '--interest',
        String(1 + proximity * 0.16 + alert * 0.12),
      );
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
        eye.style.removeProperty('--look-x');
        eye.style.removeProperty('--look-y');
        return;
      }
      const dx = target.x - (rect.left + rect.width / 2);
      const dy = target.y - (rect.top + rect.height / 2);
      // Only a direction is shared with CSS. The iris never inherits a
      // screen-space displacement, even while the face is moving or scaled.
      const depth = rect.height * MascotGaze.GAZE_DEPTH_IN_EYE_HEIGHTS;
      const slant = Math.hypot(dx, dy, depth) || 1;
      eye.style.setProperty('--look-x', String(dx / slant));
      eye.style.setProperty('--look-y', String(dy / slant));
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
    const dx = rect.left + MascotGaze.POINT_INTO_FIELD_PX - (host.left - 1);
    const dy = rect.top + rect.height / 2 - (host.top + 25);
    const turn = (Math.atan2(-dx, dy) * 180) / Math.PI;
    return Math.min(Math.max(turn, 0), 170);
  }

  /** Quick glances around the screen, now and then back at the user. */
  #scheduleWander(delay = MascotGaze.WANDER_AFTER_MS): void {
    this.#clearWanderTimer();
    this.#wanderTimer = setTimeout(() => {
      const quiet = performance.now() - this.#lastLookAt;
      if (quiet < MascotGaze.WANDER_AFTER_MS) {
        this.#scheduleWander(MascotGaze.WANDER_AFTER_MS - quiet);
        return;
      }
      if (
        !document.hidden &&
        this.#view.enabled() &&
        !this.#reducedMotion() &&
        this.#view.state() === 'idle' &&
        !this.#view.guide()
      ) {
        this.#gazeTarget =
          Math.random() < 0.3
            ? null
            : {
                x: Math.random() * innerWidth,
                y: Math.random() * innerHeight,
              };
        this.request();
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
}
