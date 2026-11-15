"""Selectable four-panel and six-panel cabinet preview."""
import re
import tkinter as tk
from tkinter import ttk

import mame
from ui_theme import ACCENT, BG, BORDER, HIGHLIGHT, MUTED, PANEL, TEXT

LAYOUTS = ("Auto", "Standard", "Solo")
SOLO_DIRECTIONS = ("up", "up-right", "right", "down", "left", "up-left")
STANDARD_DIRECTIONS = ("up", "right", "down", "left")


def cabinet_layout(preference, game="", title=""):
    if preference in ("Standard", "Solo"):
        return preference
    solo_title = re.search(r"\bsolo\b", title, re.IGNORECASE)
    return "Solo" if solo_title or game.startswith(("ddrs2k", "ddrsbm")) else "Standard"


class Cabinet(ttk.Frame):
    def __init__(self, parent, on_lamp=None):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, width=520, height=465, bg=PANEL, highlightthickness=1,
                                highlightbackground=BORDER)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self.redraw)
        self.lamps = {}
        self.item_names = {}
        self.on_lamp = on_lamp
        self.canvas.bind("<Button-1>", self.click_lamp)
        self.layout = "Standard"
        self.values = {}
        self.redraw()

    def set_layout(self, label):
        if self.layout != label:
            self.layout = label
            self.redraw()

    def redraw(self, _event=None):
        c = self.canvas
        c.delete("all")
        self.lamps.clear()
        self.item_names.clear()
        solo = self.layout == "Solo"
        left, right = (142, 378) if solo else (105, 415)
        c.create_rectangle(left, 17, right, 306, fill="#253348", outline="#6b88a6", width=2)
        c.create_rectangle(left + 36, 94, right - 36, 225, fill=BG, outline=BORDER, width=2)
        c.create_text(260, 158, text="SCREEN", fill=MUTED, font=("Segoe UI", 11))
        self.lamp("Top neon", left + 43, 28, right - 43, 49, "TOP NEON")
        self.lamp("Marquee left", left + 27, 56, 257, 82, "MARQUEE L")
        self.lamp("Marquee right", 263, 56, right - 27, 82, "MARQUEE R")
        for side, x in (("Left", left + 5), ("Right", right - 32)):
            self.lamp(f"{side} cabinet high", x, 107, x + 27, 144, "HI")
            self.lamp(f"{side} cabinet low", x, 178, x + 27, 215, "LO")
        if solo:
            self.lamp("P1 Start", 218, 235, 302, 257, "START")
        else:
            self.lamp("P1 Start", 155, 235, 229, 257, "P1 START")
            self.lamp("P2 Start", 291, 235, 365, 257, "P2 START")
        self.lamp("Woofer neon", left + 48, 269, right - 48, 294, "WOOFER")
        if solo:
            self.stage(1, 167, 186, solo=True)
        else:
            self.stage(1, 99, 145)
            self.stage(2, 276, 145)
        width, height = c.winfo_width(), c.winfo_height()
        scale = min(width / 520, height / 465) if width > 1 and height > 1 else 1
        c.scale("all", 0, 0, scale, scale)
        c.move("all", max(0, (width - 520 * scale) / 2), max(0, (height - 465 * scale) / 2))
        self.update_signals(self.values)

    def stage(self, player, x, width, solo=False):
        c, top = self.canvas, 319
        c.create_rectangle(x, top, x + width, 451, fill="#253348", outline="#6b88a6")
        center = x + width / 2
        positions = {"up": (center, 343, "↑"), "down": (center, 429, "↓"),
                     "left": (x + 31, 387, "←"), "right": (x + width - 31, 387, "→")}
        if solo:
            positions.update({"up-left": (x + 31, 343, "↖"), "up-right": (x + width - 31, 343, "↗")})
        for direction, (cx, cy, symbol) in positions.items():
            self.lamp(f"P{player} {direction}", cx - 19, cy - 15, cx + 19, cy + 15, symbol)
        c.create_text(center, 387, text=f"P{player}", fill=MUTED)

    def lamp(self, name, x1, y1, x2, y2, text):
        shape = self.canvas.create_rectangle(x1, y1, x2, y2, outline=BORDER)
        label = self.canvas.create_text((x1 + x2) / 2, (y1 + y2) / 2, text=text,
                                        font=("Segoe UI", 9, "bold"))
        self.lamps[name] = (shape, label)
        self.item_names[shape] = self.item_names[label] = name

    def click_lamp(self, _event):
        current = self.canvas.find_withtag("current")
        if self.on_lamp and current and current[0] in self.item_names:
            self.on_lamp(self.item_names[current[0]])

    def update_signals(self, values):
        self.values = values
        for name, (shape, label) in self.lamps.items():
            state = mame.signal(name, values)
            color = HIGHLIGHT if state else "#354c65" if state is False else "#1c293a"
            self.canvas.itemconfigure(shape, fill=color, outline=ACCENT if state else BORDER)
            self.canvas.itemconfigure(label, fill=BG if state else TEXT if state is False else MUTED)
