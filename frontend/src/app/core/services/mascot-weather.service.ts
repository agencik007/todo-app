import { DOCUMENT } from '@angular/common';
import { computed, inject, Injectable, signal } from '@angular/core';
import { CurrentWeather, WeatherForecast } from '../models/weather.model';
import { toWeatherType, WeatherService } from './weather.service';

/** The weather the mascot keeps up while it lasts. */
export type MascotWeatherScene = 'rain' | 'storm' | 'snow';

/** A short piece of advice under the weather line, as an i18n key suffix. */
export type MascotWeatherTip =
  'UMBRELLA' | 'RAIN_SOON' | 'UV' | 'FREEZING' | 'HOT' | 'WINDY';

/** What the speech bubble says; the bubble turns it into text. */
export type MascotWeatherReport =
  | {
      id: number;
      kind: 'weather';
      weatherCode: number;
      temperature: number;
      feelsLike: number;
      tip: MascotWeatherTip | null;
    }
  | { id: number; kind: 'location' };

/** A scene asked for by hand in the dev-only preview bar. */
export type MascotWeatherPreview =
  MascotWeatherScene | 'sun' | 'bubble' | 'real';

/** The mascot's sun scene: the sun, the shades and, when hot, the sweat. */
export interface MascotSunScene {
  /** A new number for each scene, so the mascot can tell them apart. */
  id: number;
  sweat: boolean;
}

/**
 * The mascot tells the weather: it keeps up rain, storm or snow while they
 * last, and every few minutes says the current weather in a speech bubble
 * (with a sun scene when it is sunny). Runs only while a bubble is on screen
 * (`start()` / `stop()`); the forecast itself comes from `WeatherService`.
 */
@Injectable({
  providedIn: 'root',
})
export class MascotWeatherService {
  readonly #document = inject(DOCUMENT);
  readonly #weather = inject(WeatherService);

  static readonly ENABLED_STORAGE_KEY = 'weather_effects_enabled';
  /** From the start of one report to the start of the next. */
  static readonly REPORT_EVERY_MS = 5 * 60 * 1000;
  /**
   * The first report after the list opens or the switch is turned on: long
   * enough for the forecast to arrive.
   */
  static readonly FIRST_REPORT_MS = 8000;
  /**
   * A report that had to wait (hidden tab, open dialog such as Settings,
   * forecast not there yet) tries again soon, so it lands right after the
   * obstacle is gone and not a long while later.
   */
  static readonly RETRY_MS = 2000;
  static readonly REFRESH_EVERY_MS = 30 * 60 * 1000;
  /** From this feels-like temperature (°C) the sun makes it sweat. */
  static readonly SWEAT_FROM_C = 22;
  static readonly MIN_RAIN_CHANCE = 50;

  readonly #enabled = signal(this.#loadEnabled());
  /** Setting: the bubble and the weather scenes (one switch). */
  readonly enabled = this.#enabled.asReadonly();

  readonly #sample = signal<CurrentWeather | null>(null);
  readonly #report = signal<MascotWeatherReport | null>(null);
  /** The latest thing to say; a new object (and id) for each report. */
  readonly report = this.#report.asReadonly();

  readonly #sun = signal<MascotSunScene | null>(null);
  /** The latest sun scene to play; a new object for each one. */
  readonly sun = this.#sun.asReadonly();

  /** The scene to keep up now, from the weather outside. */
  readonly ambient = computed<MascotWeatherScene | null>(() => {
    const current = this.#sample() ?? this.#weather.weather();
    if (!this.#enabled() || !current) {
      return null;
    }
    switch (toWeatherType(current.weatherCode)) {
      case 'rainy':
        return 'rain';
      case 'stormy':
        return 'storm';
      case 'snowy':
        return 'snow';
      default:
        return null;
    }
  });

  readonly gesture = computed(() => {
    const current = this.#sample() ?? this.#weather.weather();
    if (!this.enabled() || !current) return null;
    if (this.ambient() === 'storm') return 'thunder';
    if (this.ambient() === 'snow') return 'snowman';
    if (this.ambient() === 'rain') return 'umbrella';
    if (current.windSpeed >= 40) return 'wind';
    if (current.apparentTemperature <= 0) return 'frost';
    if (current.apparentTemperature >= 28) return 'fan';
    return null;
  });
  #users = 0;
  #nextId = 0;
  #reportTimer: ReturnType<typeof setTimeout> | null = null;
  #refreshTimer: ReturnType<typeof setInterval> | null = null;
  /** The "set your city" hint is shown once per visit, not every 5 minutes. */
  #askedForLocation = false;

  setEnabled(enabled: boolean): void {
    const turnedOn = enabled && !this.#enabled();
    this.#enabled.set(enabled);
    if (turnedOn && this.#users > 0) {
      this.#refresh();
      this.#scheduleReport(MascotWeatherService.FIRST_REPORT_MS);
    }
    try {
      localStorage.setItem(
        MascotWeatherService.ENABLED_STORAGE_KEY,
        String(enabled),
      );
    } catch {
      // Storage blocked: the choice lasts until the page is closed.
    }
  }

