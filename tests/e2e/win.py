"""Test window for the end-to-end scripts (its own process, like a game or another app). Logs every key, click and
wheel notch it receives. Usage: win.py NAME X Y LOGFILE. Prints its window handle, closes itself after 90 s."""
import sys
import tkinter as tk

name, x, y, log = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
open(log, "w").close()
root = tk.Tk()
root.title(f"kb2pad essai : {name}")
root.geometry(f"300x200+{x}+{y}")
root.attributes("-topmost", True)
tk.Label(root, text=f"« {name} »\nessai kb2pad, ne pas toucher", font=("Segoe UI", 12)).pack(expand=True)


def got(text):
    with open(log, "a", encoding="utf-8") as f:
        f.write(text + "\n")


root.bind("<KeyPress>", lambda e: got(e.keysym))
root.bind("<MouseWheel>", lambda e: got("wheel_up" if e.delta > 0 else "wheel_down"))
root.bind("<ButtonPress>", lambda e: got(f"click{e.num}"))
root.update()
print(int(root.wm_frame(), 16), flush=True)
root.after(90000, root.destroy)
root.mainloop()
