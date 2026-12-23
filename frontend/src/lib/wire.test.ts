import { describe, expect, it } from 'vitest'

import wireSamples from '../fixtures/wire-samples.json'
import { parseTickAndNote } from './parse'

describe('shared wire samples', () => {
    it.each(wireSamples.samples)('$name', (sample) => {
        const parsed = parseTickAndNote(JSON.stringify(sample.message))

        if (sample.valid) {
            expect(parsed).toEqual(sample.message)
        } else {
            expect(parsed).toBeNull()
        }
    })
})