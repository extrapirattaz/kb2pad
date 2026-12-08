"""kb2pad window: keyboard map, live test view, pad options (tkinter, theme A « Atelier thermique »)."""
import ctypes
import logging
import threading
import tkinter as tk
from tkinter import ttk

from . import __version__, driver, keys
from .arena import Arena
from .engine import Engine
from .mapping import (EMERGENCY_HOLD, EMERGENCY_KEY, MOUSE_BACKLOG, PROFILE_PATH, TARGETS, TOGGLE_MOUSE, accel_sens,
                      load_profile, save_profile, short_name, target_name)

BG, SURF, SURF2, BORDER = "#1A1714", "#24201C", "#2E2924", "#3A342D"
TEXT, MUTED, ACCENT, ACCENT2, DANGER = "#EDE6DA", "#A39A8D", "#E8A33D", "#D9694A", "#C4472F"
ACCENT_HOVER, ACCENT_PRESS, DISABLED = "#F2B65A", "#D08F2E", "#8A8278"
COLORS = {"BG": BG, "SURF": SURF, "BORDER": BORDER, "TEXT": TEXT, "MUTED": MUTED, "ACCENT": ACCENT, "ACCENT2": ACCENT2}
# (text, background) pairs the interface draws; tests/test_contrast.py checks each one against WCAG AA (4.5:1)
TEXT_PAIRS = [(TEXT, BG), (TEXT, SURF), (TEXT, SURF2), (TEXT, BORDER), (MUTED, BG), (MUTED, SURF), (ACCENT, BG),
              (ACCENT, SURF), (ACCENT, SURF2), (ACCENT2, BG), (BG, ACCENT), (BG, ACCENT_HOVER), (BG, ACCENT_PRESS),
              (DISABLED, BG)]
FONT = ("IBM Plex Sans", 10)
SMALL = ("IBM Plex Sans", 8)
TITLE = ("IBM Plex Sans", 13, "bold")
U = 46  # pixels per key unit
SAVE_DELAY = 400  # ms: a slider being dragged writes the profile once it stops
log = logging.getLogger("kb2pad")

BLOCK_TEXT = {"all": "tout (exclusif)", "bound": "fenêtre liée", "off": "rien"}
GESTURE_TEXT = {"press": "1 appui", "double": "2 appuis rapides", "hold": "maintenir"}


def mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def fr(x, fmt="{:.2f}"):
    return fmt.format(x).replace(".", ",")


class Tooltip:
    """Explanation shown 0.5 s after the pointer rests on a widget."""

    def __init__(self, widget, text):
        self.widget, self.text, self.tip, self.job = widget, text, None, None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _):
        self._hide()
        self.job = self.widget.after(500, self._show)

    def _show(self):
        self.job = None
        x = self.widget.winfo_rootx() + 12
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.text, bg=SURF2, fg=TEXT, font=SMALL, justify="left", wraplength=340,
                 padx=8, pady=6, highlightthickness=1, highlightbackground=BORDER).pack()

    def _hide(self, _=None):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.tip:
            self.tip.destroy()
            self.tip = None


def tip(widget, text):
    Tooltip(widget, text)
    return widget


