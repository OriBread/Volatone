// Mirrors backend/src/volatone/schemas/events.py
export interface NoteEvent {
  slot: number // scale slot index; pitch name comes from lib/scale.ts
  intensity: number // 0..1
  regime: number // -1.5..1.5
  pan: number // -1..1, bids left
}
export interface TickAndNote {
  type: 'tick_and_note'
  timestamp_ms: number // bar bucket start, Unix epoch ms
  price: number // raw mid
  note: NoteEvent | null // null = silent (zero-trade) bar
}
