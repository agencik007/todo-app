import { DOCUMENT, isPlatformBrowser } from '@angular/common';
import { HttpContext } from '@angular/common/http';
import { inject, Injectable, PLATFORM_ID, signal } from '@angular/core';
import { Router } from '@angular/router';
import { UsersService } from '@api/api/users.service';
import { TranslateService } from '@ngx-translate/core';
import type { Driver, DriveStep, PopoverDOM } from 'driver.js';
import { firstValueFrom } from 'rxjs';
import { SILENT_NOTIFICATIONS } from '../interceptors/notification.interceptor';
import { AuthStore } from '../store/auth.store';
import { aimArrow } from './guided-tour.arrow';
import {
  ResolvedTourStep,
  resolveTourSteps,
  TOUR_STEPS,
} from './guided-tour.steps';
import { LoginAnimationService } from './login-animation.service';

/**
 * The first-sign-in tour: a spotlight walk through the main controls.
 *
 * Only this service knows the library (`driver.js`, loaded on demand so it
 * stays out of the main bundle). Steps and their anchors live in
 * `guided-tour.steps.ts`, the look in `_guided-tour.scss` (`.app-tour`).
 */
@Injectable({
  providedIn: 'root',
})
export class GuidedTourService {
  static readonly POPOVER_CLASS = 'app-tour';
  /** How long an automatic start waits for the page to render its anchors. */
  static readonly READY_TIMEOUT_MS = 5000;
  /** How long an unchanged number of found steps counts as "page is ready". */
  static readonly SETTLE_MS = 1200;
  /** How long the layout must stay still before the open tour re-measures. */
  static readonly LAYOUT_SETTLE_MS = 150;

  readonly #platformId = inject(PLATFORM_ID);
  readonly #document = inject(DOCUMENT);
  readonly #translate = inject(TranslateService);
  readonly #authStore = inject(AuthStore);
  readonly #usersService = inject(UsersService);
  readonly #loginAnimation = inject(LoginAnimationService);
  readonly #router = inject(Router);

  readonly #running = signal(false);
  readonly isRunning = this.#running.asReadonly();

  #driver: Driver | null = null;
  /** The steps of the open tour, as matched to the page when it started. */
  #steps: ResolvedTourStep[] = [];
  /** Stops watching the layout of the open tour. */
  #unwatch: (() => void) | null = null;
  /** Set while the tour is closed only to start again (not "finished"). */
  #restarting = false;
  /** The user the tour was last started for automatically. */
  #autoStartedFor: number | null = null;

  /**
   * Starts the tour for a user who has not finished it yet. Only an explicit
   * `false` counts: a user cached by an older frontend has no flag and must
   * not get a tour. Needs the server to remember that it was seen. Starts at
   * most once per user and page load, so a failed save can't bring it back
   * on the next navigation.
   */
  async startIfNeeded(): Promise<void> {
    const user = this.#authStore.currentUser();
    if (
      !user ||
      user.tourCompleted !== false ||
      user.id === this.#autoStartedFor ||
      !this.#authStore.canWrite()
    ) {
      return;
    }
    this.#autoStartedFor = user.id;
    await this.#run(true, GuidedTourService.READY_TIMEOUT_MS);
  }