  /** A bubble is on screen: load the forecast (if on) and start the reports. */
  start(): void {
    this.#users++;
    if (this.#users > 1) {
      return;
    }
    this.#refresh();
    this.#refreshTimer = setInterval(
      () => this.#refresh(),
      MascotWeatherService.REFRESH_EVERY_MS,
    );
    // Browsers throttle timers in background tabs: catch up when shown.
    this.#document.addEventListener('visibilitychange', this.#onVisible);
    this.#scheduleReport(MascotWeatherService.FIRST_REPORT_MS);
  }

  stop(): void {
    this.#users = Math.max(0, this.#users - 1);
    if (this.#users > 0) {
      return;
    }
    if (this.#reportTimer !== null) {
      clearTimeout(this.#reportTimer);
      this.#reportTimer = null;
    }
    if (this.#refreshTimer !== null) {
      clearInterval(this.#refreshTimer);
      this.#refreshTimer = null;
    }
    this.#document.removeEventListener('visibilitychange', this.#onVisible);
  }

  /** Plays a scene on demand, for the dev-only preview bar. */
  preview(scene: MascotWeatherPreview): void {
    this.#sample.set(scene === 'real' ? null : sampleWeather(scene));
    this.#announce();
  }

  #onVisible = (): void => {
    if (
      this.#document.visibilityState === 'visible' &&
      Date.now() - this.#weather.lastFetchAt >=
        MascotWeatherService.REFRESH_EVERY_MS
    ) {
      this.#refresh();
    }
  };

  /** Off means no forecast request and no question about the location. */
  #refresh(): void {
    if (this.#enabled()) {
      this.#weather.refresh();
    }
  }

  #scheduleReport(delay: number): void {
    if (this.#reportTimer !== null) {
      clearTimeout(this.#reportTimer);
    }
    this.#reportTimer = setTimeout(() => {
      if (!this.#enabled()) {
        this.#scheduleReport(MascotWeatherService.REPORT_EVERY_MS);
      } else if (this.#canSpeak() && this.#announce()) {
        this.#scheduleReport(MascotWeatherService.REPORT_EVERY_MS);
      } else {
        this.#scheduleReport(MascotWeatherService.RETRY_MS);
      }
    }, delay);
  }

  /** Nobody to hear it in a hidden tab, and a dialog would cover the bubble. */
  #canSpeak(): boolean {
    return (
      !this.#document.hidden &&
      !this.#document.querySelector('.p-dialog-mask, .p-overlay-mask')
    );
  }

  /**
   * Says the weather. False when there is nothing to say yet (the forecast is
   * still on its way, or the device is offline), so the caller tries again
   * soon instead of waiting a whole interval.
   */
  #announce(): boolean {
    const sample = this.#sample();
    const current = sample ?? this.#weather.weather();
    if (!current) {
      if (!this.#weather.needsLocation()) {
        return false;
      }
      if (!this.#askedForLocation) {
        this.#askedForLocation = true;
        this.#report.set({ id: ++this.#nextId, kind: 'location' });
      }
      return true;
    }
    const forecast = sample ? null : this.#weather.forecast();
    this.#report.set({
      id: ++this.#nextId,
      kind: 'weather',
      weatherCode: current.weatherCode,
      temperature: current.temperature,
      feelsLike: current.apparentTemperature,
      tip: tipFor(current, forecast),
    });
    if (current.isDay && current.weatherCode <= 1) {
      this.#sun.set({
        id: this.#nextId,
        sweat: current.apparentTemperature >= MascotWeatherService.SWEAT_FROM_C,
      });
    }
    return true;
  }

  #loadEnabled(): boolean {
    try {
      return (
        localStorage.getItem(MascotWeatherService.ENABLED_STORAGE_KEY) !==
        'false'
      );
    } catch {
      return true;
    }
  }
}

/** The one thing worth adding to the weather line, if anything. */
function tipFor(
  current: CurrentWeather,
  forecast: WeatherForecast | null,
): MascotWeatherTip | null {
  const type = toWeatherType(current.weatherCode);
  if (type === 'rainy' || type === 'stormy') {
    return 'UMBRELLA';
  }
  const rainSoon = forecast?.hourly
    .slice(1, 4)
    .some(
      (hour) =>
        (hour.precipitationProbability ?? 0) >=
        MascotWeatherService.MIN_RAIN_CHANCE,
    );
  if (rainSoon) {
    return 'RAIN_SOON';
  }
  if (current.temperature <= 0) {
    return 'FREEZING';
  }
  if (current.apparentTemperature >= 28) {
    return 'HOT';
  }
  if (current.windSpeed >= 40) {
    return 'WINDY';
  }
  if (current.isDay && (forecast?.daily[0]?.uvIndexMax ?? 0) >= 6) {
    return 'UV';
  }
  return null;
}

/** Made-up conditions for the preview bar. */
function sampleWeather(
  scene: Exclude<MascotWeatherPreview, 'real'>,
): CurrentWeather {
  const [weatherCode, temperature, apparentTemperature] = {
    rain: [63, 12, 10],
    storm: [95, 19, 18],
    snow: [73, -2, -6],
    sun: [0, 27, 29],
    bubble: [2, 18, 16],
  }[scene];
  return {
    temperature,
    apparentTemperature,
    humidity: 60,
    precipitation: 0,
    cloudCover: 40,
    pressure: 1015,
    windSpeed: 12,
    windGusts: 20,
    windDirection: 180,
    weatherCode,
    isDay: true,
  };
}
