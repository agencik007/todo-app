import { DOCUMENT } from '@angular/common';
import {
  afterNextRender,
  ChangeDetectionStrategy,
  Component,
  effect,
  inject,
  isDevMode,
  OnInit,
  untracked,
} from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { NavigationEnd, Router, RouterOutlet } from '@angular/router';
import { TranslatePipe, TranslateService } from '@ngx-translate/core';
import { ButtonModule } from 'primeng/button';
import { ToastModule } from 'primeng/toast';
import { filter, map } from 'rxjs';
import { AppUpdateService } from './core/services/app-update.service';
import { ChangelogService } from './core/services/changelog.service';
import { ChristmasService } from './core/services/christmas.service';
import { CommandPaletteService } from './core/services/command-palette.service';
import { GuidedTourService } from './core/services/guided-tour.service';
import { LoginAnimationService } from './core/services/login-animation.service';
import { OAuthService } from './core/services/oauth.service';
import { AuthStore } from './core/store/auth.store';
import { TodoMascotPreviewComponent } from './features/todos/components/todo-mascot-preview/todo-mascot-preview';
import { AuthNavComponent } from './layout/auth-nav/components/auth-nav/auth-nav';
import { ChristmasSnowComponent } from './shared/components/christmas-snow/christmas-snow.component';
import { CommandPaletteComponent } from './shared/components/command-palette/command-palette';
import { DevToolboxComponent } from './shared/components/dev-toolbox/dev-toolbox';
import { DynamicBackgroundComponent } from './shared/components/dynamic-background/dynamic-background.component';
import { LoginAnimationComponent } from './shared/components/login-animation/login-animation';
import { OfflineBannerComponent } from './shared/components/offline-banner/offline-banner.component';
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
    TodoMascotPreviewComponent,
    DevToolboxComponent,
  ],
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App implements OnInit {
  readonly #appUpdate = inject(AppUpdateService);
  readonly #changelog = inject(ChangelogService);
  readonly #loginAnimation = inject(LoginAnimationService);
  readonly #oauth = inject(OAuthService);
  readonly #authStore = inject(AuthStore);
  readonly #guidedTour = inject(GuidedTourService);
  readonly #router = inject(Router);

  /** The current route, so the tour starts on the task list only. */
  readonly #url = toSignal(
    this.#router.events.pipe(
      filter((event) => event instanceof NavigationEnd),
      map((event) => event.urlAfterRedirects),
    ),
    { initialValue: this.#router.url },
  );

  protected readonly isCommandPaletteOpen = inject(CommandPaletteService)
    .isOpen;
  protected readonly isLoginAnimating = this.#loginAnimation.isAnimating;
  protected readonly isHistoryOpen = this.#changelog.historyOpen;
  protected readonly isChristmasActive = inject(ChristmasService).active;

  protected readonly appUpdateToastKey = AppUpdateService.TOAST_KEY;
  protected readonly title = 'Todo App';
  /** Shows the dev toolbox and the mascot test bar (`ng serve` only). */
  protected readonly isDevMode = isDevMode();
  private readonly translate = inject(TranslateService);
  private readonly document = inject(DOCUMENT);

  constructor() {
    // Browser storage is read only after hydration.
    afterNextRender(() => {
      this.#changelog.init();
      this.#greetProviderSignIn();
    });

    // A new user's first visit to the task list (right after /welcome) starts
    // the tour. The service decides whether it is still needed.
    effect(() => {
      const onTaskList = this.#url().startsWith('/todos');
      const needsTour = this.#authStore.currentUser()?.tourCompleted === false;
      // Read here too, so going back online starts a tour that had to wait.
      const canWrite = this.#authStore.canWrite();
      if (onTaskList && needsTour && canWrite) {
        untracked(() => void this.#guidedTour.startIfNeeded());
      }
    });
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

  /**
   * Signing in with a provider reloads the app, so the animation the sign-in
   * form starts itself is started here, once the session is restored.
   */
  #greetProviderSignIn(): void {
    if (this.#oauth.consumeSignIn() && this.#authStore.isAuthenticated()) {
      this.#loginAnimation.trigger();
    }
  }

  onReload(): void {
    this.#appUpdate.reload();
  }
}
