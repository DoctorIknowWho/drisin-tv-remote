"""Shows a pairing code on the laptop's screen (the TV). Started by remote.py.

Usage: python popup.py <6-digit code> <seconds>
Runs as its own process because GUI toolkits must own the main thread.
Colors match docs/style-guide.md.
"""
import sys
import time
import tkinter as tk
from tkinter import font as tkfont

code, seconds = sys.argv[1], int(sys.argv[2])
BG, SURFACE, FG, DIM, ACC = "#111318", "#1d2027", "#eceef3", "#8d93a1", "#5b8cff"

root = tk.Tk()
root.title("TV Remote - pairing code")
root.configure(bg=BG)
root.attributes("-topmost", True)
root.resizable(False, False)


def pick(*names):
    available = set(tkfont.families(root))
    return next((n for n in names if n in available), "TkDefaultFont")


SANS = pick("Segoe UI", "SF Pro Display", "Helvetica Neue", "Helvetica", "Cantarell", "DejaVu Sans")
MONO = pick("Cascadia Mono", "Consolas", "SF Mono", "Menlo", "DejaVu Sans Mono")

body = tk.Frame(root, bg=BG)
body.pack(padx=72, pady=(44, 40))

tk.Label(body, text="TV REMOTE", bg=BG, fg=ACC, font=(SANS, 16, "bold")).pack()
tk.Label(body, text="Pair your phone", bg=BG, fg=FG, font=(SANS, 34, "bold")).pack(pady=(6, 28))

digits = tk.Frame(body, bg=BG)
digits.pack()
for i, d in enumerate(code):
    box = tk.Frame(digits, bg=SURFACE)
    box.pack(side="left", padx=(36 if i == 3 else 6, 6))
    tk.Label(box, text=d, bg=SURFACE, fg=FG, font=(MONO, 96, "bold")).pack(padx=20, pady=4)

tk.Label(body, text="Type this code on your phone.", bg=BG, fg=FG,
         font=(SANS, 20)).pack(pady=(30, 4))
tk.Label(body, text="Didn't ask for a code? Press Esc to close this window.", bg=BG, fg=DIM,
         font=(SANS, 15)).pack()

root.update_idletasks()
bar_w = digits.winfo_reqwidth()
bar = tk.Canvas(body, width=bar_w, height=6, bg=SURFACE, highlightthickness=0)
bar.pack(pady=(28, 8))
fill = bar.create_rectangle(0, 0, bar_w, 6, fill=ACC, width=0)
timer = tk.Label(body, bg=BG, fg=DIM, font=(SANS, 14))
timer.pack()

end = time.monotonic() + seconds


def tick():
    left = end - time.monotonic()
    if left <= 0:
        root.destroy()
        return
    bar.coords(fill, 0, 0, bar_w * left / seconds, 6)
    s = int(left + 0.999)
    timer.config(text=f"Expires in {s // 60}:{s % 60:02d}")
    root.after(200, tick)


root.update_idletasks()
w, h = root.winfo_width(), root.winfo_height()
root.geometry(f"+{(root.winfo_screenwidth() - w) // 2}+{(root.winfo_screenheight() - h) // 2}")
root.bind("<Escape>", lambda e: root.destroy())
tick()
root.mainloop()
