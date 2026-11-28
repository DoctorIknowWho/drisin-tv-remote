"""Shows a pairing code on the laptop's screen (the TV). Started by remote.py.

Usage: python popup.py <6-digit code> <seconds>
Runs as its own process because GUI toolkits must own the main thread.
"""
import sys
import tkinter as tk

code, seconds = sys.argv[1], int(sys.argv[2])
BG, FG, DIM = "#111318", "#e8eaf0", "#8a8f9c"

root = tk.Tk()
root.title("TV Remote - pairing code")
root.configure(bg=BG)
root.attributes("-topmost", True)
root.resizable(False, False)

tk.Label(root, text="Pairing code", bg=BG, fg=DIM, font=("Helvetica", 28)).pack(padx=80, pady=(40, 0))
tk.Label(root, text=f"{code[:3]} {code[3:]}", bg=BG, fg=FG,
         font=("Helvetica", 120, "bold")).pack(padx=80)
tk.Label(root, text="Enter this on your phone to pair it.\nDidn't request it? Just ignore this window.",
         bg=BG, fg=DIM, font=("Helvetica", 18), justify="center").pack(padx=80)
timer = tk.Label(root, bg=BG, fg=DIM, font=("Helvetica", 16))
timer.pack(pady=(12, 40))


def tick(left=seconds):
    if left <= 0:
        root.destroy()
        return
    timer.config(text=f"Expires in {left // 60}:{left % 60:02d}")
    root.after(1000, tick, left - 1)


root.update_idletasks()
w, h = root.winfo_width(), root.winfo_height()
root.geometry(f"+{(root.winfo_screenwidth() - w) // 2}+{(root.winfo_screenheight() - h) // 2}")
root.bind("<Escape>", lambda e: root.destroy())
tick()
root.mainloop()
