"""Key values (0..1) -> gamepad state. Pure functions, no I/O."""
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

AXES = ("LX-", "LX+", "LY-", "LY+", "RX-", "RX+", "RY-", "RY+")  # Y+ = up
TRIGGERS = ("LT", "RT")
BUTTONS = ("A", "B", "X", "Y", "LB", "RB", "BACK", "START", "GUIDE", "LS", "RS", "UP", "DOWN", "LEFT", "RIGHT")
TARGETS = AXES + TRIGGERS + BUTTONS
ANALOG_TARGETS = set(AXES + TRIGGERS)

# Names shown in the UI for each pad type
X360_NAMES = {"LB": "LB", "RB": "RB", "LT": "LT", "RT": "RT", "BACK": "Back", "START": "Start", "GUIDE": "Guide",
              "LS": "L3", "RS": "R3", "UP": "Croix ↑", "DOWN": "Croix ↓", "LEFT": "Croix ←", "RIGHT": "Croix →"}
DS4_NAMES = {"A": "✕", "B": "○", "X": "□", "Y": "△", "LB": "L1", "RB": "R1", "LT": "L2", "RT": "R2",
             "BACK": "Share", "START": "Options", "GUIDE": "PS", "LS": "L3", "RS": "R3",
             "UP": "Croix ↑", "DOWN": "Croix ↓", "LEFT": "Croix ←", "RIGHT": "Croix →"}
AXIS_NAMES = {"LX-": "Stick G ←", "LX+": "Stick G →", "LY+": "Stick G ↑", "LY-": "Stick G ↓",
              "RX-": "Stick D ←", "RX+": "Stick D →", "RY+": "Stick D ↑", "RY-": "Stick D ↓"}


def target_name(target, pad):
    return AXIS_NAMES.get(target) or (DS4_NAMES if pad == "ds4" else X360_NAMES).get(target, target)


def short_name(target, pad):
    """Fits on a 1u key: G↑ = left stick up, D← = right stick left, ✚↓ = d-pad down."""
    if target in AXIS_NAMES:
        return AXIS_NAMES[target].replace("Stick ", "").replace(" ", "")
    return target_name(target, pad).replace("Croix ", "✚")


DEFAULT_PROFILE = {
    "pad": "x360",          # x360 | ds4
    "layout": "auto",       # auto | ansi | iso
    "deadzone": 0.05,       # key travel below this counts as 0 (Hall-effect noise at rest)
    "button_threshold": 0.5,
    "block_mode": "all",    # pad on: all = every key, click and cursor move blocked everywhere (exclusive);
                            # bound = only mapped ones, only in the bound window; off = nothing blocked
    "toggle_key": "Ins",    # turns the pad on/off from inside a game (Esc is reserved for the emergency stop)
    "toggle_mode": "press",       # press | double | hold
    "mouse_stick": "right",       # right | left | off: mouse motion drives this stick (the game camera)
    "mouse_convert": True,        # fast moves keep the stick over until the camera has caught up (else: dropped)
    "mouse_dpi": 800.0,          # counts per inch sent by the mouse (set in its own software)
    "mouse_cm360": 30.0,          # cm of mouse travel for a full camera turn (the feel, like in a PC game)
    "stick_turn_time": 2.0,       # seconds the game takes for a full turn, stick held fully over
    "mouse_antideadzone": 0.2,    # jumps over the game's own stick dead zone so slow moves still turn
    "game_curve": "linear",       # linear | expo: how the game turns the stick into camera speed
    "game_curve_exp": 2.0,        # expo: camera speed = stick ** exp (after the dead zone); kb2pad compensates
    # mouse acceleration, per axis: sensitivity x start for slow moves, x limit for fast ones, limit reached at speed
    "accel_x_start": 1.0, "accel_x_limit": 1.0, "accel_x_speed": 20.0,
    "accel_y_start": 1.0, "accel_y_limit": 1.0, "accel_y_speed": 20.0,
    "accel_link": True,           # vertical uses the horizontal values
    "map": {"W": "LY+", "S": "LY-", "A": "LX-", "D": "LX+",
            "I": "RY+", "K": "RY-", "J": "RX-", "L": "RX+",
            "U": "LT", "O": "RT", "Q": "LB", "E": "RB",
            "Space": "A", "C": "B", "R": "X", "F": "Y", "LShift": "LS", "H": "RS",
            "Tab": "BACK", "Enter": "START",
            "Up": "UP", "Down": "DOWN", "Left": "LEFT", "Right": "RIGHT",
            "MouseR": "LT", "MouseL": "RT", "MouseM": "RS", "WheelUp": "RB", "WheelDown": "LB"},
}
MOUSE_PAYOUT = 0.03   # s: the turn owed is paid out over about this time (games read the pad once per frame)
MOUSE_BACKLOG = 1.0   # s at full deflection: most turn still owed after a fast flick, the rest is dropped
WHEEL_PRESS = 0.05    # s a wheel notch holds its button (3 frames at 60 fps)
WHEEL_GAP = 0.05      # s released before the next notch, so the game counts each one
WHEEL_QUEUE = 5       # notches waiting at most: a long spin does not keep pressing for seconds
DOUBLE_TAP = 0.4      # s between the two presses of a double tap
HOLD_TIME = 0.8       # s a key is held for the "hold" gesture
EMERGENCY_HOLD = 1.5  # s Esc is held to force the pad off


