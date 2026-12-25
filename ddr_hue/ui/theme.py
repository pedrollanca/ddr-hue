"""A shared dark theme for the Windows desktop UI."""
from tkinter import ttk

BG = "#101722"
PANEL = "#162131"
FIELD = "#1c293a"
CONTROL = "#26384e"
HOVER = "#354e69"
BORDER = "#354861"
TEXT = "#edf4ff"
MUTED = "#aebfd3"
DISABLED = "#8295ac"
ACCENT = "#167355"
ACCENT_HOVER = "#1a8866"
HIGHLIGHT = "#58e3b2"


def apply(root):
    root.configure(bg=BG)
    root.option_add("*Font", ("Segoe UI", 10))
    root.option_add("*TCombobox*Listbox.background", FIELD)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=BG, foreground=TEXT, bordercolor=BORDER,
                    lightcolor=BORDER, darkcolor=BORDER, focuscolor=HIGHLIGHT)
    style.configure("TFrame", background=BG)
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Heading.TLabel", font=("Segoe UI", 11, "bold"))
    style.configure("Launch.TFrame", background=PANEL)
    style.configure("Launch.TLabel", background=PANEL, foreground=TEXT, font=("Segoe UI", 10, "bold"))
    style.configure("LaunchStatus.TLabel", background=PANEL, foreground=MUTED)
    style.configure("TLabelframe", background=BG, bordercolor=BORDER)
    style.configure("TLabelframe.Label", background=BG, foreground=TEXT, font=("Segoe UI", 11, "bold"))
    style.configure("TButton", background=CONTROL, foreground=TEXT, padding=(10, 6), borderwidth=1)
    style.map("TButton", background=[("disabled", PANEL), ("pressed", BG), ("active", HOVER)],
              foreground=[("disabled", DISABLED)])
    style.configure("Primary.TButton", background=ACCENT, foreground="#ffffff",
                    bordercolor=ACCENT, padding=(12, 6))
    style.map("Primary.TButton", background=[("disabled", PANEL), ("pressed", ACCENT), ("active", ACCENT_HOVER)])
    for widget in ("TEntry", "TCombobox"):
        style.configure(widget, padding=6, fieldbackground=FIELD, background=CONTROL,
                        foreground=TEXT, arrowcolor=TEXT, insertcolor=TEXT)
        style.map(widget, fieldbackground=[("readonly", FIELD), ("disabled", PANEL)],
                  foreground=[("readonly", TEXT), ("disabled", DISABLED)],
                  bordercolor=[("focus", HIGHLIGHT)])
    style.configure("TCheckbutton", indicatorbackground=FIELD, indicatorforeground=TEXT)
    style.map("TCheckbutton", background=[("active", BG)], indicatorbackground=[("selected", ACCENT)])
    style.configure("Treeview", rowheight=28, background=PANEL, fieldbackground=PANEL,
                    foreground=TEXT, borderwidth=1)
    style.map("Treeview", background=[("selected", ACCENT)], foreground=[("selected", "#ffffff")])
    style.configure("Treeview.Heading", background=CONTROL, foreground=TEXT,
                    font=("Segoe UI", 9, "bold"), padding=(7, 7))
    style.map("Treeview.Heading", background=[("active", HOVER)])
    style.configure("Vertical.TScrollbar", background=CONTROL, troughcolor=FIELD,
                    bordercolor=BORDER, lightcolor=CONTROL, darkcolor=CONTROL, arrowcolor=MUTED,
                    arrowsize=12, width=12)
    style.map("Vertical.TScrollbar", background=[("pressed", ACCENT), ("active", HOVER)])
