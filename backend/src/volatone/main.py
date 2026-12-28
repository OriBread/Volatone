"""Application entry point: builds the FastAPI app."""

import asyncio
import logging
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from volatone import __version__
from volatone.api.routes import router as rest_router
from volatone.api.ws import router as ws_router
from volatone.api.ws_manager import manager
from volatone.config import Settings, get_settings
from volatone.engine.observation import Observation
from volatone.ingestion.bar_builder import BarBuilder, BarExtras
from volatone.ingestion.binance_source import binance_observations
from volatone.ingestion.capture import ObservationWriter, tee_to_capture
from volatone.ingestion.mock_source import mock_observations
from volatone.ingestion.stream_ingest import FeedConfig
from volatone.pipeline import run_pipeline

logger = logging.getLogger(__name__)


def build_source(settings: Settings) -> AsyncIterator[Observation]:
    source: AsyncIterator[Observation]
    extras: Callable[[], BarExtras | None] | None = None

    if settings.source == "mock":
        source = mock_observations(seed=settings.mock_seed)
    else:
        builder = BarBuilder(interval_ms=1000)
        feed_cfg = FeedConfig(
            url=settings.binance_ws_url,
            symbol=settings.binance_symbol,
            stale_timeout_s=settings.binance_stale_timeout_s,
        )
        source = binance_observations(builder, feed_cfg)

        def current_extras() -> BarExtras | None:
            return builder.last_extras

        extras = current_extras

    if settings.capture_dir is not None:
        source = tee_to_capture(
            source,
            ObservationWriter(settings.capture_dir),
            extras,
        )

    return source


def _log_task_failure(task: asyncio.Task[None]) -> None:
    if task.cancelled():
        return

    exc = task.exception()
    if exc is not None:
        logger.error("pipeline crashed", exc_info=exc)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Manage application startup and shutdown events."""
    task = asyncio.create_task(
        run_pipeline(build_source(get_settings()), manager),
        name="pipeline",
    )
    task.add_done_callback(_log_task_failure)

    yield

    task.cancel()
    with suppress(asyncio.CancelledError, Exception):
        await task


def create_app() -> FastAPI:
    """Application factory: makes the app testable and configurable."""
    settings = get_settings()
    app = FastAPI(title="Volatone", version=__version__, lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(rest_router, prefix="/api")
    app.include_router(ws_router, prefix="/ws")
    return app


app = create_app()
