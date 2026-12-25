class FakeClock:
    def __init__(self, start_ms: int = 1_700_000_000_000) -> None:
        self.start_ms = start_ms
        self.elapsed_ms = 0

    def now_ms(self) -> int:
        return self.start_ms + self.elapsed_ms

    async def sleep(self, delay_s: float) -> None:
        self.elapsed_ms += round(delay_s * 1_000)
