// Timing shared by the assemblies.
export const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
/** Slow at both ends, from 0 to 1. */
export const ease = (x) => {
  const f = clamp(x, 0, 1);
  return f * f * (3 - 2 * f);
};
/** Rise from 0 to 1 at `from`, fall back at `to`, each taking `soft` seconds. */
export const pulse = (t, from, to, soft) =>
  t < to ? ease((t - from) / soft) : 1 - ease((t - to) / soft);
/** Move `dots` along a curve, evenly spaced. `at` counts whole trips. */
export function flow(dots, curve, at) {
  dots.forEach((dot, i) => {
    curve.getPointAt((((at + i / dots.length) % 1) + 1) % 1, dot.position);
  });
}
