"""Reads keyboard and mouse, computes the pad state and feeds the virtual pad, in a background thread."""
import ctypes
import ctypes.wintypes as wt
import os
import threading
import time

from . import keychron
from .hook import InputHook
from .keys import MOUSE, NAME_BY_USAGE, USAGE
from .mapping import (ANALOG_TARGETS, EMERGENCY_HOLD, EMERGENCY_KEY, NEUTRAL, KeyGesture, MouseStick, WheelPulses,
                      compute, mouse_rates)
from .vpad import DriverMissing, VirtualPad

IDLE_PERIOD = 0.004   # 250 Hz when no analog keyboard paces the loop
FIND_EVERY = 3.0      # seconds between searches for an analog keyboard
SYSTEM_MODS = ("LAlt", "RAlt", "LWin", "RWin")  # held and not mapped: nothing is blocked (Alt+Tab, Win, Alt+F4)
# Taskbar, desktop, Start / search, Alt+Tab: never the window the pad binds to.
SHELL_CLASSES = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW", "Windows.UI.Core.CoreWindow",
                 "XamlExplorerHostIslandWindow", "MultitaskingViewFrame", "ForegroundStaging"}
OWN_PID = os.getpid()

_u = ctypes.WinDLL("user32")  # typed copy: handles are pointer-sized
_u.GetForegroundWindow.restype = wt.HWND
_u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
_u.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
_u.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]


def front_window():
    """(handle, process id) of the window in front; (None, 0) on the secure desktop."""
    fg = _u.GetForegroundWindow()
    pid = wt.DWORD()
    if fg:
        _u.GetWindowThreadProcessId(fg, ctypes.byref(pid))
    return fg, pid.value


def bindable(hwnd, pid):
    """(can the pad bind to this window, its title). Not kb2pad itself, not the Windows shell."""
    buf = ctypes.create_unicode_buffer(128)
    _u.GetClassNameW(hwnd, buf, 128)
    if pid == OWN_PID or buf.value in SHELL_CLASSES:
        return False, ""
    _u.GetWindowTextW(hwnd, buf, 128)
    return True, buf.value or "sans titre"


