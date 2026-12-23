import { describe, expect, it, vi } from 'vitest'
import { durationMs } from './mapping'
import { SCALE_NOTES } from './scale'

// vi.mock is hoisted above imports, so shared fakes must come from vi.hoisted.
const fakes = vi.hoisted(() => ({
  trigger: vi.fn(),
  releaseAll: vi.fn(),
  dispose: vi.fn(),
  connect: vi.fn(),
  setPanValue: vi.fn(),
  pannerDispose: vi.fn(),
}))

vi.mock('tone', () => ({
  start: vi.fn().mockResolvedValue(undefined),
  now: () => 10, // the audio clock reads 10 s (already lookAhead-inclusive)
  // Tone.getContext(): lookAhead 0.1 s, hardware latency 0.1 s, per the mocks below.
  getContext: () => ({
    lookAhead: 0.1,
    rawContext: { outputLatency: 0.1 },
  }),
  MonoSynth: class {},
  PolySynth: class {
    connect = fakes.connect
    triggerAttackRelease = fakes.trigger
    releaseAll = fakes.releaseAll
    dispose = fakes.dispose
  },
  Panner: class {
    pan = { setValueAtTime: fakes.setPanValue }
    toDestination() {
      return this
    }
    dispose = fakes.pannerDispose
  },
}))

import { createAudioEngine } from './audio'

const note = { slot: 1, intensity: 0.8, regime: 0, pan: 0 }

describe('createAudioEngine', () => {
  it('does nothing before start() is called', () => {
    createAudioEngine().play(note)
    expect(fakes.trigger).not.toHaveBeenCalled()
  })

  it('plays immediately once started, with ms→seconds and intensity-scaled loudness', async () => {
    const audio = createAudioEngine()
    await audio.start()
    audio.play(note)
    // Intensity 0.8 maps to 0.25 + 0.75 * 0.8. Play's delay is 0: the scheduled
    // time falls before now(), so the clamp pins it to Tone.now() = 10.
    expect(fakes.trigger).toHaveBeenCalledWith(
      SCALE_NOTES[1],
      durationMs(0) / 1000,
      10,
      0.25 + 0.75 * 0.8,
    )
    expect(fakes.trigger).toHaveBeenCalledTimes(1)
  })

  it('schedules a future note on the audio clock, lookAhead- and latency-corrected', async () => {
    const audio = createAudioEngine()
    await audio.start()
    audio.schedule(note, 2000)
    // now(10) + 2 s - LOOKAHEAD_S(0.1) - AUDIO_SYNC_TRIM_MS(0.05) - outputLatency(0.1): the note must be
    // queued on the audio thread to emerge 2 s from the scheduling instant,
    // not 2.25 s (the classic Tone.now() lateness).
    expect(fakes.setPanValue).toHaveBeenCalledWith(note.pan, 11.75)
    expect(fakes.trigger).toHaveBeenCalledWith(
      SCALE_NOTES[1],
      durationMs(0) / 1000,
      11.75,
      0.25 + 0.75 * 0.8,
    )
  })

  it('goes silent again after stop()', async () => {
    fakes.trigger.mockClear()
    fakes.pannerDispose.mockClear()
    const audio = createAudioEngine()
    await audio.start()
    audio.stop()
    expect(fakes.pannerDispose).toHaveBeenCalledTimes(1)
    audio.play(note)
    expect(fakes.trigger).not.toHaveBeenCalled()
  })

  it('remembers nothing across a stop()/start() cycle (fresh instrument built)', async () => {
    const audio = createAudioEngine()
    await audio.start()
    audio.stop()
    await audio.start()
    audio.play(note)
    expect(fakes.trigger).toHaveBeenCalled()
  })
})
