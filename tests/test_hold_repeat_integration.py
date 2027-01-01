import asyncio
from collections.abc import AsyncIterator, Callable, Collection, Mapping
from dataclasses import replace

import pytest
from test_source_frame_consumer import Actions, Keyboard, Mouse, Proxy, Source

from naga_control.adapters.evdev.discovery import EventNode
from naga_control.adapters.evdev.frames import (
    EV_KEY,
    EV_MSC,
    EV_SYN,
    MSC_SCAN,
    SYN_REPORT,
    FrameParser,
    LogicalControlEvent,
    ParsedFrame,
    RawControlSignature,
    RawInputEvent,
)
from naga_control.application.remapping import FirstSliceSession
from naga_control.domain.actions import HoldRepeatAction
from naga_control.domain.defaults import default_configuration
from naga_control.domain.intents import KeyOutputIntent
from naga_control.domain.profiles import Binding, Profile, as_logical_control
from naga_control.ports.forwarding import ForwardingProxySpec
from naga_control.service.action_dispatcher import ActionDispatcher
from naga_control.service.frame_planner import FramePlanner
from naga_control.service.source_frame_consumer import SourceFrameConsumer
from naga_control.service.source_reader import SourceReader


def _frame(control: str, value: int, code: int) -> ParsedFrame:
    events = (
        RawInputEvent(EV_MSC, MSC_SCAN, 458860),
        RawInputEvent(EV_KEY, code, value),
        RawInputEvent(EV_SYN, SYN_REPORT, 0),
    )
    return ParsedFrame(
        events,
        (LogicalControlEvent(as_logical_control(control), value, 1, 0),),
    )


def _profile() -> Profile:
    original = default_configuration().profile("default")
    return replace(
        original,
        bindings=replace(
            original.bindings,
            common=(
                Binding(
                    as_logical_control("ring_finger"),
                    HoldRepeatAction("a", modifiers=("left_ctrl",), interval_ms=50),
                ),
            ),
        ),
    )


async def _wait_until(predicate: Callable[[], bool], timeout: float = 1.0) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while not predicate():
        if loop.time() >= deadline:
            raise AssertionError("condition was not reached")
        await asyncio.sleep(0.01)


async def test_consumer_repeats_combo_until_release() -> None:
    source = Source()
    proxy = Proxy()
    keyboard = Keyboard()
    mouse = Mouse()
    actions = Actions()
    planner = FramePlanner(ActionDispatcher(_profile()))
    consumer = SourceFrameConsumer(planner, source, lambda: proxy, keyboard, mouse, actions)
    consumer.start()
    consumer.consume(_frame("ring_finger", 1, 187))
    assert keyboard.intents[:3] == [
        KeyOutputIntent("left_ctrl", 1),
        KeyOutputIntent("a", 1),
        KeyOutputIntent("a", 0),
    ]

    await _wait_until(
        lambda: sum(intent == KeyOutputIntent("a", 1) for intent in keyboard.intents) >= 3
    )
    consumer.consume(_frame("ring_finger", 0, 187))
    count = len(keyboard.intents)
    await asyncio.sleep(0.12)
    assert len(keyboard.intents) == count
    assert keyboard.intents[-1] == KeyOutputIntent("left_ctrl", 0)
    consumer.stop()


class _Event:
    def __init__(self, event_type: int, code: int, value: int) -> None:
        self.type = event_type
        self.code = code
        self.value = value


class _BlockingSource:
    def __init__(self) -> None:
        self.grabbed = False
        self.closed = False

    async def async_read_loop(self) -> AsyncIterator[_Event]:
        yield _Event(EV_MSC, MSC_SCAN, 458860)
        yield _Event(EV_KEY, 187, 1)
        yield _Event(EV_SYN, SYN_REPORT, 0)
        await asyncio.Event().wait()

    def active_keys(self) -> Collection[int]:
        return ()

    def active_abs_values(self) -> Mapping[int, int]:
        return {}

    def revalidate(self) -> None:
        pass

    def drain_pending_frames(self) -> None:
        pass

    def grab(self) -> None:
        self.grabbed = True

    def ungrab(self) -> None:
        self.grabbed = False

    def close(self) -> None:
        self.closed = True


