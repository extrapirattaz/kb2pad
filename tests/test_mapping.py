import math

from kb2pad.keys import MOUSE, USAGE, layout, name_from_hook
from kb2pad.mapping import (DEFAULT_PROFILE, MOUSE_BACKLOG, MOUSE_PAYOUT, WHEEL_PRESS, WHEEL_QUEUE, KeyGesture,
                            MouseStick, WheelPulses, accel_sens, accelerate, compute, load_profile, mouse_rates,
                            save_profile)

M = DEFAULT_PROFILE["map"]


def test_digital_keyboard_full_deflection():
    s = compute({"W": 1.0}, M)
    assert (s.lx, s.ly) == (0.0, 1.0)


def test_digital_diagonal_stays_on_unit_circle():
    s = compute({"W": 1.0, "A": 1.0}, M)
    assert math.isclose(math.hypot(s.lx, s.ly), 1.0)
    assert s.lx < 0 < s.ly


def test_analog_diagonal_follows_key_depths():
    s = compute({"W": 0.9, "A": 0.3}, M, deadzone=0.0)
    assert math.isclose(s.ly, 0.9) and math.isclose(s.lx, -0.3)


def test_deadzone_and_rescale():
    assert compute({"W": 0.04}, M).ly == 0.0
    assert math.isclose(compute({"W": 0.525}, M).ly, 0.5)


def test_opposite_keys_cancel():
    assert compute({"A": 1.0, "D": 1.0}, M).lx == 0.0


def test_triggers_and_button_threshold():
    s = compute({"U": 0.4, "Space": 0.6, "C": 0.3}, M, deadzone=0.0)
    assert math.isclose(s.lt, 0.4)
    assert s.buttons == {"A"}


def test_profile_roundtrip_drops_unknown_targets(tmp_path):
    p = load_profile(tmp_path / "none.json")
    p["map"] = {"W": "LY+", "X": "EVIL", "NoSuchKey": "A", "MouseL": "RT"}
    save_profile(p, tmp_path / "p.json")
    assert load_profile(tmp_path / "p.json")["map"] == {"W": "LY+", "MouseL": "RT"}


