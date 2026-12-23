import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from volatone.schemas.events import TickAndNote

WIRE_SAMPLES = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "frontend"
        / "src"
        / "fixtures"
        / "wire-samples.json"
    ).read_text()
)["samples"]

@pytest.mark.parametrize("sample", WIRE_SAMPLES)
def test_wire_contract_sample(sample: dict[str, object]) -> None:
    message = sample["message"]

    if sample["valid"] is True:
        parsed = TickAndNote.model_validate(message)
        assert parsed.model_dump(mode="json") == message
    else:
        with pytest.raises(ValidationError):
            TickAndNote.model_validate(message)