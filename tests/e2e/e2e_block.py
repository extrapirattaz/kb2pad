"""End-to-end check of kb2pad's protections with real Windows input (SendInput -> low-level hooks -> engine).
Two test windows in their own processes stand for a game and another app (win.py); keys never reach the user's
apps. Run with the project venv (needs vgamepad + ViGEmBus): python tests/e2e/e2e_block.py"""
import sys
import time

from winput import Win, check, click, cursor, key, mouse, pid_of, press, send, summary, u

from kb2pad.engine import OWN_PID, Engine, bindable
from kb2pad.mapping import load_profile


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


prev_fg, prev_pos = u.GetForegroundWindow(), cursor()
e = Engine(load_profile("none.json"))  # defaults (on/off key Ins); the real profile is neither read nor written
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
finally:
    e.set_active(False)
    e.stop()
    for w in wins:
        w.proc.kill()
    u.SetCursorPos(*prev_pos)
    if prev_fg:
        u.SetForegroundWindow(prev_fg)
sys.exit(summary())
