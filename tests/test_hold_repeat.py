from dataclasses import replace
from typing import cast

import pytest
import tomli_w

from naga_control.config import dump_toml, parse_toml, to_toml_data
from naga_control.domain.actions import (
    DEFAULT_HOLD_REPEAT_INTERVAL_MS,
    HoldRepeatAction,
    KeyAction,
)
from naga_control.domain.defaults import default_configuration
from naga_control.domain.errors import ConfigValidationError
from naga_control.domain.intents import KeyOutputIntent
from naga_control.domain.profiles import (
    Binding,
    Bindings,
    Profile,
    as_logical_control,
)
from naga_control.service.action_dispatcher import ActionDispatcher
from naga_control.service.frame_planner import FramePlanner
from naga_control.service.hold_repeat import RepeatStart, RepeatStop


def test_hold_repeat_action_defaults_and_bounds() -> None:
    action = HoldRepeatAction("a")
    assert action.interval_ms == DEFAULT_HOLD_REPEAT_INTERVAL_MS == 200
    assert HoldRepeatAction("a", interval_ms=50).interval_ms == 50
    assert HoldRepeatAction("a", interval_ms=1000).interval_ms == 1000
    for interval in (49, 1001, True, "200"):
        with pytest.raises(ConfigValidationError) as error:
            HoldRepeatAction("a", interval_ms=cast(int, interval))
        assert error.value.field_path == "interval_ms"


def test_hold_repeat_action_rejects_modifier_primary_and_bad_modifiers() -> None:
    with pytest.raises(ConfigValidationError) as error:
        HoldRepeatAction("left_alt")
    assert error.value.field_path == "key"
    with pytest.raises(ConfigValidationError) as error:
        HoldRepeatAction("a", modifiers=("a",))
    assert error.value.field_path == "modifiers"
    with pytest.raises(ConfigValidationError) as error:
        HoldRepeatAction("a", modifiers=("left_ctrl", "left_ctrl"))
    assert error.value.field_path == "modifiers"
    assert HoldRepeatAction("a", modifiers=("left_ctrl", "left_shift")).modifiers == (
        "left_ctrl",
        "left_shift",
    )


def _profile() -> Profile:
    original = default_configuration().profile("default")
    action = HoldRepeatAction("a", modifiers=("left_ctrl",), interval_ms=250)
    return replace(
        original,
        bindings=Bindings(
            common=(
                Binding(as_logical_control("ring_finger"), action),
                Binding(as_logical_control("top_front"), KeyAction("a")),
            ),
            plate_2=original.bindings.plate_2,
            plate_6=original.bindings.plate_6,
            plate_12=original.bindings.plate_12,
        ),
    )


def test_toml_round_trip_and_omitted_defaults() -> None:
    data = to_toml_data(default_configuration())
    profile = cast(dict[str, object], cast(dict[str, object], data["profiles"])["default"])
    bindings = cast(dict[str, object], profile["bindings"])
    common = cast(dict[str, object], bindings["common"])
    common["ring_finger"] = {
        "type": "hold_repeat",
        "key": "a",
        "modifiers": ["left_ctrl"],
        "interval_ms": 350,
    }
    common["top_front"] = {"type": "hold_repeat", "key": "b"}
    document = tomli_w.dumps(data)
    parsed = parse_toml(document)
    bindings_after = parsed.profile("default").bindings
    assert bindings_after.action_for("ring_finger", 12) == HoldRepeatAction(
        "a", modifiers=("left_ctrl",), interval_ms=350
    )
    assert bindings_after.action_for("top_front", 12) == HoldRepeatAction("b", interval_ms=200)
    assert parse_toml(dump_toml(parsed)) == parsed


