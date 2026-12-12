import { HttpClient, HttpContext } from '@angular/common/http';
import { inject, Injectable, signal } from '@angular/core';
import { AuthService as AuthApi, ConnectResponse, OAuthProvider } from '@api';
import { firstValueFrom, map, Observable, tap } from 'rxjs';
import { SILENT_NOTIFICATIONS } from '../interceptors/notification.interceptor';
import { API_URL } from '../tokens/api-url.token';
import { LanguageService } from './language.service';

/** Provider names are brand names: shown as they are in every language. */
export const OAUTH_PROVIDER_NAMES: Readonly<Record<OAuthProvider, string>> = {
  google: 'Google',
  github: 'GitHub',
};

export function isOAuthProvider(value: unknown): value is OAuthProvider {
  return (
    typeof value === 'string' &&
    (Object.values(OAuthProvider) as string[]).includes(value)
  );
}

/** Set while the browser is away signing in; the app that loads on the way back reads it. */
const SIGN_IN_PENDING_KEY = 'oauth_sign_in';

/**
 * The sign-in providers the server has keys for, and the browser side of
 * signing in or connecting one. With no provider configured `providers()`
 * stays empty and the screens that show providers render nothing.
 */
@Injectable({
  providedIn: 'root',
})
export class OAuthService {
  readonly #http = inject(HttpClient);
  readonly #authApi = inject(AuthApi);
  readonly #apiUrl = inject(API_URL);
  readonly #language = inject(LanguageService);

  readonly #providers = signal<readonly OAuthProvider[]>([]);
  #loaded = false;
  #pending: Promise<void> | null = null;

  readonly providers = this.#providers.asReadonly();

  /**
   * Asks the server which providers are enabled. Browser only (the login and
   * register pages are prerendered), silent on failure (the list stays empty)
   * and the first successful answer is reused by later calls.
   */
  load(): Promise<void> {
    if (typeof window === 'undefined' || this.#loaded) {
      return Promise.resolve();
    }
    this.#pending ??= firstValueFrom(
      this.#authApi.listProvidersAuthProvidersGet('body', false, {
        context: new HttpContext().set(SILENT_NOTIFICATIONS, true),
      }),
    )
      .then((response) => {
        this.#providers.set(response.providers);
        this.#loaded = true;
      })
      .catch(() => undefined)
      .finally(() => {
        this.#pending = null;
      });
    return this.#pending;
  }

  /** Leaves for the provider; the server redirects on, and back to the app. */
  signIn(provider: OAuthProvider, returnUrl: string | null): void {
    this.#setSignInPending(true);
    // Back to this very page from the browser's cache: nothing was signed in.
    window.addEventListener(
      'pageshow',
      (event) => {
        if (event.persisted) this.#setSignInPending(false);
      },
      { once: true },
    );
    window.location.assign(this.#signInUrl(provider, returnUrl));
  }

  /**
   * True once, on the first load after `signIn()`. A sign-in that failed or was
   * abandoned answers true too, so the caller checks there is a session.
   */
  consumeSignIn(): boolean {
    try {
      const pending = sessionStorage.getItem(SIGN_IN_PENDING_KEY) !== null;
      this.#setSignInPending(false);
      return pending;
    } catch {
      return false;
    }
  }

  /**
   * Connects a provider to the signed-in account. The request carries the
   * bearer token and stores the state cookie (`withCredentials`), then the
   * browser leaves for the provider.
   */
  connect(provider: OAuthProvider): Observable<void> {
    return this.#http
      .post<ConnectResponse>(`${this.#apiUrl}/auth/${provider}/connect`, null, {
        withCredentials: true,
      })
      .pipe(
        tap((response) => window.location.assign(response.authorizationUrl)),
        map(() => undefined),
      );
  }

  #signInUrl(provider: OAuthProvider, returnUrl: string | null): string {
    const query = new URLSearchParams({ lang: this.#language.currentLang() });
    if (returnUrl !== null) {
      query.set('returnUrl', returnUrl);
    }
    return `${this.#apiUrl}/auth/${provider}/login?${query.toString()}`;
  }

  /** Storage can be blocked: signing in still works, only the animation is lost. */
  #setSignInPending(pending: boolean): void {
    try {
      if (pending) {
        sessionStorage.setItem(SIGN_IN_PENDING_KEY, '1');
      } else {
        sessionStorage.removeItem(SIGN_IN_PENDING_KEY);
      }
    } catch {
      // Ignored on purpose.
    }
  }
}
