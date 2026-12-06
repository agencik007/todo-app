import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
} from '@angular/core';
import { TranslatePipe } from '@ngx-translate/core';
import { ButtonModule } from 'primeng/button';
import { formatReleaseDate } from '../../../core/changelog/release.util';
import { ChangelogService } from '../../../core/services/changelog.service';

/**
 * Shown above the page once after an update: the newest release's highlights.
 * It never takes focus or covers the content. Closing it, or opening the
 * history, acknowledges the version.
 */
@Component({
  selector: 'app-whats-new-banner',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [ButtonModule, TranslatePipe],
  templateUrl: './whats-new-banner.component.html',
  styleUrl: './whats-new-banner.component.scss',
})
export class WhatsNewBannerComponent {
  readonly #changelog = inject(ChangelogService);

  readonly visible = this.#changelog.showBanner;
  readonly version = this.#changelog.currentVersion;
  readonly date = computed(() =>
    formatReleaseDate(this.#changelog.latest.date, this.#changelog.lang()),
  );
  readonly highlights = computed(() =>
    this.#changelog.latest.highlights.map(
      (highlight) => highlight[this.#changelog.lang()],
    ),
  );

  onSeeChanges(): void {
    this.#changelog.openHistory();
  }

  onDismiss(): void {
    this.#changelog.dismiss();
  }
}
