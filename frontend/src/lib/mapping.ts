export const DURATION_MIN_MS = 150
export const DURATION_MAX_MS = 800
export const REGIME_CLIP = 1.5

// TODO(P18): placeholder curve, decide with the listening pass
export function durationMs(regime: number): number {
  const clipped = Math.max(-REGIME_CLIP, Math.min(REGIME_CLIP, regime))
  const progress = (clipped + REGIME_CLIP) / (2 * REGIME_CLIP)

  return DURATION_MAX_MS - progress * (DURATION_MAX_MS - DURATION_MIN_MS)
}