@dataclass(frozen=True)
class PadState:
    lx: float = 0.0
    ly: float = 0.0
    rx: float = 0.0
    ry: float = 0.0
    lt: float = 0.0
    rt: float = 0.0
    buttons: frozenset = field(default_factory=frozenset)


NEUTRAL = PadState()


def _clamp_circle(x, y):
    m = math.hypot(x, y)
    return (x / m, y / m) if m > 1.0 else (x, y)


def mouse_rates(dpi, cm360, turn_time):
    """(degrees of camera per mouse count, degrees per second with the stick fully over)."""
    return 360.0 * 2.54 / (dpi * cm360), 360.0 / turn_time


class MouseStick:
    """Mouse displacement -> stick deflection. A mouse move is an angle; a stick is a turn rate (0..1 of the game's
    full speed). The angle owed is paid out at up to full deflection, so a flick faster than the stick keeps turning
    until it has caught up, and the total turn matches the mouse. catch_up=False keeps only what full deflection pays
    out at once: the stick follows the mouse speed and the surplus is dropped, like a plain mouse-to-stick mapping.
    Call once per loop tick with the raw counts."""

    def __init__(self):
        self.ax = self.ay = 0.0  # camera turn still owed, degrees
        self.x = self.y = 0.0    # deflection sent, before the anti-dead zone

    def update(self, dx, dy, dt, deg_per_count, rate, antideadzone=0.2, catch_up=True, curve=1.0):
        self.ax += dx * deg_per_count
        self.ay -= dy * deg_per_count  # mouse up (dy < 0) = stick up
        owed, cap = math.hypot(self.ax, self.ay), rate * (MOUSE_BACKLOG if catch_up else MOUSE_PAYOUT)
        if owed > cap:
            self.ax, self.ay = self.ax * cap / owed, self.ay * cap / owed
        if dt <= 0:
            return self.output(antideadzone, curve)
        k = min(1.0, dt / MOUSE_PAYOUT) / (rate * dt)
        x, y = _clamp_circle(self.ax * k, self.ay * k)
        if math.hypot(x, y) < 0.01:  # crumbs below 1 % of the stick: forget them
            x = y = self.ax = self.ay = 0.0
        self.ax -= x * rate * dt
        self.ay -= y * rate * dt
        self.x, self.y = x, y
        return self.output(antideadzone, curve)

    def output(self, antideadzone, curve=1.0):
        """curve: the game's exponent (speed = stick ** curve past its dead zone); m ** (1 / curve) undoes it."""
        x, y = self.x, self.y
        m = math.hypot(x, y)
        if m < 0.01:
            return 0.0, 0.0
        k = (antideadzone + (1.0 - antideadzone) * m ** (1.0 / curve)) / m
        return x * k, y * k


def accel_sens(v, start, limit, speed):
    """Sensitivity multiplier at mouse speed v (cm/s). The gain (output speed per input speed) ramps from start to
    limit, reached at `speed`, then stays: so the output speed always rises with the input speed, even when limit
    < start. Gain mode, linear with an input cap, as in Raw Accel."""
    if v <= speed:
        return start + (limit - start) * v / (2.0 * speed)
    return limit + (start - limit) * speed / (2.0 * v)


def accelerate(dx, dy, dt, dpi, p):
    """Mouse counts of one tick -> counts after the acceleration curves of profile p (speed = whole move, so a
    diagonal gets one multiplier per axis)."""
    if dt <= 0 or not (dx or dy):
        return dx, dy
    v = math.hypot(dx, dy) * 2.54 / dpi / dt
    ax = "x" if p["accel_link"] else "y"
    return (dx * accel_sens(v, p["accel_x_start"], p["accel_x_limit"], p["accel_x_speed"]),
            dy * accel_sens(v, p[f"accel_{ax}_start"], p[f"accel_{ax}_limit"], p[f"accel_{ax}_speed"]))


class WheelPulses:
    """Wheel notches (one direction) -> presses: each notch holds the button WHEEL_PRESS s, then WHEEL_GAP s released,
    so n notches are n presses the game can count. add() and value() run on the loop thread."""

    def __init__(self):
        self.queued = 0
        self.since = None  # start of the current press + gap

    def add(self, n):
        self.queued = min(WHEEL_QUEUE, self.queued + n)

    def value(self, t):
        if self.since is not None and t - self.since >= WHEEL_PRESS + WHEEL_GAP:
            self.since = None
        if self.since is None and self.queued:
            self.queued, self.since = self.queued - 1, t
        return 1.0 if self.since is not None and t - self.since < WHEEL_PRESS else 0.0


