import { HttpErrorResponse } from '@angular/common/http';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  signal,
} from '@angular/core';
import { ActivatedRoute, RouterModule } from '@angular/router';
import { TranslatePipe, TranslateService } from '@ngx-translate/core';
import { ButtonModule } from 'primeng/button';
import { CardModule } from 'primeng/card';
import { MessageModule } from 'primeng/message';
import { AuthStore } from '../../../../core/store/auth.store';
import { extractApiMessageCode } from '../../../../core/utils/api-error.util';
import { EmptyStateComponent } from '../../../../shared/ui/empty-state/empty-state.component';
import { AuthService } from '../../services/auth.service';

/**
 * The page behind the link in the "delete your account" email. It deletes
 * only when its button is pressed, never on load: mail scanners open links.
 */
@Component({
  selector: 'app-delete-account-confirm',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    RouterModule,
    CardModule,
    ButtonModule,
    MessageModule,
    TranslatePipe,
    EmptyStateComponent,
  ],
  templateUrl: './delete-account-confirm.html',
  styleUrl: './delete-account-confirm.scss',
})
export class DeleteAccountConfirmComponent {
  // 1. Injects (readonly #private)
  readonly #authService = inject(AuthService);
  readonly #authStore = inject(AuthStore);
  readonly #route = inject(ActivatedRoute);
  readonly #translate = inject(TranslateService);

  // 6. Signals (always readonly)
  readonly status = signal<'idle' | 'pending' | 'done' | 'error'>('idle');
  readonly error = signal<string | null>(null);
  /** Someone else is still signed in here: the way out leads to their app. */
  readonly signedIn = this.#authStore.hasSession;
  readonly exitLink = computed(() => (this.signedIn() ? '/todos' : '/login'));

  // 8. Private variables (use # prefix)
  readonly #token = this.#route.snapshot.paramMap.get('token');

  // 14. Event handlers (use 'on' prefix)
  onConfirm(): void {
    if (this.status() === 'pending') return;
    if (!this.#token) {
      this.#failForGood(null);
      return;
    }

    this.status.set('pending');
    this.error.set(null);
    this.#authService.confirmAccountDeletion(this.#token).subscribe({
      next: async () => {
        // The deletion ended the sessions of that account. If this browser
        // was signed in as it, the local data goes with it; someone else's
        // session stays.
        await this.#authStore.clearUserIfSessionEnded();
        this.status.set('done');
      },
      // The request is silent: this page is the only place that reports it.
      error: (err: unknown) => {
        // Only a refused token is final. Anything else (no connection, a 5xx,
        // a rate limit) leaves the link valid, so the button stays.
        if (
          err instanceof HttpErrorResponse &&
          err.status === 400 &&
          extractApiMessageCode(err) === 'USER_INVALID_DELETION_TOKEN'
        ) {
          this.#failForGood('USER_INVALID_DELETION_TOKEN');
          return;
        }
        this.error.set(
          this.#translate.instant('AUTH.DELETE_ACCOUNT_CONFIRM.ERRORS.RETRY'),
        );
        this.status.set('idle');
      },
    });
  }

  // 12. Private methods (use # prefix)
  #failForGood(messageCode: string | null): void {
    this.error.set(
      this.#translate.instant(
        messageCode
          ? `API_MESSAGES.${messageCode}`
          : 'AUTH.DELETE_ACCOUNT_CONFIRM.ERRORS.FAILED',
      ),
    );
    this.status.set('error');
  }
}
