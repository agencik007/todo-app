import {
  ChangeDetectionStrategy,
  Component,
  computed,
  HostListener,
  inject,
  SecurityContext,
  signal,
} from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { DomSanitizer } from '@angular/platform-browser';
import { ActivatedRoute, ParamMap, Router } from '@angular/router';
import { TranslatePipe, TranslateService } from '@ngx-translate/core';
import { MessageService } from 'primeng/api';
import { AvatarModule } from 'primeng/avatar';
import { ButtonModule } from 'primeng/button';
import { DialogModule } from 'primeng/dialog';
import { Tooltip } from 'primeng/tooltip';
import {
  isOAuthProvider,
  OAUTH_PROVIDER_NAMES,
} from '../../../../core/services/oauth.service';
import { PwaInstallService } from '../../../../core/services/pwa-install.service';
import { ScreenSizeService } from '../../../../core/services/screen-size.service';
import { AuthStore } from '../../../../core/store/auth.store';
import { AuthService } from '../../../../features/auth/services/auth.service';
import { DeleteAccountDialogComponent } from '../delete-account-dialog/delete-account-dialog';
import { SettingsDialogComponent } from '../settings-dialog/settings-dialog';

@Component({
  selector: 'app-user-profile',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    AvatarModule,
    ButtonModule,
    DialogModule,
    Tooltip,
    TranslatePipe,
    DeleteAccountDialogComponent,
    SettingsDialogComponent,
  ],
  templateUrl: './user-profile.html',
  styleUrl: './user-profile.scss',
})
export class UserProfileComponent {
  // 1. Injects (readonly #private)
  readonly #authStore = inject(AuthStore);
  readonly #authService = inject(AuthService);
  readonly #router = inject(Router);
  readonly #route = inject(ActivatedRoute);
  readonly #messageService = inject(MessageService);
  readonly #sanitizer = inject(DomSanitizer);
  readonly #translate = inject(TranslateService);
  readonly #screenSize = inject(ScreenSizeService);
  readonly #pwaInstall = inject(PwaInstallService);

  // 6. Signals (always readonly)
  readonly currentUser = this.#authStore.currentUser;
  readonly isLoading = this.#authStore.isLoading;
  readonly userAvatar = this.#authStore.userAvatar;
  readonly isPreviewVisible = signal(false);
  readonly isMenuOpen = signal(false);
  readonly isDeleteAccountVisible = signal(false);
  readonly isSettingsVisible = signal(false);
  readonly isCompact = computed(() => this.#screenSize.isCompact());
  readonly canInstall = this.#pwaInstall.canInstall;
  /** False offline: account changes and logout need the server. */
  readonly canWrite = this.#authStore.canWrite;
  readonly sanitizedAvatarUrl = computed(() => {
    const url = this.userAvatar();
    if (!url) return undefined;
    return (
      this.#sanitizer.sanitize(SecurityContext.URL, url as string) || undefined
    );
  });

  constructor() {
    this.#route.queryParamMap
      .pipe(takeUntilDestroyed())
      .subscribe((params) => this.#handleOAuthReturn(params));
  }

  @HostListener('document:click', ['$event'])
  onDocumentClick(event: MouseEvent): void {
    const target = event.target as HTMLElement;
    const isClickInside = target.closest('.user-profile-container');
    if (!isClickInside && this.isMenuOpen()) {
      this.isMenuOpen.set(false);
    }
  }

  @HostListener('window:delete-avatar-command')
  onDeleteAvatarCommand(): void {
    this.onDeleteAvatar();
  }

  // 12. Private methods (use # prefix)
  /**
   * The server sends the browser back from a provider to
   * /todos?settings=accounts&connected=<provider> (or &error=<code>): open
   * Settings, tell the user how it went and drop the parameters, so a reload
   * or the back button doesn't repeat it.
   */
  #handleOAuthReturn(params: ParamMap): void {
    const settings = params.get('settings');
    const connected = params.get('connected');
    const error = params.get('error');
    if (settings === null && connected === null && error === null) {
      return;
    }
    void this.#router.navigate([], {
      relativeTo: this.#route,
      queryParams: { settings: null, connected: null, error: null },
      queryParamsHandling: 'merge',
      replaceUrl: true,
    });

    if (settings === 'accounts') {
      this.isSettingsVisible.set(true);
    }
    if (isOAuthProvider(connected)) {
      this.#messageService.add({
        severity: 'success',
        summary: this.#translate.instant('MESSAGES.SUCCESS'),
        detail: this.#translate.instant('SETTINGS.ACCOUNTS.CONNECTED', {
          provider: OAUTH_PROVIDER_NAMES[connected],
        }),
        life: 3000,
      });
    }
    const errorText = error === null ? null : this.#knownApiMessage(error);
    if (errorText !== null) {
      this.#messageService.add({
        severity: 'error',
        summary: this.#translate.instant('MESSAGES.ERROR'),
        detail: errorText,
        life: 5000,
      });
    }
  }

  /** The text of an API message code, or null when the app has none for it. */
  #knownApiMessage(code: string): string | null {
    if (!/^(AUTH|USER)_[A-Z_]+$/.test(code)) {
      return null;
    }
    const key = `API_MESSAGES.${code}`;
    const text = this.#translate.instant(key);
    return text === key ? null : text;
  }

  // 13. Public methods
  onToggleMenu(): void {
    this.isMenuOpen.update((v) => !v);
  }

  onTriggerFileUpload(): void {
    const fileInput = document.getElementById(
      'avatarInput',
    ) as HTMLInputElement;
    if (fileInput) {
      fileInput.click();
    }
    this.isMenuOpen.set(false);
  }

  // 14. Event handlers (use 'on' prefix)
  async onLogout(): Promise<void> {
    await this.#authStore.logout();
    this.#router.navigate(['/login']);
    this.isMenuOpen.set(false);
  }

  onOpenSettings(): void {
    this.isMenuOpen.set(false);
    this.isSettingsVisible.set(true);
  }

  onInstallApp(): void {
    this.isMenuOpen.set(false);
    void this.#pwaInstall.install();
  }

  onOpenDeleteAccount(): void {
    this.isMenuOpen.set(false);
    this.isDeleteAccountVisible.set(true);
  }

  onFileSelected(event: Event): void {
    const file = (event.target as HTMLInputElement).files?.[0];
    if (file) {
      this.#authService.uploadAvatar(file).subscribe({
        next: () => {
          this.#messageService.add({
            severity: 'success',
            summary: this.#translate.instant('MESSAGES.SUCCESS'),
            detail: this.#translate.instant('MESSAGES.AVATAR_UPLOAD_SUCCESS'),
          });
          this.#authStore.loadAvatar();
        },
        error: (error: unknown) => {
          console.error(error);
        },
      });
    }
    (event.target as HTMLInputElement).value = '';
  }

  onDeleteAvatar(): void {
    this.#authService.deleteAvatar().subscribe({
      next: () => {
        this.#authStore.loadAvatar();
        this.isMenuOpen.set(false);
      },
      error: (error: unknown) => {
        console.error(error);
      },
    });
  }
}
