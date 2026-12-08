"""Terrain d'essai 3D: a small wireframe scene that reads the pad state and turns exactly like a game set up with the
« Jeu » tab values (seconds per turn, stick dead zone, curve). It checks the mouse settings without a game: with the
defaults, 30 cm of mouse turn the view once (360°). Drawn with the tkinter canvas, no 3D library needed."""
import math
import threading
import time
import tkinter as tk

W, H = 640, 400
FOCAL = (W / 2) / math.tan(math.radians(90) / 2)  # 90° horizontal field of view
NEAR = 0.1
WALK = 4.0          # m/s with the left stick fully over
WALK_DEADZONE = 0.1
EYE = 1.7           # m


def response(x, y, deadzone, curve):
    """The game side of the stick: radial dead zone, rescaled to 0..1, then the curve exponent (1 = linear)."""
    m = math.hypot(x, y)
    if m <= deadzone:
        return 0.0, 0.0
    s = min(1.0, (m - deadzone) / (1.0 - deadzone)) ** curve
    return x / m * s, y / m * s


def _box(cx, cz, size, height):
    a, b = size / 2, height
    pts = [(cx + dx, y, cz + dz) for y in (0.0, b) for dx, dz in ((-a, -a), (a, -a), (a, a), (-a, a))]
    edges = [(i, (i + 1) % 4) for i in range(4)] + [(4 + i, 4 + (i + 1) % 4) for i in range(4)] + \
            [(i, i + 4) for i in range(4)]
    return [(pts[i], pts[j]) for i, j in edges]


def scene():
    """(floor and box segments, compass posts: (angle in degrees, foot, top))."""
    segs = []
    for v in range(-24, 25, 3):
        segs.append(((v, 0.0, -24.0), (v, 0.0, 24.0)))
        segs.append(((-24.0, 0.0, v), (24.0, 0.0, v)))
    for cx, cz in ((5, 6), (-5, 6), (0, -7), (7, -3), (-8, -2)):
        segs += _box(cx, cz, 1.5, 1.5)
    posts = []
    for a in range(0, 360, 30):
        x, z = 10 * math.sin(math.radians(a)), 10 * math.cos(math.radians(a))
        posts.append((a, (x, 0.0, z), (x, 2.5, z)))
    return segs, posts


