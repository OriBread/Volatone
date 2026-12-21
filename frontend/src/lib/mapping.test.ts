import { describe, expect, it } from 'vitest'

import { durationMs } from './mapping'

describe('durationMs', () => {
  it('maps the regime endpoints to the duration endpoints', () => {
    expect(durationMs(-1.5)).toBe(800)
    expect(durationMs(1.5)).toBe(150)
  })

  it('decreases monotonically across the regime range', () => {
    const durations = Array.from({ length: 31 }, (_, index) => durationMs(-1.5 + index * 0.1))

    for (let index = 1; index < durations.length; index++) {
      expect(durations[index]).toBeLessThan(durations[index - 1])
    }
  })

  it('clamps regimes beyond the endpoints', () => {
    expect(durationMs(-2)).toBe(800)
    expect(durationMs(2)).toBe(150)
  })
})
