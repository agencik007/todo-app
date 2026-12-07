import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  afterNextRender,
  computed,
  effect,
  inject,
  input,
  signal,
  untracked,
} from '@angular/core';
import { TranslateService } from '@ngx-translate/core';
import { LanguageService } from '../../../../core/services/language.service';
import {
  MascotWeatherReport,
  MascotWeatherService,
} from '../../../../core/services/mascot-weather.service';
import { weatherDescriptionKey } from '../../../../core/services/weather.service';
import { numberFormat } from '../../../../shared/utils/intl.util';

/**
 * The mascot's speech bubble: says the weather every few minutes (see
 * `MascotWeatherService`). Sits beside the add button, outside the mascot
 * (which is hidden from screen readers), so a polite live region can announce
 * it.
 */
@Component({
  selector: 'app-mascot-bubble',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './mascot-bubble.html',
  styleUrl: './mascot-bubble.scss',
  host: {
    '[class.has-mascot]': 'mascot()',
    '(document:keydown.escape)': 'onDismiss()',
  },
})
export class MascotBubbleComponent {
  readonly #destroyRef = inject(DestroyRef);
  readonly #languageService = inject(LanguageService);
  readonly #translate = inject(TranslateService);
  readonly #weather = inject(MascotWeatherService);

  /** Time on screen: at least this, longer for longer texts. */
  static readonly MIN_SHOWN_MS = 6000;
  static readonly MS_PER_CHAR = 60;

  /** The task form is open: the mascot has moved there, so stay quiet. */
  readonly suppressed = input(false);
  /** The character is on the add button (it sits further in on phones). */
  readonly mascot = input(false);

  readonly #shown = signal(false);
  readonly open = computed(() => this.#shown() && !this.suppressed());

  /** The words, kept after closing so the bubble can fade out with them. */
  readonly lines = computed(() => {
    const report = this.#weather.report();
    if (!report) {
      return [];
    }
    return this.#linesFor(report, this.#languageService.currentLang());
  });

  #seenId: number | null = this.#weather.report()?.id ?? null;
  #started = false;
  #timer: ReturnType<typeof setTimeout> | null = null;

  constructor() {
    effect(() => {
      const report = this.#weather.report();
      if (report && report.id !== this.#seenId) {
        this.#seenId = report.id;
        untracked(() => this.#show());
      }
    });
    // Closes with the form, and with the setting
    effect(() => {
      if (this.suppressed() || !this.#weather.enabled()) {
        untracked(() => this.#hide());
      }
    });
    afterNextRender(() => {
      this.#weather.start();
      this.#started = true;
    });
    this.#destroyRef.onDestroy(() => {
      this.#clearTimer();
      if (this.#started) {
        this.#weather.stop();
      }
    });
  }

  #linesFor(report: MascotWeatherReport, lang: string): string[] {
    const t = (key: string, params?: object): string =>
      this.#translate.instant(key, params);
    if (report.kind === 'location') {
      return [t('MASCOT_WEATHER.LOCATION')];
    }
    const degrees = numberFormat(lang, { maximumFractionDigits: 0 });
    const description = t(weatherDescriptionKey(report.weatherCode));
    const lines = [
      t('MASCOT_WEATHER.NOW', {
        temp: degrees.format(Math.round(report.temperature) || 0),
        feelsLike: degrees.format(Math.round(report.feelsLike) || 0),
        description:
          description.charAt(0).toLocaleLowerCase(lang) + description.slice(1),
      }),
    ];
    if (report.tip) {
      lines.push(t(`MASCOT_WEATHER.TIP.${report.tip}`));
    }
    return lines;
  }

  #show(): void {
    if (this.suppressed()) {
      return;
    }
    this.#shown.set(true);
    this.#startTimer();
  }

  #hide(): void {
    this.#clearTimer();
    this.#shown.set(false);
  }

  #startTimer(): void {
    this.#clearTimer();
    const chars = this.lines().join('').length;
    this.#timer = setTimeout(
      () => this.#hide(),
      Math.max(
        MascotBubbleComponent.MIN_SHOWN_MS,
        chars * MascotBubbleComponent.MS_PER_CHAR,
      ),
    );
  }

  #clearTimer(): void {
    if (this.#timer !== null) {
      clearTimeout(this.#timer);
      this.#timer = null;
    }
  }

  /** The pointer rests on the bubble: keep it until it leaves. */
  onHold(held: boolean): void {
    if (!this.open()) {
      return;
    }
    if (held) {
      this.#clearTimer();
    } else {
      this.#startTimer();
    }
  }

  onDismiss(): void {
    if (this.open()) {
      this.#hide();
    }
  }
}