class _FailingKeyboard(Keyboard):
    def __init__(self) -> None:
        super().__init__()
        self.error = OSError("repeat write failed")
        self._a_presses = 0

    def emit(self, intent: KeyOutputIntent) -> None:
        if intent == KeyOutputIntent("a", 1):
            self._a_presses += 1
            if self._a_presses >= 2:
                raise self.error
        self.intents.append(intent)


async def test_repeat_write_failure_stops_source_and_propagates() -> None:
    source = _BlockingSource()
    proxy = Proxy()
    keyboard = _FailingKeyboard()
    mouse = Mouse()
    actions = Actions()
    planner = FramePlanner(ActionDispatcher(_profile()))
    consumer = SourceFrameConsumer(planner, source, lambda: proxy, keyboard, mouse, actions)
    node = EventNode("/dev/input/event5", "/sys/usb", "01", "1532", "00e8")
    parser = FrameParser(
        node,
        {RawControlSignature("00e8", "01", EV_KEY, 187, 458860): as_logical_control("ring_finger")},
    )
    reader = SourceReader(source, parser, consumer)

    task = asyncio.create_task(reader.run())
    try:
        with pytest.raises(OSError) as raised:
            await asyncio.wait_for(task, timeout=1.0)
    finally:
        if not task.done():
            task.cancel()
    assert raised.value is keyboard.error
    assert source.closed and not source.grabbed
    assert proxy.closed


class _Reader:
    def __init__(self, events: list[str]) -> None:
        self._events = events
        self._stop = asyncio.Event()

    def start(self) -> None:
        self._events.append("start")

    async def run(self) -> object:
        self._events.append("run")
        await self._stop.wait()
        return None

    def cancel_repeats(self) -> None:
        self._events.append("cancel-repeats")

    def stop(self) -> None:
        self._events.append("stop")


class _Output:
    def __init__(self, events: list[str], name: str) -> None:
        self._events = events
        self._name = name

    def emit(self, intent: KeyOutputIntent | object) -> None:
        return None

    def release_all(self) -> None:
        self._events.append(f"release-all:{self._name}")

    def close(self) -> None:
        self._events.append(f"close:{self._name}")


class _Actions:
    def __init__(self, events: list[str]) -> None:
        self._events = events

    async def start(self) -> None:
        self._events.append("actions-start")

    async def stop(self) -> None:
        self._events.append("actions-stop")

    def submit(self, intent: object) -> bool:
        return True


class _Source:
    def __init__(self, node: EventNode) -> None:
        self.node = node
        self.forwarding_proxy_spec = ForwardingProxySpec("proxy", "phys", 3, 1, 2, 3, (), {})

    async def async_read_loop(self) -> AsyncIterator[object]:
        if False:
            yield object()

    def active_keys(self) -> tuple[int, ...]:
        return ()

    def active_abs_values(self) -> dict[int, int]:
        return {}

    def revalidate(self) -> None:
        return None

    def drain_pending_frames(self) -> None:
        return None

    def grab(self) -> None:
        return None

    def ungrab(self) -> None:
        return None

    def close(self) -> None:
        return None


class _Connection:
    def __init__(self, node: EventNode) -> None:
        self.product_id = "00e8"
        self.nodes = (node,)


async def test_session_release_all_cancels_repeats_before_releasing_outputs() -> None:
    events: list[str] = []
    node = EventNode("/dev/input/event1", "/sys/usb", "01", "1532", "00e8")
    session = FirstSliceSession(
        _Connection(node),  # type: ignore[arg-type]
        _profile(),
        _Output(events, "keyboard"),  # type: ignore[arg-type]
        _Output(events, "mouse"),  # type: ignore[arg-type]
        _Actions(events),  # type: ignore[arg-type]
        lambda _node: _Source(node),  # type: ignore[arg-type,return-value]
        object(),  # type: ignore[arg-type]
        object(),  # type: ignore[arg-type]
        reader_factory=lambda *_args: _Reader(events),  # type: ignore[arg-type]
    )
    await session.start()
    session.release_all()
    assert events.index("cancel-repeats") < events.index("release-all:keyboard")
    assert events.index("cancel-repeats") < events.index("release-all:mouse")
    await session.stop()
