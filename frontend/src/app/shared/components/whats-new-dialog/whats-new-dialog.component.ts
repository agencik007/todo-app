import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
} from '@angular/core';
import { TranslatePipe } from '@ngx-translate/core';
import { DialogModule } from 'primeng/dialog';
import { formatReleaseDate } from '../../../core/changelog/release.util';
import { ChangelogService } from '../../../core/services/changelog.service';

/** The full history of changes: numbered releases, then the earlier archive. */
@Component({
  selector: 'app-whats-new-dialog',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DialogModule, TranslatePipe],
  templateUrl: './whats-new-dialog.component.html',
  styleUrl: './whats-new-dialog.component.scss',
})
export class WhatsNewDialogComponent {
  readonly #changelog = inject(ChangelogService);

  readonly visible = this.#changelog.historyOpen;
  readonly releases = computed(() => {
    const lang = this.#changelog.lang();
    return this.#changelog.releases.map((release) => ({
      version: release.version,
      date: formatReleaseDate(release.date, lang),
      title: release.title[lang],
      changes: release.changes.map((change) => change[lang]),
      isNew: this.#changelog.isNew(release),
    }));
  });
  readonly archive = computed(() => {
    const lang = this.#changelog.lang();
    return this.#changelog.archive.map((entry) => ({
      date: formatReleaseDate(entry.date, lang),
      text: entry.text[lang],
    }));
  });

  onVisibleChange(visible: boolean): void {
    if (!visible) {
      this.#changelog.closeHistory();
    }
  }
}
