import { balloonTiming } from '../../../../core/services/mascot-scenes';
import { MascotOuting } from '../../../../core/services/mascot.service';
import { motionDuration } from './mascot-state';

/** Owns the top-layer drawing and its Web Animations, never the active state. */
export class MascotFlight {
  readonly #host: HTMLElement;
  #flight: Animation[] = [];
  #followFrame = 0;
  constructor(host: HTMLElement) {
    this.#host = host;
  }
  get pinned(): boolean {
    return this.#host.hasAttribute('popover');
  }
  get supported(): boolean {
    return typeof this.#host.showPopover === 'function';
  }
  reset(): void {
    for (const animation of this.#flight) {
      animation.onfinish = null;
      animation.cancel();
    }
    this.#flight = [];
    cancelAnimationFrame(this.#followFrame);
    this.#host.style.removeProperty('translate');
    this.#host.removeAttribute('popover');
  }
  /**
   * Lifts the drawing into the browser's top layer (as a popover), pinned
   * over `rect`: out of the list column, which clips its content, and above
   * the dialog's mask.
   */
  #pin(rect: DOMRect): void {
    const vars = {
      '--pin-left': rect.left,
      '--pin-top': rect.top,
      '--pin-width': rect.width,
      '--pin-height': rect.height,
    };
    for (const [name, px] of Object.entries(vars)) {
      this.#host.style.setProperty(name, `${px}px`);
    }
    this.#host.setAttribute('popover', 'manual');
    this.#host.showPopover();
  }

  balloon(): void {
    const rect = this.#host.getBoundingClientRect();
    this.#pin(rect);
    this.#host.style.setProperty('--exit-y', `${-rect.bottom - 4}px`);
    this.#host.style.setProperty('--ascent', `${balloonTiming.ascent}ms`);
    this.#host.style.setProperty(
      '--return-at',
      `${balloonTiming.ascent + balloonTiming.away}ms`,
    );
    this.#host.style.setProperty('--burst', `${balloonTiming.burst}ms`);
  }
  outing(outing: MascotOuting): void {
    const rect = this.#host.getBoundingClientRect();
    const margin = 48;
    const width = document.documentElement.clientWidth;
    this.#host.style.setProperty('--trip-exit', `${-(rect.right + margin)}px`);
    this.#host.style.setProperty(
      '--trip-entry',
      `${width - rect.left + margin}px`,
    );
    this.#pin(rect);

    if (outing === 'walk') {
      const exit = rect.right + margin;
      const entry = width - rect.left + margin;
      const crossing = exit / (exit + entry);
      const rig = this.#host.querySelector<HTMLElement>('.rig');
      if (rig) {
        this.#flight = [
          rig.animate(
            [
              { transform: 'translateX(0)' },
              { offset: crossing, transform: `translateX(-${exit}px)` },
              { offset: crossing, transform: `translateX(${entry}px)` },
              { transform: 'translateX(0)' },
            ],
            motionDuration.walk,
          ),
        ];
      }
    }
  }
  /** `seat` says where the jump lands; it is asked again on every frame. */
  jump(from: DOMRect | null, seat: () => DOMRect, finish: () => void): void {
    const rig = this.#host.querySelector<HTMLElement>('.rig');
    const spin = this.#host.querySelector<HTMLElement>('.spin');
    if (!rig || !spin || !this.supported) {
      finish();
      return;
    }
    const to = seat();
    const start = from ?? new DOMRect(to.x, to.y - 120, to.width, to.height);
    const dx = start.x + start.width / 2 - (to.x + to.width / 2);
    const dy = start.y + start.height / 2 - (to.y + to.height / 2);
    const arc = 90;
    // A ballistic arc: even speed sideways, a parabola up and down
    const path: Keyframe[] = [
      { offset: 0, transform: `translate(${dx}px,${dy}px)` },
      { offset: 0.08, transform: `translate(${dx}px,${dy}px) scale(1.09,.88)` },
    ];
    for (let i = 0; i <= 12; i++) {
      const t = i / 12;
      const x = dx * (1 - t);
      const y = dy * (1 - t) - arc * 4 * t * (1 - t);
      path.push({
        offset: 0.1 + t * 0.7,
        transform: `translate(${x}px, ${y}px) scale(${1 - 0.07 * Math.cos(t * Math.PI)},${1 + 0.08 * Math.cos(t * Math.PI)})`,
      });
    }
    path.push(
      { offset: 0.87, transform: 'scale(1.12, 0.86)' },
      { offset: 0.95, transform: 'scale(.98,1.03)' },
      { offset: 1, transform: 'none' },
    );
    // Rolls the way it flies
    const roll = dx > 0 ? -360 : 360;
    const options = { duration: motionDuration.jump };

    this.#pin(to);
    this.#flight = [
      rig.animate(path, options),
      spin.animate(
        [
          { transform: 'none', easing: 'ease-in-out' },
          { offset: 0.8, transform: `rotate(${roll}deg)` },
          { transform: `rotate(${roll}deg)` },
        ],
        options,
      ),
    ];

    this.#flight[0].onfinish = finish;
    this.#follow(seat, to);
  }

  /**
   * The seat can move mid-air: on a phone the title field takes the focus and
   * the keyboard pushes the form up. The whole path shifts with it, and the
   * stylesheet eases the shift.
   */
  #follow(seat: () => DOMRect, pinned: DOMRect): void {
    this.#followFrame = requestAnimationFrame(() => {
      const now = seat();
      this.#host.style.translate = `${now.x - pinned.x}px ${now.y - pinned.y}px`;
      this.#follow(seat, pinned);
    });
  }
}
