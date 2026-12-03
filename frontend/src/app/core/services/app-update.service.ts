import { DOCUMENT, isPlatformBrowser } from '@angular/common';
import {
  ApplicationRef,
  DestroyRef,
  inject,
  Injectable,
  PLATFORM_ID,
} from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { SwUpdate } from '@angular/service-worker';
import { TranslateService } from '@ngx-translate/core';
import { MessageService } from 'primeng/api';
import { filter, first, fromEvent, interval, merge } from 'rxjs';
import { environment } from '../../../environments/environment';

/**
 * Keeps the app on the latest release when the Angular service worker is on.
 *
 * The service worker downloads a new version in the background after each
 * deploy; this service offers a reload once it is ready (never reloads on its
 * own, which would lose unsaved input), checks for updates periodically
 * because an installed app can stay open for days, and asks for a reload when
 * the cached version is broken beyond repair.
 */
@Injectable({
  providedIn: 'root',
})
export class AppUpdateService {
  readonly #swUpdate = inject(SwUpdate);
  readonly #messageService = inject(MessageService);
  readonly #translate = inject(TranslateService);
  readonly #appRef = inject(ApplicationRef);
  readonly #destroyRef = inject(DestroyRef);
  readonly #document = inject(DOCUMENT);
  readonly #platformId = inject(PLATFORM_ID);

  static readonly TOAST_KEY = 'app-update';
  static readonly CHECK_INTERVAL_MS = 6 * 60 * 60 * 1000;

  #showReloadToast(summaryKey: string, detailKey: string): void {
    this.#messageService.clear(AppUpdateService.TOAST_KEY);
    this.#messageService.add({
      key: AppUpdateService.TOAST_KEY,
      severity: 'info',
      summary: this.#translate.instant(summaryKey),
      detail: this.#translate.instant(detailKey),
      sticky: true,
      closable: true,
    });
  }

  #checkForUpdate(): void {
    this.#swUpdate
      .checkForUpdate()
      .catch((error: unknown) =>
        console.error('Service worker update check failed', error),
      );
  }

  /**
   * Removes a service worker that a production build left on this origin.
   *
   * The e2e stack serves its production image on the same localhost:4200 as
   * `ng serve`. A tab open during a test run installs that build's worker,
   * which then keeps answering with its cached app (no dev tools, no PrimeNG
   * license) until it updates itself. The dev build never registers a worker,
   * and without this it wouldn't remove one either.
   */
  async #removeLeftoverWorker(): Promise<void> {
    const view = this.#document.defaultView;
    const serviceWorker = view?.navigator.serviceWorker;
    if (!view || !serviceWorker) {
      return;
    }

    const registrations = await serviceWorker.getRegistrations();
    const removed = await Promise.all(
      registrations.map((registration) => registration.unregister()),
    );
    // The worker's caches outlive it: drop them, as its own kill switch does.
    const cacheNames = (await view.caches?.keys()) ?? [];
    await Promise.all(
      cacheNames
        .filter((name) => name.startsWith('ngsw:'))
        .map((name) => view.caches.delete(name)),
    );
    // This page came from the worker's cache and may be stale: load it again.
    // Unregistering takes effect at once, so the reload goes to the network.
    if (serviceWorker.controller && removed.includes(true)) {
      this.reload();
    }
  }

  /**
   * Subscribes to service worker events. On the server it does nothing; in dev
   * it removes a leftover service worker instead.
   */
  init(): void {
    if (!environment.serviceWorker) {
      if (isPlatformBrowser(this.#platformId)) {
        this.#removeLeftoverWorker().catch((error: unknown) =>
          console.error('Removing the leftover service worker failed', error),
        );
      }
      return;
    }
    if (!this.#swUpdate.isEnabled) {
      return;
    }

    this.#swUpdate.versionUpdates
      .pipe(takeUntilDestroyed(this.#destroyRef))
      .subscribe((event) => {
        if (event.type === 'VERSION_READY') {
          this.#showReloadToast(
            'PWA.UPDATE_READY_SUMMARY',
            'PWA.UPDATE_READY_DETAIL',
          );
        } else if (event.type === 'VERSION_INSTALLATION_FAILED') {
          // The current version keeps working; the next check retries.
          console.error('Installing the new app version failed', event.error);
        }
      });

    this.#swUpdate.unrecoverable
      .pipe(takeUntilDestroyed(this.#destroyRef))
      .subscribe(() =>
        this.#showReloadToast(
          'PWA.UNRECOVERABLE_SUMMARY',
          'PWA.UNRECOVERABLE_DETAIL',
        ),
      );

    // Start polling only once the app is stable, so it doesn't delay startup.
    this.#appRef.isStable
      .pipe(first(Boolean), takeUntilDestroyed(this.#destroyRef))
      .subscribe(() =>
        merge(
          interval(AppUpdateService.CHECK_INTERVAL_MS),
          fromEvent(this.#document, 'visibilitychange').pipe(
            filter(() => this.#document.visibilityState === 'visible'),
          ),
        )
          .pipe(takeUntilDestroyed(this.#destroyRef))
          .subscribe(() => this.#checkForUpdate()),
      );
  }

  reload(): void {
    this.#document.location.reload();
  }
}
