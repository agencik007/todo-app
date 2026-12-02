import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  HostListener,
  inject,
  SecurityContext,
  signal,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import { DomSanitizer } from '@angular/platform-browser';
import { Router, RouterLink } from '@angular/router';
import { TranslatePipe, TranslateService } from '@ngx-translate/core';
import { MessageService } from 'primeng/api';
import { AvatarModule } from 'primeng/avatar';
import { ButtonModule } from 'primeng/button';
import { DialogModule } from 'primeng/dialog';
import { ToggleSwitch } from 'primeng/toggleswitch';
import { Tooltip } from 'primeng/tooltip';
import { AppBadgeService } from '../../../../core/services/app-badge.service';
import { MascotService } from '../../../../core/services/mascot.service';
import { PushNotificationsService } from '../../../../core/services/push-notifications.service';
import { PwaInstallService } from '../../../../core/services/pwa-install.service';
import { ScreenSizeService } from '../../../../core/services/screen-size.service';
import { WeatherService } from '../../../../core/services/weather.service';
import { AuthStore } from '../../../../core/store/auth.store';
import { AuthService } from '../../../../features/auth/services/auth.service';
import { BackgroundToggleComponent } from '../../../../shared/components/background-toggle/background-toggle.component';
import { ColorToggleComponent } from '../../../../shared/components/color-toggle/color-toggle.component';
import { LanguageSelectorComponent } from '../../../../shared/components/language-selector/language-selector.component';
import { ThemeToggleComponent } from '../../../../shared/components/theme-toggle/theme-toggle.component';
import { DeleteAccountDialogComponent } from '../delete-account-dialog/delete-account-dialog';

@Component({
  selector: 'app-user-profile',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    AvatarModule,
    ButtonModule,
    DialogModule,
    FormsModule,
    Tooltip,
    ToggleSwitch,
    TranslatePipe,
    RouterLink,
    ThemeToggleComponent,
    ColorToggleComponent,
    BackgroundToggleComponent,
    LanguageSelectorComponent,
    DeleteAccountDialogComponent,
  ],
  templateUrl: './user-profile.html',
  styleUrl: './user-profile.scss',
})
export class UserProfileComponent {
  // 1. Injects (readonly #private)
  readonly #authStore = inject(AuthStore);
  readonly #authService = inject(AuthService);
  readonly #router = inject(Router);
  readonly #messageService = inject(MessageService);
  readonly #sanitizer = inject(DomSanitizer);
  readonly #translate = inject(TranslateService);
  readonly #screenSize = inject(ScreenSizeService);
  readonly #pwaInstall = inject(PwaInstallService);
  readonly #appBadge = inject(AppBadgeService);
  readonly #mascot = inject(MascotService);
  readonly #weather = inject(WeatherService);
  readonly #pushNotifications = inject(PushNotificationsService);

  // 6. Signals (always readonly)
  readonly currentUser = this.#authStore.currentUser;
  readonly isLoading = this.#authStore.isLoading;
  readonly userAvatar = this.#authStore.userAvatar;
  readonly isPreviewVisible = signal(false);
  readonly isMenuOpen = signal(false);
  readonly isDeleteAccountVisible = signal(false);
  readonly activePanel = signal<'profile' | 'settings'>('profile');
  readonly isCompact = computed(() => this.#screenSize.isCompact());
  readonly canInstall = this.#pwaInstall.canInstall;
  readonly appBadgeAvailable = this.#appBadge.available;
  readonly appBadgeEnabled = this.#appBadge.enabled;
  readonly mascotEnabled = this.#mascot.enabled;
  readonly weatherEffectsEnabled = this.#weather.effectsEnabled;
  /** False offline: account changes and logout need the server. */
  readonly canWrite = this.#authStore.canWrite;
  readonly pushState = this.#pushNotifications.state;
  readonly pushBusy = this.#pushNotifications.busy;
  readonly showIosInstallHint = this.#pushNotifications.showIosInstallHint;
  readonly pushChecked = computed(
    () => this.#pushPending() ?? this.pushState() === 'on',
  );
  readonly emailRemindersChecked = computed(
    () => this.#emailPending() ?? this.currentUser()?.emailReminders ?? false,
  );
  readonly pushSwitchDisabled = computed(
    () =>
      !['on', 'off'].includes(this.pushState()) ||
      !this.canWrite() ||
      this.pushBusy(),
  );

  /** The switches show the wanted value while the request is in flight. */
  readonly #pushPending = signal<boolean | null>(null);
  readonly #emailPending = signal<boolean | null>(null);

  readonly sanitizedAvatarUrl = computed(() => {
    const url = this.userAvatar();
    if (!url) return undefined;
    return (
      this.#sanitizer.sanitize(SecurityContext.URL, url as string) || undefined
    );
  });

  constructor() {
    // Config and permission need the server; reload them when it is back.
    effect(() => {
      if (this.canWrite()) {
        void this.#pushNotifications.refresh();
      }
    });
  }

  onMascotChange(enabled: boolean): void {
    this.#mascot.setEnabled(enabled);
  }

  onAppBadgeChange(enabled: boolean): void {
    this.#appBadge.setEnabled(enabled);
  }

  async onPushChange(enabled: boolean): Promise<void> {
    this.#pushPending.set(enabled);
    try {
      if (enabled) {
        await this.#pushNotifications.enable();
      } else {
        await this.#pushNotifications.disable();
      }
    } finally {
      this.#pushPending.set(null);
    }
  }

  async onEmailRemindersChange(enabled: boolean): Promise<void> {
    this.#emailPending.set(enabled);
    try {
      await this.#authStore.setEmailReminders(enabled);
    } catch {
      // The interceptor showed the error; the switch returns to the saved value.
    } finally {
      this.#emailPending.set(null);
    }
  }

  onWeatherEffectsChange(enabled: boolean): void {
    this.#weather.setEffectsEnabled(enabled);
  }

  @HostListener('document:click', ['$event'])
  onDocumentClick(event: MouseEvent): void {
    const target = event.target as HTMLElement;
    const isClickInside = target.closest('.user-profile-container');
    if (!isClickInside && this.isMenuOpen()) {
      this.isMenuOpen.set(false);
      this.activePanel.set('profile');
    }
  }

  @HostListener('window:delete-avatar-command')
  onDeleteAvatarCommand(): void {
    this.onDeleteAvatar();
  }

  // 13. Public methods
  onToggleMenu(): void {
    this.isMenuOpen.update((v) => !v);
    if (!this.isMenuOpen()) {
      this.activePanel.set('profile');
    }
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
