import { HttpContext } from '@angular/common/http';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  ElementRef,
  inject,
  signal,
  untracked,
  viewChild,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import {
  form,
  FormField,
  maxLength,
  required,
  schema,
} from '@angular/forms/signals';
import { ApiToken, ApiTokenScope, ApiTokensService } from '@api';
import { TranslatePipe, TranslateService } from '@ngx-translate/core';
import { ConfirmationService } from 'primeng/api';
import { ButtonModule } from 'primeng/button';
import { ConfirmDialogModule } from 'primeng/confirmdialog';
import { DialogModule } from 'primeng/dialog';
import { InputTextModule } from 'primeng/inputtext';
import { SelectModule } from 'primeng/select';
import { firstValueFrom } from 'rxjs';
import { SILENT_NOTIFICATIONS } from '../../../../core/interceptors/notification.interceptor';
import { LanguageService } from '../../../../core/services/language.service';
import { AuthStore } from '../../../../core/store/auth.store';
import { FormFieldComponent } from '../../../../shared/ui/form-field/form-field.component';
import { dateTimeFormat } from '../../../../shared/utils/intl.util';

type TokenAccess = 'read' | 'write';

interface TokenFormModel {
  name: string;
  access: TokenAccess;
  /** null: the token never expires. */
  expiresInDays: number | null;
}

interface TokenRow {
  id: number;
  name: string;
  /** "tda_AbCdEfGh… · Read and write · Expires 12 Jan 2027 · Last used 3 Jan 2027" */
  details: string;
}

const SCOPES: Record<TokenAccess, ApiTokenScope[]> = {
  read: [ApiTokenScope.TodosRead],
  write: [ApiTokenScope.TodosRead, ApiTokenScope.TodosWrite],
};

const EXPIRY_DAYS = [30, 90, 365, null] as const;

const EMPTY_FORM: TokenFormModel = {
  name: '',
  access: 'write',
  expiresInDays: 90,
};

const tokenSchema = schema<TokenFormModel>((p) => {
  required(p.name);
  maxLength(p.name, 50);
});

/**
 * The "API tokens" section of the settings dialog: the user's tokens for
 * scripts and integrations (e.g. Claude through an MCP server), revoking them
 * and creating new ones. A new token is shown once, in the create dialog.
 */
@Component({
  selector: 'app-api-tokens',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    ButtonModule,
    ConfirmDialogModule,
    DialogModule,
    FormField,
    FormFieldComponent,
    FormsModule,
    InputTextModule,
    SelectModule,
    TranslatePipe,
  ],
  providers: [ConfirmationService],
  templateUrl: './api-tokens.html',
  styleUrl: './api-tokens.scss',
})
export class ApiTokensComponent {
  // 1. Injects (readonly #private)
  readonly #apiTokens = inject(ApiTokensService);
  readonly #authStore = inject(AuthStore);
  readonly #confirmationService = inject(ConfirmationService);
  readonly #language = inject(LanguageService);
  readonly #translate = inject(TranslateService);

  // 5. viewChild / viewChildren
  readonly nameInput = viewChild<ElementRef<HTMLInputElement>>('nameInput');

  // 6. Signals (always readonly)
  /** False offline: every action here needs the server. */
  readonly canWrite = this.#authStore.canWrite;
  readonly tokens = signal<ApiToken[] | null>(null);
  /** A request is running; every action waits for it. */
  readonly busy = signal(false);
  readonly createVisible = signal(false);
  /** The value of the token just created; shown once, then forgotten. */
  readonly createdToken = signal<string | null>(null);
  readonly copied = signal(false);
  readonly tokenModel = signal<TokenFormModel>({ ...EMPTY_FORM });
  readonly tokenForm = form(this.tokenModel, tokenSchema);

