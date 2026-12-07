# kb2pad · keyboard to gamepad

kb2pad turns a keyboard and a mouse into a virtual **Xbox 360** or **PS4 (DualShock 4)** controller on Windows. Windows, Steam and games see a real controller plugged in. It is meant for games that play better, or only, with a controller.

[Version française](README.fr.md)

## Status

Version **0.3.0**, prototype. Tested on Windows 11 with a Keychron Q3 HE and the ViGEmBus 1.22.0 driver: unit tests and end-to-end checks with real Windows input, the virtual controller read back through XInput. Not yet tested in a real game.

## Features

- **Hall-effect keyboard** (Keychron HE): the real travel of each key is read, from 0 to 1. W fully down and A half down give a measured diagonal.
- **Regular mechanical keyboard**: each key is 0 or 1 (all or nothing).
- **Mouse as the camera** (right stick by default). Right click = LT (aim), left click = RT (shoot), wheel click = R3, wheel up/down = RB/LB.
- **Mouse turned into a real camera movement**: a mouse move is an angle, a stick is a turn rate. kb2pad works out the angle from the mouse DPI and the centimetres for a full turn, then holds the stick for exactly the time the game needs to turn that far. A flick faster than the stick keeps it fully over until the camera has caught up (1 s at most). This calculation can be switched off: the stick then follows the mouse speed and a fast flick loses its surplus, like a plain mouse-to-stick mapping.
- **Mouse wheel**: each notch is one press of its button (50 ms pressed, 50 ms released), so the game counts every notch. Five notches wait at most.
- **Two-way binding**: click a key, then pick its controller function; or pick a function, then press or click its key. ISO and ANSI layouts (detected automatically on Keychron boards).
- **Live test view**: keys light up with their travel, sticks and triggers move live, even while the controller is off.
- **Safe by design**: keys, clicks and the cursor are blocked only in the window the controller is bound to. Alt and Win are never blocked, so Alt+Tab always works. Emergency stop: hold Esc for 1.5 s, or press Ctrl+Alt+Del.

## Install and use

### Portable executable

1. Install the **ViGEmBus** driver, which creates the virtual controller. The app's "Installer le pilote ViGEmBus…" button downloads the official 1.22.0 release (Nefarius), checks its SHA-256, then starts the installer. Windows asks for administrator rights.
2. Run `kb2pad.exe` from any folder. No installation, no Python needed.
3. Check the download against the SHA-256 published with the release:

```powershell
Get-FileHash .\kb2pad.exe -Algorithm SHA256
```

The interface is in French. The profile is saved in `%APPDATA%\kb2pad\profile.json`.

### In a game

1. In the game, press **Ins**: the controller turns on and **binds to the game window**. The "Activer la manette" button does the same and binds to the next window brought to the front. The bound window is shown in the status bar.
2. In the bound window, the mapped keys, clicks, wheel and cursor moves no longer reach the game. **Everywhere else, nothing is blocked**: just switch windows.
3. The on/off key is set in the Manette tab ("Changer…"), with three gestures: one press, two quick presses, or hold for 0.8 s.
4. Souris tab: enter the DPI of your mouse (set in its own software) and the centimetres for a full turn, then time a full turn in the game with the stick fully over and enter it in "Stick : secondes pour un tour".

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

- **Games that read the mouse raw**: Windows always delivers raw mouse motion to games (measured on 2026-12-06). A shooter that reads the mouse directly sees it on top of the stick. Turn the mouse off in the game options, or set "La souris pilote le stick" to "aucun". The keyboard does not have this problem: a blocked key is invisible to every game.
- **DPI**: kb2pad does not change the mouse's hardware DPI (only the maker's software can). Enter it in the Souris tab, then set the speed in centimetres per turn.
- **Mouse conversion**: it assumes the game turns the camera in proportion to the stick. Time a full turn in the game and enter it.
- **Bound window**: binding follows the program. If the game is closed and started again, press Ins twice to bind it again.
- **Analog reading**: only the keys mapped to a stick or a trigger are read analog, at about 1.2 ms per key (about 76 Hz for 10 keys, measured on a Q3 HE). The controller loop does not wait for it: the mouse, wheel and buttons stay at about 220 Hz. Buttons follow the actuation point set in the keyboard.
- **Supported Hall-effect keyboards**: Keychron HE boards with the analog firmware (command `0xA9`). Other keyboards work all or nothing.
- **ViGEmBus** is no longer maintained since 2023, but remains the reference driver (DS4Windows, Steam).
- The executable is not signed: Windows SmartScreen may warn on first launch.

## Tests

```powershell
.venv\Scripts\python -m pip install pytest; .venv\Scripts\python -m pytest -q tests
```

End-to-end checks with real input (they move the cursor and send keys to their own test windows; leave the PC alone while they run):

```powershell
.venv\Scripts\python tests\e2e\e2e_block.py
```

```powershell
.venv\Scripts\python tests\e2e\e2e_mouse_wheel.py dist\kb2pad.exe
```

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
| `kb2pad/hook.py` | Global keyboard and mouse capture, blocking, raw motion and wheel |
| `kb2pad/mapping.py` | Controller state, mouse to stick, wheel presses, profile |
| `kb2pad/engine.py` | Loops: input, analog reading, controller output |
| `kb2pad/vpad.py` | Xbox 360 / DS4 controller through ViGEmBus |
| `kb2pad/driver.py` | Driver detection and verified installation |
| `kb2pad/app.py` | Interface (tkinter) |

## License and credits

Copyright (c) 2026 extrapirattaz. All rights reserved (see [LICENSE](LICENSE)).

- Keychron protocol: commands documented by the [lodestone](https://github.com/qt715/lodestone) and [keystick](https://github.com/comus3/keystick) projects, from Keychron's QMK firmware. kb2pad only sends read commands to the keyboard.
- The executable bundles [vgamepad](https://github.com/yannbouteiller/vgamepad) (MIT) with the ViGEmClient library ([Nefarius](https://github.com/nefarius/ViGEmClient), MIT), Python (PSF License) and Tcl/Tk (BSD-style license). It is built with [PyInstaller](https://pyinstaller.org).
