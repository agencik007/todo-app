import { DOCUMENT } from '@angular/common';
import {
  afterNextRender,
  ChangeDetectionStrategy,
  Component,
  inject,
  isDevMode,
  OnInit,
} from '@angular/core';
import { RouterOutlet } from '@angular/router';
import { TranslatePipe, TranslateService } from '@ngx-translate/core';
import { ButtonModule } from 'primeng/button';
import { ToastModule } from 'primeng/toast';
import { AppUpdateService } from './core/services/app-update.service';
import { ChangelogService } from './core/services/changelog.service';
import { ChristmasService } from './core/services/christmas.service';
import { CommandPaletteService } from './core/services/command-palette.service';
import { LoginAnimationService } from './core/services/login-animation.service';
import { TodoMascotPreviewComponent } from './features/todos/components/todo-mascot-preview/todo-mascot-preview';
import { AuthNavComponent } from './layout/auth-nav/components/auth-nav/auth-nav';
import { ChristmasSnowComponent } from './shared/components/christmas-snow/christmas-snow.component';
import { CommandPaletteComponent } from './shared/components/command-palette/command-palette';
import { DynamicBackgroundComponent } from './shared/components/dynamic-background/dynamic-background.component';
import { LoginAnimationComponent } from './shared/components/login-animation/login-animation';
import { OfflineBannerComponent } from './shared/components/offline-banner/offline-banner.component';
import { WeatherEffectsPreviewComponent } from './shared/components/weather-effects/weather-effects-preview/weather-effects-preview.component';
import { WeatherEffectsComponent } from './shared/components/weather-effects/weather-effects.component';
import { WhatsNewBannerComponent } from './shared/components/whats-new-banner/whats-new-banner.component';
import { WhatsNewDialogComponent } from './shared/components/whats-new-dialog/whats-new-dialog.component';
@Component({
  selector: 'app-root',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    RouterOutlet,
    AuthNavComponent,
    ToastModule,
    ButtonModule,
    TranslatePipe,
    ChristmasSnowComponent,
    CommandPaletteComponent,
    DynamicBackgroundComponent,
    OfflineBannerComponent,
    WhatsNewBannerComponent,
    WhatsNewDialogComponent,
    LoginAnimationComponent,
    WeatherEffectsComponent,
    WeatherEffectsPreviewComponent,
    TodoMascotPreviewComponent,
  ],
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App implements OnInit {
  readonly #appUpdate = inject(AppUpdateService);
  readonly #changelog = inject(ChangelogService);

  protected readonly isCommandPaletteOpen = inject(CommandPaletteService)
    .isOpen;
  protected readonly isLoginAnimating = inject(LoginAnimationService)
    .isAnimating;
  protected readonly isHistoryOpen = this.#changelog.historyOpen;
  protected readonly isChristmasActive = inject(ChristmasService).active;

  protected readonly appUpdateToastKey = AppUpdateService.TOAST_KEY;
  protected readonly title = 'Todo App';
  /** Shows the mascot and weather test bars (`ng serve` only). */
  protected readonly isDevMode = isDevMode();
  private readonly translate = inject(TranslateService);
  private readonly document = inject(DOCUMENT);

  constructor() {
    // Reads the acknowledged version only in the browser, after hydration.
    afterNextRender(() => this.#changelog.init());
  }

  ngOnInit(): void {
    this.translate.onLangChange.subscribe((event) => {
      this.document.documentElement.lang = event.lang;
    });

    // Set initial lang
    const currentLang =
      this.translate.currentLang || this.translate.defaultLang;
    if (currentLang) {
      this.document.documentElement.lang = currentLang;
    }
  }

  onReload(): void {
    this.#appUpdate.reload();
  }
}
