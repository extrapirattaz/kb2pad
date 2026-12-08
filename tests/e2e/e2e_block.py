"""End-to-end check of kb2pad's protections with real Windows input (SendInput -> low-level hooks -> engine).
Two test windows in their own processes stand for a game and another app (win.py); keys never reach the user's
apps. Run with the project venv (needs vgamepad + ViGEmBus): python tests/e2e/e2e_block.py [--stress]
--stress: the whole run under full CPU load (one busy process per logical CPU)."""
import sys
import time

from winput import (LEFT_DOWN, LEFT_UP, WHEEL, Win, burners, check, click, cursor, key, mouse, pid_of, press, send,
                    summary, u)

from kb2pad.engine import OWN_PID, Engine, bindable
from kb2pad.hook import user32
from kb2pad.mapping import load_profile

STRESS = "--stress" in sys.argv


def alt_tab():
    send(key("LAlt", True))
    time.sleep(0.05)
    press("Tab")
    time.sleep(0.15)
    send(key("LAlt", False))
    time.sleep(0.5)


def moved(win):
    u.SetCursorPos(*win.center)
    time.sleep(0.05)
    before = cursor()
    send(mouse(0x1, 6, 0))
    time.sleep(0.08)
    return cursor() != before


def tap_in(win, name, e):
    win.clear()
    send(key(name, True))
    time.sleep(0.08)
    held, btn = name in e.hook.down, set(e.state.buttons)
    send(key(name, False))
    time.sleep(0.2)
    return win.keys(), held, btn


def front(win):
    """Brings a test window to the front without a click (clicks are blocked in the exclusive mode)."""
    u.SetForegroundWindow(win.hwnd)
    time.sleep(0.3)
    return u.GetForegroundWindow() == win.hwnd


