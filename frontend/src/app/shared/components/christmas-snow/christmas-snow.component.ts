import { ChangeDetectionStrategy, Component } from '@angular/core';
import { seededRandom } from '../../utils/seeded-random.util';

interface Flake {
  left: number;
  size: number;
  opacity: number;
  drift: number;
  delay: number;
  duration: number;
}

function createFlakes(count: number): Flake[] {
  const random = seededRandom(1224);
  return Array.from({ length: count }, () => ({
    left: random() * 100,
    size: 2 + random() * 4,
    opacity: 0.35 + random() * 0.45,
    drift: (random() - 0.5) * 120,
    delay: random() * -24,
    duration: 14 + random() * 14,
  }));
}

/**
 * Gently falling snow behind the page, shown while the Christmas setting is
 * active. Decorative only; the stylesheet hides it for reduced motion.
 */
@Component({
  selector: 'app-christmas-snow',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './christmas-snow.component.html',
  styleUrl: './christmas-snow.component.scss',
  host: {
    'aria-hidden': 'true',
  },
})
export class ChristmasSnowComponent {
  readonly flakes = createFlakes(40);
}
