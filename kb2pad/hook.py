"""Global input capture: low-level keyboard and mouse hooks (key/button state, optional blocking)
and raw mouse input (relative motion for the camera stick), all on one message-loop thread.

Measured on Windows 11 (2026-12-06): a key blocked in WH_KEYBOARD_LL also disappears from raw input,
so games never see it. A mouse move blocked in WH_MOUSE_LL freezes the cursor, but raw mouse input is
still delivered to every process: games that read the mouse raw still see it (needs a kernel filter to hide).
"""
import ctypes
import ctypes.wintypes as wt
import threading

from .keys import name_from_hook

user32 = ctypes.WinDLL("user32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
WH_KEYBOARD_LL, WH_MOUSE_LL = 13, 14
WM_KEYDOWN, WM_SYSKEYDOWN, WM_QUIT, WM_INPUT, WM_MOUSEMOVE = 0x100, 0x104, 0x12, 0x00FF, 0x200
WM_REHOOK = 0x8001  # WM_APP + 1: reinstall the hooks (hooks belong to the thread that set them)
THREAD_PRIORITY_TIME_CRITICAL = 15
WM_MOUSEWHEEL, WHEEL_DELTA = 0x20A, 120  # one notch; high-resolution wheels send fractions of it
LLKHF_EXTENDED = 0x01
RID_INPUT, RIM_TYPEMOUSE, RIM_TYPEKEYBOARD, RIDEV_INPUTSINK, MOUSE_MOVE_ABSOLUTE = 0x10000003, 0, 1, 0x100, 0x01
HWND_MESSAGE = wt.HWND(-3)
# mouse message -> (button name, is_down); X buttons are resolved from mouseData
MOUSE_MSG = {0x201: ("MouseL", True), 0x202: ("MouseL", False), 0x204: ("MouseR", True), 0x205: ("MouseR", False),
             0x207: ("MouseM", True), 0x208: ("MouseM", False), 0x20B: ("X", True), 0x20C: ("X", False)}


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class RAWMOUSE(ctypes.Structure):  # RAWINPUTHEADER + RAWMOUSE, 64-bit layout
    _fields_ = [("type", wt.DWORD), ("size", wt.DWORD), ("dev", wt.HANDLE), ("wp", wt.WPARAM),
                ("flags", wt.USHORT), ("pad", wt.USHORT), ("buttons", wt.ULONG), ("raw", wt.ULONG),
                ("dx", wt.LONG), ("dy", wt.LONG), ("extra", wt.ULONG)]


HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class WNDCLASS(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("proc", WNDPROC), ("cls", ctypes.c_int), ("wnd", ctypes.c_int),
                ("inst", wt.HINSTANCE), ("icon", wt.HICON), ("cur", wt.HANDLE), ("bg", wt.HBRUSH),
                ("menu", wt.LPCWSTR), ("name", wt.LPCWSTR)]


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("page", wt.USHORT), ("usage", wt.USHORT), ("flags", wt.DWORD), ("hwnd", wt.HWND)]


user32.SetWindowsHookExW.restype = wt.HHOOK
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.UnhookWindowsHookEx.argtypes = [wt.HHOOK]
user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.CreateWindowExW.restype = wt.HWND
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
user32.GetRawInputData.restype = wt.UINT
user32.GetRawInputData.argtypes = [wt.HANDLE, wt.UINT, ctypes.c_void_p, ctypes.POINTER(wt.UINT), wt.UINT]
user32.RegisterRawInputDevices.argtypes = [ctypes.c_void_p, wt.UINT, wt.UINT]
k32.GetModuleHandleW.restype = wt.HMODULE
k32.GetTickCount.restype = wt.DWORD
k32.GetCurrentThread.restype = wt.HANDLE
k32.SetThreadPriority.argtypes = [wt.HANDLE, ctypes.c_int]