prev_fg, prev_pos = u.GetForegroundWindow(), cursor()
load = burners(240) if STRESS else []
e = Engine(load_profile("none.json"))  # defaults (on/off key Ins); the real profile is neither read nor written
e.profile["block_mode"] = "bound"      # B to F: the bound-window mode; G onwards: the exclusive mode (default)
wins = []
try:
    e.start()
    other, game = Win("autre", 300, 300), Win("jeu", 700, 300)
    wins = [other, game]
    check("own process never bound", not bindable(u.GetForegroundWindow(), OWN_PID)[0])
    click(other)
    click(game)
    check("game window in front", u.GetForegroundWindow() == game.hwnd)

    # Ins in the game: pad on, bound to the game
    press("Ins")
    time.sleep(0.3)
    check("Ins turns the pad on and binds it to the game", e.active and e.bound_pid == pid_of(game.hwnd))

    # B. bound game in front: mapped keys, clicks and cursor blocked
    got, held, _ = tap_in(game, "W", e)
    check("B W hidden from the game but seen by the pad", "w" not in got and held)
    got, _, btn = tap_in(game, "Space", e)
    check("B Space -> button A, hidden from the game", "space" not in got and "A" in btn)
    check("B cursor blocked in the game", not moved(game))

    # C. Alt held: nothing blocked
    game.clear()
    send(key("LAlt", True))
    time.sleep(0.05)
    press("W")
    time.sleep(0.1)
    alt_moved = moved(game)
    send(key("LAlt", False))
    time.sleep(0.2)
    check("C Alt+W reaches the game", "w" in game.keys())
    check("C cursor moves while Alt is held", alt_moved)

    # F. Alt+Tab to another window: everything free there, pad still on
    alt_tab()
    check("F Alt+Tab reaches the other window", u.GetForegroundWindow() == other.hwnd)
    got, held, _ = tap_in(other, "W", e)
    check("F W reaches the other window", "w" in got and held and e.active and not e.in_bound)
    check("F cursor moves over the other window", moved(other))
    alt_tab()
    check("F Alt+Tab back to the game", u.GetForegroundWindow() == game.hwnd)
    got, _, _ = tap_in(game, "W", e)
    check("F back in the game: W blocked again", "w" not in got)

    # D. emergency: Esc held 1.5 s turns the pad off, everything is free again
    send(key("Esc", True))
    time.sleep(1.0)
    check("D still on after 1.0 s of Esc", e.active)
    time.sleep(0.8)
    check("D pad off after 1.8 s of Esc", not e.active and e.notice and "urgence" in e.notice)
    send(key("Esc", False))
    time.sleep(0.2)
    got, _, _ = tap_in(game, "W", e)
    check("D W reaches the game again", "w" in got)
    check("D cursor free again", moved(game))

    # E. on/off key: double tap, then hold
    e.toggle.mode = "double"
    press("Ins")
    time.sleep(0.15)
    check("E one tap does nothing", not e.active)
    press("Ins")
    time.sleep(0.3)
    check("E double tap turns the pad on (bound to the game)", e.active and e.bound_pid == pid_of(game.hwnd))
    time.sleep(0.6)
    e.toggle.mode = "hold"
    send(key("Ins", True))
    time.sleep(0.5)
    check("E hold: still on at 0.5 s", e.active)
    time.sleep(0.5)
    check("E hold: off at 1.0 s", not e.active)
    send(key("Ins", False))
    time.sleep(0.1)

    # G. exclusive mode: while on, no key, click, wheel notch or cursor move reaches any window
    e.profile["block_mode"], e.toggle.mode = "all", "press"
    press("Ins")
    time.sleep(0.3)
    check("G Ins turns the pad on (exclusive mode)", e.active)
    got, held, _ = tap_in(game, "Z", e)
    check("G unmapped Z hidden from the game, still seen by kb2pad", "z" not in got and held)
    check("G cursor frozen", not moved(game))
    game.clear()
    u.SetCursorPos(*game.center)  # SetCursorPos is not input: it is never blocked
    send(mouse(LEFT_DOWN), mouse(LEFT_UP), mouse(WHEEL, data=120))
    time.sleep(0.3)
    check("G click and wheel hidden from the game", not game.keys(), f"{game.keys()}")
    alt_tab()
    check("G Alt+Tab blocked: the game stays in front", u.GetForegroundWindow() == game.hwnd)
    if front(other):
        got, held, _ = tap_in(other, "W", e)
        check("G another window in front: still blocked", "w" not in got and held and e.active)
    else:
        check("G test could bring the other window to the front", False)
    if front(game):
        game.clear()
        press("Ins")
        time.sleep(0.3)
        check("G Ins turns the pad off and never reaches the game", not e.active and "insert" not in game.keys(),
              f"{game.keys()}")
        got, _, _ = tap_in(game, "Z", e)
        check("G pad off: Z reaches the game again", "z" in got)

    # I. watchdog: Windows silently drops a hook that answers too late; kb2pad sees raw input no hook saw and
    #    reinstalls them. Simulated by removing the hooks; keys only ever go to the test window in front.
    press("Ins")
    time.sleep(0.3)
    if e.active and u.GetForegroundWindow() == game.hwnd:
        for h in e.hook._hooks:
            user32.UnhookWindowsHookEx(h)
        got, _, _ = tap_in(game, "Z", e)
        check("I hooks removed: Z leaks to the game (the failure the watchdog must catch)", "z" in got)
        t0 = time.perf_counter()
        while not e.hook.rehooks and time.perf_counter() - t0 < 4.0:
            tap_in(game, "Z", e)
        check("I watchdog reinstalls the hooks", e.hook.rehooks >= 1, f"after {time.perf_counter() - t0:.1f} s")
        time.sleep(0.2)
        got, held, _ = tap_in(game, "Z", e)
        check("I after the reinstall: Z blocked again", "z" not in got and held)
    else:
        check("I pad on in the game for the watchdog check", False)

    # H. the bound game closes (or crashes): the pad turns itself off, nothing stays blocked
    if e.active and e.bound_pid == pid_of(game.hwnd):
        game.proc.kill()
        time.sleep(0.5)
        check("H game closed: pad off by itself", not e.active and e.notice and "fermé" in e.notice, f"{e.notice}")
    else:
        check("H pad bound to the game before closing it", False)

    if STRESS:
        check("S pad loop rate under full CPU load", e.hz >= 150, f"{e.hz:.0f} Hz, {len(load)} busy processes")
finally:
    for p in load:
        p.kill()
    e.set_active(False)
    e.stop()
    for w in wins:
        w.proc.kill()
    u.SetCursorPos(*prev_pos)
    if prev_fg:
        u.SetForegroundWindow(prev_fg)
sys.exit(summary())
