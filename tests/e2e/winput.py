"""Shared helpers for the end-to-end scripts: real Windows input (SendInput), test windows in their own processes,
and the virtual pad read back through XInput, as a game reads it. Keys are only sent to the test windows."""
import ctypes
import ctypes.wintypes as wt
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

u = ctypes.WinDLL("user32", use_last_error=True)
u.GetForegroundWindow.restype = wt.HWND
u.SetForegroundWindow.argtypes = [wt.HWND]
u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
u.FindWindowW.restype = wt.HWND
u.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]


class MI(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("data", wt.DWORD), ("flags", wt.DWORD), ("time", wt.DWORD),
                ("extra", ctypes.c_size_t)]


class KI(ctypes.Structure):
    _fields_ = [("vk", wt.WORD), ("scan", wt.WORD), ("flags", wt.DWORD), ("time", wt.DWORD), ("extra", ctypes.c_size_t)]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("mi", MI), ("ki", KI), ("pad", ctypes.c_byte * 32)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _U)]


SCAN = {"W": (0x11, 0), "Z": (0x2C, 0), "Space": (0x39, 0), "Esc": (0x01, 0), "LAlt": (0x38, 0), "Tab": (0x0F, 0),
        "Ins": (0x52, 1)}
MOVE, LEFT_DOWN, LEFT_UP, WHEEL = 0x1, 0x2, 0x4, 0x800


def send(*inputs):
    arr = (INPUT * len(inputs))(*inputs)
    assert u.SendInput(len(inputs), arr, ctypes.sizeof(INPUT)) == len(inputs), ctypes.get_last_error()


def key(name, down):
    scan, ext = SCAN[name]
    i = INPUT(type=1)
    i.ki = KI(0, scan, 0x8 | (0 if down else 0x2) | (0x1 if ext else 0), 0, 0)  # SCANCODE | KEYUP | EXTENDED
    return i


def press(name):
    send(key(name, True), key(name, False))


def mouse(flags, dx=0, dy=0, data=0):
    i = INPUT(type=0)
    i.mi = MI(dx, dy, data & 0xFFFFFFFF, flags, 0, 0)
    return i


def cursor():
    p = wt.POINT()
    u.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def pid_of(hwnd):
    pid = wt.DWORD()
    u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


class Win:
    """A tk test window in its own process (stands for a game or another app); logs the keys and wheel it gets."""

    def __init__(self, name, x, y):
        self.log = HERE / f"e2e_{name}.log"
        self.proc = subprocess.Popen([sys.executable, str(HERE / "win.py"), name, str(x), str(y), str(self.log)],
                                     stdout=subprocess.PIPE, text=True)
        self.hwnd = int(self.proc.stdout.readline())
        self.center = (x + 150, y + 100)

    def keys(self):
        return [k.lower() for k in self.log.read_text(encoding="utf-8").split()]

    def clear(self):
        self.log.write_text("", encoding="utf-8")


def click(win):
    u.SetCursorPos(*win.center)
    send(mouse(LEFT_DOWN), mouse(LEFT_UP))
    time.sleep(0.4)


class XInputState(ctypes.Structure):
    _fields_ = [("packet", wt.DWORD), ("buttons", wt.WORD), ("lt", ctypes.c_ubyte), ("rt", ctypes.c_ubyte),
                ("lx", ctypes.c_short), ("ly", ctypes.c_short), ("rx", ctypes.c_short), ("ry", ctypes.c_short)]


_xinput = ctypes.WinDLL("xinput1_4")
XB_LB, XB_RB = 0x0100, 0x0200


def xinput(i):
    s = XInputState()
    return s if _xinput.XInputGetState(i, ctypes.byref(s)) == 0 else None


def connected():
    return {i for i in range(4) if xinput(i)}


class RawMouse:
    """Raw mouse motion as kb2pad receives it, split into injected (SendInput, no device) and physical (a real mouse),
    so a test can still measure while someone uses the PC."""

    def __init__(self):
        from kb2pad import hook as h
        self.h, self.events, self._ready = h, [], threading.Event()
        self._proc = h.WNDPROC(self._wnd)
        threading.Thread(target=self._run, daemon=True).start()
        self._ready.wait(2)

    def _wnd(self, hwnd, msg, wparam, lparam):
        h = self.h
        if msg == h.WM_INPUT:
            r = h.RAWMOUSE()
            n = wt.UINT(ctypes.sizeof(r))
            hdr = 8 + 2 * ctypes.sizeof(ctypes.c_void_p)
            if h.user32.GetRawInputData(lparam, h.RID_INPUT, ctypes.byref(r), ctypes.byref(n), hdr) != 0xFFFFFFFF \
                    and r.type == h.RIM_TYPEMOUSE and not r.flags & h.MOUSE_MOVE_ABSOLUTE:
                self.events.append((time.perf_counter(), r.dx, r.dy, not r.dev))
        return h.user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _run(self):
        h = self.h
        inst = h.k32.GetModuleHandleW(None)
        h.user32.RegisterClassW(ctypes.byref(h.WNDCLASS(proc=self._proc, inst=inst, name="kb2pad_e2e_raw")))
        hwnd = h.user32.CreateWindowExW(0, "kb2pad_e2e_raw", "e2e", 0, 0, 0, 0, 0, h.HWND_MESSAGE, None, inst, None)
        rid = h.RAWINPUTDEVICE(0x01, 0x02, h.RIDEV_INPUTSINK, hwnd)
        h.user32.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(rid))
        self._ready.set()
        msg = wt.MSG()
        while h.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            h.user32.DispatchMessageW(ctypes.byref(msg))

    def between(self, t0, t1):
        """(injected dx, physical dx, physical dy) received between t0 and t1."""
        ev = [e for e in self.events if t0 <= e[0] <= t1]
        return (sum(e[1] for e in ev if e[3]), sum(e[1] for e in ev if not e[3]), sum(e[2] for e in ev if not e[3]))


def burners(seconds):
    """Full CPU load: one busy process per logical CPU at normal priority, each ends by itself after `seconds`."""
    import os
    code = f"import time\nt = time.time() + {seconds}\nwhile time.time() < t: pass"
    return [subprocess.Popen([sys.executable, "-c", code]) for _ in range(os.cpu_count() or 4)]


results = []


def check(label, ok, detail=""):
    results.append((label, bool(ok)))
    print(("PASS " if ok else "FAIL ") + label + (f"  ({detail})" if detail else ""), flush=True)


def summary():
    fails = [r for r, ok in results if not ok]
    print(f"{len(results) - len(fails)}/{len(results)} PASS", "| FAIL: " + ", ".join(fails) if fails else "")
    return 1 if fails else 0
