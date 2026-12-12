import { MascotScene } from '../../../../core/services/mascot-scenes';

export class MascotIdle {
  #since = Date.now();
  #stage = 0;
  #hover = 0;
  #inspected = false;
  #angle: number | null = null;
  #turn = 0;
  #lastMove = 0;
  #blinkAt = 0;
  #gestureAt = Date.now() + 12000 + Math.random() * 12000;

  get canTravel(): boolean {
    const quiet = Date.now() - this.#since;
    return quiet >= 10000 && quiet < 90000 && !this.#hover;
  }

  activity(): void {
    this.#since = Date.now();
    this.#stage = 0;
  }
  leave(): void {
    this.#hover = 0;
    this.#inspected = false;
    this.#angle = null;
    this.#turn = 0;
  }

  pointer(event: PointerEvent, rect: DOMRect): boolean {
    const x = event.clientX - rect.left - rect.width / 2;
    const y = event.clientY - rect.top - rect.height / 2;
    const r = Math.hypot(x, y);
    const now = Date.now();
    if (r <= 28) {
      if (!this.#hover) this.#hover = now;
    } else {
      this.#hover = 0;
      this.#inspected = false;
    }
    if (r > 160 || r < 30 || now - this.#lastMove > 250) {
      this.#angle = null;
      this.#turn = 0;
    }
    if (r <= 160 && r >= 30) {
      const angle = Math.atan2(y, x);
      const delta = angle - (this.#angle ?? angle);
      this.#turn += Math.atan2(Math.sin(delta), Math.cos(delta));
      this.#angle = angle;
      this.#lastMove = now;
      if (Math.abs(this.#turn) > Math.PI * 3) {
        this.#turn = 0;
        return true;
      }
    }
    return false;
  }

  inspectHover(): boolean {
    if (this.#inspected || this.#hover <= 0 || Date.now() - this.#hover < 650)
      return false;
    this.#inspected = true;
    return true;
  }

  takeHover(): boolean {
    if (this.#hover <= 0 || Date.now() - this.#hover < 2200) return false;
    this.#hover = -1;
    return true;
  }

  next(overdue: boolean): MascotScene | 'blink' | null {
    const now = Date.now();
    const quiet = now - this.#since;

    const stage =
      quiet >= 120000
        ? 4
        : quiet >= 90000
          ? 3
          : quiet >= 45000
            ? 2
            : quiet >= 15000
              ? 1
              : 0;
    if (stage > this.#stage) {
      this.#stage = stage;
      if (stage === 4) return 'sleep';
      if (stage === 3) return 'yawn';
      if (stage === 2) return 'bored';
      return overdue ? 'concerned' : 'curious';
    }
    if (
      now >= this.#gestureAt &&
      quiet >= 2500 &&
      quiet < 10000 &&
      !this.#hover
    ) {
      this.#gestureAt = now + 12000 + Math.random() * 12000;
      return Math.random() < 0.5
        ? 'antic'
        : Math.random() < 0.5
          ? 'stretch'
          : 'balance';
    }
    if (now >= this.#blinkAt) {
      const hour = new Date(now).getHours();
      const sleepy = hour >= 19 || hour < 5;
      this.#blinkAt =
        now +
        (sleepy ? 2000 + Math.random() * 2600 : 3000 + Math.random() * 5000);
      return 'blink';
    }
    return null;
  }
}
