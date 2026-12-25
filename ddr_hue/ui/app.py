"""Windows Tk frontend for MAME and Hue Entertainment."""
from __future__ import annotations

import argparse
import socket
import subprocess
import threading
import time
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

from ddr_hue import __version__, hue
from ddr_hue.lighting_demo import Demo, ManualTest, colors_for_step
from ddr_hue.mame import core as mame
from ddr_hue.mame.cabinets import LAYOUTS, cabinet_layout
from ddr_hue.mame.controller_profiles import profile_directory
from ddr_hue.settings import (
    DATA_DIR,
    DEFAULTS,
    LEGACY_DATA_DIR,
    MODES,
    PAIRING_FILE,
    SETTINGS_FILE,
    light_rgb,
    load,
    migrate_local_data,
    new_light,
    save,
    validate_light,
)
from ddr_hue.ui import theme as ui_theme
from ddr_hue.ui.cabinet_view import Cabinet
from ddr_hue.ui.controller_editor import ControllerEditor


class MameSession:
    def __init__(self):
        self.process = None
        self.values = {}
        self.last_frame = 0.0
        self.error = ""
        self.shared_status = ""
        self.remote = {}
        self.network_status = "Waiting for MAME"
        self.stop = threading.Event()
        self.host = "127.0.0.1"

    def attach(self):
        while not self.stop.is_set():
            host = self.host
            try:
                with socket.create_connection((host, 8000), timeout=1) as conn:
                    self.network_status = f"Connected to {host}:8000"
                    conn.settimeout(0.5)
                    records = mame.NetworkRecords()
                    while not self.stop.is_set() and host == self.host:
                        try:
                            chunk = conn.recv(8192)
                        except TimeoutError:
                            continue
                        if not chunk:
                            break
                        records.feed(chunk)
                        self.remote = dict(records.values)
            except OSError:
                pass
            self.remote = {}
            self.network_status = f"Waiting for {self.host}:8000"
            self.stop.wait(0.75)

    def launch(self, executable, game, overlay, profile=None, shared_profiles=()):
        if self.process and self.process.poll() is None:
            raise RuntimeError("Close the current MAME game first.")
        self.values = {}
        self.last_frame = 0.0
        self.error = ""
        self.shared_status = ""
        process = self.process = mame.launch(executable, game, overlay, profile=profile, shared_profiles=shared_profiles)

        def read_frames():
            try:
                with process.stdout as lines:
                    for line in lines:
                        if process is not self.process:
                            continue
                        if line.startswith(b"DDR-INPUT-APPLIED\t"):
                            fields = line.decode().split()
                            self.shared_status = f"{fields[1]} shared fields mapped" if fields[1] != "0" else "no matching shared inputs"
                        elif line.startswith(b"DDR-INPUT-ERROR\t"):
                            self.shared_status = "shared input mapping failed"
                        else:
                            values = mame.snapshot(line)
                            if values is not None:
                                self.values = values
                                self.last_frame = time.monotonic()
            finally:
                if process.ddr_input_folder:
                    process.ddr_input_folder.cleanup()

        def read_errors():
            with process.stderr as lines:
                for line in lines:
                    if process is self.process and line.strip():
                        self.error = line.decode(errors="replace").strip()

        for reader in (read_frames, read_errors):
            threading.Thread(target=reader, daemon=True).start()


