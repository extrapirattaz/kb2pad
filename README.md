# kb2pad · keyboard to gamepad

kb2pad turns a keyboard and a mouse into a virtual **Xbox 360** or **PS4 (DualShock 4)** controller on Windows. Windows, Steam and games see a real controller plugged in. It is meant for games that play better, or only, with a controller.

[Version française](README.fr.md)

## Status

Version **0.4.0**, prototype. Tested on Windows 11 with a Keychron Q3 HE and the ViGEmBus 1.22.0 driver: unit tests, and end-to-end checks with real Windows input on the built executable, the virtual controller read back through XInput, also under full CPU load. Not yet tested in a real game.

## Features

- **Exclusive mode** (default): while the controller is on, no key, click, wheel notch or cursor move reaches any program, Alt+Tab included. Only the controller exists for the game, so keyboard and controller input can never fight. One key you choose turns it off again.
- **Hall-effect keyboard** (Keychron HE): the real travel of each key is read, from 0 to 1. W fully down and A half down give a measured diagonal.
- **Regular mechanical keyboard**: each key is 0 or 1 (all or nothing).
- **Mouse as the camera** (right stick by default). Right click = LT (aim), left click = RT (shoot), wheel click = R3, wheel up/down = RB/LB.
- **Mouse turned into a real camera movement**: kb2pad works out the angle a mouse move asks for, then holds the stick for exactly the time the game needs to turn that far (see How it works).
- **Game stick curve**: linear (or "auto", for games where you can set the curve to linear) or exponential, with its exponent. kb2pad compensates an exponential game so the mouse keeps its precision.
- **Mouse acceleration, horizontal and vertical apart**: a start value for slow, small moves, a limit for fast ones, and the speed at which the limit is reached, each on a slider, with a live graph.
- **Mouse wheel**: each notch is one press of its button (50 ms pressed, 50 ms released), so the game counts every notch.
- **Two-way binding**: click a key, then pick its controller function; or pick a function, then press or click its key. ISO and ANSI layouts (detected automatically on Keychron boards).
- **Live test view** and a **3D test field**: a small scene that turns exactly like a game set up with your values, to check the settings without a game.
- **Stability**: the app runs above normal programs (high priority, time-critical input thread), so it keeps up when the CPU is at 100 %. If Windows ever drops its input hooks, a watchdog puts them back within about a second. Errors go to a log file instead of crashing the app.
- **Ways out, always on**: the on/off key, Esc held for 1.5 s, Ctrl+Alt+Del, and the controller turns itself off when the game it is bound to closes or crashes.

## How it works

1. **Capture.** Windows low-level keyboard and mouse hooks see every key, click, wheel notch and cursor move before any program. While the controller is on, kb2pad answers "handled" for them, so they never reach the game or anything else. Raw mouse input gives the exact mouse motion, in counts.
2. **Analog keys.** On a Keychron Hall-effect board, kb2pad asks the keyboard for the travel of each mapped key (read-only commands), in its own thread. Other keyboards are all or nothing.
3. **Mouse to stick.** A mouse move is an angle; a stick is a turn rate. With your mouse DPI and the centimetres you want for a full turn, a move of *n* counts asks for an angle of `n × 360 × 2.54 / (DPI × cm per turn)` degrees. With the game's time for a full turn, stick fully over, the stick turns at `360 / seconds per turn` degrees per second. kb2pad pays the angle owed out over about 30 ms; a flick faster than the stick keeps it fully over until the camera has caught up (1 s at most). The game's own dead zone is jumped over, and an exponential curve of exponent *k* is undone by sending `speed ^ (1/k)`.
4. **Acceleration.** Before that, each tick's mouse counts are multiplied by a factor that depends on the mouse speed: the gain goes from the start value to the limit, reached at the speed you set, the way Raw Accel's gain mode does. So a faster mouse always turns the camera faster, even when the limit is below the start.
5. **Output.** About 220 times a second the controller state goes to the ViGEmBus driver, which presents it to Windows as a real Xbox 360 or DualShock 4 controller.

## Install and use

### Portable executable

