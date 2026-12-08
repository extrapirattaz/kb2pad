"""End-to-end check of the mouse and wheel calculations on the real app (the source or the built .exe):
SendInput mouse counts and wheel notches -> kb2pad's hooks -> virtual pad -> read back through XInput, as a game does.
Each run starts kb2pad in its own process with a test profile (USERPROFILE redirected: the real profile is untouched).
Usage: python tests/e2e/e2e_mouse_wheel.py [path to kb2pad.exe]   (no argument: the source, run.pyw)"""
import ctypes
import json
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from winput import (LEFT_DOWN, LEFT_UP, MOVE, ROOT, WHEEL, XB_LB, XB_RB, RawMouse, Win, burners, check, click,
                    connected, cursor, key, mouse, press, send, summary, u, xinput)

from kb2pad import __version__
from kb2pad.mapping import DEFAULT_PROFILE, MOUSE_PAYOUT, mouse_rates

TITLE = f"kb2pad {__version__} · clavier → manette"
P = DEFAULT_PROFILE
DPC, RATE = mouse_rates(P["mouse_dpi"], P["mouse_cm360"], P["stick_turn_time"])
AD = P["mouse_antideadzone"]


class Sampler(threading.Thread):
    """Reads the pad about 1000 times a second: (time, right stick X, buttons)."""

    def __init__(self, idx):
        super().__init__(daemon=True)
        self.idx, self.samples, self.running = idx, [], True

    def run(self):
        while self.running:
            s = xinput(self.idx)
            if s:
                self.samples.append((time.perf_counter(), s.rx / 32767, s.buttons))
            time.sleep(0.001)

    def turned(self, t0, t1, curve=1.0):
        """Camera turn (deg) of a game whose stick dead zone is AD, the one kb2pad jumps over, and whose response is
        stick ** curve past it (1 = linear)."""
        pts = [s for s in self.samples if t0 <= s[0] <= t1]
        total = 0.0
        for (ta, x, _), (tb, _, _) in zip(pts, pts[1:]):
            total += math.copysign(max(0.0, (abs(x) - AD) / (1 - AD)) ** curve, x) * RATE * (tb - ta)
        return total

    def presses(self, t0, t1, bit):
        pts = [s[2] & bit for s in self.samples if t0 <= s[0] <= t1]
        return sum(1 for a, b in zip(pts, pts[1:]) if b and not a)


def start_kb2pad(target, game, **profile):
    home = Path(tempfile.mkdtemp(prefix="kb2pad_e2e_"))
    prof = home / "AppData" / "Roaming" / "kb2pad" / "profile.json"
    prof.parent.mkdir(parents=True)
    prof.write_text(json.dumps(dict(P, **profile)), encoding="utf-8")
    before = connected()
    cmd = [target] if target else [sys.executable, str(ROOT / "run.pyw")]
    proc = subprocess.Popen(cmd, env=dict(os.environ, USERPROFILE=str(home)))
    for _ in range(200):  # the one-file .exe unpacks itself first
        if u.FindWindowW(None, TITLE):
            break
        time.sleep(0.1)
    else:
        kill_tree(proc)
        raise RuntimeError("kb2pad window not found")
    time.sleep(1.0)
    click(game)
    if u.GetForegroundWindow() != game.hwnd:
        kill_tree(proc)
        raise RuntimeError("test window not in front: no key sent")
    press("Ins")  # goes to the test window: the pad turns on and binds to it
    for _ in range(50):
        new = connected() - before
        if new:
            sampler = Sampler(new.pop())
            sampler.start()
            return proc, sampler
        time.sleep(0.1)
    proc.kill()
    raise RuntimeError("virtual pad did not appear")


def kill_tree(proc):
    """The one-file .exe runs the app in a child process: kill both, or the child keeps its hooks and pad."""
    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    proc.wait(5)


def stop_kb2pad(proc, sampler):
    sampler.running = False
    kill_tree(proc)
    time.sleep(0.5)


