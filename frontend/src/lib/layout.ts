import engineScale from '../fixtures/engine-scale.json'

export type SidebarMode = 'overview' | 'detail'

/** Narrowest the sidebar can be; also the overview width. */
export const SIDEBAR_MIN_PX = 280
/** Widest the sidebar can be, as a percentage of the viewport width. */
export const SIDEBAR_MAX_VW = 40
/** Width the chevron opens the sidebar to. */
export const SIDEBAR_DETAIL_PX = 600
/** At or above this width the sidebar shows the detail view. */
export const SIDEBAR_DETAIL_THRESHOLD_PX = 400

/** Playhead position as a percentage of the roll's width. */
export const PLAYHEAD_X_PERCENT = 25

/** Time a note takes to travel from the right edge of the roll to the playhead. */
export const TRAVEL_MS = 4000

/* -- Roll pitch lanes ------------------------------------------------------------- */

const PITCH_CLASSES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
const NATURAL_CLASSES = new Set(['C', 'D', 'E', 'F', 'G', 'A', 'B'])
const ACCIDENTAL_WIDTH_RATIO = 13.7 / 23.5

/** Engine spellings are flattened (Eb3, Bb3): map them onto sharp lanes. */
const FLAT_TO_SHARP: Record<string, string> = {
  Db: 'C#',
  Eb: 'D#',
  Gb: 'F#',
  Ab: 'G#',
  Bb: 'A#',
}

/** Convert 'Eb5' to 'D#5'. Octave parsing supports negative and
 * multi-digit octaves rather than relying on the final character.
 */
export function normalizePitch(pitch: string): string {
  const match = /^([A-G][#b]?)(-?\d+)$/.exec(pitch)
  if (match === null) return pitch // not a recognizable pitch: pass through; the lane lookup will miss
  return `${FLAT_TO_SHARP[match[1]] ?? match[1]}${match[2]}`
}

/**
 * Convert scientific pitch notation into a MIDI-style integer.
 */
export function pitchToMidi(pitch: string): number {
  const match = /^([A-G][#b]?)(-?\d+)$/.exec(normalizePitch(pitch))
  if (match === null) throw new Error(`Unknown pitch "${pitch}"`)

  const semitone = PITCH_CLASSES.indexOf(match[1])
  if (semitone === -1) throw new Error(`Unknown pitch "${pitch}"`)

  const octave = Number(match[2])
  return (octave + 1) * 12 + semitone
}

export interface LaneSpec {
  pitch: string
  accidental: boolean
  /** Top edge of the lane as % of roll height (0 = top). */
  topPct: number
  /** Lane height as % of roll height. */
  heightPct: number
}

/**
 * Generate chromatic lanes for every pitch in the range of the engine scale.
 *
 * Lane heights scale to the natural and accidental key-width ratio. The result
 * is shared by the frame and notes layer.
 */
export function rollPitchRange(pitches: readonly string[]): LaneSpec[] {
  if (pitches.length === 0) {
    throw new Error('Cannot create a piano roll without engine pitches')
  }

  const midiPitches = pitches.map(pitchToMidi)
  const lowestMidi = Math.min(...midiPitches)
  const highestMidi = Math.max(...midiPitches)

  const semitones: {
    pitch: string
    accidental: boolean
  }[] = []

  for (let midi = lowestMidi; midi <= highestMidi; midi++) {
    const pitchClass = PITCH_CLASSES[((midi % 12) + 12) % 12]
    const octave = Math.floor(midi / 12) - 1
    const pitch = `${pitchClass}${octave}`
    const accidental = !NATURAL_CLASSES.has(pitchClass)

    semitones.push({
      pitch,
      accidental,
    })
  }

  const totalWidth = semitones.reduce(
    (total, semitone) => total + (semitone.accidental ? ACCIDENTAL_WIDTH_RATIO : 1),
    0,
  )
  let topPct = 0
  return [...semitones].reverse().map((semitone): LaneSpec => {
    const heightPct = ((semitone.accidental ? ACCIDENTAL_WIDTH_RATIO : 1) / totalWidth) * 100
    const lane = {
      pitch: semitone.pitch,
      accidental: semitone.accidental,
      topPct,
      heightPct,
    }
    topPct += heightPct
    return lane
  })
}

/** Canonical lanes derived from the engine scale fixture.  */
export const ROLL_LANES = rollPitchRange(engineScale.notes)

/** Canonical lookup used by the notes layer. */
export const LANE_BY_PITCH: ReadonlyMap<string, LaneSpec> = new Map(
  ROLL_LANES.map((lane) => [lane.pitch, lane]),
)
