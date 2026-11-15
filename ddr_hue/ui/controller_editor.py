"""Tk editor for reusable controller bindings."""
import ctypes
import queue
import subprocess
import time
import tkinter as tk
import uuid
from ctypes import wintypes
from tkinter import ttk

from ddr_hue.mame.shared_controls import ACTIONS, Capture, guided_actions, normalized_binding
from ddr_hue.ui.theme import BG, HIGHLIGHT, MUTED, PANEL


def window_is_focused(window):
    if not hasattr(ctypes, "windll"):
        widget = window.focus_displayof()
        return widget is not None and widget.winfo_toplevel() == window
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
    user32.GetAncestor.restype = wintypes.HWND
    return user32.GetForegroundWindow() == user32.GetAncestor(window.winfo_id(), 2)


class ControllerEditor:
    def __init__(self, app, starting=None):
        self.app = app
        self.window = tk.Toplevel(app.root)
        self.window.title("Capture controller mapping")
        self.window.configure(bg=BG)
        self.window.transient(app.root)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.starting = starting or {}
        self.capture = None
        self.devices = {}
        self.ready = False
        self.pending = None
        self.armed = False
        self.capture_started = 0
        self.steps = []
        self.next_prompt = None
        self.job = None
        self.guided = False
        self.capture_layout = tk.StringVar(value=app.effective_layout())
        frame = ttk.Frame(self.window, padding=16)
        frame.pack(fill="both", expand=True)
        self.prompt = tk.StringVar(value="Controller capture")
        self.progress = tk.StringVar(value="Choose Standard or Solo, then start capturing.")
        self.capture_panel = tk.Frame(frame, bg=PANEL, padx=16, pady=10, takefocus=True)
        self.capture_panel.grid(row=0, column=0, columnspan=4, sticky="ew", pady=(0, 10))
        tk.Label(self.capture_panel, textvariable=self.prompt, bg=PANEL, fg=HIGHLIGHT,
                 font=("Segoe UI", 19, "bold"), anchor="w").pack(fill="x")
        tk.Label(self.capture_panel, textvariable=self.progress, bg=PANEL, fg=MUTED,
                 anchor="w", justify="left", wraplength=510).pack(fill="x")
        self.name = tk.StringVar(value=self.starting.get("name", ""))
        self.player = tk.StringVar(value=str(self.starting.get("player", 1)))
        self.device_id = self.starting.get("device", "")
        self.device_name = tk.StringVar(value=self.starting.get("device_name", "No controller captured yet"))
        ttk.Label(frame, text="Profile name").grid(row=1, column=0, sticky="w", pady=5)
        ttk.Entry(frame, textvariable=self.name, width=34).grid(row=1, column=1, sticky="ew")
        ttk.Label(frame, text="Cabinet player").grid(row=2, column=0, sticky="w")
        ttk.Combobox(frame, values=("1", "2"), textvariable=self.player,
                     state="readonly", width=6).grid(row=2, column=1, sticky="w")
        ttk.Label(frame, textvariable=self.device_name).grid(row=3, column=0, columnspan=3, sticky="w", pady=8)
        self.status = tk.StringVar(value="")
        ttk.Label(frame, textvariable=self.status, wraplength=485).grid(row=4, column=0, columnspan=4, sticky="w")
        self.mappings = {action: tk.StringVar(value=self.starting.get("bindings", {}).get(action, ""))
                         for action in ACTIONS}
        self.buttons = []
        for row, action in enumerate(ACTIONS, 5):
            variable = self.mappings[action]
            ttk.Label(frame, text=action).grid(row=row, column=0, sticky="w", pady=3)
            ttk.Label(frame, textvariable=variable, width=29).grid(row=row, column=1, sticky="w", padx=8)
            button = ttk.Button(frame, text="Capture", state="disabled", command=lambda a=action: self.arm(a))
            button.grid(row=row, column=2, padx=4, sticky="ew")
            self.buttons.append(button)
            ttk.Button(frame, text="Clear", command=lambda v=variable: v.set("")).grid(row=row, column=3)
        footer = ttk.Frame(frame)
        footer.grid(row=15, column=0, columnspan=4, sticky="ew", pady=(12, 0))
        self.form_layout = ttk.Combobox(footer, values=("Standard", "Solo"), textvariable=self.capture_layout,
                                        state="readonly", width=10)
        self.form_layout.pack(side="left", padx=(0, 7))
        self.wizard = ttk.Button(footer, text="Start guided capture", style="Primary.TButton",
                                 command=lambda: self.open_capture(guided=True))
        self.wizard.pack(side="left")
        self.open_button = ttk.Button(footer, text="Manual capture", command=self.open_capture)
        self.open_button.pack(side="left", padx=7)
        self.skip = ttk.Button(frame, text="Skip input", state="disabled", command=self.skip_input)
        self.skip.grid(row=16, column=0, columnspan=2, sticky="w", pady=8)
        self.stop = ttk.Button(frame, text="Stop capture", state="disabled", command=self.stop_input)
        self.stop.grid(row=16, column=2, sticky="e", pady=8)
        ttk.Button(frame, text="Save profile", command=self.save).grid(row=16, column=3, sticky="e", pady=8)
        self.window.bind("<F8>", self.skip_input)

    def open_capture(self, guided=False):
        selected = self.app.catalog.get(self.app.game.get(), "") if self.app.catalog_exe == self.app.config["mame"] else ""
        process = self.app.session.process
        if process and process.poll() is None:
            self.status.set("Close the current MAME game before starting capture.")
            return
        if not self.app.config["mame"]:
            self.status.set("Choose your MAME executable in Setup first.")
            return
        self.prompt.set("Getting input ready")
        self.progress.set("First input: Up" if guided else "Waiting for connected devices.")
        self.window.update_idletasks()
        try:
            self.capture = Capture(self.app.config["mame"], selected)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            self.prompt.set("Could not start capture")
            self.status.set(str(error))
            return
        self.guided = guided
        self.capture_started = time.monotonic()
        self.devices.clear()
        self.open_button.state(["disabled"])
        self.wizard.state(["disabled"])
        self.stop.state(["!disabled"])
        self.status.set("Waiting for input devices.")
        self.poll()

    def start_wizard(self):
        self.steps = list(guided_actions(self.capture_layout.get() == "Solo"))
        self.arm(self.steps.pop(0), wizard=True)

    def arm(self, action, wizard=False):
        if not wizard:
            self.steps.clear()
            self.next_prompt = None
        self.pending = uuid.uuid4().hex, action
        self.armed = False
        self.prompt.set(f"Press {action}")
        if wizard:
            total = len(guided_actions(self.capture_layout.get() == "Solo"))
            self.progress.set(f"Input {total - len(self.steps)} of {total}  |  F8 to skip")
            self.skip.state(["!disabled"])
        else:
            self.progress.set("Press the key, move the stick, or step on the pad.")
        self.status.set("")
        self.capture_panel.focus_set()
        self.window.update_idletasks()

    def skip_input(self, _event=None):
        if self.pending and self.guided:
            self.accept(self.pending[0], "SKIP")
            return "break"

    def stop_input(self):
        self.close_capture()
        self.prompt.set("Capture stopped")
        self.progress.set("Review the bindings or start capture again.")
        self.status.set("")

    def accept(self, request, token):
        if not self.pending or request != self.pending[0]:
            return
        _, action = self.pending
        self.pending = None
        self.armed = False
        self.skip.state(["disabled"])
        if token == "SKIP" and self.guided:
            self.advance(f"{action} skipped")
            return
        try:
            value, device, name = normalized_binding(token, self.devices)
            if device and self.device_id and device.casefold() != self.device_id.casefold():
                raise ValueError("That input came from another device. Use a separate profile for that controller.")
        except ValueError as error:
            self.status.set(str(error))
            if self.guided:
                self.steps.insert(0, action)
                self.next_prompt = time.monotonic() + 1.1
            return
        if device:
            self.device_id = device
            self.device_name.set(name)
            if not self.name.get().strip():
                self.name.set(name)
        self.mappings[action].set(value)
        self.advance(f"{action} captured")

    def advance(self, message):
        self.prompt.set(message)
        if self.steps:
            self.next_prompt = time.monotonic() + 0.65
            self.progress.set("Release the input and wait for the next prompt.")
        elif self.guided:
            self.close_capture()
            self.prompt.set("Capture complete")
            self.progress.set("Review the bindings and click Save profile.")
            self.status.set("")
        else:
            self.progress.set("Pick another input or save.")

    def poll(self):
        self.job = None
        focused = window_is_focused(self.window)
        try:
            self.capture.set_focus(focused and bool(self.pending) and self.armed)
        except OSError as error:
            self.stop_input()
            self.status.set(str(error))
            return
        while True:
            try:
                kind, *values = self.capture.events.get_nowait()
            except queue.Empty:
                break
            if kind == "device":
                self.devices[values[0]] = tuple(values[1:])
            elif kind == "ready":
                self.ready = True
                if self.guided:
                    self.start_wizard()
                else:
                    self.prompt.set("Choose an input")
                    self.progress.set("Click Capture beside the binding you want to change.")
                    for button in self.buttons:
                        button.state(["!disabled"])
                    names = ", ".join(name for _, name in self.devices.values())
                    self.status.set(f"Detected: {names}. Choose Capture beside an input." if names else
                                    "MAME sees no joystick. Keyboard input is available.")
            elif kind == "capture":
                if focused:
                    self.accept(*values)
                elif self.pending and values[0] == self.pending[0]:
                    self.armed = False
                if not self.capture:
                    return
            elif kind in ("closed", "error"):
                self.close_capture()
                self.prompt.set("Capture ended")
                self.status.set(values[0] if values else "MAME capture closed. Reopen it to capture more inputs.")
                return
        now = time.monotonic()
        if self.next_prompt is not None and now >= self.next_prompt:
            self.next_prompt = None
            self.arm(self.steps.pop(0), wizard=True)
        if focused and self.pending and not self.armed:
            try:
                self.capture.arm(self.pending[0], allow_skip=self.guided)
                self.capture.set_focus(True)
                self.armed = True
            except OSError as error:
                self.stop_input()
                self.status.set(str(error))
                return
        if not self.ready and now - self.capture_started > 15:
            self.close_capture()
            self.prompt.set("Could not start capture")
            self.status.set("MAME did not initialize background input. Check the executable and try again.")
            return
        self.job = self.window.after(80, self.poll)

    def save(self):
        name = self.name.get().strip()
        bindings = {key: value.get() for key, value in self.mappings.items() if value.get()}
        if not name or not bindings:
            self.status.set("Enter a name and capture at least one input.")
            return
        profiles = self.app.config["shared_controllers"]
        identifier = self.starting.get("id") or uuid.uuid4().hex
        if any(p["name"].casefold() == name.casefold() and p["id"] != identifier for p in profiles):
            self.status.set("A captured profile already uses that name.")
            return
        if not any(value.startswith("JOY:") for value in bindings.values()):
            self.device_id = ""
            self.device_name.set("Keyboard")
        profile = dict(id=identifier, name=name, player=int(self.player.get()), bindings=bindings,
                       device=self.device_id, device_name=self.device_name.get())
        self.app.store_shared_controller(profile)
        self.close()

    def close_capture(self):
        if self.job is not None:
            self.window.after_cancel(self.job)
            self.job = None
        if self.capture:
            self.capture.close()
            self.capture = None
        self.ready = False
        self.pending = None
        self.armed = False
        for button in self.buttons:
            button.state(["disabled"])
        self.open_button.state(["!disabled"])
        self.wizard.state(["!disabled"])
        self.skip.state(["disabled"])
        self.stop.state(["disabled"])
        self.guided = False
        self.steps.clear()
        self.next_prompt = None

    def close(self):
        self.close_capture()
        self.app.controller_editor = None
        self.window.destroy()
