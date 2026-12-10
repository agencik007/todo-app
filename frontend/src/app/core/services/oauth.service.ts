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

  /** Address that starts signing in with a provider; the server redirects on. */
  signInUrl(provider: OAuthProvider, returnUrl: string | null): string {
    const query = new URLSearchParams({ lang: this.#language.currentLang() });
    if (returnUrl !== null) {
      query.set('returnUrl', returnUrl);
    }
    return `${this.#apiUrl}/auth/${provider}/login?${query.toString()}`;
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
}
