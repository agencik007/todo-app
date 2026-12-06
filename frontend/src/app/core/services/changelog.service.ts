import { DOCUMENT } from '@angular/common';
import { computed, inject, Injectable, signal } from '@angular/core';
import {
  ArchiveEntry,
  LocalizedText,
  Release,
  ReleaseCatalog,
} from '../changelog/release.model';
import { compareVersions, isVersion } from '../changelog/release.util';
import catalogJson from '../changelog/releases.json';
import { LanguageService } from './language.service';

const catalog: ReleaseCatalog = catalogJson;

/**
 * What changed in the app, and whether this browser has seen it yet.
 *
 * The release notes are bundled with the build (`releases.json`), so they work
 * offline and describe exactly the code that is running. The newest release's
 * number is the app version. The last version the user acknowledged is kept in
 * `localStorage`; the update banner shows while the running version is newer,
 * and closing it (or opening the history) acknowledges it. The stored number is
 * never lowered, so rolling a deploy back doesn't bring old banners back.
 */
@Injectable({
  providedIn: 'root',
})
export class ChangelogService {
  static readonly STORAGE_KEY = 'changelog_seen_version';

  readonly #window = inject(DOCUMENT).defaultView;
  readonly #language = inject(LanguageService);

  readonly releases: readonly Release[] = catalog.releases;
  readonly archive: readonly ArchiveEntry[] = catalog.archive;
  /** The newest release: the version of the running app. */
  readonly latest: Release = catalog.releases[0];
  readonly currentVersion = this.latest.version;

  /** The release notes' language: Polish for Polish, English for anything else. */
  readonly lang = computed<keyof LocalizedText>(() =>
    this.#language.currentLang() === 'pl' ? 'pl' : 'en',
  );

  /** `undefined` until `init()` has read the storage (never on the server). */
  readonly #seenVersion = signal<string | undefined>(undefined);
  readonly #historyOpen = signal(false);
  readonly #newerThan = signal<string | null>(null);

  readonly showBanner = computed(() => {
    const seen = this.#seenVersion();
    return seen !== undefined && compareVersions(this.currentVersion, seen) > 0;
  });
  readonly historyOpen = this.#historyOpen.asReadonly();

  /**
   * Reads the acknowledged version and follows other tabs. Call it in the
   * browser after hydration. A first visit (nothing stored, or something that
   * isn't a version) starts from the running version without a banner.
   */
  init(): void {
    const stored = this.#read();
    if (isVersion(stored)) {
      this.#seenVersion.set(stored);
    } else {
      this.#seenVersion.set(this.currentVersion);
      this.#write(this.currentVersion);
    }

    this.#window?.addEventListener('storage', (event) => {
      if (
        event.key === ChangelogService.STORAGE_KEY &&
        isVersion(event.newValue)
      ) {
        this.#raiseSeenVersion(event.newValue, false);
      }
    });
  }

  /** Whether a release is newer than what the user had seen when they opened the history. */
  isNew(release: Release): boolean {
    const since = this.#newerThan();
    return since !== null && compareVersions(release.version, since) > 0;
  }

  /** Acknowledges the running version. */
  dismiss(): void {
    this.#raiseSeenVersion(this.currentVersion, true);
  }

  openHistory(): void {
    this.#newerThan.set(this.#seenVersion() ?? this.currentVersion);
    this.#historyOpen.set(true);
    this.dismiss();
  }

  closeHistory(): void {
    this.#historyOpen.set(false);
    this.#newerThan.set(null);
  }

  #raiseSeenVersion(version: string, persist: boolean): void {
    const seen = this.#seenVersion();
    if (seen !== undefined && compareVersions(version, seen) <= 0) {
      return;
    }
    this.#seenVersion.set(version);
    if (persist) {
      this.#write(version);
    }
  }

  #read(): string | null {
    try {
      return (
        this.#window?.localStorage.getItem(ChangelogService.STORAGE_KEY) ?? null
      );
    } catch {
      return null;
    }
  }

  #write(version: string): void {
    try {
      this.#window?.localStorage.setItem(ChangelogService.STORAGE_KEY, version);
    } catch {
      // Storage blocked: the acknowledgement lasts until the page is closed.
    }
  }
}
