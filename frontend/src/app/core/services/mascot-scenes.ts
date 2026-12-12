export const balloonTiming = {
  ascent: 2500,
  away: 3000,
  burst: 1450,
} as const;

export const sceneDuration = {
  antic: 1400,
  curious: 1800,
  bored: 3400,
  yawn: 2300,
  sleep: 0,
  wake: 1600,
  surprised: 850,
  proud: 1600,
  dance: 2500,
  finale: 3000,
  concerned: 2000,
  relieved: 1400,
  welcome: 1800,
  shy: 2400,
  confused: 1700,
  motivated: 1400,
  nod: 1100,
  clap: 1400,
  sneak: 3600,
  peek: 3400,
  stretch: 2300,
  juggle: 3600,
  pushUp: 2900,
  balance: 2700,
  magic: 2300,
  balloon: balloonTiming.ascent + balloonTiming.away + balloonTiming.burst,
  read: 3900,
  coffee: 3100,
  wind: 2600,
  frost: 2400,
  fan: 2300,
  umbrella: 2600,
  thunder: 1900,
  snowman: 3400,
  night: 4200,
} as const;
export type MascotScene = keyof typeof sceneDuration;

export type TaskFeedback =
  'created' | 'failed' | 'undone' | 'completed' | 'overdue' | 'last';
export type MascotReaction =
  | 'joy'
  | 'motivated'
  | 'clap'
  | 'proud'
  | 'dance'
  | 'finale'
  | 'relieved'
  | 'nod'
  | 'confused'
  | 'surprised';

export class TaskReactions {
  #recent: number[] = [];
  next(event: TaskFeedback): MascotReaction {
    if (event === 'failed' || event === 'undone') {
      this.#recent = [];
      return event === 'failed' ? 'confused' : 'surprised';
    }
    if (event === 'created') return 'nod';
    if (event === 'last') {
      this.#recent = [];
      return 'finale';
    }
    const now = Date.now();
    this.#recent = this.#recent.filter((time) => now - time < 15000);
    this.#recent.push(now);
    if (this.#recent.length >= 5) {
      this.#recent = [];
      return 'dance';
    }
    if (event === 'overdue') return 'relieved';
    return (['joy', 'motivated', 'clap', 'proud'] as const)[
      this.#recent.length - 1
    ];
  }
}
