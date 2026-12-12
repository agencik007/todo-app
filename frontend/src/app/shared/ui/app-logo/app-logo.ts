import { ChangeDetectionStrategy, Component, input } from '@angular/core';

/**
 * The app mark: three ticked rows on a tile in the theme's primary colour.
 * The single source of its shape — the PNG/ICO icons are drawn from the masters
 * in `public/icons/icon.svg` and `scripts/icons/*.svg`, which copy these paths
 * (scaled to a 512 viewBox) in the default Ocean Depth colours.
 */
@Component({
  selector: 'app-logo',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './app-logo.html',
  styleUrl: './app-logo.scss',
  host: {
    'aria-hidden': 'true',
    '[class.app-logo--draw]': 'drawDelays() !== null',
  },
})
export class AppLogoComponent {
  static readonly ROWS = [
    { check: 'M5 8.5 l3 3 l5.5 -6', line: 'M18 9 H27' },
    { check: 'M5 17 l3 3 l5.5 -6', line: 'M18 17.5 H27' },
    { check: 'M5 25.5 l3 3 l5.5 -6', line: 'M18 26 H27' },
  ] as const;

  /** Per-row start (ms) to draw the ticks in; null shows them at once. */
  readonly drawDelays = input<readonly number[] | null>(null);

  readonly rows = AppLogoComponent.ROWS;
}
