"""Own one ordered evdev reader lifecycle without per-event task creation."""

import asyncio
from contextlib import suppress
from typing import Protocol

from naga_control.adapters.evdev.frames import FrameParser, ParsedFrame
from naga_control.adapters.evdev.source import (
    AsyncInputSource,
    SourceReadResult,
    read_parsed_frames,
)


class SourceFrameSink(Protocol):
    def start(self) -> None: ...

    def consume(self, frame: ParsedFrame) -> None: ...

    def stop(self) -> None: ...


class SourceReader:
    """Run one source sequentially and always stop its forwarding lifecycle."""

    def __init__(
        self, source: AsyncInputSource, parser: FrameParser, sink: SourceFrameSink
    ) -> None:
        self._source = source
        self._parser = parser
        self._sink = sink
        self._started = False
        self._stop_error: BaseException | None = None
        self._task: asyncio.Task[object] | None = None
        self._async_failure: BaseException | None = None
        bind = getattr(sink, "set_failure_callback", None)
        if callable(bind):
            bind(self._notify_async_failure)

    def _notify_async_failure(self, error: BaseException) -> None:
        if self._async_failure is None:
            self._async_failure = error
        task = self._task
        if task is not None and not task.done():
            task.cancel()

    def cancel_repeats(self) -> None:
        cancel = getattr(self._sink, "cancel_repeats", None)
        if callable(cancel):
            cancel()

    def start(self) -> None:
        if self._stop_error is not None:
            raise self._stop_error
        if self._started:
            raise RuntimeError("source reader is already active")
        self._started = True
        self._sink.start()

    async def run(self) -> SourceReadResult:
        if not self._started:
            self.start()
        self._task = asyncio.current_task()
        try:
            result = await read_parsed_frames(self._source, self._parser, self._sink.consume)
        except asyncio.CancelledError:
            if self._async_failure is not None:
                error = self._async_failure
                with suppress(Exception):
                    self.stop()
                raise error from None
            with suppress(Exception):
                self.stop()
            raise
        except BaseException:
            with suppress(Exception):
                self.stop()
            raise
        finally:
            self._task = None
        if result.error is not None:
            with suppress(Exception):
                self.stop()
            return result
        self.stop()
        return result

    def stop(self) -> None:
        """Close a started source even if its read task never got to run."""
        if self._stop_error is not None:
            raise self._stop_error
        if not self._started:
            return
        self._started = False
        try:
            self._sink.stop()
        except BaseException as exc:
            self._stop_error = exc
            raise
