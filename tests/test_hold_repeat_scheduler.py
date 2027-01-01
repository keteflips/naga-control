import asyncio

from naga_control.domain.intents import KeyOutputIntent
from naga_control.service.hold_repeat import (
    HoldRepeatScheduler,
    RepeatStart,
    RepeatStop,
)


class Keyboard:
    def __init__(self) -> None:
        self.intents: list[KeyOutputIntent] = []
        self.error: Exception | None = None
        self.released = 0
        self.closed = 0

    def emit(self, intent: KeyOutputIntent) -> None:
        if self.error is not None:
            raise self.error
        self.intents.append(intent)

    def release_all(self) -> None:
        self.released += 1

    def close(self) -> None:
        self.closed += 1


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


async def test_repeat_waits_for_interval_then_emits_repeat_events() -> None:
    clock = Clock()
    keyboard = Keyboard()
    failures: list[Exception] = []
    scheduler = HoldRepeatScheduler(keyboard, on_failure=failures.append, clock=clock)
    scheduler.apply((RepeatStart("ring_finger", "a", 50),))

    scheduler.process_due(0.049)
    assert keyboard.intents == []
    scheduler.process_due(0.050)
    assert keyboard.intents == [KeyOutputIntent("a", 1), KeyOutputIntent("a", 0)]
    scheduler.process_due(0.099)
    assert len(keyboard.intents) == 2
    scheduler.process_due(0.100)
    assert keyboard.intents == [
        KeyOutputIntent("a", 1),
        KeyOutputIntent("a", 0),
        KeyOutputIntent("a", 1),
        KeyOutputIntent("a", 0),
    ]
    assert failures == []
    scheduler.stop()


async def test_multiple_intervals_cancel_and_stop() -> None:
    clock = Clock()
    keyboard = Keyboard()
    scheduler = HoldRepeatScheduler(keyboard, on_failure=lambda exc: None, clock=clock)
    scheduler.apply(
        (
            RepeatStart("ring_finger", "a", 100),
            RepeatStart("top_front", "b", 50),
        )
    )
    scheduler.process_due(0.05)
    assert [(intent.key, intent.value) for intent in keyboard.intents] == [("b", 1), ("b", 0)]
    keyboard.intents.clear()
    scheduler.process_due(0.10)
    assert [(intent.key, intent.value) for intent in keyboard.intents] == [
        ("a", 1),
        ("a", 0),
        ("b", 1),
        ("b", 0),
    ]

    scheduler.apply((RepeatStop("top_front"),))
    keyboard.intents.clear()
    scheduler.process_due(0.20)
    assert keyboard.intents == [KeyOutputIntent("a", 1), KeyOutputIntent("a", 0)]
    scheduler.stop()
    keyboard.intents.clear()
    scheduler.process_due(0.50)
    assert keyboard.intents == []


async def test_repeat_skips_pulses_while_another_mapping_holds_key() -> None:
    clock = Clock()
    keyboard = Keyboard()
    held = {"a"}
    scheduler = HoldRepeatScheduler(
        keyboard,
        on_failure=lambda exc: None,
        key_is_held=lambda key: key in held,
        clock=clock,
    )
    scheduler.apply((RepeatStart("ring_finger", "a", 50),))
    scheduler.process_due(0.05)
    assert keyboard.intents == []
    held.clear()
    scheduler.process_due(0.10)
    assert keyboard.intents == [KeyOutputIntent("a", 1), KeyOutputIntent("a", 0)]
    scheduler.stop()


async def test_repeat_write_failure_notifies_once_and_clears_jobs() -> None:
    clock = Clock()
    keyboard = Keyboard()
    error = OSError("uinput write failed")
    keyboard.error = error
    failures: list[Exception] = []
    scheduler = HoldRepeatScheduler(keyboard, on_failure=failures.append, clock=clock)
    scheduler.apply((RepeatStart("ring_finger", "a", 50),))

    scheduler.process_due(0.050)
    assert failures == [error]
    scheduler.process_due(1.0)
    assert failures == [error]
    scheduler.stop()


async def test_asyncio_timer_emits_repeat_while_held() -> None:
    keyboard = Keyboard()
    seen = asyncio.Event()
    original_emit = keyboard.emit

    def emit(intent: KeyOutputIntent) -> None:
        original_emit(intent)
        if intent.value == 1:
            seen.set()

    keyboard.emit = emit  # type: ignore[method-assign]
    scheduler = HoldRepeatScheduler(keyboard, on_failure=lambda exc: seen.set())
    scheduler.apply((RepeatStart("ring_finger", "a", 50),))
    try:
        await asyncio.wait_for(seen.wait(), timeout=1.0)
    finally:
        scheduler.stop()
    assert KeyOutputIntent("a", 1) in keyboard.intents
    assert KeyOutputIntent("a", 0) in keyboard.intents
