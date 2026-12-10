import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  input,
} from '@angular/core';
import { OAuthProvider } from '@api';
import { TranslatePipe } from '@ngx-translate/core';
import { ButtonModule } from 'primeng/button';
import {
  OAUTH_PROVIDER_NAMES,
  OAuthService,
} from '../../../../core/services/oauth.service';

/**
 * "Continue with Google / GitHub" under a sign-in or register form. Renders
 * nothing (no divider either) while the server has no provider configured.
 */
@Component({
  selector: 'app-provider-buttons',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [ButtonModule, TranslatePipe],
  templateUrl: './provider-buttons.html',
  styleUrl: './provider-buttons.scss',
})
export class ProviderButtonsComponent {
  readonly #oauth = inject(OAuthService);

  /** Where the app goes after signing in: a path starting with a single `/`. */
  readonly returnUrl = input<string | null>(null);

  protected readonly buttons = computed(() =>
    this.#oauth.providers().map((provider) => ({
      provider,
      name: OAUTH_PROVIDER_NAMES[provider],
    })),
  );

  constructor() {
    void this.#oauth.load();
  }

  protected onSignIn(provider: OAuthProvider): void {
    // A full navigation: the CSP's form-action 'self' rules out a form post
    window.location.assign(this.#oauth.signInUrl(provider, this.returnUrl()));
  }
}
