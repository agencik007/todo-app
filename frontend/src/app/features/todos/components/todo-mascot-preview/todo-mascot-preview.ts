import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  effect,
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
import {
  MascotWeatherPreview,
  MascotWeatherService,
} from '../../../../core/services/mascot-weather.service';
import { MascotService } from '../../../../core/services/mascot.service';
import { IconButtonDirective } from '../../../../shared/ui/icon-button/icon-button.directive';

import {
  MascotScene,
  sceneDuration,
} from '../../../../core/services/mascot-scenes';

interface PreviewItem {
  action: MascotPreviewAction;
  label: string;
  /** Shows nothing with reduced motion. */
  moves: boolean;
}

/**
 * Dev-only bar for testing the mascot's states and weather, folded into one
 * button. Unfolded, its buttons play a state on the mascot on screen.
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
  readonly #mascotWeather = inject(MascotWeatherService);
  readonly #destroyRef = inject(DestroyRef);

  static readonly ITEMS: readonly PreviewItem[] = [
    { action: 'idle', label: 'MASCOT_PREVIEW.IDLE', moves: false },
    { action: 'blink', label: 'MASCOT_PREVIEW.BLINK', moves: true },

    { action: 'wander', label: 'MASCOT_PREVIEW.WANDER', moves: true },
    { action: 'joy', label: 'MASCOT_PREVIEW.JOY', moves: false },
    ...(Object.keys(sceneDuration) as MascotScene[]).map((action) => ({
      action,
      label: 'MASCOT_PREVIEW.' + action.toUpperCase(),
      moves: true,
    })),
    { action: 'trip', label: 'MASCOT_PREVIEW.TRIP', moves: true },
    { action: 'walk', label: 'MASCOT_PREVIEW.WALK', moves: true },
    { action: 'pirouette', label: 'MASCOT_PREVIEW.PIROUETTE', moves: true },
    { action: 'dizzy', label: 'MASCOT_PREVIEW.DIZZY', moves: true },
    { action: 'thinking', label: 'MASCOT_PREVIEW.THINKING', moves: false },
    { action: 'jump', label: 'MASCOT_PREVIEW.JUMP', moves: true },
    { action: 'form', label: 'MASCOT_PREVIEW.FORM', moves: false },
  ];

  /** Weather scenes; "real" goes back to the forecast. */
  static readonly WEATHER_ITEMS: readonly {
    scene: MascotWeatherPreview;
    label: string;
  }[] = [
    { scene: 'rain', label: 'MASCOT_PREVIEW.RAIN' },
    { scene: 'storm', label: 'MASCOT_PREVIEW.STORM' },
    { scene: 'snow', label: 'MASCOT_PREVIEW.SNOW' },
    { scene: 'sun', label: 'MASCOT_PREVIEW.SUN' },
    { scene: 'bubble', label: 'MASCOT_PREVIEW.BUBBLE' },
    { scene: 'real', label: 'MASCOT_PREVIEW.REAL_WEATHER' },
  ];

  readonly weatherItems = TodoMascotPreviewComponent.WEATHER_ITEMS;
  readonly isOpen = this.#preview.isOpen;
  readonly target = this.#preview.target;
  readonly enabled = this.#mascot.enabled;
  readonly reducedMotion = signal(false);
  readonly #now = signal(Date.now());
  readonly animationSeconds = computed(() =>
    this.#secondsUntil(this.target()?.animationEndsAt()),
  );
  readonly tripSeconds = computed(() =>
    this.#secondsUntil(this.target()?.nextTripCheckAt()),
  );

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
    effect((onCleanup) => {
      if (this.isOpen() && this.enabled() && this.target()) {
        this.#now.set(Date.now());
        const timer = setInterval(() => this.#now.set(Date.now()), 250);
        onCleanup(() => clearInterval(timer));
      }
    });
    const query = matchMedia('(prefers-reduced-motion: reduce)');
    const read = (): void => this.reducedMotion.set(query.matches);
    read();
    query.addEventListener('change', read);
    this.#destroyRef.onDestroy(() => query.removeEventListener('change', read));
  }

  #secondsUntil(deadline: number | null | undefined): number | null {
    if (deadline == null) return null;
    // A manually started animation can begin between two clock ticks.
    const now = Math.max(this.#now(), Date.now());
    return Math.max(0, Math.ceil((deadline - now) / 1000));
  }

  onToggleOpen(): void {
    this.isOpen.update((isOpen) => !isOpen);
  }

  onPlay(action: MascotPreviewAction, event: MouseEvent): void {
    const button = event.currentTarget as Element | null;
    this.target()?.playPreview(action, button?.getBoundingClientRect() ?? null);
  }

  onPlayWeather(scene: MascotWeatherPreview): void {
    this.target()?.playPreview('idle', null);
    this.#mascotWeather.preview(scene);
  }

  onToggleEnabled(): void {
    this.#mascot.setEnabled(!this.enabled());
  }
}