def test_profile_rejects_bad_values(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text('{"layout": "x", "pad": 3, "toggle_key": "Nope", "toggle_mode": "triple", "deadzone": -5,'
                 ' "mouse_dpi": 1e999, "mouse_cm360": 0, "button_threshold": 2, "mouse_antideadzone": "0.5",'
                 ' "block_mode": "most", "game_curve": 2, "game_curve_exp": 9, "accel_x_start": -1,'
                 ' "accel_link": "no"}', encoding="utf-8")
    p = load_profile(f)
    assert (p["layout"], p["pad"], p["toggle_key"], p["block_mode"]) == ("auto", "x360", "Ins", "all")
    assert (p["game_curve"], p["game_curve_exp"], p["accel_x_start"], p["accel_link"]) == ("linear", 4.0, 0.2, True)
    assert p["toggle_mode"] == "press" and p["deadzone"] == 0.0 and p["button_threshold"] == 1.0
    assert p["mouse_dpi"] == 800.0 and p["mouse_cm360"] == 2.0 and p["mouse_antideadzone"] == 0.2
    f.write_text("[1, 2]", encoding="utf-8")
    assert load_profile(f)["pad"] == "x360"


def test_toggle_key_migration_and_reserved_esc(tmp_path):
    f = tmp_path / "p.json"
    f.write_text('{"toggle_key": "ScrLk"}', encoding="utf-8")  # 0.1 profile: old fixed default
    assert load_profile(f)["toggle_key"] == "Ins"
    f.write_text('{"toggle_key": "F8", "toggle_mode": "double"}', encoding="utf-8")
    assert (load_profile(f)["toggle_key"], load_profile(f)["toggle_mode"]) == ("F8", "double")
    f.write_text('{"toggle_key": "Esc", "toggle_mode": "hold"}', encoding="utf-8")
    assert load_profile(f)["toggle_key"] == "Ins"


def test_gesture_press_double_hold():
    g = KeyGesture("press")
    assert g.event(True, 0.0) and not g.event(False, 0.1) and g.event(True, 5.0)
    g = KeyGesture("double")
    assert not g.event(True, 0.0)
    g.event(False, 0.05)
    assert g.event(True, 0.3)             # second press within 0.4 s
    g.event(False, 0.35)
    assert not g.event(True, 0.5)         # starts a new pair, not a third tap
    g.event(False, 0.55)
    assert not g.event(True, 2.0)         # too slow
    g = KeyGesture("hold", hold=0.8)
    assert not g.event(True, 0.0) and not g.poll(0.5)
    assert g.poll(0.85) and not g.poll(2.0)  # fires once per hold
    g.event(False, 2.1)
    assert not g.poll(5.0)
    assert not KeyGesture("press").poll(9.0)


def test_keys_tables():
    assert USAGE["W"] == 0x1A and USAGE["Space"] == 0x2C and USAGE["F12"] == 0x45
    assert name_from_hook(0x57, 0x11, False) == "W"
    assert name_from_hook(0x26, 0x48, True) == "Up"
    assert name_from_hook(0x13, 0x45, False) == "Pause"
    names = {k[0] for k in layout("iso")}
    assert "NUBS" in names and "NUBS" not in {k[0] for k in layout("ansi")}
    assert all(n in USAGE or n in MOUSE for n in names)


def test_mouse_buttons_map_like_keys():
    s = compute({"MouseL": 1.0, "MouseR": 1.0}, M)
    assert s.rt == 1.0 and s.lt == 1.0


DPC, RATE = mouse_rates(800, 30, 2.0)  # 800 DPI, 30 cm per turn, stick turns 180 deg/s


def test_mouse_rates():
    assert math.isclose(DPC * 800 / 2.54, 12.0)  # 1 cm = 12 deg
    assert RATE == 180.0


def test_steady_mouse_speed_gives_matching_deflection():
    for catch_up in (True, False):  # below the stick's full speed, both modes give the same deflection
        ms = MouseStick()
        per_tick = 4.5 / 2.54 * 800 * 0.01  # 4.5 cm/s = 54 deg/s = 0.3 of the stick's 180 deg/s
        for _ in range(40):
            out = ms.update(per_tick, -per_tick, 0.01, DPC, RATE, antideadzone=0.0, catch_up=catch_up)
        assert math.isclose(out[0], 0.3, abs_tol=0.01) and math.isclose(out[1], 0.3, abs_tol=0.01)
    s = compute({}, M, mouse=out, mouse_stick="right")
    assert s.rx > 0.28 and s.ry > 0.28 and s.lx == 0.0


def turned(ms, first_dx, ticks=300, dt=0.004, catch_up=True):
    """Total camera turn (deg) and seconds at full deflection after one instant mouse move."""
    total, full = 0.0, 0.0
    for i in range(ticks):
        ms.update(first_dx if i == 0 else 0, 0, dt, DPC, RATE, antideadzone=0.0, catch_up=catch_up)
        total += ms.x * RATE * dt
        full += dt if ms.x > 0.999 else 0.0
    return total, full


def test_fast_flick_keeps_turning_until_caught_up():
    total, full = turned(MouseStick(), 90 / DPC)  # 90 deg flick, faster than the stick can turn
    assert math.isclose(total, 90, abs_tol=0.5)   # same turn as the mouse
    assert 0.4 < full < 0.5                       # about 0.5 s at full deflection (90 / 180 deg/s)


def test_flick_backlog_is_capped():
    total, _ = turned(MouseStick(), 720 / DPC, ticks=600)
    assert math.isclose(total, RATE * MOUSE_BACKLOG, abs_tol=0.5)


def test_without_catch_up_a_fast_flick_loses_its_surplus():
    total, full = turned(MouseStick(), 90 / DPC, catch_up=False)
    assert math.isclose(total, RATE * MOUSE_PAYOUT, abs_tol=0.1)  # 5.4 deg kept of 90
    assert full < 0.01                                             # one tick at full, then it eases off


def pressed(w, start, ticks, dt=0.004):
    """(presses, seconds held) of a WheelPulses over `ticks` loop ticks."""
    presses, held, last = 0, 0.0, 0.0
    for i in range(ticks):
        v = w.value(start + i * dt)
        presses += v > last
        held += dt * v
        last = v
    return presses, held


def test_wheel_notches_become_separate_presses():
    w = WheelPulses()
    w.add(3)
    presses, held = pressed(w, 0.0, 200)  # 0.8 s
    assert presses == 3 and math.isclose(held, 3 * WHEEL_PRESS, abs_tol=0.013)
    w.add(50)                             # a long spin: only the last few notches are kept
    assert pressed(w, 1.0, 1000)[0] == WHEEL_QUEUE


def test_hook_wheel_counts_whole_notches():
    from kb2pad.hook import InputHook
    h = InputHook()
    h._wheel = 300            # high-resolution wheel: 2.5 notches up
    assert h.take_wheel() == 2 and h.take_wheel() == 0
    h._wheel += -100          # half a notch left, then most of one down
    assert h.take_wheel() == 0
    h._wheel += -100
    assert h.take_wheel() == -1


def test_mouse_stops_and_antideadzone():
    ms = MouseStick()
    assert ms.update(0, 0, 0.01, DPC, RATE) == (0.0, 0.0)
    x, _ = ms.update(2, 0, 0.01, DPC, RATE, antideadzone=0.2)  # a tiny move jumps over the game's dead zone
    assert x >= 0.2
    for _ in range(50):
        out = ms.update(0, 0, 0.01, DPC, RATE)
    assert out == (0.0, 0.0)


def test_block_mode_migrates_from_block_keys_and_toggle_accepts_side_buttons(tmp_path):
    f = tmp_path / "p.json"
    f.write_text('{"block_keys": false}', encoding="utf-8")   # 0.3: blocking switched off
    assert load_profile(f)["block_mode"] == "off"
    f.write_text('{"block_keys": true}', encoding="utf-8")    # 0.3 default: now the exclusive mode
    assert load_profile(f)["block_mode"] == "all"
    f.write_text('{"block_keys": false, "block_mode": "bound"}', encoding="utf-8")
    assert load_profile(f)["block_mode"] == "bound"
    f.write_text('{"toggle_key": "Mouse5", "toggle_mode": "press"}', encoding="utf-8")
    assert load_profile(f)["toggle_key"] == "Mouse5"
    f.write_text('{"toggle_key": "MouseL", "toggle_mode": "press"}', encoding="utf-8")  # needed to click
    assert load_profile(f)["toggle_key"] == "Ins"


def test_exclusive_mode_blocks_everything_while_on_except_in_kb2pad():
    from kb2pad.engine import Engine
    e = Engine(load_profile("none.json"))
    assert e.profile["block_mode"] == "all"
    e.profile["mouse_stick"] = "off"
    assert not e._should_block("Z") and not e._should_block_move()          # pad off: nothing blocked
    e.active = True                                                          # any window, bound or not
    for name in ("Z", "W", "LAlt", "LWin", "Tab", "Esc", "Ins", "MouseL", "Mouse4", "WheelDown"):
        assert e._should_block(name), name
    assert e._should_block_move()                                            # cursor frozen, even mouse off
    e.hook.down.add("LAlt")
    assert e._should_block("Tab")                                            # Alt+Tab blocked too
    e.ui_focused = True
    assert not e._should_block("Z") and not e._should_block_move()          # the kb2pad window stays usable
    e.ui_focused, e.profile["block_mode"] = False, "off"
    assert not e._should_block("W") and not e._should_block_move()


def test_engine_blocks_only_in_the_bound_window_and_never_with_alt():
    from kb2pad.engine import Engine
    e = Engine(load_profile("none.json"))
    e.profile["block_mode"] = "bound"
    e.active, e.in_bound = True, False
    assert not e._should_block("W") and not e._should_block_move()  # other window: nothing blocked
    e.in_bound = True
    assert e._should_block("W") and e._should_block_move() and not e._should_block("Esc")
    assert not e._should_block(e.profile["toggle_key"])
    assert e._should_block("WheelUp") and not e._should_block("Mouse4")  # mapped wheel blocked, unmapped button not
    e.capture = True
    assert not e._should_block("WheelDown") and e._should_block("Z")  # capture: the wheel still scrolls the UI
    e.capture = False
    e.hook.down.add("LAlt")                                      # Alt+Tab must always work
    assert not e._should_block("Tab") and not e._should_block_move()
    e.hook.down.discard("LAlt")
    e.ui_focused = True
    assert not e._should_block("W")


def test_engine_tick_merges_analog_travel_and_wheel(monkeypatch):
    import kb2pad.engine as eng
    monkeypatch.setattr(eng, "front_window", lambda: (1, 1))
    e = eng.Engine(load_profile("none.json"))
    e.analog = {"W": 0.5}          # read by the analog thread: half travel
    e.hook.down.add("J")           # standard key: all or nothing (right stick left)
    e.hook._wheel = 120            # one notch up
    e._tick(0.004)
    s = e.state
    assert math.isclose(s.ly, (0.5 - 0.05) / 0.95, abs_tol=1e-6) and s.rx == -1.0 and "RB" in s.buttons


def test_engine_emergency_and_toggle_gestures(monkeypatch):
    import kb2pad.engine as eng
    e = eng.Engine(load_profile("none.json"))
    e.active = True
    now = [100.0]
    monkeypatch.setattr(eng.time, "monotonic", lambda: now[0])
    e._on_key("Esc", True)
    now[0] += 1.6
    assert e.emergency.poll(now[0])
    e.toggle.mode = "double"
    e._on_key("Ins", True)
    e._on_key("Ins", False)
    assert not e.toggle_requested
    now[0] += 0.2
    e._on_key("Ins", True)
    assert e.toggle_requested


def test_accel_identity_start_limit_and_rising_output():
    assert accel_sens(37.0, 1.0, 1.0, 20.0) == 1.0
    assert accel_sens(0.0, 0.5, 2.0, 20.0) == 0.5                            # slow moves: the start value
    lo, hi = accel_sens(20.0 - 1e-9, 0.5, 2.0, 20.0), accel_sens(20.0 + 1e-9, 0.5, 2.0, 20.0)
    assert math.isclose(lo, hi, rel_tol=1e-6)                                # continuous where the gain caps
    assert math.isclose(accel_sens(1e6, 0.5, 2.0, 20.0), 2.0, rel_tol=1e-4)  # tends to the limit
    for start, limit in ((3.0, 0.3), (0.3, 3.0)):                            # even when slowing down:
        out = [v * accel_sens(v, start, limit, 20.0) for v in range(0, 200)]
        assert all(b > a for a, b in zip(out, out[1:]))                     # faster mouse = faster camera


def test_accelerate_per_axis_and_linked():
    p = dict(DEFAULT_PROFILE, accel_x_start=2.0, accel_x_limit=2.0, accel_y_start=0.5, accel_y_limit=0.5,
             accel_link=False)
    assert accelerate(100, 100, 0.01, 800.0, p) == (200.0, 50.0)
    assert accelerate(100, 100, 0.01, 800.0, dict(p, accel_link=True)) == (200.0, 200.0)
    assert accelerate(0, 0, 0.01, 800.0, p) == (0, 0) and accelerate(5, 5, 0.0, 800.0, p) == (5, 5)


def test_expo_curve_compensation_gives_the_game_the_speed_asked():
    ad, k = 0.2, 2.0
    ms = MouseStick()
    ms.x, ms.y = 0.25, 0.0                       # a quarter of the game's full turn speed wanted
    out = ms.output(ad, curve=k)[0]
    assert math.isclose(((out - ad) / (1 - ad)) ** k, 0.25)
    assert ms.output(ad, curve=1.0)[0] == ad + (1 - ad) * 0.25


def test_engine_tick_applies_acceleration(monkeypatch):
    import kb2pad.engine as eng
    monkeypatch.setattr(eng, "front_window", lambda: (1, 1))
    doubled, plain = eng.Engine(load_profile("none.json")), eng.Engine(load_profile("none.json"))
    doubled.profile.update(accel_x_start=2.0, accel_x_limit=2.0)
    doubled.hook._dx, plain.hook._dx = 30, 60
    doubled._tick(0.004)
    plain._tick(0.004)
    assert math.isclose(doubled.state.rx, plain.state.rx) and doubled.state.rx > 0


def test_hook_watchdog_sees_dropped_hooks_across_tick_wrap():
    from kb2pad.hook import InputHook
    h = InputHook()
    h.last_event, h.last_raw = 5000, 5500
    assert not h.lost()                          # the hooks saw input half a second before the last raw input
    h.last_raw = 7000
    assert h.lost()                              # raw input for 2 s that no hook saw
    h.last_event, h.last_raw = 0xFFFFFF00, 0x500  # GetTickCount wrapped after 49 days
    assert h.lost()
    h.last_event, h.last_raw = 0x600, 0x500      # hook newer than the last raw input: fine
    assert not h.lost()


def test_arena_turns_like_the_game_model():
    from kb2pad.arena import response
    assert response(0.1, 0.0, 0.2, 1.0) == (0.0, 0.0)
    assert response(1.0, 0.0, 0.2, 2.0) == (1.0, 0.0)
    assert math.isclose(response(0.6, 0.0, 0.2, 2.0)[0], 0.25)
