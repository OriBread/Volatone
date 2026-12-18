import asyncio
import math

from volatone.engine.observation import Observation
from volatone.ingestion.mock_source import MockProfile, mock_observations


class FakeClock:
    def __init__(self) -> None:
        self.elapsed_ms = 0

    def now_ms(self) -> int:
        return 1_700_000_000_000 + self.elapsed_ms

    async def sleep(self, delay_s: float) -> None:
        self.elapsed_ms += round(delay_s * 1_000)


def collect_first(
    count: int,
    profile: MockProfile | None = None,
    seed: int = 1234,
) -> list[Observation]:
    if profile is None:
        profile = MockProfile()

    async def collect() -> list[Observation]:
        clock = FakeClock()
        stream = mock_observations(
            profile,
            seed=seed,
            sleep=clock.sleep,
            now_ms=clock.now_ms,
        )
        return [await anext(stream) for _ in range(count)]

    return asyncio.run(collect())


def test_seed_makes_observations_reproducible() -> None:
    first = collect_first(600, seed=1234)
    repeated = collect_first(600, seed=1234)
    different = collect_first(600, seed=5678)

    assert first == repeated
    assert first != different


def test_observations_are_valid_and_timestamps_increase() -> None:
    observations = collect_first(600)

    for observation in observations:
        assert observation.mid > 0
        assert math.isfinite(observation.mid)
        assert observation.trade_count >= 0
        assert observation.bid_depth >= 0
        assert math.isfinite(observation.bid_depth)
        assert observation.ask_depth >= 0
        assert math.isfinite(observation.ask_depth)

    assert all(
        later.timestamp_ms > earlier.timestamp_ms
        for earlier, later in zip(observations, observations[1:], strict=False)
    )


def test_default_profile_emits_zero_trade_bars() -> None:
    observations = collect_first(1_200)

    assert any(observation.trade_count == 0 for observation in observations)


def test_gap_marks_next_observation_and_advances_timestamp() -> None:
    profile = MockProfile(gap_prob_per_bar=0.05)
    observations = collect_first(600, profile=profile, seed=1234)

    gap_indices = [index for index, observation in enumerate(observations) if observation.after_gap]

    assert gap_indices
    for index in gap_indices:
        assert index > 0
        elapsed_ms = observations[index].timestamp_ms - observations[index - 1].timestamp_ms
        assert elapsed_ms >= (profile.gap_min_bars + 1) * 1_000


def test_regime_volatility_is_separated() -> None:
    profile = MockProfile(gap_prob_per_bar=0.0)
    observations = collect_first(600, profile=profile, seed=1234)
    cycle_s = profile.cycle_typical_s + profile.cycle_high_s + profile.cycle_low_s
    returns: dict[str, list[float]] = {"typical": [], "high": [], "low": []}

    previous_mid = profile.start_mid
    for index, observation in enumerate(observations):
        position_s = (index * profile.interval_s) % cycle_s
        absolute_log_return = abs(math.log(observation.mid / previous_mid))

        if position_s < profile.cycle_typical_s:
            regime = "typical"
        elif position_s < profile.cycle_typical_s + profile.cycle_high_s:
            regime = "high"
        else:
            regime = "low"

        returns[regime].append(absolute_log_return)
        previous_mid = observation.mid

    mean_typical = sum(returns["typical"]) / len(returns["typical"])
    mean_high = sum(returns["high"]) / len(returns["high"])
    mean_low = sum(returns["low"]) / len(returns["low"])

    assert mean_high > mean_typical > mean_low


def test_depth_imbalance_varies() -> None:
    observations = collect_first(600)

    assert any(observation.bid_depth != observation.ask_depth for observation in observations)