def slow_move(counts=2000, step=20):  # 2000 counts/s = 76 deg/s with the defaults, 0.42 of the stick
    for _ in range(counts // step):
        send(mouse(MOVE, step, 0))
        time.sleep(0.01)


def flick(counts=3000, parts=5):  # in 50 ms: far faster than the stick turns
    for _ in range(parts):
        send(mouse(MOVE, counts // parts, 0))
        time.sleep(0.01)


def measure(sampler, raw, action, settle, curve=1.0):
    """(turn measured on the pad, turn the mouse asked for, injected counts, counts from a real mouse meanwhile)."""
    t0 = time.perf_counter()
    action()
    time.sleep(settle)
    t1 = time.perf_counter()
    inj, phys, _ = raw.between(t0, t1 - 0.15)  # a move in the last instant is not paid out yet
    return sampler.turned(t0, t1, curve), (inj + phys) * DPC, inj, phys


def wheel(game, sampler, up=3, down=2):
    u.SetCursorPos(*game.center)  # the wheel goes to the window under the cursor: the test window only
    time.sleep(0.2)
    game.clear()
    t0 = time.perf_counter()
    for n, data in ((up, 120), (down, -120)):
        for _ in range(n):
            send(mouse(WHEEL, data=data))
            time.sleep(0.03)
        time.sleep(0.6)
    t1 = time.perf_counter()
    return sampler.presses(t0, t1, XB_RB), sampler.presses(t0, t1, XB_LB), game.keys()


def close(a, b, tol):
    return abs(a - b) <= tol * abs(b)


def main(target, stress=False):
    print(f"target: {target or 'source (run.pyw)'} | {DPC:.4f} deg/count, stick {RATE:.0f} deg/s, dead zone {AD}"
          + (" | under full CPU load" if stress else ""))
    prev_fg, prev_pos = u.GetForegroundWindow(), cursor()
    load = burners(400) if stress else []
    if stress:  # the sampler reads the pad like a game: keep it above the busy processes too
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x80)
    game = Win("jeu", 700, 300)
    raw = RawMouse()
    try:
        # A. calculation on, nothing blocked: the stick turns the camera exactly as far as the mouse moved
        proc, s = start_kb2pad(target, game, mouse_convert=True, block_mode="off")
        try:
            u.SetCursorPos(*game.center)
            got, want, inj, phys = measure(s, raw, slow_move, 0.6)
            check("A raw input gets every injected count", inj == 2000, f"{inj}")
            check("A slow move: same turn as the mouse", close(got, want, 0.05),
                  f"{got:.1f} deg for {want:.1f}, real mouse {phys:+d} counts")
            got, want, inj, phys = measure(s, raw, flick, 1.5)
            check("A fast flick: stick catches up, same turn", close(got, want, 0.05),
                  f"{got:.1f} deg for {want:.1f}, real mouse {phys:+d} counts")
            rb, lb, seen = wheel(game, s)
            check("A wheel: 3 notches up = 3 RB presses, 2 down = 2 LB", (rb, lb) == (3, 2), f"RB {rb}, LB {lb}")
            check("A wheel reaches the window when blocking is off", {"wheel_up", "wheel_down"} <= set(seen),
                  f"window got {seen}")  # tk merges quick notches
        finally:
            stop_kb2pad(proc, s)

        # B. calculation off: slow moves unchanged, the surplus of a fast flick is dropped
        proc, s = start_kb2pad(target, game, mouse_convert=False, block_mode="off")
        try:
            u.SetCursorPos(*game.center)
            got, want, inj, phys = measure(s, raw, slow_move, 0.6)
            check("B slow move: same turn, calculation off", close(got, want, 0.05),
                  f"{got:.1f} deg for {want:.1f}, real mouse {phys:+d} counts")
            got, want, inj, phys = measure(s, raw, flick, 1.5)
            cap = RATE * (0.05 + MOUSE_PAYOUT) * 1.5 + max(0, phys) * DPC  # 50 ms at full during the flick + payout
            check("B fast flick: surplus dropped", got < cap,
                  f"{got:.1f} deg of {want:.1f}, at most {cap:.1f}, injected {inj}, real mouse {phys:+d} counts")
            check("B fast flick: still turns the right way", got > 5.0, f"{got:.1f} deg")
        finally:
            stop_kb2pad(proc, s)

        # D. the game slows small stick moves (exponent 2): kb2pad compensates, the turn still matches the mouse
        proc, s = start_kb2pad(target, game, block_mode="off", game_curve="expo", game_curve_exp=2.0)
        try:
            u.SetCursorPos(*game.center)
            got, want, inj, phys = measure(s, raw, slow_move, 0.6, curve=2.0)
            check("D exponential game: slow move, same turn", close(got, want, 0.05),
                  f"{got:.1f} deg for {want:.1f}, real mouse {phys:+d} counts")
            got, want, inj, phys = measure(s, raw, flick, 1.5, curve=2.0)
            check("D exponential game: fast flick, same turn", close(got, want, 0.05),
                  f"{got:.1f} deg for {want:.1f}, real mouse {phys:+d} counts")
        finally:
            stop_kb2pad(proc, s)

        # E. acceleration x2 at every speed (start = limit = 2): the camera turns twice as far
        proc, s = start_kb2pad(target, game, block_mode="off", accel_x_start=2.0, accel_x_limit=2.0)
        try:
            u.SetCursorPos(*game.center)
            got, want, inj, phys = measure(s, raw, slow_move, 0.8)
            check("E acceleration x2: twice the turn", close(got, 2 * want, 0.05),
                  f"{got:.1f} deg for 2 x {want:.1f}, real mouse {phys:+d} counts")
        finally:
            stop_kb2pad(proc, s)

        # C. exclusive mode (default): the wheel still drives the pad but reaches no window, nor do clicks
        proc, s = start_kb2pad(target, game, mouse_convert=True, block_mode="all")
        try:
            rb, lb, seen = wheel(game, s)
            check("C wheel drives the pad in the exclusive mode", (rb, lb) == (3, 2), f"RB {rb}, LB {lb}")
            check("C wheel hidden from the game window", not any(k.startswith("wheel") for k in seen), f"{seen}")
            game.clear()
            send(mouse(LEFT_DOWN), mouse(LEFT_UP))
            time.sleep(0.3)
            check("C click hidden from the game window", "click1" not in game.keys(), f"{game.keys()}")
            if u.GetForegroundWindow() == game.hwnd:  # Esc only ever goes to the test window
                send(key("Esc", True))
                time.sleep(1.8)
                send(key("Esc", False))
                time.sleep(0.3)
                got, _, _, _ = measure(s, raw, flick, 0.8)
                rb, lb, seen = wheel(game, s)
                check("C after Esc held 1.8 s: pad off, mouse and wheel do nothing", abs(got) < 0.5 and rb == lb == 0,
                      f"{got:.1f} deg, RB {rb}, LB {lb}")
                check("C after the emergency stop the wheel reaches the window again", "wheel_up" in seen, f"{seen}")
            else:
                check("C test window still in front for the emergency stop", False)
        finally:
            stop_kb2pad(proc, s)
    finally:
        for p in load:
            p.kill()
        game.proc.kill()
        u.SetCursorPos(*prev_pos)
        if prev_fg:
            u.SetForegroundWindow(prev_fg)
    return summary()


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--stress"]
    sys.exit(main(args[0] if args else None, "--stress" in sys.argv))