  /**
   * Replays the tour (from the settings or the command palette), after going
   * to the task list, where its anchors are. Never changes what the server
   * knows. `stepKey` opens the tour at that step (the dev toolbox's step
   * list); a tour that is already open is closed first. Resolves to whether a
   * tour started: it doesn't when that step has no element on this screen.
   */
  async start(options: { stepKey?: string } = {}): Promise<boolean> {
    this.#driver?.destroy();
    if (!this.#router.url.startsWith('/todos')) {
      await this.#router.navigateByUrl('/todos');
    }
    return this.#run(
      false,
      GuidedTourService.READY_TIMEOUT_MS,
      options.stepKey,
    );
  }

  async #run(
    markAsDone: boolean,
    waitMs: number,
    stepKey?: string,
  ): Promise<boolean> {
    const window = this.#document.defaultView;
    if (!isPlatformBrowser(this.#platformId) || !window || this.#running()) {
      return false;
    }

    // Taken before the first await so a second call can't start a second tour.
    this.#running.set(true);

    const resolved = await this.#resolveWhenReady(window, waitMs);
    // The step the toolbox asked for may be absent on this screen.
    const firstIndex = stepKey
      ? resolved.findIndex(({ def }) => def.key === stepKey)
      : 0;
    if (resolved.length === 0 || firstIndex < 0) {
      this.#running.set(false);
      return false;
    }

    let driverModule: typeof import('driver.js');
    try {
      driverModule = await import('driver.js');
    } catch {
      // Offline with the chunk not cached yet: try again next time.
      this.#running.set(false);
      return false;
    }

    const t = (key: string): string => this.#translate.instant(key);
    const reducedMotion = window.matchMedia(
      '(prefers-reduced-motion: reduce)',
    ).matches;

    this.#steps = resolved;
    const steps: DriveStep[] = resolved.map(({ def, key, element }) => ({
      element,
      popover: {
        title: t(`TOUR.STEPS.${key}.TITLE`),
        description: t(`TOUR.STEPS.${key}.DESCRIPTION`),
        side: def.side,
        align: def.align ?? 'center',
      },
    }));

    this.#driver = driverModule.driver({
      steps,
      popoverClass: GuidedTourService.POPOVER_CLASS,
      showProgress: true,
      progressText: '{{current}} / {{total}}',
      nextBtnText: t('TOUR.NEXT'),
      prevBtnText: t('TOUR.BACK'),
      doneBtnText: t('TOUR.DONE'),
      closeBtnLabel: t('TOUR.CLOSE'),
      animate: !reducedMotion,
      smoothScroll: !reducedMotion,
      allowKeyboardControl: true,
      // A stray click on the dimmed page must not end the tour for good.
      overlayClickBehavior: 'none',
      // No frame around the element (see _guided-tour.scss), so the popover
      // sits right at its edge and the arrow's tip ends there.
      stagePadding: 0,
      stageRadius: 0,
      popoverOffset: 14,
      onPopoverRender: (popover, { driver }) =>
        this.#addSkipButton(popover, driver),
      onPopoverPositioned: (popover, { state }) =>
        aimArrow(popover, state.activeElement, window),
      onDestroyed: (_element, _step, { reason }) => {
        this.#driver = null;
        this.#steps = [];
        this.#unwatch?.();
        this.#unwatch = null;
        this.#running.set(false);
        if (markAsDone && reason !== 'replaced' && !this.#restarting) {
          void this.#markAsDone();
        }
      },
    });
    this.#driver.drive(firstIndex);
    this.#watchLayout(window, markAsDone);
    return true;
  }

  /**
   * The library measures once, a frame after a resize, but the layout can
   * still be moving then (the sidebar's width transition, a breakpoint
   * moving a button, the page zoom changing). Once it has been still for a
   * moment, measure again; and when the elements the steps point at are no
   * longer the ones on the page (a phone's search icon replacing the desktop
   * button), start again from the same step.
   */
  #watchLayout(window: Window, markAsDone: boolean): void {
    let timer: number | undefined;
    const settle = (event?: Event): void => {
      // The popover's own hover transitions are not layout changes.
      if (
        event?.target instanceof Element &&
        event.target.closest('.driver-popover')
      ) {
        return;
      }
      window.clearTimeout(timer);
      timer = window.setTimeout(
        () => void this.#reconcile(window, markAsDone),
        GuidedTourService.LAYOUT_SETTLE_MS,
      );
    };

    window.addEventListener('resize', settle);
    this.#document.addEventListener('transitionend', settle, true);
    this.#unwatch = (): void => {
      window.clearTimeout(timer);
      window.removeEventListener('resize', settle);
      this.#document.removeEventListener('transitionend', settle, true);
    };
  }

  async #reconcile(window: Window, markAsDone: boolean): Promise<void> {
    const driver = this.#driver;
    const index = driver?.getActiveIndex();
    if (!driver || index === undefined || !this.#steps[index]) {
      return;
    }

    const fresh = resolveTourSteps(this.#document, window);
    const unchanged =
      fresh.length === this.#steps.length &&
      fresh.every(
        (step, i) =>
          step.key === this.#steps[i].key &&
          step.element === this.#steps[i].element,
      );
    if (unchanged) {
      driver.refresh();
      return;
    }

    // The same step if it still exists, else the next one that does.
    const order = TOUR_STEPS.map(({ key }) => key);
    const from = order.indexOf(this.#steps[index].def.key);
    const resume = fresh.find(({ def }) => order.indexOf(def.key) >= from);
    this.#restarting = true;
    driver.destroy();
    this.#restarting = false;
    await this.#run(markAsDone, 0, resume?.def.key);
  }

  /**
   * The page renders its anchors a moment after the route changes, and the
   * sign-in animation covers it for a while. Waits (up to `waitMs`) until
   * every step has its element, or until the number of steps has stopped
   * changing for a moment: some steps are legitimately absent (the sidebar
   * on a phone), so "all of them" is not always reachable.
   */
  async #resolveWhenReady(
    window: Window,
    waitMs: number,
  ): Promise<ResolvedTourStep[]> {
    const startedAt = Date.now();
    let lastCount = -1;
    let stableSince = startedAt;

    for (;;) {
      const now = Date.now();
      const resolved = this.#loginAnimation.isAnimating()
        ? []
        : resolveTourSteps(this.#document, window);

      if (resolved.length === TOUR_STEPS.length || now - startedAt >= waitMs) {
        return resolved;
      }
      if (resolved.length !== lastCount) {
        lastCount = resolved.length;
        stableSince = now;
      } else if (
        resolved.length > 0 &&
        now - stableSince >= GuidedTourService.SETTLE_MS
      ) {
        return resolved;
      }
      await new Promise((resolve) => setTimeout(resolve, 200));
    }
  }

  /** Esc and the X already close it; a text button is easier to find. */
  #addSkipButton(popover: PopoverDOM, driver: Driver): void {
    popover.footerButtons.querySelector('.app-tour-skip')?.remove();
    if (driver.isLastStep()) {
      return;
    }

    const skip = this.#document.createElement('button');
    skip.type = 'button';
    skip.className = 'driver-popover-footer-btn app-tour-skip';
    skip.textContent = this.#translate.instant('TOUR.SKIP');
    skip.addEventListener('click', () => driver.destroy());
    popover.footerButtons.prepend(skip);
  }

  /** The tour is not critical: a failure is silent and it simply shows again. */
  async #markAsDone(): Promise<void> {
    try {
      const user = await firstValueFrom(
        this.#usersService.completeTourUsersMeTourPost('body', false, {
          context: new HttpContext().set(SILENT_NOTIFICATIONS, true),
        }),
      );
      await this.#authStore.setUser(user);
    } catch {
      // Nothing to do: see above.
    }
  }
}