def compute(values, mapping, deadzone=0.05, threshold=0.5, mouse=(0.0, 0.0), mouse_stick="off"):
    """values: {key name: 0..1}; mapping: {key name: target}. Several keys on one target: the deepest wins.
    mouse: (x, y) stick deflection from MouseStick, added to the stick named by mouse_stick."""
    level = dict.fromkeys(AXES + TRIGGERS, 0.0)
    buttons = set()
    for key, target in mapping.items():
        v = values.get(key, 0.0)
        if target in level:
            v = 0.0 if v <= deadzone else min(1.0, (v - deadzone) / (1.0 - deadzone))
            level[target] = max(level[target], v)
        elif target in BUTTONS and v >= threshold:
            buttons.add(target)
    mlx, mly = mouse if mouse_stick == "left" else (0.0, 0.0)
    mrx, mry = mouse if mouse_stick == "right" else (0.0, 0.0)
    lx, ly = _clamp_circle(level["LX+"] - level["LX-"] + mlx, level["LY+"] - level["LY-"] + mly)
    rx, ry = _clamp_circle(level["RX+"] - level["RX-"] + mrx, level["RY+"] - level["RY-"] + mry)
    return PadState(lx, ly, rx, ry, level["LT"], level["RT"], frozenset(buttons))


PROFILE_PATH = Path.home() / "AppData" / "Roaming" / "kb2pad" / "profile.json"


CHOICES = {"pad": ("x360", "ds4"), "layout": ("auto", "ansi", "iso"), "mouse_stick": ("right", "left", "off"),
           "toggle_mode": ("press", "double", "hold"), "block_mode": ("all", "bound", "off"),
           "game_curve": ("linear", "expo")}
RANGES = {"deadzone": (0.0, 0.5), "button_threshold": (0.05, 1.0), "mouse_antideadzone": (0.0, 0.9),
          "mouse_dpi": (100.0, 32000.0), "mouse_cm360": (2.0, 200.0), "stick_turn_time": (0.2, 10.0),
          "game_curve_exp": (1.0, 4.0)}
for _a in "xy":
    RANGES.update({f"accel_{_a}_start": (0.2, 4.0), f"accel_{_a}_limit": (0.2, 4.0), f"accel_{_a}_speed": (1.0, 200.0)})
EMERGENCY_KEY = "Esc"
TOGGLE_MOUSE = ("Mouse4", "Mouse5")  # side buttons can be the on/off key; the main buttons are needed to click


class KeyGesture:
    """Presses of one key -> a trigger. mode: press (each press), double (two presses within DOUBLE_TAP s),
    hold (held for `hold` s). event() runs on each press/release; poll() on every loop tick (a held key sends nothing)."""

    def __init__(self, mode="press", hold=HOLD_TIME):
        self.mode, self.hold = mode, hold
        self._down_at = None
        self._last_tap = None
        self._fired = False

    def event(self, down, t):
        if not down:
            self._down_at = None
            return False
        self._down_at, self._fired = t, False
        if self.mode == "press":
            return True
        if self.mode == "double":
            if self._last_tap is not None and t - self._last_tap <= DOUBLE_TAP:
                self._last_tap = None
                return True
            self._last_tap = t
        return False

    def poll(self, t):
        since = self._down_at  # read once: the hook thread may clear it meanwhile
        if self.mode != "hold" or since is None or self._fired or t - since < self.hold:
            return False
        self._fired = True
        return True


def load_profile(path=None):
    """Defaults, overridden by the saved file. The file is untrusted: every value is checked or clamped."""
    from .keys import MOUSE, USAGE
    p = json.loads(json.dumps(DEFAULT_PROFILE))
    try:
        saved = json.loads(Path(path or PROFILE_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return p
    if not isinstance(saved, dict):
        return p
    known = set(USAGE) | set(MOUSE)
    for k, (lo, hi) in RANGES.items():
        v = saved.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v):
            p[k] = min(hi, max(lo, float(v)))
    for k, allowed in CHOICES.items():
        if saved.get(k) in allowed:
            p[k] = saved[k]
    for k in ("mouse_convert", "accel_link"):
        if isinstance(saved.get(k), bool):
            p[k] = saved[k]
    if "block_mode" not in saved and saved.get("block_keys") is False:  # 0.3 and older: block_keys on/off
        p["block_mode"] = "off"
    # 0.1 profiles (no toggle_mode) only stored the old fixed default, ScrLk, missing on many keyboards
    tk = saved.get("toggle_key")
    if (tk in USAGE or tk in TOGGLE_MOUSE) and tk != EMERGENCY_KEY and "toggle_mode" in saved:
        p["toggle_key"] = saved["toggle_key"]
    if isinstance(saved.get("map"), dict):
        p["map"] = {k: t for k, t in saved["map"].items() if k in known and t in TARGETS}
    return p


def save_profile(profile, path=None):
    path = Path(path or PROFILE_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(profile, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