class Engine:
    def __init__(self, profile):
        self.profile = profile
        self.active = False
        self.ui_focused = False   # the kb2pad window has focus: never block anything there
        self.values = {}
        self.state = NEUTRAL
        self.kb = None
        self.pad = None
        self.pad_error = None
        self.hz = 0.0
        self.analog = {}          # latest key travel from the analog keyboard, read in its own thread
        self.analog_hz = 0.0
        self._analog_thread = None
        self.captured = None      # last key pressed while capture is on (read by the UI)
        self.capture = False
        self.running = False
        self._next_find = 0.0
        self._skip = set()        # Keychron interfaces without analog firmware
        self._pad_lock = threading.Lock()
        self.toggle_requested = False
        self.loop_error = None
        self.notice = None        # why the pad turned itself off (shown by the UI)
        self.bound_pid = None     # process the pad is bound to: keys are blocked only while it is in front
        self.bound_title = ""
        self.in_bound = False
        self._no_fg = 0.0
        self.mouse = MouseStick()
        self.wheel = {"WheelUp": WheelPulses(), "WheelDown": WheelPulses()}
        self.toggle = KeyGesture(profile["toggle_mode"])
        self.emergency = KeyGesture("hold", EMERGENCY_HOLD)
        self.hook = InputHook(self._should_block, self._on_key, self._should_block_move)

    # --- hook thread -------------------------------------------------------------------------------
    def _blocking(self):
        """Block only in the bound window: switching to any other window, or holding Alt / Win, frees everything."""
        p = self.profile
        if not (self.active and p["block_keys"] and self.in_bound) or self.ui_focused:
            return False
        return not any(m in self.hook.down and m not in p["map"] for m in SYSTEM_MODS)

    def _should_block(self, name):
        if self.capture:
            return name not in MOUSE  # clicks and the wheel still reach the window during capture
        p = self.profile
        return self._blocking() and name in p["map"] and name != p["toggle_key"]

    def _should_block_move(self):
        return self._blocking() and self.profile["mouse_stick"] != "off"

    def _on_key(self, name, down):
        t = time.monotonic()
        if name == EMERGENCY_KEY:  # seen even when mapped and blocked
            self.emergency.event(down, t)
        if down and self.capture and name not in MOUSE:
            self.captured, self.capture = name, False
        elif name == self.profile["toggle_key"] and self.toggle.event(down, t):
            self.toggle_requested = True  # the loop thread acts: plugging a pad is too slow for a hook

    # --- control -----------------------------------------------------------------------------------
    def set_active(self, on):
        with self._pad_lock:
            if on and self.pad is None:
                try:
                    self.pad = VirtualPad(self.profile["pad"])
                    self.pad_error = None
                except DriverMissing as e:
                    self.pad_error = str(e)
                    return False
            self.active = on
            self.in_bound = False
            if on:  # binds to the window in front if it is a game window (toggle key), else to the next one opened
                self.notice, self.bound_pid, self.bound_title = None, None, ""
            return True

    def force_off(self, why):
        if self.active:
            self.set_active(False)
            self.notice = why

    def replug(self):
        """Pad type changed: unplug the old virtual pad, plug the new one if active."""
        with self._pad_lock:
            was = self.active
            self.active = False
            if self.pad:
                self.pad.close()
                self.pad = None
        if was:
            self.set_active(True)

    def start(self):
        self.hook.start()
        self.running = True
        threading.Thread(target=self._loop, name="pad-loop", daemon=True).start()
        self._analog_thread = threading.Thread(target=self._analog_loop, name="analog-read", daemon=True)
        self._analog_thread.start()

    def stop(self):
        self.running = False
        self.hook.stop()
        time.sleep(0.05)
        if self._analog_thread:
            self._analog_thread.join(1.0)  # a read in flight ends within its timeouts
        if self.pad:
            self.pad.close()
        if self.kb:
            self.kb.close()

    # --- loop --------------------------------------------------------------------------------------
    def _read_analog(self, mapping, values):
        now = time.perf_counter()
        if self.kb is None and now >= self._next_find:
            self._next_find = now + FIND_EVERY
            try:
                self.kb = keychron.KeychronHE.find(self._skip)
            except OSError:
                self.kb = None
        if self.kb is None:
            return
        usages = [USAGE[n] for n, t in mapping.items() if t in ANALOG_TARGETS and n in USAGE]
        try:
            for u, v in self.kb.travels(usages).items():
                values[NAME_BY_USAGE[u]] = v  # analog travel replaces the on/off state
        except OSError:  # unplugged
            self.kb.close()
            self.kb = None

    def _analog_loop(self):
        """The board answers one key every few ms (4 ms on a Q3 HE: 40 ms for 10 keys). Reading it here keeps the
        pad loop, and so the mouse, wheel and buttons, at full rate."""
        reads, t_rate = 0, time.perf_counter()
        while self.running:
            values = {}
            try:
                self._read_analog(dict(self.profile["map"]), values)
            except Exception as e:  # keep the pad loop alive; the board is searched for again later
                self.loop_error = repr(e)
            self.analog = values
            if self.kb is None or not values:
                time.sleep(0.05 if self.kb is None else IDLE_PERIOD)  # no board, or no analog key mapped
            reads += 1
            now = time.perf_counter()
            if now - t_rate >= 1.0:
                self.analog_hz, reads, t_rate = (reads / (now - t_rate) if self.kb else 0.0), 0, now

    def _tick(self, dt):
        t = time.monotonic()
        if self.emergency.poll(t):
            self.force_off("arrêt d'urgence (Échap maintenue)")
        if self.toggle.poll(t):
            self.toggle_requested = True
        if self.toggle_requested:
            self.toggle_requested = False
            self.set_active(not self.active)
        fg, pid = front_window()
        if self.active and self.bound_pid is None and fg:
            ok, title = bindable(fg, pid)
            if ok:
                self.bound_pid, self.bound_title = pid, title
        self.in_bound = self.active and pid == self.bound_pid
        # Secure desktop (Ctrl+Alt+Del, lock, UAC) leaves no foreground window and its key releases never reach
        # the hook. It is also the way out that no hook can block: the pad turns off.
        # Wait 0.5 s: the foreground is also briefly empty while switching windows.
        if fg:
            self._no_fg = 0.0
        else:
            self._no_fg += dt
            if self._no_fg > 0.5:
                self.hook.reset()
                self.emergency.event(False, t)
                self.toggle.event(False, t)
                self.force_off("écran sécurisé (Ctrl+Alt+Suppr, verrouillage)")
        p = self.profile
        mapping = dict(p["map"])
        values = dict.fromkeys(list(self.hook.down), 1.0)  # standard keyboard: all or nothing
        notches = self.hook.take_wheel()
        if notches:
            self.wheel["WheelUp" if notches > 0 else "WheelDown"].add(abs(notches))
        for name, pulses in self.wheel.items():
            if pulses.value(t):
                values[name] = 1.0
        values.update(self.analog)  # analog travel replaces the on/off state
        dx, dy = self.hook.take_mouse()
        deg_per_count, rate = mouse_rates(p["mouse_dpi"], p["mouse_cm360"], p["stick_turn_time"])
        mouse = self.mouse.update(dx, dy, dt, deg_per_count, rate, p["mouse_antideadzone"], p["mouse_convert"])
        state = compute(values, mapping, p["deadzone"], p["button_threshold"], mouse, p["mouse_stick"])
        self.values, self.state = values, state
        pad = self.pad
        if pad:
            try:
                pad.send(state if self.active else NEUTRAL)
            except Exception as e:  # pad replugged meanwhile, or driver gone
                self.pad_error = str(e)

    def _loop(self):
        frames, t_rate = 0, time.perf_counter()
        t_prev = t_rate
        while self.running:
            t0 = time.perf_counter()
            try:
                self._tick(t0 - t_prev)
            except Exception as e:  # never leave keys blocked behind a dead loop
                self.active = False
                self.loop_error = repr(e)
                time.sleep(0.5)
            t_prev = t0
            frames += 1
            if t0 - t_rate >= 1.0:
                self.hz, frames, t_rate = frames / (t0 - t_rate), 0, t0
            rest = IDLE_PERIOD - (time.perf_counter() - t0)
            if rest > 0:
                time.sleep(rest)
