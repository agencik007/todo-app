import { HttpContext } from '@angular/common/http';
import {
  afterNextRender,
  ChangeDetectionStrategy,
  Component,
  computed,
  DestroyRef,
  effect,
  inject,
  signal,
  untracked,
} from '@angular/core';
import { ConnectionsResponse, OAuthProvider, UsersService } from '@api';
import { TranslatePipe, TranslateService } from '@ngx-translate/core';
import { ConfirmationService } from 'primeng/api';
import { ButtonModule } from 'primeng/button';
import { ConfirmDialogModule } from 'primeng/confirmdialog';
import { firstValueFrom } from 'rxjs';
import { SILENT_NOTIFICATIONS } from '../../../../core/interceptors/notification.interceptor';
import {
  OAUTH_PROVIDER_NAMES,
  OAuthService,
} from '../../../../core/services/oauth.service';
import { AuthStore } from '../../../../core/store/auth.store';

interface ProviderRow {
  provider: OAuthProvider;
  name: string;
  icon: string;
  /** The provider's email address, or null when not connected. */
  email: string | null;
  /** False for a provider switched off on the server: it can only be removed. */
  enabled: boolean;
}

/**
 * The "Connected accounts" section of the settings dialog: one row per
 * sign-in provider (connect / disconnect) and the password row. Renders
 * nothing while the server has no provider configured, so the dialog looks as
 * it always did.
 */
@Component({
  selector: 'app-connected-accounts',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [ButtonModule, ConfirmDialogModule, TranslatePipe],
  providers: [ConfirmationService],
  templateUrl: './connected-accounts.html',
  styleUrl: './connected-accounts.scss',
})
export class ConnectedAccountsComponent {
  // 1. Injects (readonly #private)
  readonly #authStore = inject(AuthStore);
  readonly #confirmationService = inject(ConfirmationService);
  readonly #destroyRef = inject(DestroyRef);
  readonly #oauth = inject(OAuthService);
  readonly #translate = inject(TranslateService);
  readonly #users = inject(UsersService);

  // 6. Signals (always readonly)
  /** False offline: connecting, disconnecting and the password need the server. */
  readonly canWrite = this.#authStore.canWrite;
  readonly connections = signal<ConnectionsResponse | null>(null);
  /** A request is running; every action waits for it. */
  readonly busy = signal(false);
  readonly rows = computed<ProviderRow[]>(() => {
    const enabled = this.#oauth.providers();
    const linked = new Map(
      (this.connections()?.connections ?? []).map((c) => [c.provider, c.email]),
    );
    // A linked provider that was switched off stays listed so it can be removed.
    return Object.values(OAuthProvider)
      .filter((provider) => enabled.includes(provider) || linked.has(provider))
      .map((provider) => ({
        provider,
        name: OAUTH_PROVIDER_NAMES[provider],
        icon: `pi pi-${provider}`,
        email: linked.get(provider) ?? null,
        enabled: enabled.includes(provider),
      }));
  });
  /** Shown only with a provider enabled and the connections loaded. */
  readonly visible = computed(
    () => this.#oauth.providers().length > 0 && this.connections() !== null,
  );
  /** Setting a password on an unproven email removes the linked providers. */
  readonly showPasswordHint = computed(() => {
    const connections = this.connections();
    return (
      !!connections &&
      !connections.hasPassword &&
      !connections.emailProven &&
      connections.connections.length > 0
    );
  });

  constructor() {
    // Also runs again when the server becomes reachable after being offline.
    effect(() => {
      if (this.canWrite()) {
        untracked(() => void this.#load());
      }
    });

    // A successful connect leaves the section locked while the page navigates
    // to the provider; coming back from the back-forward cache restores it as
    // it was, so unlock it then.
    afterNextRender(() => {
      const onPageShow = (event: PageTransitionEvent): void => {
        if (event.persisted) this.busy.set(false);
      };
      window.addEventListener('pageshow', onPageShow);
      this.#destroyRef.onDestroy(() =>
        window.removeEventListener('pageshow', onPageShow),
      );
    });
  }

  // 12. Private methods (use # prefix)
  async #load(): Promise<void> {
    await this.#oauth.load();
    if (this.#oauth.providers().length > 0) {
      await this.#loadConnections();
    }
  }

  /** Silent on failure: the section stays hidden (or keeps its last rows). */
  async #loadConnections(): Promise<void> {
    try {
      this.connections.set(
        await firstValueFrom(
          this.#users.getConnectionsUsersMeConnectionsGet('body', false, {
            context: new HttpContext().set(SILENT_NOTIFICATIONS, true),
          }),
        ),
      );
    } catch {
      // Nothing to show; the action that follows reports its own errors.
    }
  }

  /** Runs an action with the section locked. The interceptor reports errors. */
  async #run(action: () => Promise<unknown>): Promise<void> {
    this.busy.set(true);
    try {
      await action();
    } catch {
      // The interceptor showed the error.
    } finally {
      this.busy.set(false);
    }
  }

  // 14. Event handlers (use 'on' prefix)
  onConnect(provider: OAuthProvider): void {
    this.busy.set(true);
    this.#oauth.connect(provider).subscribe({
      // On success the page navigates to the provider: stay locked.
      error: () => this.busy.set(false),
    });
  }

  onDisconnect(row: ProviderRow): void {
    const params = { provider: row.name };
    this.#confirmationService.confirm({
      header: this.#translate.instant(
        'SETTINGS.ACCOUNTS.DISCONNECT_TITLE',
        params,
      ),
      message: this.#translate.instant(
        'SETTINGS.ACCOUNTS.DISCONNECT_MESSAGE',
        params,
      ),
      icon: 'pi pi-exclamation-triangle',
      acceptLabel: this.#translate.instant('SETTINGS.ACCOUNTS.DISCONNECT'),
      rejectLabel: this.#translate.instant('SETTINGS.ACCOUNTS.CANCEL'),
      accept: () =>
        void this.#run(async () => {
          try {
            await firstValueFrom(
              this.#users.disconnectConnectionUsersMeConnectionsProviderDelete(
                row.provider,
              ),
            );
          } finally {
            // Success or not (404, last sign-in method) the rows may be stale.
            await this.#loadConnections();
          }
        }),
    });
  }

  onSetPassword(): void {
    void this.#run(() =>
      firstValueFrom(
        this.#users.requestPasswordSetupUsersMePasswordSetupPost(),
      ),
    );
  }
}