  readonly rows = computed<TokenRow[]>(() => {
    const lang = this.#language.currentLang();
    const date = dateTimeFormat(lang, { dateStyle: 'medium' });
    return (this.tokens() ?? []).map((token) => {
      const write = token.scopes.includes(ApiTokenScope.TodosWrite);
      const parts = [
        `${token.tokenPrefix}…`,
        this.#translate.instant(
          write
            ? 'SETTINGS.API_TOKENS.ACCESS_WRITE'
            : 'SETTINGS.API_TOKENS.ACCESS_READ',
        ),
        token.expiresAt
          ? this.#translate.instant('SETTINGS.API_TOKENS.EXPIRES', {
              date: date.format(new Date(token.expiresAt)),
            })
          : this.#translate.instant('SETTINGS.API_TOKENS.NEVER_EXPIRES'),
        token.lastUsedAt
          ? this.#translate.instant('SETTINGS.API_TOKENS.LAST_USED', {
              date: date.format(new Date(token.lastUsedAt)),
            })
          : this.#translate.instant('SETTINGS.API_TOKENS.NEVER_USED'),
      ];
      return { id: token.id, name: token.name, details: parts.join(' · ') };
    });
  });

  readonly accessOptions = computed(() => {
    this.#language.currentLang();
    return (['write', 'read'] as const).map((value) => ({
      value,
      label: this.#translate.instant(
        value === 'write'
          ? 'SETTINGS.API_TOKENS.ACCESS_WRITE'
          : 'SETTINGS.API_TOKENS.ACCESS_READ',
      ),
    }));
  });

  readonly expiryOptions = computed(() => {
    this.#language.currentLang();
    return EXPIRY_DAYS.map((days) => ({
      value: days,
      label:
        days === null
          ? this.#translate.instant('SETTINGS.API_TOKENS.EXPIRY_NEVER')
          : this.#translate.instant('SETTINGS.API_TOKENS.EXPIRY_DAYS', {
              days,
            }),
    }));
  });

  constructor() {
    // Also runs again when the server becomes reachable after being offline.
    effect(() => {
      if (this.canWrite()) {
        untracked(() => void this.#load());
      }
    });
  }

  // 12. Private methods (use # prefix)
  /** Silent on failure: the section stays hidden (or keeps its last rows). */
  async #load(): Promise<void> {
    try {
      this.tokens.set(
        await firstValueFrom(
          this.#apiTokens.getApiTokensUsersMeApiTokensGet('body', false, {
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
  onOpenCreate(): void {
    this.tokenModel.set({ ...EMPTY_FORM });
    this.tokenForm().reset();
    this.createdToken.set(null);
    this.copied.set(false);
    this.createVisible.set(true);
  }

  onAccessChange(access: TokenAccess): void {
    this.tokenModel.update((m) => ({ ...m, access }));
  }

  onExpiryChange(expiresInDays: number | null): void {
    this.tokenModel.update((m) => ({ ...m, expiresInDays }));
  }

  onCreate(): void {
    if (this.tokenForm().invalid() || this.busy()) {
      this.tokenForm.name().markAsTouched();
      return;
    }
    const model = this.tokenModel();
    void this.#run(async () => {
      try {
        const created = await firstValueFrom(
          this.#apiTokens.createTokenUsersMeApiTokensPost({
            name: model.name.trim(),
            scopes: SCOPES[model.access],
            expiresInDays: model.expiresInDays,
          }),
        );
        this.createdToken.set(created.token);
      } finally {
        await this.#load();
      }
    });
  }

  async onCopy(): Promise<void> {
    const token = this.createdToken();
    if (!token) return;
    try {
      await navigator.clipboard.writeText(token);
      this.copied.set(true);
    } catch {
      // No clipboard access: the token stays selectable in the field.
    }
  }

  onCreateShow(): void {
    this.nameInput()?.nativeElement.focus();
  }

  onCreateHide(): void {
    // Never keep the value once the dialog is closed.
    this.createdToken.set(null);
  }

  onRevoke(row: TokenRow): void {
    const params = { name: row.name };
    this.#confirmationService.confirm({
      header: this.#translate.instant(
        'SETTINGS.API_TOKENS.REVOKE_TITLE',
        params,
      ),
      message: this.#translate.instant(
        'SETTINGS.API_TOKENS.REVOKE_MESSAGE',
        params,
      ),
      icon: 'pi pi-exclamation-triangle',
      acceptLabel: this.#translate.instant('SETTINGS.API_TOKENS.REVOKE'),
      rejectLabel: this.#translate.instant('SETTINGS.API_TOKENS.CANCEL'),
      accept: () =>
        void this.#run(async () => {
          try {
            await firstValueFrom(
              this.#apiTokens.revokeTokenUsersMeApiTokensTokenIdDelete(row.id),
            );
          } finally {
            await this.#load();
          }
        }),
    });
  }
}
