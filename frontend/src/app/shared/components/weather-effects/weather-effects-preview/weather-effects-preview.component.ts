import {
  ChangeDetectionStrategy,
  Component,
  inject,
  signal,
} from '@angular/core';
import { TranslatePipe } from '@ngx-translate/core';
import { TooltipModule } from 'primeng/tooltip';
import { WeatherType } from '../../../../core/models/weather.model';
import { WeatherService } from '../../../../core/services/weather.service';
import { IconButtonDirective } from '../../../ui/icon-button/icon-button.directive';
import { WeatherIconComponent } from '../../weather-widget/weather-icon/weather-icon.component';

/**
 * Dev-only bar for testing the weather scenes, folded into one button in the
 * bottom left corner. Unfolded, one button per weather type plays its scene
 * right away and the first one switches between day and night. `App`
 * renders it only in dev mode.
 */
@Component({
  selector: 'app-weather-effects-preview',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    TooltipModule,
    TranslatePipe,
    IconButtonDirective,
    WeatherIconComponent,
  ],
  templateUrl: './weather-effects-preview.component.html',
  styleUrl: './weather-effects-preview.component.scss',
})
export class WeatherEffectsPreviewComponent {
  readonly #weatherService = inject(WeatherService);

  readonly isOpen = signal(false);
  readonly isDay = signal(true);

  /** Each type with the condition name the weather widget already uses. */
  readonly types: readonly { type: WeatherType; label: string }[] = [
    { type: 'sunny', label: 'WEATHER.CODE.CLEAR' },
    { type: 'partly-cloudy', label: 'WEATHER.CODE.PARTLY_CLOUDY' },
    { type: 'cloudy', label: 'WEATHER.CODE.OVERCAST' },
    { type: 'rainy', label: 'WEATHER.CODE.RAIN' },
    { type: 'stormy', label: 'WEATHER.CODE.THUNDERSTORM' },
    { type: 'snowy', label: 'WEATHER.CODE.SNOW' },
    { type: 'foggy', label: 'WEATHER.CODE.FOG' },
  ];

  onPlay(type: WeatherType): void {
    this.#weatherService.previewEffect(type, this.isDay());
  }

  onToggleOpen(): void {
    this.isOpen.update((isOpen) => !isOpen);
  }

  onToggleDayNight(): void {
    this.isDay.update((isDay) => !isDay);
  }
}
