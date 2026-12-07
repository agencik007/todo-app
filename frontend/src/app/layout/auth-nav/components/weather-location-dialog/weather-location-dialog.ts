import {
  ChangeDetectionStrategy,
  Component,
  inject,
  model,
  output,
} from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { TranslatePipe } from '@ngx-translate/core';
import {
  AutoCompleteCompleteEvent,
  AutoCompleteModule,
  AutoCompleteSelectEvent,
} from 'primeng/autocomplete';
import { ButtonModule } from 'primeng/button';
import { DialogModule } from 'primeng/dialog';
import { Subject, switchMap } from 'rxjs';
import { ChosenLocation } from '../../../../core/models/weather.model';
import { LanguageService } from '../../../../core/services/language.service';
import { LocationSearchService } from '../../../../core/services/location-search.service';
import { WeatherService } from '../../../../core/services/weather.service';

/**
 * Where the mascot's weather is for: a city picked by name, or the device's
 * position. Opens from the settings dialog. A city search sends only the
 * typed text, never the device's position.
 */
@Component({
  selector: 'app-weather-location-dialog',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [AutoCompleteModule, ButtonModule, DialogModule, TranslatePipe],
  templateUrl: './weather-location-dialog.html',
  styleUrl: './weather-location-dialog.scss',
})
export class WeatherLocationDialogComponent {
  readonly #languageService = inject(LanguageService);
  readonly #locationSearch = inject(LocationSearchService);
  readonly #weather = inject(WeatherService);

  readonly visible = model(false);

  /** The dialog has finished closing (after its animation). */
  readonly closed = output<void>();

  readonly place = this.#weather.place;
  readonly needsLocation = this.#weather.needsLocation;
  readonly chosenLocation = this.#weather.chosenLocation;

  readonly #queries = new Subject<string>();
  readonly suggestions = toSignal(
    this.#queries.pipe(
      switchMap((query) =>
        this.#locationSearch.search(
          query.trim(),
          this.#languageService.currentLang(),
        ),
      ),
    ),
    { initialValue: [] as ChosenLocation[] },
  );

  /** "Kraków, Lesser Poland, Poland" in the suggestions. */
  readonly cityLabel = (location: ChosenLocation): string =>
    location.region ? `${location.name}, ${location.region}` : location.name;

  onSearch(event: AutoCompleteCompleteEvent): void {
    this.#queries.next(event.query);
  }

  onChooseCity(event: AutoCompleteSelectEvent): void {
    this.#weather.chooseLocation(event.value as ChosenLocation);
    this.visible.set(false);
  }

  onUseDeviceLocation(): void {
    this.#weather.useDeviceLocation();
    this.visible.set(false);
  }
}
