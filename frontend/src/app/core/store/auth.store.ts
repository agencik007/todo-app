import { HttpContext, HttpErrorResponse } from '@angular/common/http';
import {
  computed,
  effect,
  inject,
  Injectable,
  signal,
  untracked,
} from '@angular/core';
import { Router } from '@angular/router';
import { UserResponse as User } from '@api';
import { UsersService } from '@api/api/users.service';
import { firstValueFrom, switchMap } from 'rxjs';
import { AuthService } from '../../features/auth/services/auth.service';
import { SILENT_NOTIFICATIONS } from '../interceptors/notification.interceptor';
import { IndexedDbService } from '../services/indexed-db.service';
import { LanguageService } from '../services/language.service';
import { NetworkStatusService } from '../services/network-status.service';
import { OfflineDataService } from '../services/offline-data.service';
import { PushNotificationsService } from '../services/push-notifications.service';
import { isServerUnreachable } from '../utils/network-error.util';

/**
 * AuthStore - Centralized authentication state management using Angular Signals.
 *
 * This store manages:
 * - Current user data
 * - Authentication status
 * - User avatar
 * - Loading and error states
 * - Language synchronization
 * - Offline sessions: when the app starts without a connection, the last
 *   synced data of the previous user is shown (OfflineDataService) until the
 *   server can be reached again; only todo changes can be made meanwhile
 */
@Injectable({
  providedIn: 'root',
})
export class AuthStore {
  private authService = inject(AuthService);
  private indexedDbService = inject(IndexedDbService);
  private languageService = inject(LanguageService);
  private usersService = inject(UsersService);
  readonly #networkStatus = inject(NetworkStatusService);
  readonly #offlineData = inject(OfflineDataService);
  readonly #pushNotifications = inject(PushNotificationsService);
  readonly #router = inject(Router);

  // Private writable state signals
  private readonly _currentUser = signal<User | null>(null);
  private readonly _isLoading = signal(false);
  private readonly _error = signal<string | null>(null);
  private readonly _isAuthenticated = signal(false);
  private readonly _userAvatar = signal<string | null>(null);
  private readonly _isInitialized = signal(false);
  readonly #isOfflineSession = signal(false);

  // Public readonly signals
  readonly currentUser = this._currentUser.asReadonly();
  readonly isLoading = this._isLoading.asReadonly();
  readonly error = this._error.asReadonly();
  readonly isAuthenticated = this._isAuthenticated.asReadonly();
  readonly userAvatar = this._userAvatar.asReadonly();
  readonly isInitialized = this._isInitialized.asReadonly();

  /** Started offline: the user and their data come from the offline snapshot. */
  readonly isOfflineSession = this.#isOfflineSession.asReadonly();

  /** A signed-in user, online or offline: show their pages and menu. */
  readonly hasSession = computed(
    () => this._isAuthenticated() || this.#isOfflineSession(),
  );

  /** Changes need the server: a real session and a reachable API. */
  readonly canWrite = computed(
    () => this._isAuthenticated() && this.#networkStatus.online(),
  );

  /** Bumped by every new avatar load and by clearUser(): older loads give up. */
  #avatarLoad = 0;
  #isResuming = false;
  #isLoggingOut = false;