1. Install the **ViGEmBus** driver, which creates the virtual controller. The app's "Installer le pilote ViGEmBus…" button downloads the official 1.22.0 release (Nefarius), checks its SHA-256, then starts the installer. Windows asks for administrator rights.
2. Download `kb2pad.exe` from the [latest release](https://github.com/extrapirattaz/kb2pad/releases/latest) and run it from any folder. No installation, no Python needed.
3. Check the download against the SHA-256 published with the release:

```powershell
Get-FileHash .\kb2pad.exe -Algorithm SHA256
```

The interface is in French; hover a setting to see what it does. The profile is saved in `%APPDATA%\kb2pad\profile.json`, the log in `%APPDATA%\kb2pad\kb2pad.log`.

### In a game

1. Start the game, then press **Ins** (the on/off key): the controller turns on and binds to the game window. The "Activer la manette" button does the same and binds to the next window brought to the front.
2. In the default exclusive mode, everything goes to the controller and nothing else. Press **Ins** again to get your keyboard and mouse back.
3. The on/off key is set in the Manette tab ("Changer…"): any key, or a side mouse button (Mouse 4 / Mouse 5), with three gestures: one press, two quick presses, or hold for 0.8 s. Pick a key the game does not use.
4. Manette tab, "Manette active, bloquer": **tout** (exclusive), **fenêtre liée** (only the mapped keys, only in the bound window; Alt and Win free everything) or **rien**.
5. Souris tab: enter the DPI of your mouse (set in its own software) and the centimetres for a full turn.
6. Jeu tab: time a full turn in the game with the stick fully over and enter it; set the game's dead zone and its curve. If the game lets you choose its stick response, choose linear there and keep "Linéaire / auto" here.
7. Accélération tab: start, limit and "limite atteinte à" for each axis. 1.00 everywhere means no acceleration.
8. Jeu tab, "Terrain d'essai 3D…": with the default settings, 30 cm of mouse must turn the view exactly once.

**Emergency stop, always on, cannot be disabled**: hold **Esc for 1.5 s**. Ctrl+Alt+Del also turns the controller off: no program can block it. Esc is reserved for this and cannot be the on/off key.

### From source

Windows 10 or 11, Python 3.12 or newer.

```powershell
python -m venv .venv
```

```powershell
$env:VGAMEPAD_SKIP_VIGEMBUS_INSTALL = "true"; .venv\Scripts\python -m pip install -r requirements.txt
```

The variable stops `vgamepad` from running its own, older driver installer during `pip install`.

```powershell
.venv\Scripts\pythonw run.pyw
```

## Known limits

- **Exclusive mode**: Alt+Tab, the Windows key and clicks do nothing while the controller is on. Turn it off first (on/off key), or use the "fenêtre liée" mode.
- **Games that read the mouse raw**: Windows always delivers raw mouse motion to games (measured on 2026-12-06), even in the exclusive mode. A shooter that reads the mouse directly sees it on top of the stick. Turn the mouse off in the game options, or set "La souris pilote le stick" to "aucun". The keyboard does not have this problem: a blocked key is invisible to every game.
- **DPI**: kb2pad does not change the mouse's hardware DPI (only the maker's software can). Enter it in the Souris tab.
- **Mouse conversion**: it assumes the game turns the camera at a speed set by the stick, with the curve chosen in the Jeu tab. Time a full turn in the game and enter it.
- **Analog reading**: only the keys mapped to a stick or a trigger are read analog, at about 1.2 ms per key (about 76 Hz for 10 keys, measured on a Q3 HE). The controller loop does not wait for it: the mouse, wheel and buttons stay at about 220 Hz.
- **Supported Hall-effect keyboards**: Keychron HE boards with the analog firmware (command `0xA9`). Other keyboards work all or nothing.
- **ViGEmBus** is no longer maintained since 2023, but remains the reference driver (DS4Windows, Steam).
- The executable is not signed: Windows SmartScreen may warn on first launch.

## Tests

```powershell
.venv\Scripts\python -m pip install pytest; .venv\Scripts\python -m pytest -q tests
```

End-to-end checks with real input (they move the cursor and send keys to their own test windows; leave the PC alone while they run). Add `--stress` to run them with every CPU core busy:

```powershell
.venv\Scripts\python tests\e2e\e2e_block.py
```

```powershell
.venv\Scripts\python tests\e2e\e2e_mouse_wheel.py dist\kb2pad.exe
```

Results for 0.4.0: 32 unit tests; protections 33/33 (34/34 under load, controller loop at 225 Hz); mouse and wheel on the executable 16/16, also under load.

## Build the executable

```powershell
.venv\Scripts\python -m pip install pyinstaller==6.22.3
```

```powershell
.venv\Scripts\pyinstaller --noconfirm --clean --onefile --windowed --name kb2pad --collect-binaries vgamepad --distpath dist --workpath build --specpath build run.pyw
```

## Structure

| File | Role |
|---|---|
| `kb2pad/hidraw.py` | Raw Windows HID access (ctypes, no dependency) |
| `kb2pad/keychron.py` | Key travel of Keychron HE boards (read only) |
| `kb2pad/hook.py` | Global keyboard and mouse capture, blocking, raw motion, wheel, hook watchdog |
| `kb2pad/mapping.py` | Controller state, mouse to stick, curve, acceleration, wheel presses, profile |
| `kb2pad/engine.py` | Loops: input, analog reading, controller output; blocking modes |
| `kb2pad/vpad.py` | Xbox 360 / DS4 controller through ViGEmBus |
| `kb2pad/driver.py` | Driver detection and verified installation |
| `kb2pad/app.py` | Interface (tkinter) |
| `kb2pad/arena.py` | 3D test field |

## License and credits

MIT License, copyright (c) 2026 extrapirattaz (see [LICENSE](LICENSE)).

kb2pad stands on open-source work: [vgamepad](https://github.com/yannbouteiller/vgamepad) (MIT) and [ViGEmClient](https://github.com/nefarius/ViGEmClient) (MIT) for the virtual controller, the [ViGEmBus](https://github.com/nefarius/ViGEmBus) driver (BSD-3-Clause), Python and Tcl/Tk, [PyInstaller](https://pyinstaller.org) for the executable. The acceleration curve follows the gain model of [Raw Accel](https://github.com/RawAccelOfficial/rawaccel) (MIT). The Keychron read commands are documented by [lodestone](https://github.com/qt715/lodestone) and [keystick](https://github.com/comus3/keystick), from Keychron's QMK firmware; kb2pad has its own implementation. Details and license texts: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
