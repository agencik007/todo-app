import { DOCUMENT } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  signal,
} from '@angular/core';
import { TranslatePipe, TranslateService } from '@ngx-translate/core';
import { MessageService } from 'primeng/api';
import { ButtonModule } from 'primeng/button';
import { TooltipModule } from 'primeng/tooltip';
import { AppUpdateService } from '../../../core/services/app-update.service';
import { LoginAnimationService } from '../../../core/services/login-animation.service';
import { NetworkStatusService } from '../../../core/services/network-status.service';
import { IconButtonDirective } from '../../ui/icon-button/icon-button.directive';

type ToastSeverity = 'success' | 'info' | 'warn' | 'error';

interface ToastItem {
  severity: ToastSeverity;
  label: string;
  /** Same summary and lifetime as the toasts the app raises itself. */
  summary: string;
  life: number;
}

/**
 * Dev-only toolbox for UI states that are awkward to reach by hand: toasts, the
 * offline banner and the login animation, folded into one button.
 * `App` renders it only in dev mode, next to the mascot preview.
 */
@Component({
  selector: 'app-dev-toolbox',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [ButtonModule, TooltipModule, TranslatePipe, IconButtonDirective],
  templateUrl: './dev-toolbox.html',
  styleUrl: './dev-toolbox.scss',
})
export class DevToolboxComponent {
  readonly #messageService = inject(MessageService);
  readonly #translate = inject(TranslateService);
  readonly #networkStatus = inject(NetworkStatusService);
  readonly #loginAnimation = inject(LoginAnimationService);
  readonly #document = inject(DOCUMENT);

  static readonly TOASTS: readonly ToastItem[] = [
    {
      severity: 'success',
      label: 'DEV_TOOLBOX.TOAST_SUCCESS',
      summary: 'MESSAGES.SUCCESS',
      life: 3000,
    },
    {
      severity: 'info',
      label: 'DEV_TOOLBOX.TOAST_INFO',
      summary: 'DEV_TOOLBOX.TOAST_INFO',
      life: 3000,
    },
    {
      severity: 'warn',
      label: 'DEV_TOOLBOX.TOAST_WARN',
      summary: 'DEV_TOOLBOX.TOAST_WARN',
      life: 5000,
    },
    {
      severity: 'error',
      label: 'DEV_TOOLBOX.TOAST_ERROR',
      summary: 'MESSAGES.ERROR',
      life: 5000,
    },
  ];

  readonly toasts = DevToolboxComponent.TOASTS;
  readonly isOpen = signal(false);
  readonly isOffline = computed(() => !this.#networkStatus.online());
  readonly isLoginAnimating = this.#loginAnimation.isAnimating;

  onToggleOpen(): void {
    this.isOpen.update((isOpen) => !isOpen);
  }

  onShowToast(item: ToastItem): void {
    this.#messageService.add({
      severity: item.severity,
      summary: this.#translate.instant(item.summary),
      detail: this.#translate.instant('DEV_TOOLBOX.TOAST_DETAIL'),
      life: item.life,
    });
  }

  /** The reload toast of a new app version: sticky, in its own container. */
  onShowUpdateToast(): void {
    this.#messageService.clear(AppUpdateService.TOAST_KEY);
    this.#messageService.add({
      key: AppUpdateService.TOAST_KEY,
      severity: 'info',
      summary: this.#translate.instant('PWA.UPDATE_READY_SUMMARY'),
      detail: this.#translate.instant('PWA.UPDATE_READY_DETAIL'),
      sticky: true,
      closable: true,
    });
  }

  onClearToasts(): void {
    this.#messageService.clear();
  }

  /**
   * Fires the browser's own events, which `NetworkStatusService` listens to, so
   * the app runs the real path. Any API answer while "offline" flips it back
   * (the notification interceptor reports the server reachable).
   */
  onToggleOffline(): void {
    this.#document.defaultView?.dispatchEvent(
      new Event(this.isOffline() ? 'online' : 'offline'),
    );
  }

  onPlayLoginAnimation(): void {
    this.#loginAnimation.trigger();
  }
}