class InputHook:
    """down: names of keys and mouse buttons held ("W", "MouseL"...).
    should_block(name) decides per key/button event; should_block_move() per mouse move.
    on_key(name, is_down) fires on each press/release. take_mouse() returns and clears raw (dx, dy);
    take_wheel() the wheel notches (+ = up). A notch is blocked when should_block("WheelUp" / "WheelDown")."""

    def __init__(self, should_block=lambda name: False, on_key=lambda name, down: None,
                 should_block_move=lambda: False):
        self.down = set()
        self._blocked = set()  # names whose press was swallowed
        self.should_block = should_block
        self.should_block_move = should_block_move
        self.on_key = on_key
        self._dx = self._dy = 0
        self._wheel = 0  # wheel delta not yet taken, in 1/120 of a notch
        self._mlock = threading.Lock()
        # keep references: Windows calls them
        self._kproc, self._mproc, self._wproc = HOOKPROC(self._on_kb), HOOKPROC(self._on_mouse), WNDPROC(self._on_wnd)
        self._tid = None
        self._ready = threading.Event()
        self.error = None
        self._hooks = []
        # watchdog: tick of the last event a hook saw, and of the last raw input with content (raw input reaches us
        # even when Windows has dropped the hooks; GetLastInputInfo is no good: other devices update it constantly)
        self.last_event = self.last_raw = k32.GetTickCount()
        self.rehooks = 0

    def _press(self, name, is_down):
        """Returns True to swallow the event. A release is swallowed only if its press was,
        so a key held while the pad turns on is never left stuck down for Windows."""
        was_down = name in self.down
        (self.down.add if is_down else self.down.discard)(name)
        if is_down != was_down:
            try:
                self.on_key(name, is_down)
            except Exception:  # never let an error kill the system hook
                pass
        if not is_down:
            block = name in self._blocked
            self._blocked.discard(name)
            return block
        if was_down:  # auto-repeat follows the decision of the first press
            return name in self._blocked
        if self.should_block(name):
            self._blocked.add(name)
            return True
        return False

    def reset(self):
        """Forget held keys (their releases went to the secure desktop: Win+L, Ctrl+Alt+Del, UAC)."""
        self.down.clear()
        self._blocked.clear()

    def _on_kb(self, code, wparam, lparam):
        if code == 0:
            self.last_event = k32.GetTickCount()
            try:
                k = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                name = name_from_hook(k.vkCode, k.scanCode, k.flags & LLKHF_EXTENDED)
                # injected keys count too (AutoHotkey, macro tools, tests)
                if name and self._press(name, wparam in (WM_KEYDOWN, WM_SYSKEYDOWN)):
                    return 1
            except Exception:  # an error must never kill the system hook: let the key through
                pass
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def _on_mouse(self, code, wparam, lparam):
        if code == 0:
            self.last_event = k32.GetTickCount()
            try:
                if self._mouse_event(wparam, lparam):
                    return 1
            except Exception:
                pass
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def _mouse_event(self, wparam, lparam):
        """True to swallow the mouse event."""
        if wparam == WM_MOUSEMOVE:
            return self.should_block_move()
        if wparam == WM_MOUSEWHEEL:
            m = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            delta = ctypes.c_short(m.mouseData >> 16).value
            with self._mlock:
                self._wheel += delta
            return bool(delta) and self.should_block("WheelUp" if delta > 0 else "WheelDown")
        if wparam in MOUSE_MSG:
            name, is_down = MOUSE_MSG[wparam]
            if name == "X":
                m = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                name = "Mouse4" if (m.mouseData >> 16) == 1 else "Mouse5"
            return self._press(name, is_down)
        return False

    def _on_wnd(self, hwnd, msg, wparam, lparam):
        if msg == WM_INPUT:
            r = RAWMOUSE()
            n = wt.UINT(ctypes.sizeof(r))
            hdr = 8 + 2 * ctypes.sizeof(ctypes.c_void_p)
            if user32.GetRawInputData(lparam, RID_INPUT, ctypes.byref(r), ctypes.byref(n), hdr) != 0xFFFFFFFF:
                if r.type == RIM_TYPEKEYBOARD:
                    self.last_raw = k32.GetTickCount()
                elif r.type == RIM_TYPEMOUSE:
                    if r.dx or r.dy or r.buttons & 0xFFFF:  # a report without content calls no hook
                        self.last_raw = k32.GetTickCount()
                    if not r.flags & MOUSE_MOVE_ABSOLUTE:
                        with self._mlock:
                            self._dx += r.dx
                            self._dy += r.dy
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def take_mouse(self):
        with self._mlock:
            d, self._dx, self._dy = (self._dx, self._dy), 0, 0
        return d

    def take_wheel(self):
        with self._mlock:
            n = int(self._wheel / WHEEL_DELTA)  # whole notches; a fraction waits for the rest of its notch
            self._wheel -= n * WHEEL_DELTA
        return n

    def _install(self, inst):
        """New hooks first, then the old ones go: no instant without a hook. Runs on the hook thread."""
        old = self._hooks
        self._hooks = [user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kproc, inst, 0),
                       user32.SetWindowsHookExW(WH_MOUSE_LL, self._mproc, inst, 0)]
        for h in old:
            if h:
                user32.UnhookWindowsHookEx(h)
        self.last_event = k32.GetTickCount()
        return all(self._hooks)

    def _run(self):
        self._tid = k32.GetCurrentThreadId()
        # Windows silently removes a low-level hook that answers too late (LowLevelHooksTimeout): never wait on a
        # busy CPU.
        k32.SetThreadPriority(k32.GetCurrentThread(), THREAD_PRIORITY_TIME_CRITICAL)
        inst = k32.GetModuleHandleW(None)
        wc = WNDCLASS(proc=self._wproc, inst=inst, name="kb2pad_raw")
        user32.RegisterClassW(ctypes.byref(wc))
        hwnd = user32.CreateWindowExW(0, "kb2pad_raw", "kb2pad", 0, 0, 0, 0, 0, HWND_MESSAGE, None, inst, None)
        # generic desktop mouse and keyboard, even in background (a key the hook blocks never reaches raw input)
        rid = (RAWINPUTDEVICE * 2)(RAWINPUTDEVICE(0x01, 0x02, RIDEV_INPUTSINK, hwnd),
                                   RAWINPUTDEVICE(0x01, 0x06, RIDEV_INPUTSINK, hwnd))
        if not (hwnd and self._install(inst)
                and user32.RegisterRawInputDevices(rid, 2, ctypes.sizeof(RAWINPUTDEVICE))):
            self.error = ctypes.get_last_error() or -1
        self._ready.set()
        if not self.error:
            msg = wt.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_REHOOK:
                    self._install(inst)
                    self.rehooks += 1
                else:
                    user32.DispatchMessageW(ctypes.byref(msg))
        for h in self._hooks:
            if h:
                user32.UnhookWindowsHookEx(h)

    def lost(self, grace_ms=1000):
        """True when raw input kept coming for grace_ms after the last event a hook saw: Windows dropped the hooks
        (it does so, silently, to a hook that answers later than LowLevelHooksTimeout)."""
        behind = (self.last_raw - self.last_event) & 0xFFFFFFFF  # tick counts wrap after 49 days
        return grace_ms < behind < 0x80000000

    def rehook(self):
        if self._tid:
            user32.PostThreadMessageW(self._tid, WM_REHOOK, 0, 0)

    def start(self):
        threading.Thread(target=self._run, name="input-hook", daemon=True).start()
        self._ready.wait(2)
        if self.error:
            raise OSError(self.error, "input hooks could not be installed")

    def stop(self):
        if self._tid:
            user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