class App:
    def __init__(self, root):
        self.root = root
        self.profile = load_profile()
        self.engine = Engine(self.profile)
        self.selected = None
        self.func_sel = None   # pad function picked in the « Touches » tab
        self.pending = None    # next key goes to: None = select it, "toggle" = on/off key, a target = map to it
        self.driver_done = False
        self.arena = None
        self._save_job = None
        self._fills = {}       # last fill of each drawn key: only changes are sent to tk
        self._texts = {}       # last text of the labels updated every tick
        root.title(f"kb2pad {__version__} · clavier → manette")
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.quit)
        root.report_callback_exception = self.on_ui_error
        self._style()
        self._build()
        self.engine.start()
        self.draw_keyboard()
        self.tick()

    # --- layout ------------------------------------------------------------------------------------
    def _style(self):
        """clam colours its hover and pressed states light grey: every map is set again so text never turns white
        on white (each pair is listed in TEXT_PAIRS and checked by the tests)."""
        s = ttk.Style()
        s.theme_use("clam")
        flat = dict(lightcolor=SURF2, darkcolor=SURF2, bordercolor=BORDER)
        s.configure(".", background=BG, foreground=TEXT, font=FONT, fieldbackground=SURF, bordercolor=BORDER,
                    lightcolor=BG, darkcolor=BG, troughcolor=SURF, selectbackground=ACCENT, selectforeground=BG,
                    insertcolor=TEXT, focuscolor=ACCENT)
        s.map(".", foreground=[("disabled", DISABLED)])
        s.configure("TButton", background=SURF2, padding=(10, 5), **flat)
        s.map("TButton", background=[("pressed", SURF), ("active", BORDER)], foreground=[("disabled", DISABLED)],
              bordercolor=[("active", ACCENT), ("focus", ACCENT)], lightcolor=[("pressed", SURF)],
              darkcolor=[("pressed", SURF)])
        s.configure("Accent.TButton", background=ACCENT, foreground=BG, lightcolor=ACCENT, darkcolor=ACCENT)
        s.map("Accent.TButton", background=[("pressed", ACCENT_PRESS), ("active", ACCENT_HOVER)],
              foreground=[("pressed", BG), ("active", BG)], lightcolor=[("active", ACCENT_HOVER)],
              darkcolor=[("active", ACCENT_HOVER)])
        for w in ("TCheckbutton", "TRadiobutton"):
            s.configure(w, background=BG, foreground=TEXT, indicatorbackground=SURF, indicatorforeground=ACCENT,
                        upperbordercolor=BORDER, lowerbordercolor=BORDER)
            s.map(w, background=[("active", BG)], foreground=[("disabled", DISABLED), ("active", ACCENT)],
                  indicatorbackground=[("pressed", SURF2), ("active", SURF2)],
                  indicatorforeground=[("disabled", DISABLED)])
        s.configure("TCombobox", arrowcolor=TEXT, background=SURF2, fieldbackground=SURF2, foreground=TEXT, **flat)
        s.map("TCombobox", fieldbackground=[("readonly", SURF2)], foreground=[("readonly", TEXT)],
              background=[("pressed", BORDER), ("active", BORDER)], arrowcolor=[("disabled", DISABLED)],
              selectbackground=[("readonly", SURF2)], selectforeground=[("readonly", TEXT)],
              bordercolor=[("focus", ACCENT), ("active", ACCENT)])
        self.root.option_add("*TCombobox*Listbox.background", SURF)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", BG)
        s.configure("TSpinbox", arrowcolor=TEXT, background=SURF2, fieldbackground=SURF2, foreground=TEXT, **flat)
        s.map("TSpinbox", background=[("pressed", BORDER), ("active", BORDER)], arrowcolor=[("disabled", DISABLED)],
              bordercolor=[("focus", ACCENT)])
        s.configure("Horizontal.TScale", background=SURF2, troughcolor=SURF, **flat)
        s.map("Horizontal.TScale", background=[("disabled", BG), ("pressed", ACCENT), ("active", ACCENT)],
              lightcolor=[("pressed", ACCENT), ("active", ACCENT)], darkcolor=[("pressed", ACCENT), ("active", ACCENT)])
        s.configure("TNotebook", background=BG, bordercolor=BORDER, tabmargins=0, lightcolor=BG, darkcolor=BG)
        s.configure("TNotebook.Tab", background=SURF, foreground=MUTED, padding=(10, 4), bordercolor=BORDER,
                    lightcolor=SURF, darkcolor=SURF)
        s.map("TNotebook.Tab", background=[("selected", BG), ("active", SURF2)],
              foreground=[("selected", ACCENT), ("active", TEXT)], lightcolor=[("selected", BG)],
              darkcolor=[("selected", BG)], padding=[("selected", (10, 4))])
        s.configure("Muted.TLabel", foreground=MUTED, font=SMALL)
        s.configure("Warn.TLabel", foreground=ACCENT2, font=SMALL)
        s.configure("Key.TLabel", foreground=ACCENT, font=(FONT[0], FONT[1], "bold"))
        s.configure("Title.TLabel", font=TITLE)

    def _build(self):
        top = ttk.Frame(self.root, padding=(14, 12, 14, 0))
        top.pack(fill="x")
        ttk.Label(top, text="kb2pad", style="Title.TLabel").pack(side="left")
        self.status = ttk.Label(top, text="", style="Muted.TLabel")
        self.status.pack(side="left", padx=14)
        self.btn_active = tip(ttk.Button(top, text="Activer la manette", style="Accent.TButton", command=self.toggle),
                              "Allume la manette virtuelle. Elle se lie à la première fenêtre que vous ouvrez ensuite "
                              "(le jeu). Dans le jeu, votre touche marche/arrêt fait la même chose.")
        self.btn_active.pack(side="right")
        self.btn_driver = ttk.Button(top, text="Installer le pilote ViGEmBus…", command=self.install_driver)
        if not driver.installed():
            self.btn_driver.pack(side="right", padx=8)
        info = ttk.Frame(self.root, padding=(14, 2, 14, 0))
        info.pack(fill="x")
        self.keyinfo = ttk.Label(info, text="")
        self.keyinfo.pack(side="left")
        self.alert = ttk.Label(info, text="", style="Warn.TLabel")
        self.alert.pack(side="right")

        self.kcanvas = tk.Canvas(self.root, width=int(18.5 * U), height=int(7.6 * U), bg=BG, highlightthickness=0)
        self.kcanvas.pack(padx=14, pady=6)
        self.kcanvas.bind("<Button-1>", self.on_click)

        bottom = ttk.Frame(self.root, padding=(14, 0, 14, 12))
        bottom.pack(fill="x")
        self.pcanvas = tk.Canvas(bottom, width=430, height=230, bg=SURF, highlightthickness=1,
                                 highlightbackground=BORDER)
        self.pcanvas.pack(side="left", anchor="n")
        side = ttk.Notebook(bottom)
        side.pack(side="left", fill="both", expand=True, padx=(16, 0))
        names = ("Touches", "Souris", "Accélération", "Jeu", "Manette")
        tabs = [ttk.Frame(side, padding=(10, 8)) for _ in names]
        for tab, text in zip(tabs, names):
            side.add(tab, text=text)
        self._build_keys(tabs[0])
        self._build_mouse(tabs[1])
        self._build_accel(tabs[2])
        self._build_game(tabs[3])
        self._build_pad(tabs[4])

    def _build_keys(self, tab):
        self.sel_label = ttk.Label(tab, text="Cliquez une touche du clavier dessiné, ou « Appuyer… ».")
        self.sel_label.grid(row=0, column=0, columnspan=3, sticky="w")
        self.target = ttk.Combobox(tab, state="readonly", width=18)
        self.target.grid(row=1, column=0, sticky="w", pady=4)
        self.target.bind("<<ComboboxSelected>>", self.assign)
        tip(ttk.Button(tab, text="Appuyer…", command=self.start_capture),
            "Appuyez ensuite sur la touche à régler : elle est sélectionnée.").grid(row=1, column=1, padx=4)
        ttk.Button(tab, text="Retirer", command=self.unassign).grid(row=1, column=2)
        ttk.Label(tab, text="Ou partez de la manette : une fonction, puis sa touche.").grid(
            row=2, column=0, columnspan=3, sticky="w", pady=(14, 0))
        self.func = ttk.Combobox(tab, state="readonly", width=18)
        self.func.grid(row=3, column=0, sticky="w", pady=4)
        self.func.bind("<<ComboboxSelected>>", self.on_func)
        ttk.Button(tab, text="Choisir sa touche…", command=self.pick_key).grid(row=3, column=1, columnspan=2,
                                                                               sticky="w", padx=4)
        self.func_keys = ttk.Label(tab, text="", style="Muted.TLabel")
        self.func_keys.grid(row=4, column=0, columnspan=3, sticky="w")
        ttk.Label(tab, text="Bord orange : touche assignée. Bord jaune : touche sélectionnée.\n"
                  "Les touches s'allument selon leur enfoncement, même manette inactive.",
                  style="Muted.TLabel", justify="left").grid(row=5, column=0, columnspan=3, sticky="w", pady=(10, 0))
        self.refresh_names()

    def _build_mouse(self, tab):
        self.mouse_kind = tk.StringVar(value=self.profile["mouse_stick"])
        f = ttk.Frame(tab)
        f.grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(f, text="La souris pilote le stick :").pack(side="left")
        for v, t in (("right", "droit"), ("left", "gauche"), ("off", "aucun")):
            ttk.Radiobutton(f, text=t, value=v, variable=self.mouse_kind, command=self.set_mouse).pack(side="left", padx=4)
        tip(ttk.Label(tab, text="DPI de la souris"),
            "Les points par pouce envoyés par la souris, réglés dans son propre logiciel. kb2pad ne les change pas : "
            "il s'en sert pour savoir combien de centimètres la souris a parcourus.").grid(row=1, column=0, sticky="w",
                                                                                         pady=(6, 0))
        self.dpi = tk.StringVar(value=f"{self.profile['mouse_dpi']:.0f}")
        sb = ttk.Spinbox(tab, from_=100, to=32000, increment=100, textvariable=self.dpi, width=7, command=self.set_dpi)
        sb.grid(row=1, column=1, sticky="w", padx=6, pady=(6, 0))
        sb.bind("<Return>", self.set_dpi)
        sb.bind("<FocusOut>", self.set_dpi)
        self._slider(tab, 2, "Souris : cm pour un tour", "mouse_cm360", 5.0, 100.0, "{:.0f}",
                     tip="Le ressenti voulu, comme la sensibilité d'un jeu PC : combien de centimètres de souris font "
                         "un tour complet de caméra.")
        self.convert = tk.BooleanVar(value=self.profile["mouse_convert"])
        tip(ttk.Checkbutton(tab, text="Calcul du déplacement réel (rattrape les gestes rapides)", variable=self.convert,
                            command=self.set_convert),
            "Coché : un geste plus rapide que le stick le laisse à fond jusqu'à ce que la caméra ait tourné d'autant "
            f"que la souris ({MOUSE_BACKLOG:.0f} s au plus). Décoché : le stick suit la vitesse de la souris et le "
            "surplus d'un geste rapide est perdu.").grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self.calc = ttk.Label(tab, text="", style="Muted.TLabel", justify="left")
        self.calc.grid(row=4, column=0, columnspan=3, sticky="w", pady=(4, 0))

    def _build_accel(self, tab):
        ttk.Label(tab, text="Horizontal").grid(row=0, column=1, columnspan=2, sticky="w", padx=6)
        ttk.Label(tab, text="Vertical").grid(row=0, column=3, columnspan=2, sticky="w", padx=6)
        rows = (("Départ (gestes lents)", "start", 0.2, 3.0, "{:.2f}",
                 "Multiplicateur des petits gestes lents. Au-dessus de 1, un petit geste tourne plus : utile à bas DPI "
                 "ou si la caméra démarre trop lentement."),
                ("Limite (gestes rapides)", "limit", 0.2, 3.0, "{:.2f}",
                 "Multiplicateur maximal, atteint par les gestes rapides. En dessous du départ, les grands gestes "
                 "tournent moins : utile à haut DPI."),
                ("Limite atteinte à (cm/s)", "speed", 2.0, 100.0, "{:.0f}",
                 "Vitesse de la souris à laquelle la limite est atteinte. Petite valeur : la limite arrive vite."))
        self.accel_y = []
        for i, (text, part, lo, hi, fmt, help_) in enumerate(rows, start=1):
            self._slider(tab, i, text, f"accel_x_{part}", lo, hi, fmt, length=100, tip=help_, on_change=self.draw_accel)
            self.accel_y.append(self._slider(tab, i, None, f"accel_y_{part}", lo, hi, fmt, col=2, length=100,
                                             tip=help_, on_change=self.draw_accel))
        self.link = tk.BooleanVar(value=self.profile["accel_link"])
        tip(ttk.Checkbutton(tab, text="Vertical identique à l'horizontal", variable=self.link, command=self.set_link),
            "Décochez pour régler la hauteur à part, par exemple une caméra verticale plus calme."
            ).grid(row=4, column=0, columnspan=5, sticky="w", pady=(4, 0))
        self.acanvas = tk.Canvas(tab, width=390, height=74, bg=SURF, highlightthickness=1, highlightbackground=BORDER)
        self.acanvas.grid(row=5, column=0, columnspan=5, sticky="w", pady=(6, 0))
        ttk.Label(tab, text="1,00 partout = sans accélération. Courbe en gain (comme Raw Accel) : la caméra va toujours "
                  "plus vite\nquand la souris va plus vite, même si la limite est sous le départ.",
                  style="Muted.TLabel", justify="left").grid(row=6, column=0, columnspan=5, sticky="w", pady=(4, 0))
        self.set_link(save=False)

    def _build_game(self, tab):
        ttk.Label(tab, text="Ces réglages décrivent le jeu, pour que la souris y tourne exactement.",
                  style="Muted.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        self._slider(tab, 1, "Stick : secondes pour un tour", "stick_turn_time", 0.5, 6.0, "{:.1f}",
                     tip="Chronométrez dans le jeu un tour complet de caméra, stick droit à fond, et reportez la durée.")
        self._slider(tab, 2, "Zone morte du stick du jeu", "mouse_antideadzone", 0.0, 0.4,
                     tip="Le jeu ignore les petits mouvements du stick sous ce seuil. kb2pad saute par-dessus, pour que "
                         "les gestes lents de la souris tournent quand même. Augmentez si les petits gestes ne font "
                         "rien, baissez si la caméra dérive.")
        self.curve = tk.StringVar(value=self.profile["game_curve"])
        f = ttk.Frame(tab)
        f.grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Label(f, text="Courbe du stick :").pack(side="left")
        tip(ttk.Radiobutton(f, text="Linéaire / auto", value="linear", variable=self.curve, command=self.set_curve),
            "Le jeu tourne en proportion du stick. Si le jeu propose une courbe de réponse, choisissez « linéaire » "
            "dans le jeu et laissez ce réglage ici.").pack(side="left", padx=4)
        tip(ttk.Radiobutton(f, text="Exponentielle", value="expo", variable=self.curve, command=self.set_curve),
            "Pour les jeux qui ne se règlent pas : ils ralentissent les petits mouvements du stick. kb2pad compense, "
            "pour que la souris garde la même précision.").pack(side="left", padx=4)
        self.curve_exp = self._slider(tab, 4, "Exposant de la courbe", "game_curve_exp", 1.0, 3.0, "{:.1f}",
                                      tip="2 est la valeur la plus courante. Plus haut : le jeu ralentit encore plus "
                                          "les petits mouvements.")
        ttk.Label(tab, text="Test : 30 cm de souris (réglage par défaut) doivent faire un tour dans le terrain 3D.",
                  style="Muted.TLabel").grid(row=5, column=0, columnspan=3, sticky="w", pady=(8, 0))
        tip(ttk.Button(tab, text="Terrain d'essai 3D…", command=self.open_arena),
            "Une petite scène qui tourne comme un jeu réglé avec ces valeurs : vérifiez vos réglages sans lancer "
            "de jeu.").grid(row=6, column=0, sticky="w", pady=(4, 0))
        self.set_curve(save=False)

    def _build_pad(self, tab):
        self.pad_kind = tk.StringVar(value=self.profile["pad"])
        f = ttk.Frame(tab)
        f.grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(f, text="Manette :").pack(side="left")
        ttk.Radiobutton(f, text="Xbox 360", value="x360", variable=self.pad_kind, command=self.set_pad).pack(side="left", padx=6)
        ttk.Radiobutton(f, text="PS4 (DualShock 4)", value="ds4", variable=self.pad_kind, command=self.set_pad).pack(side="left")
        self.layout_kind = tk.StringVar(value=self.profile["layout"])
        f = ttk.Frame(tab)
        f.grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Label(f, text="Disposition :").pack(side="left")
        for v, t in (("auto", "Auto"), ("iso", "ISO"), ("ansi", "ANSI")):
            ttk.Radiobutton(f, text=t, value=v, variable=self.layout_kind, command=self.set_layout).pack(side="left", padx=4)
        self._slider(tab, 2, "Zone morte des touches", "deadzone", 0.0, 0.3,
                     tip="Clavier analogique : une touche enfoncée de moins que ce seuil compte pour 0.")
        self._slider(tab, 3, "Seuil des boutons", "button_threshold", 0.1, 0.9,
                     tip="Clavier analogique : enfoncement à partir duquel une touche appuie un bouton (A, B, LB…).")
        self.block = tk.StringVar(value=self.profile["block_mode"])
        f = ttk.Frame(tab)
        f.grid(row=4, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Label(f, text="Manette active, bloquer :").pack(side="left")
        for v, t, h in (("all", "tout",
                         "Mode exclusif : tant que la manette est active, aucune touche, aucun clic et aucun mouvement "
                         "de curseur n'arrive aux applications, Alt+Tab compris. Seule la manette compte. Pour sortir : "
                         "la touche marche/arrêt, Échap maintenue, ou Ctrl+Alt+Suppr."),
                        ("bound", "fenêtre liée",
                         "Seulement les touches assignées, et seulement dans la fenêtre liée. Changer de fenêtre ou "
                         "tenir Alt ou Win libère tout."),
                        ("off", "rien", "Rien n'est bloqué : le jeu reçoit aussi le clavier et la souris.")):
            tip(ttk.Radiobutton(f, text=t, value=v, variable=self.block, command=self.set_block), h).pack(side="left",
                                                                                                         padx=4)
        f = ttk.Frame(tab)
        f.grid(row=5, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Label(f, text="Marche/arrêt :").pack(side="left")
        self.toggle_label = ttk.Label(f, text=keys.label(self.profile["toggle_key"]), style="Key.TLabel")
        self.toggle_label.pack(side="left", padx=6)
        tip(ttk.Button(f, text="Changer…", command=self.change_toggle),
            "Appuyez ensuite sur la touche voulue, ou un bouton latéral de la souris (Souris 4 ou 5). Choisissez une "
            "touche que le jeu n'utilise pas. Échap est réservée à l'arrêt d'urgence.").pack(side="left")
        self.toggle_hint = ttk.Label(f, text="", style="Muted.TLabel")
        self.toggle_hint.pack(side="left", padx=6)
        self.toggle_mode = tk.StringVar(value=self.profile["toggle_mode"])
        f = ttk.Frame(tab)
        f.grid(row=6, column=0, columnspan=3, sticky="w")
        for v, t in GESTURE_TEXT.items():
            ttk.Radiobutton(f, text=t, value=v, variable=self.toggle_mode, command=self.set_toggle_mode).pack(side="left", padx=4)
        ttk.Label(tab, text=f"Arrêt d'urgence, toujours actif : Échap maintenue {fr(EMERGENCY_HOLD, '{:.1f}')} s, "
                  "ou Ctrl+Alt+Suppr.\nLa manette se coupe aussi seule si le jeu lié se ferme.",
                  style="Muted.TLabel", justify="left").grid(row=7, column=0, columnspan=3, sticky="w", pady=(4, 0))

    def _slider(self, parent, row, text, key, lo, hi, fmt="{:.2f}", col=0, length=160, tip=None, on_change=None):
        """Label (if text), scale and its value on one grid row; returns the scale."""
        if text is not None:
            lbl = ttk.Label(parent, text=text)
            lbl.grid(row=row, column=col, sticky="w")
            if tip:
                Tooltip(lbl, tip)
        val = ttk.Label(parent, text=fr(self.profile[key], fmt), width=5)
        val.grid(row=row, column=col + 2, sticky="w")

        def changed(v):
            self.profile[key] = round(float(v), 2)
            val.configure(text=fr(self.profile[key], fmt))
            self.save()
            if on_change:
                on_change()
        s = ttk.Scale(parent, from_=lo, to=hi, value=self.profile[key], command=changed, length=length)
        s.grid(row=row, column=col + 1, sticky="w", padx=6, pady=1)
        if tip:
            Tooltip(s, tip)
        return s

    # --- actions -----------------------------------------------------------------------------------
    def save(self):
        """Writes the profile SAVE_DELAY ms after the last change (the engine reads the same dict at once)."""
        if self._save_job:
            self.root.after_cancel(self._save_job)
        self._save_job = self.root.after(SAVE_DELAY, self._save_now)

    def _save_now(self):
        self._save_job = None
        try:
            save_profile(self.profile)
        except OSError as e:
            log.error("profile not saved: %s", e)
            self.engine.notice = f"profil non enregistré ({e.strerror})"

    def layout_name(self):
        k = self.profile["layout"]
        if k == "auto":
            kb = self.engine.kb
            return "iso" if kb and keys.USAGE["NUBS"] in kb.matrix else ("ansi" if kb else "iso")
        return k

    def toggle(self):
        if not self.engine.set_active(not self.engine.active) and not self.btn_driver.winfo_ismapped():
            self.btn_driver.pack(side="right", padx=8)

    def set_pad(self):
        self.profile["pad"] = self.pad_kind.get()
        self.save()
        self.engine.replug()
        self.refresh_names()
        if self.selected:
            self.select(self.selected)
        else:
            self.draw_keyboard()

    def set_dpi(self, _=None):
        try:
            v = int(float(self.dpi.get().replace(",", ".")))
        except ValueError:
            v = self.profile["mouse_dpi"]
        self.profile["mouse_dpi"] = float(min(32000, max(100, v)))
        self.dpi.set(f"{self.profile['mouse_dpi']:.0f}")
        self.save()

    def set_toggle_mode(self):
        self.profile["toggle_mode"] = self.engine.toggle.mode = self.toggle_mode.get()
        self.save()

    def change_toggle(self):
        self.pending = "toggle"
        self.engine.capture_also = TOGGLE_MOUSE
        self.engine.captured, self.engine.capture = None, True
        self.toggle_hint.configure(text="Appuyez sur la touche voulue…")

    def set_convert(self):
        self.profile["mouse_convert"] = self.convert.get()
        self.save()

    def set_link(self, save=True):
        self.profile["accel_link"] = self.link.get()
        for s in self.accel_y:
            s.state(["disabled"] if self.profile["accel_link"] else ["!disabled"])
        self.draw_accel()
        if save:
            self.save()

    def set_curve(self, save=True):
        self.profile["game_curve"] = self.curve.get()
        self.curve_exp.state(["!disabled"] if self.profile["game_curve"] == "expo" else ["disabled"])
        if save:
            self.save()

    def open_arena(self):
        if self.arena and self.arena.alive:
            self.arena.win.lift()
            return
        self.arena = Arena(self.root, self.engine, COLORS, SMALL)

    def calc_text(self):
        p = self.profile
        sec = fr(p["stick_turn_time"] / p["mouse_cm360"])
        fast = f"Au-delà de {p['mouse_cm360'] / p['stick_turn_time']:.0f} cm/s, "
        fast += (f"le stick reste à fond jusqu'à rattraper ({MOUSE_BACKLOG:.0f} s au plus)." if p["mouse_convert"]
                 else "le surplus est perdu (calcul coupé : le stick suit la vitesse).")
        return (f"1 cm de souris ({p['mouse_dpi'] / 2.54:.0f} points) = {360 / p['mouse_cm360']:.0f}° de caméra "
                f"= {sec} s de stick à fond.\n{fast}\nLes réglages du jeu (secondes pour un tour, zone morte,\ncourbe) "
                "sont dans l'onglet Jeu, l'accélération dans son onglet.")

    def set_layout(self):
        self.profile["layout"] = self.layout_kind.get()
        self.save()
        self.draw_keyboard()

    def set_block(self):
        self.profile["block_mode"] = self.block.get()
        self.save()

    def set_mouse(self):
        self.profile["mouse_stick"] = self.mouse_kind.get()
        self.save()

    def install_driver(self):
        self.btn_driver.configure(text="Installation… (validez la fenêtre Windows)", state="disabled")

        def run():
            try:
                code = driver.install()
                msg = None if driver.installed() else f"Pilote non installé (code {code})."
            except Exception as e:
                log.exception("driver install failed")
                msg = str(e)
            self.engine.pad_error = msg
            self.driver_done = True
        threading.Thread(target=run, daemon=True).start()

    def refresh_names(self):
        pad = self.profile["pad"]
        names = [target_name(t, pad) for t in TARGETS]
        self.target["values"] = names
        self.func["values"] = names
        if self.func_sel:
            self.func.set(target_name(self.func_sel, pad))

    def select(self, name):
        self.selected = name
        pad = self.profile["pad"]
        cur = self.profile["map"].get(name)
        self.target.set(target_name(cur, pad) if cur else "")
        self.sel_label.configure(text=f"Touche {keys.label(name)} ({name}) →")
        self.draw_keyboard()

    def got_key(self, name):
        """A key pressed during capture, or clicked on the drawn keyboard."""
        pending, self.pending = self.pending, None
        self.engine.capture_also = ()
        if pending == "toggle":
            ok = (name in keys.USAGE or name in TOGGLE_MOUSE) and name != EMERGENCY_KEY
            if ok:
                self.profile["toggle_key"] = name
                self.save()
            self.toggle_label.configure(text=keys.label(self.profile["toggle_key"]))
            mapped = self.profile["map"].get(name)
            hint = "" if ok else ("Échap est réservée à l'arrêt d'urgence." if name == EMERGENCY_KEY
                                  else "Choisissez une touche, ou Souris 4 / Souris 5.")
            if ok and mapped:
                hint = f"Attention : aussi assignée à {target_name(mapped, self.profile['pad'])}."
            self.toggle_hint.configure(text=hint)
            return
        if pending:  # a pad function waiting for its key
            self.profile["map"][name] = pending
            self.save()
        self.select(name)

    def on_click(self, ev):
        for name, x, y, w in self.keymap:
            if x <= ev.x <= x + w and y <= ev.y <= y + U - 6:
                self.engine.capture = False
                self.got_key(name)
                return

    def start_capture(self):
        self.pending = None
        self.engine.captured, self.engine.capture = None, True
        self.sel_label.configure(text="Appuyez sur une touche…")

    def on_func(self, _=None):
        pad = self.profile["pad"]
        self.func_sel = next(t for t in TARGETS if target_name(t, pad) == self.func.get())
        self.draw_keyboard()

    def pick_key(self):
        if not self.func_sel:
            self.func_keys.configure(text="Choisissez d'abord une fonction de la manette.")
            return
        self.pending = self.func_sel
        self.engine.captured, self.engine.capture = None, True
        self.func_keys.configure(text="Appuyez sur une touche, ou cliquez-la sur le clavier dessiné…")

    def assign(self, _=None):
        if not self.selected:
            return
        pad = self.profile["pad"]
        t = next(t for t in TARGETS if target_name(t, pad) == self.target.get())
        self.profile["map"][self.selected] = t
        self.save()
        self.draw_keyboard()

    def unassign(self):
        if self.selected and self.profile["map"].pop(self.selected, None):
            self.save()
            self.target.set("")
            self.draw_keyboard()

    def on_ui_error(self, exc, val, tb):
        log.error("interface error", exc_info=(exc, val, tb))
        self.engine.notice = f"erreur d'interface : {val!r}"[:90]

    def quit(self):
        if self._save_job:
            self.root.after_cancel(self._save_job)
            self._save_now()
        if self.arena:
            self.arena.alive = False
        self.engine.stop()
        log.info("kb2pad closed")
        self.root.destroy()

    # --- drawing -----------------------------------------------------------------------------------
    def draw_keyboard(self):
        c = self.kcanvas
        c.delete("all")
        self.keymap, self.key_items, self._fills = [], {}, {}
        self.drawn_layout = self.layout_name()
        pad = self.profile["pad"]
        for name, kx, ky, kw in keys.layout(self.drawn_layout):
            x, y, w = 4 + kx * U, 4 + ky * U, kw * U - 6
            mapped = self.profile["map"].get(name)
            hl = name == self.selected or (mapped is not None and mapped == self.func_sel)
            edge = ACCENT if hl else (ACCENT2 if mapped else BORDER)
            r = c.create_rectangle(x, y, x + w, y + U - 6, fill=SURF, outline=edge, width=2 if hl else 1)
            c.create_text(x + 6, y + 5, text=keys.label(name), anchor="nw", fill=TEXT, font=FONT)
            if mapped:
                c.create_text(x + w - 4, y + U - 9, text=short_name(mapped, pad), anchor="se", fill=ACCENT, font=SMALL)
            self.keymap.append((name, x, y, w))
            self.key_items.setdefault(name, []).append(r)
        if self.func_sel:
            linked = [keys.label(k) for k, t in self.profile["map"].items() if t == self.func_sel]
            self.func_keys.configure(text="Touches liées : " + (", ".join(linked) or "aucune"))

    def draw_accel(self):
        """Sensitivity multiplier against mouse speed, 0 to 100 cm/s: horizontal solid, vertical dashed."""
        c, p = self.acanvas, self.profile
        c.delete("all")
        w, h, top = 390, 74, 3.0
        for m in (1.0, 2.0):
            y = h - 6 - (h - 18) * m / top
            c.create_line(30, y, w - 4, y, fill=BORDER, dash=(2, 3))
            c.create_text(26, y, text=f"×{m:.0f}", anchor="e", fill=MUTED, font=SMALL)
        c.create_text(w - 4, h - 4, text="100 cm/s", anchor="se", fill=MUTED, font=SMALL)
        ax = "x" if p["accel_link"] else "y"
        for part, colour, dash in (("x", ACCENT, None), (ax, ACCENT2, (5, 3))):
            pts = []
            for i in range(0, 101, 2):
                m = accel_sens(float(i), p[f"accel_{part}_start"], p[f"accel_{part}_limit"], p[f"accel_{part}_speed"])
                pts += [30 + (w - 34) * i / 100, h - 6 - (h - 18) * min(m, top) / top]
            c.create_line(*pts, fill=colour, width=2, dash=dash)

    def draw_pad(self):
        c, s = self.pcanvas, self.engine.state
        c.delete("all")
        for cx, (x, y), label in ((95, (s.lx, s.ly), "Stick gauche"), (240, (s.rx, s.ry), "Stick droit")):
            c.create_oval(cx - 55, 50, cx + 55, 160, outline=BORDER, width=2)
            c.create_line(cx - 55, 105, cx + 55, 105, fill=BORDER)
            c.create_line(cx, 50, cx, 160, fill=BORDER)
            px, py = cx + x * 55, 105 - y * 55
            c.create_line(cx, 105, px, py, fill=ACCENT2, width=2)
            c.create_oval(px - 8, py - 8, px + 8, py + 8, fill=ACCENT, outline="")
            c.create_text(cx, 180, text=f"{label}  {x:+.2f} {y:+.2f}", fill=MUTED, font=SMALL)
        pad = self.profile["pad"]
        for i, (v, t) in enumerate(((s.lt, "LT"), (s.rt, "RT"))):
            x = 335 + i * 45
            c.create_rectangle(x, 50, x + 22, 160, outline=BORDER)
            c.create_rectangle(x, 160 - 110 * v, x + 22, 160, fill=ACCENT, outline="")
            c.create_text(x + 11, 180, text=f"{target_name(t, pad)} {v:.2f}", fill=MUTED, font=SMALL)
        lit = [target_name(b, pad) for b in s.buttons]
        c.create_text(10, 10, text="Boutons : " + (" ".join(sorted(lit)) or "—"), anchor="nw", fill=TEXT, font=SMALL)
        c.create_text(10, 212, text="Envoyé au jeu" if self.engine.active else "Test seulement (manette inactive)",
                      anchor="w", fill=ACCENT if self.engine.active else MUTED, font=SMALL)
        c.create_text(420, 212, text="Urgence : Échap maintenue " + fr(EMERGENCY_HOLD, "{:.1f}") + " s",
                      anchor="e", fill=MUTED, font=SMALL)

    def _set_text(self, widget, text):
        if self._texts.get(widget) != text:
            self._texts[widget] = text
            widget.configure(text=text)

    def tick(self):
        """33 ms refresh; rescheduled first so an error can never freeze the window."""
        iconic = self.root.state() == "iconic"
        self.root.after(250 if iconic else 33, self.tick)
        e = self.engine
        e.ui_focused = ctypes.windll.user32.GetForegroundWindow() == int(self.root.wm_frame(), 16)
        if e.captured:
            name, e.captured = e.captured, None
            self.got_key(name)
        if self.driver_done:
            self.driver_done = False
            if driver.installed():
                self.btn_driver.pack_forget()
            self.btn_driver.configure(text="Installer le pilote ViGEmBus…", state="normal")
        if self.arena and self.arena.alive:
            self.arena.draw()
        if iconic:
            return
        if self.layout_name() != self.drawn_layout:
            self.draw_keyboard()
        for name, items in self.key_items.items():
            v = e.values.get(name, 0.0)
            fill = mix(SURF, ACCENT, 0.15 + 0.6 * v) if v > 0 else SURF
            if self._fills.get(name) != fill:
                self._fills[name] = fill
                for r in items:
                    self.kcanvas.itemconfigure(r, fill=fill)
        self.draw_pad()
        self.update_texts()

    def update_texts(self):
        e, p = self.engine, self.profile
        kb = (f"{e.kb.name} · analogique {e.analog_hz:.0f} Hz · manette {e.hz:.0f} Hz" if e.kb
              else f"Clavier standard · tout ou rien · {e.hz:.0f} Hz")
        pad = "Manette active" if e.active else "Manette inactive"
        if e.active:
            pad += f" · liée à « {e.bound_title[:28]} »" if e.bound_pid else " · se liera à la prochaine fenêtre ouverte"
        self._set_text(self.status, f"{kb}   |   {pad}")
        alerts = [x for x in (e.pad_error, e.loop_error and f"erreur : {e.loop_error[:60]}",
                              e.notice and not e.active and f"coupée : {e.notice}",
                              e.hook.rehooks and f"crochets réinstallés {e.hook.rehooks} fois") if x]
        self._set_text(self.alert, " · ".join(alerts))
        self._set_text(self.keyinfo, f"Marche/arrêt : {keys.label(p['toggle_key'])} ({GESTURE_TEXT[p['toggle_mode']]})"
                       f"   ·   Urgence : Échap maintenue {fr(EMERGENCY_HOLD, '{:.1f}')} s"
                       f"   ·   Manette active, bloque : {BLOCK_TEXT[p['block_mode']]}")
        self._set_text(self.calc, self.calc_text())
        self._set_text(self.btn_active, "Désactiver la manette" if e.active else "Activer la manette")


def setup_logging():
    """Rotating log next to the profile (%APPDATA%\\kb2pad\\kb2pad.log, 2 x 256 KB); uncaught errors go there too."""
    import sys
    from logging.handlers import RotatingFileHandler
    try:
        PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(PROFILE_PATH.parent / "kb2pad.log", maxBytes=256 * 1024, backupCount=1,
                                      encoding="utf-8")
    except OSError:
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(threadName)s: %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    sys.excepthook = lambda *exc: log.critical("uncaught error", exc_info=exc)
    threading.excepthook = lambda a: log.critical("uncaught error in %s", a.thread and a.thread.name,
                                                  exc_info=(a.exc_type, a.exc_value, a.exc_traceback))


def main():
    setup_logging()
    log.info("kb2pad %s started", __version__)
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
