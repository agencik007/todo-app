import { computed, signal } from '@angular/core';
import {
  MascotReaction,
  MascotScene,
  sceneDuration,
} from '../../../../core/services/mascot-scenes';
import type { MascotOuting } from '../../../../core/services/mascot.service';

export const motionDuration = {
  ...sceneDuration,
  away: 0,
  press: 0,
  jump: 820,
  thinking: 4000,
  joy: 700,
  trip: 3600,
  walk: 12000,
  pirouette: 3000,
  dizzy: 2000,
  sun: 4000,
} as const;

export type Motion = keyof typeof motionDuration;
export type FormPose = 'idle' | 'thinking' | 'urging';

// Priority belongs to the event, not the pose. Dizziness after a trip
// is interruptible, while dizziness triggered by the pointer takes precedence.
const priority = {
  sleep: 0,
  ambient: 1,
  weather: 2,
  task: 3,
  interaction: 4,
  form: 5,
  preview: 6,
};
type Source = keyof typeof priority;
interface ActiveMotion {
  name: Motion;
  source: Source;
  endsAt: number | null;
}

/** One owner per drawing. Leaving a scene always invalidates its completion. */
export class MascotState {
  readonly #active = signal<ActiveMotion | null>(null);
  readonly motion = computed(() => this.#active()?.name ?? 'idle');
  readonly endsAt = computed(() => this.#active()?.endsAt ?? null);
  readonly #render: (name: Motion | 'idle') => void;
  #timer: ReturnType<typeof setTimeout> | null = null;
  #pending: MascotReaction | null = null;

  constructor(render: (name: Motion | 'idle') => void) {
    this.#render = render;
  }

  canStart(source: Source): boolean {
    const current = this.#active();
    if (!current) return true;
    if (
      current.name === 'sleep' &&
      (source === 'ambient' || source === 'weather')
    )
      return false;
    return (
      priority[source] > priority[current.source] ||
      (source === 'task' && current.source === 'task')
    );
  }

  ambient(name: MascotScene | MascotOuting): void {
    const source = name === 'sleep' ? 'sleep' : 'ambient';
    if (this.canStart(source)) this.#enter(name, source);
  }
  weather(name: 'sun' | MascotScene): boolean {
    if (!this.canStart('weather')) return false;
    this.#enter(name, 'weather');
    return true;
  }
  interact(name: 'wake' | 'dizzy' | 'shy'): void {
    if (this.canStart('interaction')) this.#enter(name, 'interaction');
  }
  press(): void {
    if (
      this.canStart('interaction') ||
      this.#active()?.source === 'interaction'
    )
      this.#enter('press', 'interaction');
  }
  release(): void {
    const current = this.#active();
    if (current?.name === 'press') this.#finish(current);
  }
  task(name: MascotReaction): void {
    if (this.canStart('task')) this.#enter(name, 'task');
    else if (this.#active()?.source !== 'preview') this.#pending = name;
  }
  preview(name: Exclude<Motion, 'away' | 'jump' | 'press'>): void {
    this.#pending = null;
    this.#enter(name, 'preview');
  }
  closePreview(): void {
    if (this.#active()?.source === 'preview') this.reset();
  }
  activity(): void {
    const active = this.#active();
    if (!active || active.source === 'preview') return;
    if (active.name === 'sleep' || active.name === 'yawn')
      this.interact('wake');
    else if (active.name === 'bored' || active.name === 'curious') this.reset();
  }
  waitForJump(): void {
    this.#enter('away', 'form');
  }
  jump(): () => void {
    const current = this.#enter('jump', 'form');
    return () => this.#finish(current);
  }
  /** A resize ends a measured flight early, preserving any pending task. */
  land(): void {
    const current = this.#active();
    if (
      current &&
      ['jump', 'trip', 'pirouette', 'walk', 'balloon'].includes(current.name)
    )
      this.#finish(current, true);
  }
  /** Disable, hide or explicitly reset. Nothing should replay on return. */
  reset(): void {
    this.#pending = null;
    this.#leave();
    this.#render('idle');
  }
  dispose(): void {
    this.#pending = null;
    this.#leave();
  }

  #leave(): void {
    if (this.#timer !== null) clearTimeout(this.#timer);
    this.#timer = null;
    this.#active.set(null);
  }

  #enter(name: Motion, source: Source): ActiveMotion {
    this.#leave();
    const duration = motionDuration[name];
    const current = {
      name,
      source,
      endsAt: duration ? Date.now() + duration : null,
    };
    this.#active.set(current);
    // A jump ends on the Web Animation's finish event. Sleep, press and away
    // last until an external event. All other scenes share this one timer.
    if (duration && name !== 'jump') {
      this.#timer = setTimeout(() => this.#finish(current), duration);
    }
    this.#render(name);
    return current;
  }

  #finish(current: ActiveMotion, interrupted = false): void {
    if (this.#active() !== current) return;
    const pending = this.#pending;
    this.#pending = null;
    if (pending) this.#enter(pending, 'task');
    else if (
      !interrupted &&
      (current.name === 'trip' || current.name === 'pirouette')
    ) {
      this.#enter('dizzy', current.source);
    } else this.reset();
  }
}
