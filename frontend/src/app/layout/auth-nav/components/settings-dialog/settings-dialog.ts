import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  inject,
  model,
  signal,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { TranslatePipe } from '@ngx-translate/core';
import { DialogModule } from 'primeng/dialog';
import { ToggleSwitch } from 'primeng/toggleswitch';
import { AppBadgeService } from '../../../../core/services/app-badge.service';
import { ChangelogService } from '../../../../core/services/changelog.service';
import { ChristmasService } from '../../../../core/services/christmas.service';
import { GuidedTourService } from '../../../../core/services/guided-tour.service';
import { MascotWeatherService } from '../../../../core/services/mascot-weather.service';
import { MascotService } from '../../../../core/services/mascot.service';
import { PushNotificationsService } from '../../../../core/services/push-notifications.service';
import { WeatherService } from '../../../../core/services/weather.service';
import { AuthStore } from '../../../../core/store/auth.store';
import { BackgroundToggleComponent } from '../../../../shared/components/background-toggle/background-toggle.component';
import { ColorToggleComponent } from '../../../../shared/components/color-toggle/color-toggle.component';
import { LanguageSelectorComponent } from '../../../../shared/components/language-selector/language-selector.component';
import { ThemeToggleComponent } from '../../../../shared/components/theme-toggle/theme-toggle.component';
import { ApiTokensComponent } from '../api-tokens/api-tokens';
import { ConnectedAccountsComponent } from '../connected-accounts/connected-accounts';
import { WeatherLocationDialogComponent } from '../weather-location-dialog/weather-location-dialog';

@Component({
  selector: 'app-settings-dialog',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    ApiTokensComponent,
    BackgroundToggleComponent,
    ColorToggleComponent,
    ConnectedAccountsComponent,
    DialogModule,
    FormsModule,
    LanguageSelectorComponent,
    RouterLink,
    ThemeToggleComponent,
    ToggleSwitch,
    TranslatePipe,
    WeatherLocationDialogComponent,
  ],
  templateUrl: './settings-dialog.html',
  styleUrl: './settings-dialog.scss',
})
export class SettingsDialogComponent {
  // 1. Injects (readonly #private)
  readonly #authStore = inject(AuthStore);
  readonly #appBadge = inject(AppBadgeService);
  readonly #changelog = inject(ChangelogService);
  readonly #guidedTour = inject(GuidedTourService);
  readonly #christmas = inject(ChristmasService);
  readonly #mascot = inject(MascotService);
  readonly #mascotWeather = inject(MascotWeatherService);
  readonly #weather = inject(WeatherService);
  readonly #pushNotifications = inject(PushNotificationsService);

  // 3. Inputs / models
  readonly visible = model(false);

  // 6. Signals (always readonly)
  readonly currentUser = this.#authStore.currentUser;
  readonly appVersion = this.#changelog.currentVersion;
  readonly appBadgeAvailable = this.#appBadge.available;
  readonly appBadgeEnabled = this.#appBadge.enabled;
  readonly mascotEnabled = this.#mascot.enabled;
  readonly weatherEnabled = this.#mascotWeather.enabled;
  /** Where the weather is for: the picked city or the device's place. */
  readonly weatherPlace = computed(() => this.#weather.place()?.name ?? null);
  readonly weatherNeedsLocation = this.#weather.needsLocation;
  readonly isLocationOpen = signal(false);
  readonly christmasEnabled = this.#christmas.enabled;
  readonly christmasInSeason = this.#christmas.inSeason;
  /** False offline: the notification settings need the server. */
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

  constructor() {
    // Config and permission need the server; reload them when it is back.
    effect(() => {
      if (this.canWrite()) {
        void this.#pushNotifications.refresh();
      }
    });
  }

  // 14. Event handlers (use 'on' prefix)
  onMascotChange(enabled: boolean): void {
    this.#mascot.setEnabled(enabled);
  }

  onTour(): void {
    this.visible.set(false);
    void this.#guidedTour.start();
  }

  onWhatsNew(): void {
    this.visible.set(false);
    this.#changelog.openHistory();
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

  onWeatherChange(enabled: boolean): void {
    this.#mascotWeather.setEnabled(enabled);
  }

  onOpenLocation(): void {
    this.isLocationOpen.set(true);
  }

  onChristmasChange(enabled: boolean): void {
    this.#christmas.setEnabled(enabled);
  }
}
