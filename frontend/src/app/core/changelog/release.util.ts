import { dateTimeFormat } from '../../shared/utils/intl.util';

const VERSION_PATTERN = /^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$/;

/** Whether the value is a `MAJOR.MINOR.PATCH` string. */
export function isVersion(value: unknown): value is string {
  return typeof value === 'string' && VERSION_PATTERN.test(value);
}

/**
 * Compares two versions component by component, as numbers (`1.10.0` is newer
 * than `1.9.0`). Negative when `a` is older, positive when it is newer.
 */
export function compareVersions(a: string, b: string): number {
  const left = a.split('.').map(Number);
  const right = b.split('.').map(Number);
  for (let i = 0; i < 3; i++) {
    if (left[i] !== right[i]) {
      return left[i] - right[i];
    }
  }
  return 0;
}

/** `2026-12-06` as a long date in the given language (the day, not shifted by the time zone). */
export function formatReleaseDate(date: string, lang: string): string {
  return dateTimeFormat(lang, { dateStyle: 'long', timeZone: 'UTC' }).format(
    new Date(`${date}T00:00:00Z`),
  );
}
