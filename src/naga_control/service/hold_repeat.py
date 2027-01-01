"""Event-loop repetition timers for hold_repeat bindings."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass

from naga_control.domain.intents import KeyOutputIntent
from naga_control.domain.profiles import LogicalControlId
from naga_control.ports.output import KeyboardOutput


@dataclass(frozen=True, slots=True)
class RepeatStart:
    control_id: LogicalControlId
    key: str
    interval_ms: int


@dataclass(frozen=True, slots=True)
class RepeatStop:
    control_id: LogicalControlId


type RepeatChange = RepeatStart | RepeatStop


def _never_held(_key: str) -> bool:
    return False


@dataclass(slots=True)
class _RepeatJob:
    key: str
    interval_seconds: float
    next_due: float


class HoldRepeatScheduler:
    """Own the bounded repeat timers for one source without per-event tasks."""

    def __init__(
        self,
        keyboard: KeyboardOutput,
        *,
        on_failure: Callable[[Exception], None],
        key_is_held: Callable[[str], bool] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._keyboard = keyboard
        self._on_failure = on_failure
        self._key_is_held = key_is_held or _never_held
        self._clock = clock
        self._jobs: dict[LogicalControlId, _RepeatJob] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._timer: asyncio.TimerHandle | None = None
        self._stopped = False
        self._failed = False

    def apply(self, changes: tuple[RepeatChange, ...]) -> None:
        for change in changes:
            if isinstance(change, RepeatStart):
                self._schedule(change)
            else:
                self._cancel(change.control_id)

    def cancel_all(self) -> None:
        self._jobs.clear()
        self._cancel_timer()

    def stop(self) -> None:
        self._stopped = True
        self.cancel_all()

    def process_due(self, now: float | None = None) -> None:
        """Emit every repeat whose deadline has arrived and re-arm the timer."""
        if self._stopped or self._failed or not self._jobs:
            return
        current = self._clock() if now is None else now
        due: list[tuple[float, LogicalControlId]] = sorted(
            (
                (job.next_due, control_id)
                for control_id, job in self._jobs.items()
                if job.next_due <= current
            ),
            key=lambda item: item[0],
        )
        for _deadline, control_id in due:
            job = self._jobs.get(control_id)
            if job is None:
                continue
            if not self._key_is_held(job.key):
                try:
                    self._keyboard.emit(KeyOutputIntent(job.key, 1))
                    self._keyboard.emit(KeyOutputIntent(job.key, 0))
                except Exception as exc:
                    self._fail(exc)
                    return
            job.next_due = current + job.interval_seconds
        self._arm()

    def _schedule(self, change: RepeatStart) -> None:
        if self._stopped or self._failed:
            return
        if self._loop is None:
            try:
                self._loop = asyncio.get_running_loop()
            except RuntimeError:
                self._loop = None
        now = self._clock()
        interval = change.interval_ms / 1000
        self._jobs[change.control_id] = _RepeatJob(change.key, interval, now + interval)
        self._arm()

    def _cancel(self, control_id: LogicalControlId) -> None:
        self._jobs.pop(control_id, None)
        self._arm()

    def _arm(self) -> None:
        self._cancel_timer()
        if self._stopped or self._failed or not self._jobs or self._loop is None:
            return
        if self._loop.is_closed():
            return
        deadline = min(job.next_due for job in self._jobs.values())
        delay = max(0.0, deadline - self._clock())
        self._timer = self._loop.call_later(delay, self._on_timer)

    def _cancel_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _on_timer(self) -> None:
        self._timer = None
        self.process_due()

    def _fail(self, error: Exception) -> None:
        if self._failed:
            return
        self._failed = True
        self._jobs.clear()
        self._cancel_timer()
        self._on_failure(error)
