import {
  ChangeDetectionStrategy,
  Component,
  computed,
  ElementRef,
  inject,
  input,
  output,
  signal,
  viewChild,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import { TranslatePipe, TranslateService } from '@ngx-translate/core';
import { DatePicker } from 'primeng/datepicker';
import { FocusTrap } from 'primeng/focustrap';
import { Popover } from 'primeng/popover';
import { LanguageService } from '../../../../core/services/language.service';
import {
  addDays,
  DUE_TIME_PRESETS,
  formatDueFull,
  formatDueLabel,
  formatTime,
  fromIsoDate,
  fromTimeString,
  toIsoDate,
  toTimeString,
} from '../../utils/due-date.util';

/** What "Other…" starts from when the task has no time yet. */
const CUSTOM_TIME_START = '12:00';

/** Keeps the picker's value stable while other inputs change. */
const sameInstant = (a: Date | null, b: Date | null): boolean =>
  a?.getTime() === b?.getTime();

/**
 * The due date and its optional time as one field: a trigger that opens a panel
 * with a calendar and the time choices. Holds no value of its own.
 */
@Component({
  selector: 'app-due-date-field',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, DatePicker, FocusTrap, Popover, TranslatePipe],
  templateUrl: './due-date-field.html',
  styleUrl: './due-date-field.scss',
})
export class DueDateFieldComponent {
  readonly #language = inject(LanguageService);
  readonly #translate = inject(TranslateService);

  /** `YYYY-MM-DD`. */
  date = input<string | null>(null);
  /** `HH:MM`; only meaningful with a date. */
  time = input<string | null>(null);
  /** Id of the trigger, for the field's label. */
  inputId = input.required<string>();

  /** `null` clears the whole due moment. */
  dateChange = output<string | null>();
  /** `null` removes the time and keeps the date. */
  timeChange = output<string | null>();

  readonly trigger =
    viewChild.required<ElementRef<HTMLButtonElement>>('trigger');
  readonly panel = viewChild<ElementRef<HTMLElement>>('panel');

  readonly open = signal(false);
  /** "Other…" was chosen while the panel is open. */
  readonly customRequested = signal(false);

  /** The pickers hold `Date`s; the inputs are the API's strings. */
  readonly dateValue = computed(
    () => {
      const iso = this.date();
      return iso ? fromIsoDate(iso) : null;
    },
    { equal: sameInstant },
  );

  readonly timeValue = computed(
    () => {
      const time = this.time();
      return time ? fromTimeString(time) : null;
    },
    { equal: sameInstant },
  );

  readonly hourFormat = computed(() =>
    this.#language.currentLang() === 'pl' ? '24' : '12',
  );

  /** Bound by hand: the calendar kept Sunday under the Polish PrimeNG strings. */
  readonly firstDayOfWeek = computed(() =>
    this.#language.currentLang() === 'pl' ? 1 : 0,
  );

  readonly presets = computed(() => {
    const lang = this.#language.currentLang();
    return DUE_TIME_PRESETS.map((time) => ({
      time,
      label: formatTime(time, lang),
    }));
  });

  /** A time none of the presets stands for. */
  readonly hasOtherTime = computed(() => {
    const time = this.time();
    return !!time && !DUE_TIME_PRESETS.includes(time);
  });

  readonly showCustomTime = computed(
    () => !!this.time() && (this.customRequested() || this.hasOtherTime()),
  );

  /** The field's text, worded like the due chip on the list. */
  readonly text = computed(() => {
    const lang = this.#language.currentLang();
    const date = this.date();
    if (!date) return null;
    return formatDueLabel(date, this.time(), new Date(), lang, {
      today: this.#translate.instant('TODOS.LIST.DUE_TODAY'),
      tomorrow: this.#translate.instant('TODOS.LIST.DUE_TOMORROW'),
      yesterday: this.#translate.instant('TODOS.LIST.DUE_YESTERDAY'),
    });
  });

  readonly fullText = computed(() => {
    const lang = this.#language.currentLang();
    const date = this.date();
    return date ? formatDueFull(date, this.time(), lang) : null;
  });

  readonly accessibleName = computed(() => {
    this.#language.currentLang();
    const label = this.#translate.instant('TODOS.FORM.FIELD_DUE_DATE');
    const value =
      this.text() ??
      this.#translate.instant('TODOS.FORM.FIELD_DUE_DATE_PLACEHOLDER');
    return `${label}: ${value}`;
  });

  onShow(): void {
    this.open.set(true);
    // The panel sits at the end of the document, so Tab would never reach it.
    const panel = this.panel()?.nativeElement;
    const day =
      panel?.querySelector<HTMLElement>('.p-datepicker-day-selected') ??
      panel?.querySelector<HTMLElement>(
        '.p-datepicker-today .p-datepicker-day',
      );
    // An inline calendar gives no day a tab stop until a key moves between them.
    if (day) day.tabIndex = 0;
    (day ?? panel)?.focus({ preventScroll: true });
  }

  onHide(): void {
    this.open.set(false);
    this.customRequested.set(false);
    const active = document.activeElement;
    // A click on another control keeps the focus it just took.
    if (
      !active ||
      active === document.body ||
      this.panel()?.nativeElement.contains(active)
    ) {
      this.trigger().nativeElement.focus({ preventScroll: true });
    }
  }

  onDateSelect(date: Date | null): void {
    this.dateChange.emit(date ? toIsoDate(date) : null);
  }

  /** Sets the date to today (0) or tomorrow (1); the time stays. */
  onQuickDate(offsetDays: 0 | 1): void {
    this.dateChange.emit(addDays(toIsoDate(new Date()), offsetDays));
  }

  onPresetTime(time: string | null): void {
    this.customRequested.set(false);
    this.timeChange.emit(time);
  }

  onOtherTime(): void {
    this.customRequested.set(true);
    if (!this.time()) this.timeChange.emit(CUSTOM_TIME_START);
  }

  onCustomTime(date: Date | null): void {
    if (!date) return;
    // Stays open even when the steppers pass a preset's time.
    this.customRequested.set(true);
    this.timeChange.emit(toTimeString(date));
  }

  onClear(): void {
    this.dateChange.emit(null);
    this.trigger().nativeElement.focus();
  }
}