  constructor() {
    // Back online during an offline session: restore the real session.
    effect(() => {
      if (this.#networkStatus.online() && this.#isOfflineSession()) {
        untracked(() => this.#resumeSession());
      }
    });
  }

  // ==================== Initialization ====================

  /**
   * Called during APP_INITIALIZER. Attempts a silent token refresh using the
   * HttpOnly cookie. If the cookie is valid, fetches the current user and
   * restores the session. If not, marks the user as unauthenticated.
   *
   * This replaces the old localStorage-based check — there is no access token
   * to read on page load; the only source of truth is the refresh cookie.
   */
  async initializeAuth(): Promise<void> {
    if (typeof window === 'undefined') {
      // SSR: cannot access cookies or user state here.
      return;
    }

    this._isLoading.set(true);
    try {
      await this.#restoreSession();
    } finally {
      this._isLoading.set(false);
      this._isInitialized.set(true);
    }
  }

  /**
   * Refresh token, then the profile. Without a connection, falls back to the
   * offline snapshot; any other failure (no or expired refresh cookie) means
   * no session, and the data stored for the previous user is wiped.
   */
  async #restoreSession(): Promise<void> {
    try {
      // The HttpOnly refresh cookie buys a new access token (kept in memory).
      await firstValueFrom(this.authService.refreshToken());
      const user = await firstValueFrom(this.authService.getCurrentUser());
      await this.setUser(user);
    } catch (error) {
      if (isServerUnreachable(error) && (await this.#startOfflineSession())) {
        return;
      }
      if (isServerUnreachable(error)) {
        this._isAuthenticated.set(false);
        return;
      }
      // Changes made offline wait for the same user's next sign-in.
      this.clearUser({ keepPendingChanges: true });
    }
  }

  /** Shows the last synced data read-only. False when there is none. */
  async #startOfflineSession(): Promise<boolean> {
    const snapshot = await this.#offlineData.restore();
    if (!snapshot) {
      return false;
    }

    this._currentUser.set(snapshot.user);
    this.#isOfflineSession.set(true);
    if (snapshot.user.language) {
      this.languageService.setLanguage(snapshot.user.language);
    }
    await this.loadAvatarFromCache();
    return true;
  }

  /** Online again: swap the offline session for a real one, or log out. */
  #resumeSession(): void {
    if (this.#isResuming) {
      return;
    }
    this.#isResuming = true;

