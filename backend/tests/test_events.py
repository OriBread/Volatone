import pytest
from pydantic import ValidationError

from volatone.schemas.events import NoteEvent, TickAndNote


def test_note_event_accepts_valid_values() -> None:
    note = NoteEvent(slot=4, intensity=0.5, regime=0.0, pan=-0.1)

    assert note.slot == 4


@pytest.mark.parametrize(
    ("slot", "intensity", "regime", "pan"),
    [
        (-1, 0.5, 0.0, -0.1),
        (10, 0.5, 0.0, -0.1),
        (4, 1.1, 0.0, -0.1),
        (4, 0.5, 0.0, -1.1),
        (4, 0.5, 1.6, -0.1),
    ],
)
def test_note_event_rejects_out_of_range_values(
    slot: int,
    intensity: float,
    regime: float,
    pan: float,
) -> None:
    with pytest.raises(ValidationError):
        NoteEvent(slot=slot, intensity=intensity, regime=regime, pan=pan)


def test_tick_and_note_accepts_silent_bar() -> None:
    message = TickAndNote(timestamp_ms=1_700_000_000_000, price=65_000.0, note=None)

    assert message.note is None


def test_tick_and_note_rejects_wrong_type() -> None:
    with pytest.raises(ValidationError):
        TickAndNote.model_validate(
            {
                "type": "wrong",
                "timestamp_ms": 1_700_000_000_000,
                "price": 65_000.0,
                "note": None,
            }
        )


def test_model_dump_has_exact_wire_keys() -> None:
    message = TickAndNote(
        timestamp_ms=1_700_000_000_000,
        price=65_012.5,
        note=NoteEvent(slot=4, intensity=0.5, regime=0.0, pan=-0.1),
    )

    payload = message.model_dump(mode="json")

    assert set(payload) == {"type", "timestamp_ms", "price", "note"}
    note_payload = payload["note"]
    assert isinstance(note_payload, dict)
    assert set(note_payload) == {"slot", "intensity", "regime", "pan"}
