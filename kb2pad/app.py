"""kb2pad window: keyboard map, live test view, pad options (tkinter, theme A « Atelier thermique »)."""
import ctypes
import threading
import tkinter as tk
from tkinter import ttk

from . import __version__, driver, keys
from .engine import Engine
from .mapping import (EMERGENCY_HOLD, EMERGENCY_KEY, MOUSE_BACKLOG, TARGETS, load_profile, save_profile, short_name,
                      target_name)

BG, SURF, SURF2, BORDER = "#1A1714", "#24201C", "#2E2924", "#3A342D"
TEXT, MUTED, ACCENT, ACCENT2, DANGER = "#EDE6DA", "#A39A8D", "#E8A33D", "#D9694A", "#C4472F"
FONT = ("IBM Plex Sans", 10)
SMALL = ("IBM Plex Sans", 8)
TITLE = ("IBM Plex Sans", 13, "bold")
U = 46  # pixels per key unit


def mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(a, b))


class App:
    def __init__(self, root):
        self.root = root
        self.profile = load_profile()
        self.engine = Engine(self.profile)
        self.selected = None
        self.func_sel = None   # pad function picked in the « Touches » tab
        self.pending = None    # next key goes to: None = select it, "toggle" = on/off key, a target = map to it
        self.driver_done = False
        root.title(f"kb2pad {__version__} · clavier → manette")
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.quit)
        self._style()
        self._build()
        self.engine.start()
        self.draw_keyboard()
        self.tick()

    # --- layout ------------------------------------------------------------------------------------
    def _style(self):
        s = ttk.Style()
        s.theme_use("clam")
        s.configure(".", background=BG, foreground=TEXT, font=FONT, fieldbackground=SURF, bordercolor=BORDER)
        s.configure("TButton", background=SURF2, padding=(10, 5))
        s.map("TButton", background=[("active", BORDER)], bordercolor=[("active", ACCENT), ("focus", ACCENT)])
        s.configure("Accent.TButton", background=ACCENT, foreground=BG)
        s.map("Accent.TButton", background=[("active", "#F2B65A")])
        s.configure("TCombobox", arrowcolor=TEXT, background=SURF2)
        s.map("TCombobox", fieldbackground=[("readonly", SURF2)], foreground=[("readonly", TEXT)],
              selectbackground=[("readonly", SURF2)], selectforeground=[("readonly", TEXT)])
        self.root.option_add("*TCombobox*Listbox.background", SURF)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", BG)
        s.configure("TCheckbutton", background=BG, indicatorbackground=SURF, indicatorforeground=ACCENT)
        s.configure("TRadiobutton", background=BG, indicatorbackground=SURF, indicatorforeground=ACCENT)
        s.configure("Horizontal.TScale", background=BG, troughcolor=SURF)
        s.configure("TSpinbox", arrowcolor=TEXT, background=SURF2, fieldbackground=SURF2, foreground=TEXT)
        s.configure("TNotebook", background=BG, bordercolor=BORDER, tabmargins=0)
        s.configure("TNotebook.Tab", background=SURF2, foreground=MUTED, padding=(12, 4), bordercolor=BORDER)
        s.map("TNotebook.Tab", background=[("selected", BG)], foreground=[("selected", ACCENT)])
        s.configure("Muted.TLabel", foreground=MUTED, font=SMALL)
        s.configure("Title.TLabel", font=TITLE)

    def _build(self):
        top = ttk.Frame(self.root, padding=(14, 12, 14, 4))
        top.pack(fill="x")
        ttk.Label(top, text="kb2pad", style="Title.TLabel").pack(side="left")
        self.status = ttk.Label(top, text="", style="Muted.TLabel")
        self.status.pack(side="left", padx=14)
        self.btn_active = ttk.Button(top, text="Activer la manette", style="Accent.TButton", command=self.toggle)
        self.btn_active.pack(side="right")
        self.btn_driver = ttk.Button(top, text="Installer le pilote ViGEmBus…", command=self.install_driver)
        if not driver.installed():
            self.btn_driver.pack(side="right", padx=8)

        self.kcanvas = tk.Canvas(self.root, width=int(18.5 * U), height=int(7.6 * U), bg=BG, highlightthickness=0)
        self.kcanvas.pack(padx=14, pady=6)
        self.kcanvas.bind("<Button-1>", self.on_click)

        bottom = ttk.Frame(self.root, padding=(14, 0, 14, 12))
        bottom.pack(fill="x")
        self.pcanvas = tk.Canvas(bottom, width=430, height=230, bg=SURF, highlightthickness=1,
                                 highlightbackground=BORDER)
        self.pcanvas.pack(side="left")
        side = ttk.Notebook(bottom)
        side.pack(side="left", fill="both", expand=True, padx=(16, 0))
        tabs = [ttk.Frame(side, padding=(10, 8)) for _ in range(3)]
        for tab, text in zip(tabs, ("Touches", "Souris", "Manette")):
            side.add(tab, text=text)
        self._build_keys(tabs[0])
        self._build_mouse(tabs[1])
        self._build_pad(tabs[2])

    def _build_keys(self, tab):
        self.sel_label = ttk.Label(tab, text="Cliquez une touche du clavier dessiné, ou « Appuyer… ».")
        self.sel_label.grid(row=0, column=0, columnspan=3, sticky="w")
        self.target = ttk.Combobox(tab, state="readonly", width=18)
        self.target.grid(row=1, column=0, sticky="w", pady=4)
        self.target.bind("<<ComboboxSelected>>", self.assign)
        ttk.Button(tab, text="Appuyer…", command=self.start_capture).grid(row=1, column=1, padx=4)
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
        self.refresh_names()

    def _build_mouse(self, tab):
        self.mouse_kind = tk.StringVar(value=self.profile["mouse_stick"])
        f = ttk.Frame(tab)
        f.grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(f, text="La souris pilote le stick :").pack(side="left")
        for v, t in (("right", "droit"), ("left", "gauche"), ("off", "aucun")):
            ttk.Radiobutton(f, text=t, value=v, variable=self.mouse_kind, command=self.set_mouse).pack(side="left", padx=4)
        ttk.Label(tab, text="DPI de la souris").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.dpi = tk.StringVar(value=f"{self.profile['mouse_dpi']:.0f}")
        sb = ttk.Spinbox(tab, from_=100, to=32000, increment=100, textvariable=self.dpi, width=7, command=self.set_dpi)
        sb.grid(row=1, column=1, sticky="w", padx=6, pady=(6, 0))
        sb.bind("<Return>", self.set_dpi)
        sb.bind("<FocusOut>", self.set_dpi)
        self._slider(tab, 2, "Souris : cm pour un tour", "mouse_cm360", 5.0, 100.0, "{:.0f}")
        self._slider(tab, 3, "Stick : secondes pour un tour", "stick_turn_time", 0.5, 6.0, "{:.1f}")
        self._slider(tab, 4, "Zone morte du jeu", "mouse_antideadzone", 0.0, 0.4)
        self.convert = tk.BooleanVar(value=self.profile["mouse_convert"])
        ttk.Checkbutton(tab, text="Calcul du déplacement réel (rattrape les gestes rapides)", variable=self.convert,
                        command=self.set_convert).grid(row=5, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self.calc = ttk.Label(tab, text="", style="Muted.TLabel", justify="left")
        self.calc.grid(row=6, column=0, columnspan=3, sticky="w", pady=(4, 0))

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
        self._slider(tab, 2, "Zone morte des touches", "deadzone", 0.0, 0.3)
        self._slider(tab, 3, "Seuil des boutons", "button_threshold", 0.1, 0.9)
        self.block = tk.BooleanVar(value=self.profile["block_keys"])
        ttk.Checkbutton(tab, text="Fenêtre liée : touches, clics et curseur assignés bloqués", variable=self.block,
                        command=self.set_block).grid(row=4, column=0, columnspan=3, sticky="w", pady=(4, 0))
        f = ttk.Frame(tab)
        f.grid(row=5, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Label(f, text="Marche/arrêt :").pack(side="left")
        self.toggle_label = ttk.Label(f, text=keys.label(self.profile["toggle_key"]), foreground=ACCENT)
        self.toggle_label.pack(side="left", padx=6)
        ttk.Button(f, text="Changer…", command=self.change_toggle).pack(side="left")
        self.toggle_hint = ttk.Label(f, text="", style="Muted.TLabel")
        self.toggle_hint.pack(side="left", padx=6)
        self.toggle_mode = tk.StringVar(value=self.profile["toggle_mode"])
        f = ttk.Frame(tab)
        f.grid(row=6, column=0, columnspan=3, sticky="w")
        for v, t in (("press", "1 appui"), ("double", "2 appuis rapides"), ("hold", "maintenir")):
            ttk.Radiobutton(f, text=t, value=v, variable=self.toggle_mode, command=self.set_toggle_mode).pack(side="left", padx=4)
        hold = f"{EMERGENCY_HOLD:.1f}".replace(".", ",")
        ttk.Label(tab, text=f"Arrêt d'urgence, toujours actif : Échap maintenue {hold} s, ou Ctrl+Alt+Suppr.\n"
                  "La manette se lie à la fenêtre où vous l'activez (ou à la première ouverte\naprès « Activer »). "
                  "Ailleurs rien n'est bloqué, et Alt+Tab marche toujours.",
                  style="Muted.TLabel", justify="left").grid(row=7, column=0, columnspan=3, sticky="w", pady=(4, 0))

    def _slider(self, parent, row, text, key, lo, hi, fmt="{:.2f}"):
        ttk.Label(parent, text=text).grid(row=row, column=0, sticky="w")
        val = ttk.Label(parent, text=fmt.format(self.profile[key]), width=5)
        val.grid(row=row, column=2, sticky="w")

        def changed(v):
            self.profile[key] = round(float(v), 2)
            val.configure(text=fmt.format(self.profile[key]))
            save_profile(self.profile)
        s = ttk.Scale(parent, from_=lo, to=hi, value=self.profile[key], command=changed, length=160)
        s.grid(row=row, column=1, sticky="w", padx=6)
        return s

    # --- actions -----------------------------------------------------------------------------------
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
        save_profile(self.profile)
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
        save_profile(self.profile)

    def set_toggle_mode(self):
        self.profile["toggle_mode"] = self.engine.toggle.mode = self.toggle_mode.get()
        save_profile(self.profile)

    def change_toggle(self):
        self.pending = "toggle"
        self.engine.captured, self.engine.capture = None, True
        self.toggle_hint.configure(text="Appuyez sur la touche voulue…")

    def set_convert(self):
        self.profile["mouse_convert"] = self.convert.get()
        save_profile(self.profile)

    def calc_text(self):
        p = self.profile
        sec = f"{p['stick_turn_time'] / p['mouse_cm360']:.2f}".replace(".", ",")
        fast = f"Au-delà de {p['mouse_cm360'] / p['stick_turn_time']:.0f} cm/s, "
        fast += (f"le stick reste à fond jusqu'à rattraper ({MOUSE_BACKLOG:.0f} s au plus)." if p["mouse_convert"]
                 else "le surplus est perdu (calcul coupé : le stick suit la vitesse).")
        return (f"1 cm de souris ({p['mouse_dpi'] / 2.54:.0f} points) = {360 / p['mouse_cm360']:.0f}° de caméra "
                f"= {sec} s de stick à fond.\n{fast}\nSecondes pour un tour : chronométrez "
                "un tour complet dans le jeu, stick à fond.")

    def set_layout(self):
        self.profile["layout"] = self.layout_kind.get()
        save_profile(self.profile)
        self.draw_keyboard()

    def set_block(self):
        self.profile["block_keys"] = self.block.get()
        save_profile(self.profile)

    def set_mouse(self):
        self.profile["mouse_stick"] = self.mouse_kind.get()
        save_profile(self.profile)

    def install_driver(self):
        self.btn_driver.configure(text="Installation… (validez la fenêtre Windows)", state="disabled")

        def run():
            try:
                code = driver.install()
                msg = None if driver.installed() else f"Pilote non installé (code {code})."
            except Exception as e:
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
        if pending == "toggle":
            ok = name in keys.USAGE and name != EMERGENCY_KEY
            if ok:
                self.profile["toggle_key"] = name
                save_profile(self.profile)
            self.toggle_label.configure(text=keys.label(self.profile["toggle_key"]))
            self.toggle_hint.configure(text="" if ok else "Échap est réservée à l'arrêt d'urgence."
                                       if name == EMERGENCY_KEY else "Choisissez une touche du clavier.")
            return
        if pending:  # a pad function waiting for its key
            self.profile["map"][name] = pending
            save_profile(self.profile)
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
        save_profile(self.profile)
        self.draw_keyboard()

    def unassign(self):
        if self.selected and self.profile["map"].pop(self.selected, None):
            save_profile(self.profile)
            self.target.set("")
            self.draw_keyboard()

    def quit(self):
        self.engine.stop()
        self.root.destroy()

    # --- drawing -----------------------------------------------------------------------------------
    def draw_keyboard(self):
        c = self.kcanvas
        c.delete("all")
        self.keymap, self.key_items = [], {}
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
        c.create_text(420, 212, text="Urgence : Échap maintenue " + f"{EMERGENCY_HOLD:.1f} s".replace(".", ","),
                      anchor="e", fill=MUTED, font=SMALL)

    def tick(self):
        e = self.engine
        e.ui_focused = ctypes.windll.user32.GetForegroundWindow() == int(self.root.wm_frame(), 16)
        if self.driver_done:
            self.driver_done = False
            if driver.installed():
                self.btn_driver.pack_forget()
            self.btn_driver.configure(text="Installer le pilote ViGEmBus…", state="normal")
        if e.captured:
            name, e.captured = e.captured, None
            self.got_key(name)
        if self.layout_name() != self.drawn_layout:
            self.draw_keyboard()
        for name, items in self.key_items.items():
            v = e.values.get(name, 0.0)
            for r in items:
                self.kcanvas.itemconfigure(r, fill=mix(SURF, ACCENT, 0.15 + 0.6 * v) if v > 0 else SURF)
        self.draw_pad()
        kb = (f"{e.kb.name} · analogique {e.analog_hz:.0f} Hz · manette {e.hz:.0f} Hz" if e.kb
              else f"Clavier standard · tout ou rien · {e.hz:.0f} Hz")
        pad = ("Manette active" if e.active else "Manette inactive") + (f" · {e.pad_error}" if e.pad_error else "")
        if e.notice and not e.active:
            pad += f" · coupée : {e.notice}"
        if e.active:
            pad += f" · liée à « {e.bound_title[:28]} »" if e.bound_pid else " · se liera à la prochaine fenêtre ouverte"
        self.status.configure(text=f"{kb}   |   {pad}")
        self.calc.configure(text=self.calc_text())
        self.btn_active.configure(text="Désactiver la manette" if e.active else "Activer la manette")
        self.root.after(33, self.tick)


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