    this.authService
      .refreshToken()
      .pipe(switchMap(() => this.authService.getCurrentUser()))
      .subscribe({
        next: (user) => {
          this.#isResuming = false;
          void this.setUser(user);
        },
        error: (error: unknown) => {
          this.#isResuming = false;
          if (isServerUnreachable(error)) {
            return; // still unreachable; NetworkStatusService retries
          }
          // The session ended while offline (expired or revoked).
          this.clearUser({ keepPendingChanges: true });
          void this.#router.navigate(['/login']);
        },
      });
  }

  // ==================== User Management ====================

  async setUser(user: User): Promise<void> {
    this._currentUser.set(user);
    this._isAuthenticated.set(true);
    this.#isOfflineSession.set(false);
    this._error.set(null);
    // Replaces any other user's offline data before this user's is saved.
    await this.#offlineData.start(user);

    if (user.language) {
      this.languageService.setLanguage(user.language);
    }

    this.#syncTimezone(user);

    // Not awaited: the first render and the redirect after sign-in don't
    // need the avatar.
    void this.loadAvatarWithCacheCheck(user.avatarUrl);
  }

  /**
   * Reminders are due in the user's timezone: tell the server when this
   * browser's differs (travel, a new device). Silent; offline sessions never
   * get here, and a failure is retried at the next sign-in.
   */
  #syncTimezone(user: User): void {
    const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    if (!timezone || user.timezone === timezone) {
      return;
    }

    this.usersService
      .updateTimezoneUsersMeTimezonePut({ timezone }, 'body', false, {
        context: new HttpContext().set(SILENT_NOTIFICATIONS, true),
      })
      .subscribe({
        next: (updated) => {
          if (this._currentUser()?.id === updated.id) {
            this._currentUser.set(updated);
          }
        },
        error: () => undefined,
      });
  }

  /** Turns the reminder emails on or off and keeps the stored user in step. */
  setEmailReminders(enabled: boolean): Promise<void> {
    return firstValueFrom(
      this.usersService.updateEmailRemindersUsersMeEmailRemindersPut({
        enabled,
      }),
    ).then((updated) => this._currentUser.set(updated));
  }

  /**
   * Clear all user-related state signals and the in-memory access token, and
   * delete everything stored on the device for offline use (logout, deleted
   * account). An expired session passes keepPendingChanges: the todo changes
   * made offline and not sent yet stay until the same user signs in again.
   */
  clearUser({ keepPendingChanges = false } = {}): void {
    this.#avatarLoad++;
    this.authService.clearTokens();
    this._currentUser.set(null);
    this._isAuthenticated.set(false);
    this.#isOfflineSession.set(false);
    this._error.set(null);
    this._userAvatar.set(null);
    this.#pushNotifications.dropLocal();
    void this.#offlineData.clear({ keepPendingChanges });
    void this.indexedDbService.deleteAvatar();
  }

  /**
   * After the server ended every session of an account from an emailed link
   * (a new password, a deletion): the refresh cookie of this browser either
   * still works (someone else is signed in here: left alone) or does not (it
   * was that account's session: the local state goes). Without a session
   * here there is nothing to compare and nothing to clear, so no request is
   * made. Only a 401 from the refresh means the session is gone; any other
   * failure (unreachable server, 5xx) decides nothing and leaves it alone.
   */
  async clearUserIfSessionEnded(options?: {
    keepPendingChanges?: boolean;
  }): Promise<void> {
    if (!this.hasSession()) {
      return;
    }
    try {
      await firstValueFrom(this.authService.refreshToken());
    } catch (error) {
      if (error instanceof HttpErrorResponse && error.status === 401) {
        this.clearUser(options);
      }
    }
  }

  /**
   * Performs a full logout:
   * 1. Removes this browser's push subscription (needs the access token; at
   *    most 3 seconds, never fails)
   * 2. Notifies the backend (which clears the refresh cookie via Set-Cookie)
   * 3. Clears the in-memory access token and all UI signals
   */
  async logout(): Promise<void> {
    if (this.#isLoggingOut) {
      return;
    }
    this.#isLoggingOut = true;
    try {
      await this.#pushNotifications.forgetDevice();

      // Notify backend first — it will clear the HttpOnly refresh cookie.
      this.authService.logout().subscribe();

      // Clear signals and in-memory token immediately for UI responsiveness.
      this.clearUser();
    } finally {
      this.#isLoggingOut = false;
    }
  }

  // ==================== Avatar Management ====================

  /**
   * Load avatar with intelligent cache check.
   * Only fetches from server if:
   * - No cached avatar exists
   * - Avatar URL has changed
   */
  private async loadAvatarWithCacheCheck(
    avatarUrl: string | null | undefined,
  ): Promise<void> {
    const load = ++this.#avatarLoad;
    try {
      if (!avatarUrl) {
        this._userAvatar.set(null);
        await this.indexedDbService.deleteAvatar();
        return;
      }

      const cachedBlob = await this.indexedDbService.getAvatar();
      const cachedUrl = await this.indexedDbService.getAvatarUrl();

      if (load !== this.#avatarLoad) {
        return;
      }

      if (cachedBlob && cachedUrl === avatarUrl) {
        const blobUrl = URL.createObjectURL(cachedBlob);
        this._userAvatar.set(blobUrl);
        return;
      }

      this.authService.fetchAndCacheAvatar(avatarUrl).subscribe({
        next: () => this.loadAvatarFromCache(load),
        error: () => this.loadAvatarFromCache(load),
      });
    } catch {
      if (load === this.#avatarLoad) {
        this._userAvatar.set(null);
      }
    }
  }

  private async loadAvatarFromCache(load = this.#avatarLoad): Promise<void> {
    try {
      const blob = await this.indexedDbService.getAvatar();
      if (load !== this.#avatarLoad) {
        return;
      }
      if (blob) {
        const url = URL.createObjectURL(blob);
        this._userAvatar.set(url);
      } else {
        this._userAvatar.set(null);
      }
    } catch {
      this._userAvatar.set(null);
    }
  }

  /** After an upload or a removal: show what is cached now. */
  async loadAvatar(): Promise<void> {
    await this.loadAvatarFromCache(++this.#avatarLoad);
  }

  // ==================== Error Management ====================

  setError(message: string): void {
    this._error.set(message);
  }

  clearError(): void {
    this._error.set(null);
  }

  // ==================== Language Sync ====================

  syncLanguage(lang: string): void {
    if (this._isAuthenticated()) {
      this.usersService
        .updateLanguageUsersMeLanguagePut({ language: lang })
        .subscribe({
          error: (err: unknown) =>
            console.error('Failed to sync language', err),
        });
    }
  }
}
