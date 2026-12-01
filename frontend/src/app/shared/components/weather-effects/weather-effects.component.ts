import { DOCUMENT, isPlatformBrowser } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  effect,
  inject,
  PLATFORM_ID,
  signal,
  untracked,
} from '@angular/core';
import { WeatherType } from '../../../core/models/weather.model';
import { LoginAnimationService } from '../../../core/services/login-animation.service';
import { WeatherService } from '../../../core/services/weather.service';

interface WeatherScene {
  type: WeatherType;
  isDay: boolean;
  hero: HeroKind;
  trailKind: TrailKind;
  trail: TrailBit[];
}

/** What flies along the arc. */
type HeroKind = 'sun' | 'moon' | 'cloud' | 'mist';

/** What the hero leaves behind on its way. */
type TrailKind = 'spark' | 'star' | 'puff' | 'drop' | 'flake' | 'mist';

/**
 * One bit of the trail, passed to CSS as custom properties: `at` (0–1) is
 * where on the arc it is left behind, `size` is 0–1, `dx`/`dy` are -1–1
 * scatter; the SCSS scales them.
 */
interface TrailBit {
  at: number;
  size: number;
  dx: number;
  dy: number;
}

/**
 * Full-screen weather scene played once after every forecast update (and on
 * demand from the widget): in one second the sun, the moon, a cloud or a
 * fog bank rises from the bottom left, sweeps over the screen and sets at the
 * bottom right, leaving sparks, stars, rain, snow or mist behind.
 * Purely decorative: no pointer events, hidden from assistive technology and
 * skipped for reduced motion or a hidden tab.
 */
@Component({
  selector: 'app-weather-effects',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './weather-effects.component.html',
  styleUrl: './weather-effects.component.scss',
})
export class WeatherEffectsComponent {
  readonly #weatherService = inject(WeatherService);
  readonly #loginAnimation = inject(LoginAnimationService);
  readonly #document = inject(DOCUMENT);
  readonly #isBrowser = isPlatformBrowser(inject(PLATFORM_ID));

  /** Keep in sync with `$scene-duration` in the SCSS. */
  static readonly DURATION_MS = 1400;

  readonly scene = signal<WeatherScene | null>(null);

  /** Animation delays (s) of the fading copies that blur the hero's motion. */
  readonly ghostLags = [0.04, 0.08, 0.12, 0.16, 0.2];

  #pending = false;
  #timeoutId: ReturnType<typeof setTimeout> | undefined;

  constructor() {
    // A new forecast or a replay request queues a scene.
    effect(() => {
      this.#weatherService.weather();
      this.#weatherService.replayRequests();
      this.#pending = true;
      untracked(() => this.#playPending());
    });

    // Picked by hand in the dev preview bar: plays right away, even with the
    // effects turned off or reduced motion on, since it was asked for.
    effect(() => {
      const preview = this.#weatherService.previewRequests();
      if (preview) {
        untracked(() => this.#play(preview.type, preview.isDay));
      }
    });

    // Never on top of the login animation: wait until it has finished.
    effect(() => {
      if (!this.#loginAnimation.isAnimating()) {
        untracked(() => this.#playPending());
      }
    });

    inject(DestroyRef).onDestroy(() => clearTimeout(this.#timeoutId));
  }

  #playPending(): void {
    const weather = this.#weatherService.weather();
    const type = this.#weatherService.weatherType();
    if (
      !this.#pending ||
      !weather ||
      !type ||
      this.#loginAnimation.isAnimating()
    ) {
      return;
    }
    this.#pending = false;
    if (this.#canPlay()) {
      this.#play(type, weather.isDay);
    }
  }

  #play(type: WeatherType, isDay: boolean): void {
    clearTimeout(this.#timeoutId);
    // Restart from scratch when a scene is already running.
    this.scene.set(null);
    this.#timeoutId = setTimeout(() => {
      this.scene.set(createScene(type, isDay));
      this.#timeoutId = setTimeout(
        () => this.scene.set(null),
        WeatherEffectsComponent.DURATION_MS,
      );
    });
  }

  #canPlay(): boolean {
    return (
      this.#isBrowser &&
      this.#weatherService.effectsEnabled() &&
      this.#document.visibilityState === 'visible' &&
      !window.matchMedia('(prefers-reduced-motion: reduce)').matches
    );
  }
}

function createScene(type: WeatherType, isDay: boolean): WeatherScene {
  const clearSky = type === 'sunny' || type === 'partly-cloudy';
  const hero: HeroKind = clearSky
    ? isDay
      ? 'sun'
      : 'moon'
    : type === 'foggy'
      ? 'mist'
      : 'cloud';
  const trailKind = clearSky ? (isDay ? 'spark' : 'star') : TRAIL_KIND[type];
  return {
    type,
    isDay,
    hero,
    trailKind,
    trail: createTrail(type === 'stormy' ? 60 : TRAIL_COUNT[trailKind]),
  };
}

const TRAIL_KIND: Record<WeatherType, TrailKind> = {
  sunny: 'spark',
  'partly-cloudy': 'spark',
  cloudy: 'puff',
  rainy: 'drop',
  stormy: 'drop',
  snowy: 'flake',
  foggy: 'mist',
};

const TRAIL_COUNT: Record<TrailKind, number> = {
  spark: 44,
  star: 28,
  puff: 16,
  drop: 46,
  flake: 40,
  mist: 14,
};

/** Spread evenly along the visible part of the arc, with a little jitter. */
function createTrail(count: number): TrailBit[] {
  return Array.from({ length: count }, (_, i) => ({
    at: 0.06 + ((i + Math.random()) / count) * 0.88,
    size: Math.random(),
    dx: Math.random() * 2 - 1,
    dy: Math.random() * 2 - 1,
  }));
}