class App:
    def __init__(self, root, *, smoke=False):
        self.root = root
        ui_theme.apply(root)
        self.root.title("DDR Hue")
        self.root.minsize(920, 650)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        if not smoke:
            migrate_local_data(DATA_DIR, LEGACY_DATA_DIR)
        self.config = load(SETTINGS_FILE, DEFAULTS) if not smoke else dict(DEFAULTS, lights=[], known_outputs={})
        self.credentials = load(PAIRING_FILE) if not smoke else {}
        self.legacy = (load(LEGACY_DATA_DIR / "PC.json")
                       if not smoke and not self.config.get("legacy_lights_migrated") else {})
        for new, old in (("mame", "Exe"), ("game", "Game"), ("host", "Host"), ("overlay", "Overlay"),
                         ("bridge", "Address"), ("area", "Area")):
            if old in self.legacy and not SETTINGS_FILE.exists():
                self.config[new] = self.legacy[old]
        self.session = MameSession()
        self.session.host = self.config["host"]
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ddr-io")
        self.pending = None
        self.stream = None
        self.areas = hue.saved_areas(self.config["area_cache"], self.config["bridge"])
        self.live = {}
        self.demo = None
        self.game_id = ""
        self.catalog = {}
        self.catalog_exe = ""
        self.light_rows = {}
        self.dirty_outputs = False
        self.closing = False
        self.error_reported = False
        self.health = {}
        self.next_preview = 0.0
        self.smoke = smoke
        self.controller_editor = None
        self.build()
        if not smoke:
            threading.Thread(target=self.session.attach, daemon=True).start()
            if self.config["mame"]:
                self.scan()
            if self.credentials.get("host") and self.credentials["host"] == self.config["bridge"]:
                self.root.after(150, self.restore_bridge)
        self.root.after(33, self.tick)

    def build(self):
        navigation = tk.Frame(self.root, bg=ui_theme.PANEL, padx=12, pady=8)
        self.page_name = tk.StringVar(value="Cabinet")
        for title, caption in (("Cabinet", "Cabinet & tests"), ("Lights", "Hue mappings"),
                               ("Controllers", "Controllers"), ("Setup", "Connections")):
            button = tk.Radiobutton(
                navigation, text=caption, value=title, variable=self.page_name,
                command=self.show_page, indicatoron=False, width=13, padx=5, pady=7,
                bg=ui_theme.CONTROL, fg=ui_theme.TEXT, activebackground=ui_theme.HOVER, activeforeground="#ffffff",
                selectcolor=ui_theme.ACCENT, highlightbackground=ui_theme.PANEL, highlightcolor=ui_theme.HIGHLIGHT,
                borderwidth=0, font=("Segoe UI", 10, "bold"),
            )
            button.pack(side="left", padx=(0, 7))
        controls = ttk.Frame(self.root, padding=(14, 10), style="Launch.TFrame")
        controls.pack(fill="x", padx=12, pady=(12, 8))
        controls.columnconfigure(0, weight=1)
        controls.columnconfigure(1, weight=1)
        ttk.Label(controls, text="DDR game", style="Launch.TLabel").grid(row=0, column=0, sticky="w")
        self.game = tk.StringVar(value="Choose MAME in Connections" if not self.config["mame"] else "")
        self.games = ttk.Combobox(controls, textvariable=self.game, state="readonly", width=46)
        self.games.grid(row=1, column=0, sticky="ew", padx=(0, 10), pady=(4, 0))
        overlay = self.config["overlay"]
        legacy_overlay = mame.FULL_CABINET_WITH_PADS if overlay is True else "Off"
        self.overlay = tk.StringVar(value=overlay if overlay in mame.ARTWORK_VIEWS else legacy_overlay)
        ttk.Label(controls, text="MAME overlay", style="Launch.TLabel").grid(row=0, column=1, sticky="w")
        overlay_picker = ttk.Combobox(controls, textvariable=self.overlay, state="readonly", width=24,
                                      values=("Off", *mame.ARTWORK_VIEWS))
        overlay_picker.grid(row=1, column=1, sticky="ew", padx=(0, 10), pady=(4, 0))
        overlay_picker.bind("<<ComboboxSelected>>", self.save_overlay)
        ttk.Button(controls, text="Launch MAME", command=self.launch, style="Primary.TButton").grid(
            row=1, column=2, sticky="ew", padx=(0, 8), pady=(4, 0))
        self.live_hue_label = tk.StringVar(value="Start live Hue")
        ttk.Button(controls, textvariable=self.live_hue_label, command=self.toggle_live_hue, width=15).grid(
            row=1, column=3, sticky="ew", pady=(4, 0))
        self.mame_status = tk.StringVar(value="MAME: choose an executable in Connections")
        self.hue_status = tk.StringVar(value="Hue: saved area available" if self.selected_area() else "Hue: choose an area in Connections")
        ttk.Label(controls, textvariable=self.mame_status, style="LaunchStatus.TLabel").grid(
            row=2, column=0, columnspan=4, sticky="w", pady=(8, 0))
        ttk.Label(controls, textvariable=self.hue_status, style="LaunchStatus.TLabel").grid(
            row=3, column=0, columnspan=4, sticky="w", pady=(2, 0))
        navigation.pack(fill="x", padx=12)
        area = ttk.Frame(self.root)
        area.pack(fill="both", expand=True, padx=12, pady=8)
        preview, lights, controls_tab, setup = (ttk.Frame(area, padding=10) for _ in range(4))
        self.pages = dict(Cabinet=preview, Lights=lights, Controllers=controls_tab, Setup=setup)
        self.show_page()
        self.build_controllers(controls_tab)
        toolbar = ttk.Frame(preview)
        toolbar.pack(fill="x", pady=(0, 8))
        ttk.Label(toolbar, text="Preview layout").pack(side="left", padx=(0, 8))
        preference = self.config["cabinet_layout"]
        self.layout_choice = tk.StringVar(value=preference if preference in LAYOUTS else "Auto")
        picker = ttk.Combobox(toolbar, textvariable=self.layout_choice, values=LAYOUTS,
                              state="readonly", width=13)
        picker.pack(side="left")
        picker.bind("<<ComboboxSelected>>", self.save_cabinet_layout)
        self.layout_status = tk.StringVar()
        ttk.Label(toolbar, textvariable=self.layout_status, style="Muted.TLabel").pack(side="left", padx=8)
        self.demo_label = tk.StringVar(value="Preview demo")
        self.test_label = tk.StringVar(value="Test Hue lights")
        self.manual_label = tk.StringVar(value="Manual Hue test")
        for label, action in ((self.manual_label, self.toggle_manual_test),
                              (self.test_label, self.toggle_hue_test), (self.demo_label, self.toggle_demo)):
            ttk.Button(toolbar, textvariable=label, command=action).pack(side="right", padx=(6, 0))
        self.cabinet = Cabinet(preview, on_lamp=self.toggle_test_lamp)
        self.cabinet.pack(side="left", fill="both", expand=True)
        raw = ttk.Frame(preview, padding=(10, 0, 0, 0))
        raw.pack(side="right", fill="y")
        outputs_panel = ttk.Frame(raw)
        outputs_panel.pack(fill="both", expand=True)
        self.outputs = ttk.Treeview(outputs_panel, columns=("value",), height=12)
        self.outputs.heading("#0", text="MAME output")
        self.outputs.heading("value", text="Value")
        self.outputs.column("#0", width=205)
        self.outputs.column("value", width=55, stretch=False)
        scroll = ttk.Scrollbar(outputs_panel, orient="vertical", command=self.outputs.yview)
        self.outputs.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.outputs.pack(fill="both", expand=True)
        self.channel_test = ttk.Frame(raw, padding=(0, 8, 0, 0))
        channel_header = ttk.Frame(self.channel_test)
        channel_header.pack(fill="x", pady=(0, 6))
        ttk.Label(channel_header, text="Direct channel check", style="Heading.TLabel").pack(side="left")
        ttk.Button(channel_header, text="All off", command=self.clear_manual_lights).pack(side="right")
        channel_body = ttk.Frame(self.channel_test)
        channel_body.pack(fill="x")
        self.test_channels = ttk.Treeview(channel_body, columns=("mode",), height=3, selectmode="browse")
        self.test_channels.heading("#0", text="Click a light to toggle")
        self.test_channels.heading("mode", text="Dim check")
        self.test_channels.column("#0", width=170)
        self.test_channels.column("mode", width=78, stretch=False)
        channel_scroll = ttk.Scrollbar(channel_body, orient="vertical", command=self.test_channels.yview)
        self.test_channels.configure(yscrollcommand=channel_scroll.set)
        channel_scroll.pack(side="right", fill="y")
        self.test_channels.pack(fill="both", expand=True)
        self.test_channels.bind("<ButtonRelease-1>", self.toggle_test_channel)
        self.test_channels.bind("<space>", self.toggle_test_channel)

        bar = ttk.Frame(lights)
        bar.pack(fill="x", pady=(0, 8))
        actions = (("Add a Hue light", self.edit_light), ("Edit mapping", self.edit_selected),
                   ("Remove mapping", self.remove_light), ("Check light status", self.check_lights))
        for text, action in actions:
            ttk.Button(bar, text=text, command=action).pack(side="left", padx=(0, 7))
        self.light_list = ttk.Treeview(lights, columns=("signals", "state"), selectmode="browse")
        for key, title, width in (("#0", "Light", 200), ("signals", "Assigned MAME signals", 350),
                                  ("state", "Bridge / preview", 220)):
            self.light_list.heading(key, text=title)
            self.light_list.column(key, width=width)
        self.light_list.pack(fill="both", expand=True)
        self.light_list.bind("<Double-1>", lambda _event: self.edit_selected())

        self.fields = {name: tk.StringVar(value=self.config[name]) for name in ("mame", "host", "bridge")}
        mame_settings = ttk.LabelFrame(setup, text="MAME", padding=(12, 8))
        mame_settings.pack(fill="x", pady=(0, 12))
        hue_settings = ttk.LabelFrame(setup, text="Philips Hue", padding=(12, 8))
        hue_settings.pack(fill="x", pady=(0, 12))
        for section in (mame_settings, hue_settings):
            section.columnconfigure(1, weight=1)
        fields = ((mame_settings, 0, "MAME executable", "mame"),
                  (mame_settings, 1, "MAME network host", "host"),
                  (hue_settings, 0, "Bridge IP address", "bridge"))
        for section, row, label, name in fields:
            ttk.Label(section, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=4)
            ttk.Entry(section, textvariable=self.fields[name], width=40).grid(row=row, column=1, sticky="ew")
        ttk.Button(mame_settings, text="Browse for MAME", command=self.browse).grid(
            row=0, column=2, padx=(8, 0), sticky="ew")
        ttk.Button(mame_settings, text="Rescan games", command=self.scan).grid(
            row=1, column=2, padx=(8, 0), sticky="ew")
        ttk.Button(hue_settings, text="Pair bridge", command=self.pair_bridge).grid(
            row=0, column=2, padx=(8, 0), sticky="ew")
        ttk.Label(hue_settings, text="Entertainment area").grid(row=1, column=0, sticky="w")
        self.area_name = tk.StringVar()
        self.area_picker = ttk.Combobox(hue_settings, textvariable=self.area_name, state="readonly")
        self.area_picker.grid(row=1, column=1, sticky="ew", pady=4)
        self.area_picker.bind("<<ComboboxSelected>>", self.select_area)
        self.show_areas()
        ttk.Button(hue_settings, text="Refresh areas", command=self.refresh_areas).grid(
            row=1, column=2, padx=(8, 0), sticky="ew")
        ttk.Label(hue_settings, style="Muted.TLabel", wraplength=610, text=(
            "Press the button on your Hue Bridge before pairing. Create an Entertainment area in the Hue app."
        )).grid(row=2, column=1, sticky="w", pady=5)
        ttk.Button(hue_settings, text="Reuse previous pairing", command=self.reuse_pairing).grid(
            row=3, column=1, sticky="w", pady=(2, 0))
        ttk.Button(setup, text="Save connections", command=self.save_setup, style="Primary.TButton").pack(anchor="w")

    def effective_layout(self):
        process = self.session.process
        if process and process.poll() is None:
            game = self.game_id
            title = next((name for name, identifier in self.catalog.items() if identifier == game), "")
        else:
            title = self.game.get()
            game = self.catalog.get(title, self.config["game"])
        return cabinet_layout(self.layout_choice.get(), game, title)

    def save_cabinet_layout(self, _event=None):
        self.config["cabinet_layout"] = self.layout_choice.get()
        if self.demo and not self.demo.physical:
            self.demo = Demo(self.config["lights"], time.monotonic(), solo=self.effective_layout() == "Solo")
        self.persist()

    def show_page(self):
        for page in self.pages.values():
            page.pack_forget()
        self.pages[self.page_name.get()].pack(fill="both", expand=True)

    def build_controllers(self, tab):
        row = ttk.Frame(tab)
        row.pack(fill="x", pady=(0, 12))
        ttk.Label(row, text="Use when launching").pack(side="left", padx=(0, 8))
        self.controller_profile = ttk.Combobox(row, state="readonly", width=31)
        self.controller_profile.pack(side="left", padx=(0, 8))
        self.controller_profile.bind("<<ComboboxSelected>>", self.save_controller_profile)
        ttk.Button(row, text="Capture a controller", command=self.open_controller_editor).pack(side="left")
        ttk.Button(row, text="Edit selected", command=self.edit_shared_controller).pack(side="left", padx=8)
        self.saved_controllers = ttk.Treeview(tab, show="headings", selectmode="browse",
                                              columns=("name", "device", "player", "bindings"), height=8)
        for key, label, width in (("name", "Profile", 170), ("device", "Controller recognized by MAME", 285),
                                  ("player", "Player", 70), ("bindings", "Captured inputs", 260)):
            self.saved_controllers.heading(key, text=label)
            self.saved_controllers.column(key, width=width, stretch=key in ("device", "bindings"))
        self.saved_controllers.pack(fill="x", pady=(0, 14))
        ttk.Label(tab, text=(
            "Capture a controller once. Use Auto-match controllers to apply saved profiles by device ID "
            "when each mix starts. Assign a second device to Player 2 to use both at once."
        ), wraplength=730).pack(anchor="w", pady=(0, 8))
        ttk.Label(tab, text=(
            "Capture the four arrows, then Start, Select or Coin as needed. Add Up-left and Up-right "
            "for six-panel Solo cabinets. Skipped controls keep their MAME assignments."
        ), wraplength=730).pack(anchor="w")
        self.refresh_controller_profiles()

    def refresh_controller_profiles(self):
        shared = self.config["shared_controllers"]
        legacy = self.config["profiles"]
        self.profile_options = [("defaults", "", "MAME defaults"), ("shared", "auto", "Auto-match controllers")]
        self.profile_options += [("shared", item["id"], item["name"]) for item in shared]
        self.profile_options += [("legacy", item["id"], f"{item['name']} (MAME config)") for item in legacy]
        self.controller_profile["values"] = [label for _, _, label in self.profile_options]
        active = (("shared", self.config["shared_profile"]) if self.config["shared_profile"]
                  else ("legacy", self.config["profile"]) if self.config["profile"] else ("defaults", ""))
        index = next((i for i, (kind, key, _) in enumerate(self.profile_options) if (kind, key) == active), 0)
        self.controller_profile.current(index)
        self.saved_controllers.delete(*self.saved_controllers.get_children())
        for profile in shared:
            self.saved_controllers.insert("", "end", iid=profile["id"], values=(
                profile["name"], profile["device_name"], profile["player"], ", ".join(profile["bindings"]),
            ))

    def save_controller_profile(self, _event=None):
        index = self.controller_profile.current()
        if index < 0:
            return
        kind, key, _ = self.profile_options[index]
        self.config["profile"] = key if kind == "legacy" else ""
        self.config["shared_profile"] = key if kind == "shared" else ""
        self.persist()

    def open_controller_editor(self, profile=None):
        if self.controller_editor:
            self.controller_editor.window.lift()
            return
        self.controller_editor = ControllerEditor(self, profile)

    def edit_shared_controller(self):
        choice = self.saved_controllers.selection()
        if choice:
            profile = next(item for item in self.config["shared_controllers"] if item["id"] == choice[0])
            self.open_controller_editor(profile)

    def store_shared_controller(self, profile):
        updated = [item for item in self.config["shared_controllers"] if item["id"] != profile["id"]]
        self.config["shared_controllers"] = [profile, *updated]
        self.config["profile"] = ""
        self.config["shared_profile"] = "auto"
        self.persist()
        self.refresh_controller_profiles()

    def shared_profiles_for_launch(self):
        choice = self.config["shared_profile"]
        if choice == "auto":
            # Prefer identified, connected gamepads. Keyboard-only profiles are fallbacks per player.
            return sorted(self.config["shared_controllers"], key=lambda item: not item["device"])
        return [item for item in self.config["shared_controllers"] if item["id"] == choice]

    def fail(self, error):
        messagebox.showerror("DDR Hue", str(error), parent=self.root)

    def submit(self, task, done):
        if self.pending or self.closing or (self.demo and self.demo.physical):
            return False
        self.pending = self.worker.submit(task), done
        return True

    def persist(self):
        save(SETTINGS_FILE, self.config)
        self.dirty_outputs = False

    def browse(self):
        path = filedialog.askopenfilename(parent=self.root, filetypes=[("Executable", "*.exe")])
        if path:
            self.fields["mame"].set(path)
            self.save_setup()

    def save_overlay(self, _event=None):
        overlay = self.overlay.get()
        self.config["overlay"] = overlay if overlay in mame.ARTWORK_VIEWS else False
        self.persist()

    def save_setup(self):
        exe = self.fields["mame"].get().strip()
        if exe and not Path(exe).is_file():
            self.fail("Choose your MAME executable.")
            return
        host = self.fields["host"].get().strip() or "127.0.0.1"
        bridge = self.fields["bridge"].get().strip()
        if (self.stream or self.pending) and bridge != self.config["bridge"]:
            self.fail("Stop Hue before changing the bridge.")
            return
        if bridge != self.config["bridge"]:
            self.config["area"] = ""
            self.config["area_cache"] = {}
            self.areas = []
            self.show_areas()
            self.hue_status.set("Hue: select an area after pairing")
        self.config.update(mame=exe, host=host, bridge=bridge)
        self.session.host = host
        self.persist()
        self.scan()

    def scan(self):
        exe = self.config["mame"]
        if not exe:
            self.mame_status.set("MAME: choose an executable in Connections")
            return

        def show_games(result):
            if exe != self.config["mame"]:
                self.scan()
                return
            self.catalog_exe = exe
            self.catalog = {f"{title} [{key}]": key for key, title in result}
            self.games["values"] = list(self.catalog)
            selection = next((name for name, key in self.catalog.items() if key == self.config["game"]), "")
            self.game.set(selection or next(iter(self.catalog), ""))
            self.mame_status.set(f"MAME: {len(result)} DDR / Dancing Stage sets found")

        self.submit(lambda: mame.catalog(exe), show_games)

    def launch(self):
        if self.demo and self.demo.physical:
            self.fail("Stop the Hue test before launching MAME.")
            return
        if self.controller_editor and self.controller_editor.capture:
            self.fail("Close the controller capture window before launching a game.")
            return
        selected = self.catalog.get(self.game.get())
        if not selected or self.catalog_exe != self.config["mame"]:
            self.fail("Choose a DDR game first. If the list is empty, open Connections and select Rescan games.")
            return
        try:
            profile_id = self.config["profile"]
            profile = profile_directory(DATA_DIR / "controller-profiles", profile_id) if profile_id else None
            self.session.launch(self.config["mame"], selected, self.config["overlay"], profile=profile,
                                shared_profiles=self.shared_profiles_for_launch())
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            self.fail(error)
            return
        self.clear_demo()
        self.game_id = self.config["game"] = selected
        self.error_reported = False
        self.persist()

    def bridge(self):
        if not self.credentials or self.credentials.get("host") != self.fields["bridge"].get().strip():
            raise ValueError("Open Connections to pair the bridge or reuse a previous pairing.")
        return hue.Bridge(self.credentials["host"], self.credentials)

    def pair_bridge(self):
        self.change_pairing(False)

    def reuse_pairing(self):
        self.change_pairing(True)

    def change_pairing(self, legacy):
        if self.stream:
            self.fail("Stop Hue before changing the pairing.")
            return
        host = self.fields["bridge"].get().strip()
        exe = self.fields["mame"].get().strip()
        if legacy and not exe:
            self.fail("Choose the MAME executable from the original DDR installation first.")
            return

        def task():
            if legacy:
                return hue.import_legacy(exe, host, LEGACY_DATA_DIR / "Pairing.xml")
            return hue.Bridge.pair(host)

        def paired(keys):
            previous_host = self.config["bridge"]
            if previous_host and previous_host != keys["host"]:
                self.config["area"] = ""
                self.config["area_cache"] = {}
                self.areas = []
                self.show_areas()
            self.credentials = keys
            self.config["bridge"] = keys["host"]
            self.fields["bridge"].set(keys["host"])
            save(PAIRING_FILE, keys)
            self.persist()
            self.refresh_areas()

        if self.submit(task, paired):
            self.hue_status.set("Hue: checking pairing")

    def restore_bridge(self):
        if self.closing:
            return
        if self.pending:
            self.root.after(150, self.restore_bridge)
        else:
            self.refresh_areas(background=True)

    def show_areas(self):
        self.area_picker["values"] = [item.name for item in self.areas]
        index = next((i for i, area in enumerate(self.areas) if area.id == self.config["area"]), -1)
        if index >= 0:
            self.area_picker.current(index)
        else:
            self.area_name.set("")

    def refresh_areas(self, *, background=False):
        try:
            bridge = self.bridge()
        except ValueError as error:
            if not background:
                self.fail(error)
            return

        def fetch():
            try:
                return bridge.areas()
            except Exception:
                if background:
                    return None
                raise

        def refresh(areas):
            if bridge.host != self.fields["bridge"].get().strip():
                return
            if areas is None:
                self.hue_status.set("Hue: bridge offline | saved areas retained" if self.areas else "Hue: bridge unavailable")
                return
            self.areas = areas
            self.config["area_cache"] = hue.cache_areas(bridge.host, areas)
            self.show_areas()
            area = self.selected_area()
            if area:
                self.migrate_lights(area)
            self.persist()
            status = f"Hue: {area.name} | bridge authenticated" if area else f"Hue: {len(areas)} Entertainment areas found"
            if self.stream:
                status += " | streaming"
            self.hue_status.set(status)

        self.submit(fetch, refresh)

    def selected_area(self):
        return next((area for area in self.areas if area.id == self.config["area"]), None)

    def select_area(self, _event=None):
        index = self.area_picker.current()
        if index < 0:
            return
        if self.stream:
            self.fail("Stop Hue before changing the area.")
            current = self.selected_area()
            self.area_name.set(current.name if current else "")
            return
        area = self.areas[index]
        self.config["area"] = area.id
        self.hue_status.set(f"Hue: {area.name} selected")
        self.migrate_lights(area)
        self.persist()

    def migrate_lights(self, area):
        if self.config["lights"] or area.id != self.legacy.get("Area"):
            return
        for old, preset in (("Marquee", "Marquee"), ("Neon", "Blend")):
            rid = self.legacy.get(old)
            channel = next((ch for ch in area.channels if ch.target == f"{rid}:0"), None)
            if channel:
                light = new_light(channel.target, self.legacy.get(old + "Name", channel.name), preset)
                self.config["lights"].append(light)
        self.persist()
        self.legacy = {}

    def selected_light(self):
        selection = self.light_list.selection()
        return int(selection[0]) if selection else None

    def edit_selected(self):
        index = self.selected_light()
        if index is not None:
            self.edit_light(index)

    def edit_light(self, index=None):
        if self.stream:
            self.fail("Stop Hue before editing light assignments.")
            return
        area = self.selected_area()
        if area is None:
            self.fail("Open Connections, refresh Entertainment areas and choose an area.")
            return
        existing = self.config["lights"]
        used = {light["target"] for i, light in enumerate(existing) if i != index}
        targets = {ch.name: ch.target for ch in area.channels if ch.target not in used}
        if not targets:
            self.fail("Add another compatible light to the Hue Entertainment area and refresh.")
            return
        if index is None:
            preset = "Marquee" if not existing else "Blend" if len(existing) == 1 else "Single"
            data = new_light(name="", preset=preset)
        else:
            data = existing[index]
        dialog = tk.Toplevel(self.root)
        dialog.configure(bg=ui_theme.BG)
        dialog.title("Light assignment")
        dialog.transient(self.root)
        dialog.grab_set()
        frame = ttk.Frame(dialog, padding=14)
        frame.pack(fill="both", expand=True)
        values = {key: tk.StringVar(value=value) for key, value in data.items()}
        values["target"].set(next((name for name, key in targets.items() if key == data["target"]), ""))
        if not values["target"].get() and index is None:
            values["target"].set(next(iter(targets)))
        known = set(self.session.remote if not self.demo else {})
        if not self.demo:
            known.update(self.live)
        game_id = self.catalog.get(self.game.get(), "")
        known.update(self.config["known_outputs"].get(game_id, ()))
        known.update(self.config["known_outputs"].get(self.game_id, ()))
        signals = ("", *mame.SIGNALS, *(f"Raw: {name}" for name in sorted(known, key=str.casefold)))
        fields = (("Hue channel", "target", tuple(targets)), ("Label", "name", None),
                  ("Behavior", "mode", MODES), ("First signal", "first", signals),
                  ("Second signal", "second", signals), ("First color", "color_a", None),
                  ("First level %", "level_a", None), ("Second color", "color_b", None),
                  ("Second level %", "level_b", None))
        for row, (label, key, choices) in enumerate(fields):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=4, padx=(0, 12))
            if choices is not None:
                field = ttk.Combobox(frame, textvariable=values[key], values=choices, state="readonly", width=45)
            else:
                field = ttk.Entry(frame, textvariable=values[key], width=47)
            field.grid(row=row, column=1, sticky="ew")
            if key.startswith("color"):
                def pick(variable=values[key]):
                    color = colorchooser.askcolor(variable.get(), parent=dialog)[1]
                    if color:
                        variable.set(color)
                ttk.Button(frame, text="Pick", command=pick).grid(row=row, column=2, padx=6)

        def apply():
            item = {key: value.get().strip() for key, value in values.items()}
            try:
                if item["target"] not in targets:
                    raise ValueError("Choose a Hue channel.")
                if not item["first"] and not (item["second"] and item["mode"] != "Single"):
                    raise ValueError("Choose a MAME signal for this light.")
                item["target"] = targets[item["target"]]
                item["name"] = item["name"] or "Light"
                item["level_a"], item["level_b"] = int(item["level_a"]), int(item["level_b"])
                validate_light(item)
                updated = list(existing)
                if index is None:
                    updated.append(item)
                else:
                    updated[index] = item
                self.config["lights"] = updated
                self.persist()
            except (ValueError, OSError) as error:
                messagebox.showerror("Light assignment", str(error), parent=dialog)
                return
            dialog.destroy()

        ttk.Label(frame, wraplength=400, text=(
            "Named signals adapt to the active cabinet. Raw signals use the exact MAME output. "
            "In Marquee mode, the first and second levels are the one-input and two-input brightness."
        )).grid(row=len(fields), columnspan=3, sticky="w", pady=8)
        ttk.Button(frame, text="Save light", command=apply).grid(row=len(fields) + 1, column=1, sticky="e")

    def remove_light(self):
        if self.stream:
            self.fail("Stop Hue before editing light assignments.")
            return
        index = self.selected_light()
        if index is not None and messagebox.askyesno("Remove light", "Remove this light assignment?", parent=self.root):
            del self.config["lights"][index]
            self.persist()

    def start_hue(self, *, test=False, manual=False):
        if self.stream or self.pending:
            if test or manual:
                self.fail("Stop the current Hue stream or wait for the current request before testing.")
            return
        if self.demo:
            if not (test or manual):
                self.fail("Stop Demo before starting the MAME lighting stream.")
                return
            self.clear_demo()
        try:
            bridge = self.bridge()
            if not self.config["area"]:
                raise ValueError("Select an Entertainment area in Connections.")
            area = self.config["area"]
            targets = {light["target"] for light in self.config["lights"]}
            if not targets:
                raise ValueError("Add a light assignment first.")
        except ValueError as error:
            self.fail(error)
            return

        def streaming(stream):
            self.stream = stream
            if manual:
                self.cabinet.set_layout(self.effective_layout())
                self.demo = ManualTest(self.cabinet.lamps, self.config["lights"])
                self.manual_label.set("Stop manual test")
                self.cabinet.canvas.configure(cursor="hand2")
                self.channel_test.pack(fill="x")
                self.hue_status.set("Hue: manual test connected")
            elif test:
                self.demo = Demo(self.config["lights"], time.monotonic(), physical=True,
                                 solo=self.effective_layout() == "Solo")
                self.test_label.set("Stop Hue test")
                self.hue_status.set("Hue: live lighting test")
            else:
                self.live_hue_label.set("Stop live Hue")
                self.hue_status.set("Hue: Entertainment stream connected")

        if self.submit(lambda: hue.Stream(bridge, area, targets), streaming):
            self.hue_status.set("Hue: opening Entertainment stream")

    def stop_hue(self, *, reason="stopped"):
        if self.stream and not self.pending:
            stream, self.stream = self.stream, None
            if self.demo and self.demo.physical:
                self.clear_demo()
            if self.submit(stream.stop, lambda _: self.hue_status.set(f"Hue: {reason}")):
                self.live_hue_label.set("Start live Hue")
                self.hue_status.set("Hue: stopping")

    def toggle_live_hue(self):
        if self.pending:
            return
        if self.stream and self.demo:
            self.clear_demo()
            self.live_hue_label.set("Stop live Hue")
            self.hue_status.set("Hue: Entertainment stream connected")
        elif self.stream:
            self.stop_hue()
        else:
            if self.demo:
                self.clear_demo()
            self.start_hue()

    def toggle_hue_test(self):
        if isinstance(self.demo, Demo) and self.demo.physical:
            self.stop_hue(reason="test stopped")
        else:
            self.start_hue(test=True)

    def toggle_manual_test(self):
        if isinstance(self.demo, ManualTest):
            self.stop_hue(reason="manual test stopped")
        else:
            self.start_hue(manual=True)

    def toggle_test_lamp(self, name):
        if isinstance(self.demo, ManualTest):
            self.demo.toggle_lamp(name)
            self.next_preview = 0.0

    def toggle_test_channel(self, event):
        if not isinstance(self.demo, ManualTest):
            return
        if event.keysym == "space":
            items = self.test_channels.selection()
            target = items[0] if items else ""
        else:
            target = self.test_channels.identify_row(event.y)
        if target:
            self.demo.toggle_channel(target)
            self.next_preview = 0.0
        if event.keysym == "space":
            return "break"

    def clear_manual_lights(self):
        if isinstance(self.demo, ManualTest):
            self.demo.clear()
            self.next_preview = 0.0

    def clear_demo(self):
        if isinstance(self.demo, ManualTest):
            self.manual_label.set("Manual Hue test")
            self.cabinet.canvas.configure(cursor="")
            self.channel_test.pack_forget()
        self.demo = None
        self.demo_label.set("Preview demo")
        self.test_label.set("Test Hue lights")

    def check_lights(self):
        try:
            bridge = self.bridge()
        except ValueError as error:
            self.fail(error)
            return

        def update(state):
            self.health = state
            self.hue_status.set("Hue: bridge authenticated" +
                                (" | Entertainment stream connected" if self.stream else ""))

        self.submit(bridge.health, update)

    def toggle_demo(self):
        if self.stream or self.pending:
            return
        if self.demo:
            self.clear_demo()
        else:
            self.demo = Demo(self.config["lights"], time.monotonic(), solo=self.effective_layout() == "Solo")
            self.demo_label.set("Stop Demo")

    def demo_frame(self, now):
        frame = self.demo.frame(now)
        if frame is None:
            self.stop_hue(reason="test complete, Entertainment area released")
            return {}, None
        number, step, values = frame
        mode = "Hue test" if self.demo.physical else "Demo"
        self.mame_status.set(f"{mode} {number}/{len(self.demo.steps)} | {step.label}")
        return values, step

    def current_outputs(self):
        now = time.monotonic()
        process = self.session.process
        if process and process.poll() is None:
            if now - self.session.last_frame < 1:
                values = self.session.values
                status = f"MAME: {self.game_id} | {len(values)} output(s)"
                if self.session.shared_status:
                    status += " | " + self.session.shared_status
                self.mame_status.set(status)
                cached = self.config["known_outputs"].get(self.game_id, [])
                if not values.keys() <= set(cached):
                    self.config["known_outputs"][self.game_id] = sorted(set(cached) | values.keys())
                    self.dirty_outputs = True
                return values
            self.mame_status.set(f"MAME: {self.game_id} | waiting for lamp data. Dismiss any MAME startup screen.")
            return {}
        if self.dirty_outputs:
            self.persist()
        if process and process.returncode and not self.error_reported:
            self.error_reported = True
            self.fail(self.session.error or f"MAME exited with status {process.returncode}.")
        self.mame_status.set("MAME: " + self.session.network_status)
        return self.session.remote

    def update_preview(self, colors):
        layout = self.effective_layout()
        layout_changed = layout != self.cabinet.layout
        self.cabinet.set_layout(layout)
        self.layout_status.set("Single stage / six panels" if layout == "Solo" else "Two stages / four panels each")
        self.cabinet.update_signals(self.live)
        if isinstance(self.demo, ManualTest):
            if layout_changed:
                self.demo.set_lamps(self.cabinet.lamps)
            sync_rows(self.test_channels, [
                (light["target"], light["name"], ("On" if light["target"] in self.demo.direct else "Off",))
                for light in self.config["lights"]
            ])
        sync_rows(self.outputs, [(name, name, (value,)) for name, value in sorted(self.live.items())])
        rows = []
        for index, light in enumerate(self.config["lights"]):
            rgb = colors[light["target"]]
            text = " / ".join(filter(None, (light["first"], light["second"])))
            service = light["target"].split(":", 1)[0]
            status = self.health.get(service, "streaming" if self.stream else "preview")
            rows.append((str(index), light["name"], (text, f"{status} | #{bytes(rgb).hex().upper()}")))
        sync_rows(self.light_list, rows)

    def tick(self):
        if self.closing:
            return
        try:
            if self.pending and self.pending[0].done():
                future, done = self.pending
                self.pending = None
                try:
                    done(future.result())
                except Exception as error:
                    self.hue_status.set("Hue / MAME request failed")
                    self.fail(error)
            now = time.monotonic()
            lights = self.config["lights"]
            if isinstance(self.demo, ManualTest):
                self.live = self.demo.values()
                colors = self.demo.colors(lights, self.live)
                self.mame_status.set("Manual test | click a cabinet lamp or an assigned Hue channel")
            else:
                self.live, step = self.demo_frame(now) if self.demo else (self.current_outputs(), None)
                colors = (colors_for_step(lights, step, self.live) if step else
                          {light["target"]: light_rgb(light, self.live) for light in lights})
            if self.stream:
                if self.stream.connected:
                    self.stream.send(colors)
                else:
                    self.stop_hue(reason="stream lost")
            if now >= self.next_preview:
                self.update_preview(colors)
                self.next_preview = now + 0.10
        finally:
            self.root.after(33, self.tick)

    def close(self):
        self.closing = True
        if self.controller_editor:
            self.controller_editor.close()
        self.session.stop.set()
        if self.dirty_outputs:
            self.persist()
        stream, pending = self.stream, self.pending
        if stream:
            self.worker.submit(stream.stop)
        elif pending:
            def close_result(future):
                if not future.cancelled() and not future.exception():
                    result = future.result()
                    if isinstance(result, hue.Stream):
                        try:
                            result.stop()
                        except (OSError, RuntimeError):
                            pass
            pending[0].add_done_callback(close_result)
        self.worker.shutdown(wait=False)
        self.root.destroy()


