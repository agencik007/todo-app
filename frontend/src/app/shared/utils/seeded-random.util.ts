/**
 * Small deterministic PRNG so decorations land in the same spots on every
 * render (and on the server during SSR, avoiding hydration mismatches).
 */
export function seededRandom(seed: number): () => number {
  return () => {
    seed = (seed * 16807) % 2147483647;
    return (seed - 1) / 2147483646;
  };
}
