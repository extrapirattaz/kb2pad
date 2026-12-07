"""Key names, HID usages, Windows scan codes and the drawn layouts (TKL, ANSI and ISO).

A key is named by its position on an US/ISO QWERTY board ("W", "Semi", "NUBS"...).
The label drawn on screen comes from the active Windows layout, so AZERTY/QWERTZ users see their own letters.
"""
import ctypes

# name: (HID usage, scan code, extended)
_K = {
    "Esc": (0x29, 0x01, 0), "Grave": (0x35, 0x29, 0), "Minus": (0x2D, 0x0C, 0), "Equal": (0x2E, 0x0D, 0),
    "Bksp": (0x2A, 0x0E, 0), "Tab": (0x2B, 0x0F, 0), "LBrkt": (0x2F, 0x1A, 0), "RBrkt": (0x30, 0x1B, 0),
    "Bslash": (0x31, 0x2B, 0), "Caps": (0x39, 0x3A, 0), "Semi": (0x33, 0x27, 0), "Quote": (0x34, 0x28, 0),
    "Enter": (0x28, 0x1C, 0), "LShift": (0xE1, 0x2A, 0), "NUBS": (0x64, 0x56, 0), "Comma": (0x36, 0x33, 0),
    "Dot": (0x37, 0x34, 0), "Slash": (0x38, 0x35, 0), "RShift": (0xE5, 0x36, 0), "LCtrl": (0xE0, 0x1D, 0),
    "LWin": (0xE3, 0x5B, 1), "LAlt": (0xE2, 0x38, 0), "Space": (0x2C, 0x39, 0), "RAlt": (0xE6, 0x38, 1),
    "RWin": (0xE7, 0x5C, 1), "Menu": (0x65, 0x5D, 1), "RCtrl": (0xE4, 0x1D, 1), "PrtSc": (0x46, 0x37, 1),
    "ScrLk": (0x47, 0x46, 0), "Pause": (0x48, 0x45, 0), "Ins": (0x49, 0x52, 1), "Home": (0x4A, 0x47, 1),
    "PgUp": (0x4B, 0x49, 1), "Del": (0x4C, 0x53, 1), "End": (0x4D, 0x4F, 1), "PgDn": (0x4E, 0x51, 1),
    "Right": (0x4F, 0x4D, 1), "Left": (0x50, 0x4B, 1), "Down": (0x51, 0x50, 1), "Up": (0x52, 0x48, 1),
}
for _i, _c in enumerate("1234567890"):
    _K[_c] = (0x1E + _i, 0x02 + _i, 0)
for _c, _s in zip("QWERTYUIOP", range(0x10, 0x1A)):
    _K[_c] = (0x04 + ord(_c) - ord("A"), _s, 0)
for _c, _s in zip("ASDFGHJKL", range(0x1E, 0x27)):
    _K[_c] = (0x04 + ord(_c) - ord("A"), _s, 0)
for _c, _s in zip("ZXCVBNM", range(0x2C, 0x33)):
    _K[_c] = (0x04 + ord(_c) - ord("A"), _s, 0)
for _i in range(12):
    _K[f"F{_i + 1}"] = (0x3A + _i, (0x3B + _i) if _i < 10 else (0x57 + _i - 10), 0)

USAGE = {n: v[0] for n, v in _K.items()}
NAME_BY_USAGE = {v[0]: n for n, v in _K.items()}
NAME_BY_SCAN = {(v[1], v[2]): n for n, v in _K.items() if n != "Pause"}
VK_PAUSE = 0x13

SHORT = {"Esc": "Esc", "Grave": None, "Bksp": "⌫", "Tab": "Tab", "Caps": "Caps", "Enter": "Entrée",
         "LShift": "Maj", "RShift": "Maj", "LCtrl": "Ctrl", "RCtrl": "Ctrl", "LWin": "Win", "RWin": "Win",
         "LAlt": "Alt", "RAlt": "AltGr", "Space": "Espace", "Menu": "Menu", "PrtSc": "Impr", "ScrLk": "Arrêt",
         "Pause": "Pause", "Ins": "Inser", "Home": "Début", "PgUp": "PgPréc", "Del": "Suppr", "End": "Fin",
         "PgDn": "PgSuiv", "Right": "→", "Left": "←", "Down": "↓", "Up": "↑"}


def name_from_hook(vk, scan, extended):
    if vk == VK_PAUSE:
        return "Pause"
    return NAME_BY_SCAN.get((scan, 1 if extended else 0))


def label(name):
    """Label in the active Windows layout for character keys, short French names otherwise."""
    if name in MOUSE:
        return MOUSE[name]
    if name in SHORT and SHORT[name]:
        return SHORT[name]
    if name.startswith("F") and name[1:].isdigit():
        return name
    _, scan, ext = _K[name]
    buf = ctypes.create_unicode_buffer(32)
    n = ctypes.windll.user32.GetKeyNameTextW((scan << 16) | (ext << 24), buf, 32)
    return buf.value[:6] if n else name


_TOP = "Esc _1 F1 F2 F3 F4 _.5 F5 F6 F7 F8 _.5 F9 F10 F11 F12 _.25 PrtSc ScrLk Pause"
_NAV = {1: "_.25 Ins Home PgUp", 2: "_.25 Del End PgDn", 4: "_1.25 Up", 5: "_.25 Left Down Right"}
_ROWS = {
    "ansi": [
        "Grave 1 2 3 4 5 6 7 8 9 0 Minus Equal Bksp:2",
        "Tab:1.5 Q W E R T Y U I O P LBrkt RBrkt Bslash:1.5",
        "Caps:1.75 A S D F G H J K L Semi Quote Enter:2.25",
        "LShift:2.25 Z X C V B N M Comma Dot Slash RShift:2.75",
        "LCtrl:1.25 LWin:1.25 LAlt:1.25 Space:6.25 RAlt:1.25 RWin:1.25 Menu:1.25 RCtrl:1.25",
    ],
    "iso": [
        "Grave 1 2 3 4 5 6 7 8 9 0 Minus Equal Bksp:2",
        "Tab:1.5 Q W E R T Y U I O P LBrkt RBrkt Enter:1.5",
        "Caps:1.75 A S D F G H J K L Semi Quote Bslash Enter:1.25",
        "LShift:1.25 NUBS Z X C V B N M Comma Dot Slash RShift:2.75",
        "LCtrl:1.25 LWin:1.25 LAlt:1.25 Space:6.25 RAlt:1.25 RWin:1.25 Menu:1.25 RCtrl:1.25",
    ],
}


MOUSE = {"MouseL": "Clic G", "MouseR": "Clic D", "MouseM": "Clic mol.", "WheelUp": "Mol. ↑", "WheelDown": "Mol. ↓",
         "Mouse4": "Souris 4", "Mouse5": "Souris 5"}


def layout(kind):
    """List of (name, x, y, w) in key units; y is the row index (0 = F row, 6.5 = mouse buttons)."""
    out = [(n, 2.0 + i * 1.75, 6.5, 1.5) for i, n in enumerate(MOUSE)]
    for y, row in enumerate([_TOP] + [r + " " + _NAV.get(i + 1, "") for i, r in enumerate(_ROWS[kind])]):
        x = 0.0
        for tok in row.split():
            name, _, w = tok.partition(":")
            if name.startswith("_"):
                x += float(name[1:])
                continue
            w = float(w or 1)
            out.append((name, x, y + (0.25 if y else 0), w))
            x += w
    return out
