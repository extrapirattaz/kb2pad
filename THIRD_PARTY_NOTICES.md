# Third-party notices

kb2pad itself is under the MIT License (see [LICENSE](LICENSE)). It relies on the open-source projects below.

## Bundled in `kb2pad.exe`

| Component | License | Role |
|---|---|---|
| [vgamepad](https://github.com/yannbouteiller/vgamepad) 0.2.0, by Yann Bouteiller | MIT | Python access to the virtual controllers |
| [ViGEmClient](https://github.com/nefarius/ViGEmClient), by Benjamin Höglinger-Stelzer (Nefarius), shipped inside vgamepad | MIT | Client library of the ViGEmBus driver |
| [Python](https://www.python.org) | [PSF License](https://docs.python.org/3/license.html) | Runtime |
| [Tcl/Tk](https://www.tcl.tk) | [BSD-style license](https://www.tcl.tk/software/tcltk/license.html) | Interface toolkit (tkinter) |
| [PyInstaller](https://pyinstaller.org) bootloader | [GPL-2.0 with the bootloader exception](https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt) | Starts the one-file executable. The exception allows distributing the executable under any license. |

## Used but not bundled

| Component | License | How kb2pad uses it |
|---|---|---|
| [ViGEmBus](https://github.com/nefarius/ViGEmBus) 1.22.0, by Nefarius | BSD-3-Clause | The driver that creates the virtual controller. The app downloads the official installer from its GitHub release and checks its SHA-256 before running it. |
| [Raw Accel](https://github.com/RawAccelOfficial/rawaccel) | MIT | Model of the mouse acceleration curve (gain mode, linear with an input cap). The idea only: no code is copied. |
| [lodestone](https://github.com/qt715/lodestone), [keystick](https://github.com/comus3/keystick), [Keychron QMK firmware](https://github.com/Keychron/qmk_firmware) | GPL-3.0 / GPL-3.0 / GPL-2.0 or later | Documentation of the read commands of Keychron Hall-effect boards. kb2pad has its own implementation of these commands; no code is copied. |
| [IBM Plex Sans](https://github.com/IBM/plex) | SIL Open Font License 1.1 | Interface font, used when it is installed on the PC (not shipped). |

## License texts

### vgamepad

```
MIT License

Copyright (c) 2021 Yann Bouteiller

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### ViGEmClient

```
MIT License

Copyright (c) 2018 Benjamin Höglinger-Stelzer

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

The Python, Tcl/Tk and PyInstaller license texts are at the links above.