def sync_rows(tree, rows):
    existing = set(tree.get_children())
    for key, label, values in rows:
        if key in existing:
            tree.item(key, text=label, values=values)
            existing.remove(key)
        else:
            tree.insert("", "end", iid=key, text=label, values=values)
    if existing:
        tree.delete(*existing)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"DDR Hue {__version__}")
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()
    root = tk.Tk()
    app = App(root, smoke=args.smoke_test)
    if args.smoke_test:
        try:
            assert app.controller_profile.get() == "MAME defaults"
            app.config["profiles"] = [{"id": "demo-profile", "name": "Test joystick"}]
            app.config["profile"] = "demo-profile"
            app.refresh_controller_profiles()
            assert app.controller_profile.get() == "Test joystick (MAME config)"
            app.page_name.set("Controllers")
            app.show_page()
            assert app.pages["Controllers"].winfo_manager() == "pack"
            assert not app.pages["Cabinet"].winfo_manager()
            app.open_controller_editor()
            assert "Up-left" in app.controller_editor.mappings
            assert app.controller_editor.capture_layout.get() == "Standard"
            app.controller_editor.close()
            app.page_name.set("Cabinet")
            app.show_page()
            app.toggle_demo()
            samples, step = app.demo_frame(app.demo.started + 3.0)
            assert step.label == "Both marquee lamps"
            assert samples["halogen 1"] == samples["halogen 2"] == 1
            app.live = samples
            app.update_preview({})
            root.update_idletasks()
            assert len(app.outputs.get_children()) == len(samples) > 10
            assert app.cabinet.canvas.coords(app.cabinet.lamps["P1 up"][0])[1] > app.cabinet.canvas.coords(app.cabinet.lamps["P1 Start"][0])[1]
            assert app.cabinet.canvas.coords(app.cabinet.lamps["Top neon"][0])[1] < app.cabinet.canvas.coords(app.cabinet.lamps["P1 Start"][0])[1]
            room = hue.Area("area-a", "Saved DDR", (hue.Channel(2, "speaker:0", "Speaker"),))
            app.config.update(bridge="192.0.2.3", area=room.id, area_cache=hue.cache_areas("192.0.2.3", [room]))
            app.areas = hue.saved_areas(app.config["area_cache"], app.config["bridge"])
            app.show_areas()
            assert app.area_name.get() == "Saved DDR" and app.selected_area() == room
            app.layout_choice.set("Solo")
            app.update_preview({})
            assert "P1 up-left" in app.cabinet.lamps and "P2 up" not in app.cabinet.lamps
            print("Tk window, cabinet positions and virtual outputs passed.")
        except Exception:
            app.close()
            raise
        root.after(100, app.close)
    root.mainloop()
