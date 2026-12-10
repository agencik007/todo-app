import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  model,
  signal,
} from '@angular/core';
import { FormField, form, required, schema } from '@angular/forms/signals';
import { Router } from '@angular/router';
import { TranslatePipe, TranslateService } from '@ngx-translate/core';
import { ButtonModule } from 'primeng/button';
import { DialogModule } from 'primeng/dialog';
import { PasswordModule } from 'primeng/password';
import { AuthStore } from '../../../../core/store/auth.store';
import { extractApiMessageCode } from '../../../../core/utils/api-error.util';
import { AuthService } from '../../../../features/auth/services/auth.service';
import { FormFieldComponent } from '../../../../shared/ui/form-field/form-field.component';

interface DeleteAccountData {
  password: string;
}

const deleteAccountSchema = schema<DeleteAccountData>((p) => {
  required(p.password);
});

@Component({
  selector: 'app-delete-account-dialog',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    ButtonModule,
    DialogModule,
    FormField,
    FormFieldComponent,
    PasswordModule,
    TranslatePipe,
  ],
  templateUrl: './delete-account-dialog.html',
  styleUrl: './delete-account-dialog.scss',
})
export class DeleteAccountDialogComponent {
  // 1. Injects (readonly #private)
  readonly #authService = inject(AuthService);
  readonly #authStore = inject(AuthStore);
  readonly #router = inject(Router);
  readonly #translate = inject(TranslateService);

  // 3. Inputs / models
  readonly visible = model(false);

  // 6. Signals (always readonly)
  readonly data = signal<DeleteAccountData>({ password: '' });
  readonly deleteForm = form(this.data, deleteAccountSchema);
  readonly isSubmitting = signal(false);
  /** An account without a password confirms by an emailed link instead. */
  readonly hasPassword = computed(
    () => this.#authStore.currentUser()?.hasPassword ?? true,
  );
  readonly canWrite = this.#authStore.canWrite;
  readonly isSendingLink = signal(false);
  readonly linkSent = signal(false);
  readonly linkError = signal<string | null>(null);

  // 14. Event handlers (use 'on' prefix)
  onSubmit(event: Event): void {
    event.preventDefault();
    if (this.deleteForm().invalid() || this.isSubmitting()) return;

    this.isSubmitting.set(true);
    this.#authService.deleteAccount(this.data().password).subscribe({
      next: () => {
        this.isSubmitting.set(false);
        this.visible.set(false);
        this.#authStore.clearUser();
        this.#router.navigate(['/login']);
      },
      // The error toast comes from notificationInterceptor.
      error: () => this.isSubmitting.set(false),
    });
  }

  onSendLink(): void {
    if (this.isSendingLink() || !this.canWrite()) return;

    this.isSendingLink.set(true);
    this.linkError.set(null);
    // The request is silent: the dialog reports the result inline.
    this.#authService.requestAccountDeletion().subscribe({
      next: () => {
        this.isSendingLink.set(false);
        this.linkSent.set(true);
      },
      error: (err: unknown) => {
        const code = extractApiMessageCode(err);
        this.isSendingLink.set(false);
        this.linkError.set(
          this.#translate.instant(
            code ? `API_MESSAGES.${code}` : 'NAV.DELETE_ACCOUNT.LINK_ERROR',
          ),
        );
      },
    });
  }

  onHide(): void {
    this.linkSent.set(false);
    this.linkError.set(null);
    this.data.set({ password: '' });
    this.deleteForm().reset();
  }
}