class Arena:
    """A Toplevel window. A thread integrates the pad state at about 500 Hz (as a game reads its pad every frame);
    draw() runs on the tk thread from the app tick."""

    def __init__(self, root, engine, colors, small):
        self.engine, self.c, self.small = engine, colors, small
        self.win = tk.Toplevel(root, bg=colors["BG"])
        self.win.title("kb2pad · terrain d'essai 3D")
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.canvas = tk.Canvas(self.win, width=W, height=H, bg=colors["BG"], highlightthickness=0)
        self.canvas.pack(padx=10, pady=(10, 4))
        tk.Label(self.win, bg=colors["BG"], fg=colors["MUTED"], font=small, justify="left",
                 text="Le terrain tourne comme un jeu réglé avec l'onglet Jeu. Activez la manette (votre touche "
                      "marche/arrêt), puis bougez la souris :\navec les réglages par défaut, 30 cm de souris = un tour "
                      "(360°). Bouton Back / Share de la manette (Tab par défaut) : recentrer.").pack(padx=10, pady=(0, 10))
        self.segs, self.posts = scene()
        self.lock = threading.Lock()
        self.reset()
        self.alive = True
        threading.Thread(target=self._run, name="arena", daemon=True).start()

    def reset(self):
        with self.lock:
            self.yaw = self.pitch = self.turned = 0.0
            self.x = self.z = 0.0

    def _run(self):
        prev = time.perf_counter()
        while self.alive:
            time.sleep(0.002)
            now = time.perf_counter()
            dt, prev = now - prev, now
            p, s = self.engine.profile, self.engine.state
            if "BACK" in s.buttons:
                self.reset()
                continue
            rate = 360.0 / p["stick_turn_time"]
            curve = p["game_curve_exp"] if p["game_curve"] == "expo" else 1.0
            rx, ry = response(s.rx, s.ry, p["mouse_antideadzone"], curve)
            lx, ly = response(s.lx, s.ly, WALK_DEADZONE, 1.0)
            with self.lock:
                self.yaw = (self.yaw + rx * rate * dt) % 360.0
                self.turned += rx * rate * dt
                self.pitch = max(-85.0, min(85.0, self.pitch + ry * rate * dt))
                yr = math.radians(self.yaw)
                self.x += (ly * math.sin(yr) + lx * math.cos(yr)) * WALK * dt
                self.z += (ly * math.cos(yr) - lx * math.sin(yr)) * WALK * dt

    def _project(self, a, b, view):
        """Segment a-b in screen coordinates, clipped at the near plane; None if behind the camera."""
        pa, pb = view(a), view(b)
        if pa[2] < NEAR and pb[2] < NEAR:
            return None
        if pa[2] < NEAR or pb[2] < NEAR:
            if pa[2] < NEAR:
                pa, pb = pb, pa
            t = (pa[2] - NEAR) / (pa[2] - pb[2])
            pb = tuple(u + (v - u) * t for u, v in zip(pa, pb))
        return [W / 2 + FOCAL * pa[0] / pa[2], H / 2 - FOCAL * pa[1] / pa[2],
                W / 2 + FOCAL * pb[0] / pb[2], H / 2 - FOCAL * pb[1] / pb[2]]

    def draw(self):
        with self.lock:
            yaw, pitch, turned, cx, cz = self.yaw, self.pitch, self.turned, self.x, self.z
        yr, pr = math.radians(yaw), math.radians(pitch)
        sy, cy, sp, cp = math.sin(yr), math.cos(yr), math.sin(pr), math.cos(pr)

        def view(pt):
            dx, dy, dz = pt[0] - cx, pt[1] - EYE, pt[2] - cz
            x, z = dx * cy - dz * sy, dx * sy + dz * cy
            return x, dy * cp - z * sp, dy * sp + z * cp

        c, col = self.canvas, self.c
        c.delete("all")
        for a, b in self.segs:
            line = self._project(a, b, view)
            if line:
                c.create_line(*line, fill=col["BORDER"] if a[1] == 0 and b[1] == 0 else col["ACCENT2"])
        for angle, foot, top in self.posts:
            line = self._project(foot, top, view)
            if line:
                hue = col["ACCENT"] if angle == 0 else col["TEXT"]
                c.create_line(*line, fill=hue, width=3)
                c.create_text(line[2], line[3] - 10, text=f"{angle}°", fill=hue, font=self.small)
        c.create_line(W / 2 - 8, H / 2, W / 2 + 8, H / 2, fill=col["TEXT"])
        c.create_line(W / 2, H / 2 - 8, W / 2, H / 2 + 8, fill=col["TEXT"])
        p, s = self.engine.profile, self.engine.state
        curve = f"exponentielle {p['game_curve_exp']:.1f}" if p["game_curve"] == "expo" else "linéaire"
        hud = (f"Cap {yaw:5.1f}° · tangage {pitch:+5.1f}° · rotation cumulée {turned:+7.1f}° "
               f"({turned / 360:+.2f} tour)").replace(".", ",")
        c.create_text(10, 10, anchor="nw", text=hud, fill=col["TEXT"], font=self.small)
        game = (f"Jeu simulé : {p['stick_turn_time']:.1f} s par tour, zone morte {p['mouse_antideadzone']:.2f}, "
                f"courbe {curve} · stick droit {s.rx:+.2f} {s.ry:+.2f}").replace(".", ",")
        c.create_text(10, 28, anchor="nw", text=game, fill=col["MUTED"], font=self.small)
        state = "Manette active : envoyé au jeu" if self.engine.active else "Manette inactive : aperçu seulement"
        c.create_text(10, H - 10, anchor="sw", text=state, fill=col["ACCENT"] if self.engine.active else col["MUTED"],
                      font=self.small)

    def close(self):
        self.alive = False
        self.win.destroy()