def test_toml_rejects_invalid_repeat_interval_and_modifier() -> None:
    data = to_toml_data(default_configuration())
    profile = cast(dict[str, object], cast(dict[str, object], data["profiles"])["default"])
    bindings = cast(dict[str, object], profile["bindings"])
    common = cast(dict[str, object], bindings["common"])
    common["ring_finger"] = {"type": "hold_repeat", "key": "a", "interval_ms": 49}
    with pytest.raises(ConfigValidationError) as error:
        parse_toml(tomli_w.dumps(data))
    assert error.value.field_path == "profiles.default.bindings.common.ring_finger.interval_ms"
    common["ring_finger"] = {"type": "hold_repeat", "key": "left_alt"}
    with pytest.raises(ConfigValidationError) as error:
        parse_toml(tomli_w.dumps(data))
    assert error.value.field_path == "profiles.default.bindings.common.ring_finger.key"


def test_dispatcher_holds_repeat_combo_and_ignores_physical_repeats() -> None:
    dispatcher = ActionDispatcher(_profile())

    pressed = dispatcher.dispatch(as_logical_control("ring_finger"), 1)
    assert pressed.intents == (
        KeyOutputIntent("left_ctrl", 1),
        KeyOutputIntent("a", 1),
        KeyOutputIntent("a", 0),
    )
    assert pressed.repeat_changes == (RepeatStart(as_logical_control("ring_finger"), "a", 250),)
    repeated = dispatcher.dispatch(as_logical_control("ring_finger"), 2)
    assert repeated.handled and repeated.intents == () and repeated.repeat_changes == ()
    released = dispatcher.dispatch(as_logical_control("ring_finger"), 0)
    assert released.intents == (KeyOutputIntent("left_ctrl", 0),)
    assert released.repeat_changes == (RepeatStop(as_logical_control("ring_finger")),)


def test_repeat_press_retains_old_action_across_profile_change() -> None:
    dispatcher = ActionDispatcher(_profile())
    dispatcher.dispatch(as_logical_control("ring_finger"), 1)
    dispatcher.set_profile(default_configuration().profile("default"))

    released = dispatcher.dispatch(as_logical_control("ring_finger"), 0)

    assert released.intents == (KeyOutputIntent("left_ctrl", 0),)
    assert released.repeat_changes == (RepeatStop(as_logical_control("ring_finger")),)


def test_repeat_does_not_interfere_with_another_held_key() -> None:
    original = default_configuration().profile("default")
    profile = replace(
        original,
        bindings=replace(
            original.bindings,
            common=(
                Binding(as_logical_control("top_front"), KeyAction("a")),
                Binding(as_logical_control("ring_finger"), HoldRepeatAction("a")),
            ),
        ),
    )
    dispatcher = ActionDispatcher(profile)
    dispatcher.dispatch(as_logical_control("top_front"), 1)
    assert dispatcher.key_is_held("a")

    pressed = dispatcher.dispatch(as_logical_control("ring_finger"), 1)
    assert pressed.intents == ()
    assert len(pressed.repeat_changes) == 1
    assert dispatcher.dispatch(as_logical_control("top_front"), 0).intents == (
        KeyOutputIntent("a", 0),
    )
    assert not dispatcher.key_is_held("a")


def test_frame_planner_marks_unsafe_and_reset_plans_for_repeat_cleanup() -> None:
    planner = FramePlanner(ActionDispatcher(_profile()))
    from naga_control.adapters.evdev.frames import (
        EV_KEY,
        LogicalControlEvent,
        ParsedFrame,
        RawInputEvent,
    )

    frame = ParsedFrame(
        (RawInputEvent(EV_KEY, 187, 1),),
        (LogicalControlEvent(as_logical_control("ring_finger"), 1, 0),),
    )
    plan = planner.plan(frame)
    assert plan.repeat_changes == (RepeatStart(as_logical_control("ring_finger"), "a", 250),)
    reset = ParsedFrame(
        (RawInputEvent(EV_KEY, 30, 1),),
        (),
        reset_controls=(as_logical_control("ring_finger"),),
        resync_required=True,
    )
    reset_plan = planner.plan(reset)
    assert reset_plan.cancel_all_repeats is True
    assert reset_plan.repeat_changes == (RepeatStop(as_logical_control("ring_finger")),)
