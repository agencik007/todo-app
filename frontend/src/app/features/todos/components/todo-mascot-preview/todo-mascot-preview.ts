import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  inject,
  signal,
} from '@angular/core';
import { RouterLink } from '@angular/router';
import { TranslatePipe } from '@ngx-translate/core';
import { ButtonModule } from 'primeng/button';
import { TooltipModule } from 'primeng/tooltip';
import {
  MascotPreviewAction,
  MascotPreviewService,
} from '../../../../core/services/mascot-preview.service';
import { MascotService } from '../../../../core/services/mascot.service';
import { IconButtonDirective } from '../../../../shared/ui/icon-button/icon-button.directive';

interface PreviewItem {
  action: MascotPreviewAction;
  label: string;
  /** Shows nothing with reduced motion. */
  moves: boolean;
}

/**
 * Dev-only bar for testing the mascot's states, folded into one button above
 * the weather one. Unfolded, its buttons play a state on the mascot on screen.
 * `App` renders it only in dev mode.
 */
@Component({
  selector: 'app-todo-mascot-preview',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    RouterLink,
    ButtonModule,
    TooltipModule,
    TranslatePipe,
    IconButtonDirective,
  ],
  templateUrl: './todo-mascot-preview.html',
  styleUrl: './todo-mascot-preview.scss',
})
export class TodoMascotPreviewComponent {
  readonly #preview = inject(MascotPreviewService);
  readonly #mascot = inject(MascotService);
  readonly #destroyRef = inject(DestroyRef);

  static readonly ITEMS: readonly PreviewItem[] = [
    { action: 'idle', label: 'MASCOT_PREVIEW.IDLE', moves: false },
    { action: 'blink', label: 'MASCOT_PREVIEW.BLINK', moves: true },
    { action: 'antic', label: 'MASCOT_PREVIEW.ANTIC', moves: true },
    { action: 'wander', label: 'MASCOT_PREVIEW.WANDER', moves: true },
    { action: 'joy', label: 'MASCOT_PREVIEW.JOY', moves: false },
    { action: 'trip', label: 'MASCOT_PREVIEW.TRIP', moves: true },
    { action: 'walk', label: 'MASCOT_PREVIEW.WALK', moves: true },
    { action: 'pirouette', label: 'MASCOT_PREVIEW.PIROUETTE', moves: true },
    { action: 'dizzy', label: 'MASCOT_PREVIEW.DIZZY', moves: true },
    { action: 'thinking', label: 'MASCOT_PREVIEW.THINKING', moves: false },
    { action: 'jump', label: 'MASCOT_PREVIEW.JUMP', moves: true },
    { action: 'form', label: 'MASCOT_PREVIEW.FORM', moves: false },
  ];

  readonly isOpen = this.#preview.isOpen;
  readonly target = this.#preview.target;
  readonly enabled = this.#mascot.enabled;
  readonly reducedMotion = signal(false);

  readonly state = computed(() => this.target()?.state() ?? null);
  readonly items = computed(() => {
    const unavailable = !this.target() || !this.enabled();
    const still = this.reducedMotion();
    return TodoMascotPreviewComponent.ITEMS.map((item) => ({
      ...item,
      disabled: unavailable || (still && item.moves),
    }));
  });

  constructor() {
    const query = matchMedia('(prefers-reduced-motion: reduce)');
    const read = (): void => this.reducedMotion.set(query.matches);
    read();
    query.addEventListener('change', read);
    this.#destroyRef.onDestroy(() => query.removeEventListener('change', read));
  }

  onToggleOpen(): void {
    this.isOpen.update((isOpen) => !isOpen);
  }

  onPlay(action: MascotPreviewAction, event: MouseEvent): void {
    const button = event.currentTarget as Element | null;
    this.target()?.playPreview(action, button?.getBoundingClientRect() ?? null);
  }

  onToggleEnabled(): void {
    this.#mascot.setEnabled(!this.enabled());
  }
}
