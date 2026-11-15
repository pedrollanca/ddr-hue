"""Tk editor for reusable controller bindings."""
import time
import tkinter as tk
import uuid
from tkinter import ttk

from shared_controls import ACTIONS, Capture, guided_actions, normalized_binding
from ui_theme import BG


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
        self.capture_started = 0
        self.steps = []
        self.next_prompt = None
        self.job = None
        self.guided = False
        self.capture_layout = tk.StringVar(value=app.effective_layout())
        frame = ttk.Frame(self.window, padding=16)
        frame.pack(fill="both", expand=True)
        self.name = tk.StringVar(value=self.starting.get("name", ""))
        self.player = tk.StringVar(value=str(self.starting.get("player", 1)))
        self.device_id = self.starting.get("device", "")
        self.device_name = tk.StringVar(value=self.starting.get("device_name", "No controller captured yet"))
        ttk.Label(frame, text="Profile name").grid(row=0, column=0, sticky="w", pady=5)
        ttk.Entry(frame, textvariable=self.name, width=34).grid(row=0, column=1, sticky="ew")
        ttk.Label(frame, text="Cabinet player").grid(row=1, column=0, sticky="w")
        ttk.Combobox(frame, values=("1", "2"), textvariable=self.player,
                     state="readonly", width=6).grid(row=1, column=1, sticky="w")
        ttk.Label(frame, textvariable=self.device_name).grid(row=2, column=0, columnspan=3, sticky="w", pady=8)
        self.status = tk.StringVar(value="Start guided capture, then stay in MAME until the prompts finish. F8 skips a binding.")
        ttk.Label(frame, textvariable=self.status, wraplength=485).grid(row=3, column=0, columnspan=4, sticky="w")
        self.mappings = {action: tk.StringVar(value=self.starting.get("bindings", {}).get(action, ""))
                         for action in ACTIONS}
        self.buttons = []
        for row, action in enumerate(ACTIONS, 4):
            variable = self.mappings[action]
            ttk.Label(frame, text=action).grid(row=row, column=0, sticky="w", pady=3)
            ttk.Label(frame, textvariable=variable, width=29).grid(row=row, column=1, sticky="w", padx=8)
            button = ttk.Button(frame, text="Capture", state="disabled", command=lambda a=action: self.arm(a))
            button.grid(row=row, column=2, padx=4, sticky="ew")
            self.buttons.append(button)
            ttk.Button(frame, text="Clear", command=lambda v=variable: v.set("")).grid(row=row, column=3)
        footer = ttk.Frame(frame)
        footer.grid(row=14, column=0, columnspan=4, sticky="ew", pady=(12, 0))
        self.form_layout = ttk.Combobox(footer, values=("Standard", "Solo"), textvariable=self.capture_layout,
                                        state="readonly", width=10)
        self.form_layout.pack(side="left", padx=(0, 7))
        self.wizard = ttk.Button(footer, text="Start guided capture", style="Primary.TButton",
                                 command=lambda: self.open_capture(guided=True))
        self.wizard.pack(side="left")
        self.open_button = ttk.Button(footer, text="Manual capture", command=self.open_capture)
        self.open_button.pack(side="left", padx=7)
        ttk.Button(frame, text="Save profile", command=self.save).grid(row=15, column=3, sticky="e", pady=8)

    def open_capture(self, guided=False):
        selected = self.app.catalog.get(self.app.game.get())
        process = self.app.session.process
        if process and process.poll() is None:
            self.status.set("Close the current MAME game before opening the capture window.")
            return
        if not selected or self.app.catalog_exe != self.app.config["mame"]:
            self.status.set("Choose any detected DDR game in the main window first.")
            return
        try:
            self.capture = Capture(self.app.config["mame"], selected)
        except (OSError, ValueError) as error:
            self.status.set(str(error))
            return
        self.guided = guided
        self.capture_started = time.monotonic()
        self.devices.clear()
        self.open_button.state(["disabled"])
        self.wizard.state(["disabled"])
        self.status.set("Starting MAME's capture window. Accept any ROM warning there if prompted.")
        self.poll()

    def start_wizard(self):
        self.steps = list(guided_actions(self.capture_layout.get() == "Solo"))
        self.arm(self.steps.pop(0), wizard=True)

    def arm(self, action, wizard=False):
        if not wizard:
            self.steps.clear()
            self.next_prompt = None
        try:
            request = uuid.uuid4().hex
            self.capture.arm(request, action, allow_skip=wizard)
            self.pending = request, action, time.monotonic() + 18
            hint = " or press F8 to skip" if wizard else ""
            self.status.set(f"In MAME, press or step on {action}{hint}.")
        except OSError as error:
            if self.guided:
                self.close_capture()
            self.status.set(str(error))

    def accept(self, request, token):
        if not self.pending or request != self.pending[0]:
            return
        _, action, _ = self.pending
        self.pending = None
        if token == "SKIP" and self.guided:
            self.advance(f"{action} skipped")
            return
        try:
            value, device, name = normalized_binding(token, self.devices)
            if device and self.device_id and device.casefold() != self.device_id.casefold():
                raise ValueError("That input came from another device. Use a separate profile for that controller.")
        except ValueError as error:
            self.status.set(str(error))
            return
        if device:
            self.device_id = device
            self.device_name.set(name)
            if not self.name.get().strip():
                self.name.set(name)
        self.mappings[action].set(value)
        self.advance(f"{action} captured")

    def advance(self, message):
        if self.steps:
            self.next_prompt = time.monotonic() + 0.65
            self.status.set(message + ". Release the input and wait for the next prompt.")
        elif self.guided:
            self.close_capture()
            self.window.lift()
            self.status.set("Guided capture finished. Review the bindings and click Save profile.")
        else:
            self.status.set(message + ". Pick another input or save.")

    def poll(self):
        import queue

        self.job = None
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
                    for button in self.buttons:
                        button.state(["!disabled"])
                    names = ", ".join(name for _, name in self.devices.values())
                    self.status.set(f"Detected: {names}. Choose Capture beside an input." if names else
                                    "MAME sees no joystick. Keyboard input is available.")
            elif kind == "capture":
                self.accept(*values)
                if not self.capture:
                    return
            elif kind in ("closed", "error"):
                self.close_capture()
                self.status.set(values[0] if values else "MAME capture closed. Reopen it to capture more inputs.")
                return
        now = time.monotonic()
        if self.next_prompt is not None and now >= self.next_prompt:
            self.next_prompt = None
            self.arm(self.steps.pop(0), wizard=True)
        if self.pending and now > self.pending[2]:
            if self.guided:
                self.close_capture()
                self.status.set("An input timed out. Captured bindings are kept. Resume with guided or manual capture.")
                return
            self.pending = None
            self.status.set("Capture timed out. Click Capture and focus the MAME window to try again.")
        if not self.ready and now - self.capture_started > 35:
            self.close_capture()
            self.status.set("MAME did not start capture. Check that this game runs and try again.")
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
        for button in self.buttons:
            button.state(["disabled"])
        self.open_button.state(["!disabled"])
        self.wizard.state(["!disabled"])
        self.guided = False
        self.steps.clear()
        self.next_prompt = None

    def close(self):
        self.close_capture()
        self.app.controller_editor = None
        self.window.destroy()
