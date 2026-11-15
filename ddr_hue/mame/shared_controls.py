"""One-time controller capture using MAME's own input provider and saved device IDs."""
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

ACTIONS = ("Up", "Down", "Left", "Right", "Up-left", "Up-right",
           "Start", "Select left", "Select right", "Coin")
def guided_actions(solo=False):
    return ACTIONS if solo else ACTIONS[:4] + ACTIONS[6:]


JOY_TOKEN = re.compile(r"JOYCODE_(\d+)_([A-Z0-9_]+)")
KEY_TOKEN = re.compile(r"KEYCODE_[A-Z0-9_]+")
CAPTURE = Path(__file__).with_name("assets") / "CaptureInputs.lua"
SHARED = Path(__file__).with_name("assets") / "SharedInputs.lua"


def normalized_binding(token, devices):
    if KEY_TOKEN.fullmatch(token):
        return token, "", ""
    match = JOY_TOKEN.fullmatch(token)
    if match and int(match[1]) in devices:
        device_id, name = devices[int(match[1])]
        if not device_id or sum(other.casefold() == device_id.casefold()
                                for other, _ in devices.values()) != 1:
            raise ValueError("MAME did not give this controller a unique ID. Try a different input provider.")
        return "JOY:" + match[2], device_id, name
    raise ValueError("MAME did not identify the controller for this input.")


def lua_string(value):
    # Decimal escapes keep IDs, Unicode and punctuation as data.
    return '"' + "".join(f"\\{byte:03d}" for byte in value.encode("utf-8")) + '"'


def write_profiles(path, profiles):
    lines = ["return {"]
    for profile in profiles:
        player = int(profile["player"])
        if player not in (1, 2):
            raise ValueError("Controller player must be 1 or 2.")
        lines.append(f"{{player={player}, device={lua_string(profile['device'])}, bindings={{")
        for action, token in profile["bindings"].items():
            if action in ACTIONS:
                lines.append(f"[{lua_string(action)}]={lua_string(token)},")
        lines.append("}},")
    lines.append("}")
    path.write_text("\n".join(lines), encoding="ascii")


def capture_command(exe, directory, usage, config):
    if re.search(r"(?m)^-background_input\s", usage):
        background = "-background_input"
    elif re.search(r"(?m)^-global_inputs\s", usage):
        background = "-global_inputs"
    else:
        raise ValueError("This MAME build has no Windows background input option.")
    args = [
        str(exe), "-noreadconfig", "-video", "none", "-sound", "none", background,
        "-joystick", "-noplugins", "-noconsole", "-output", "none", "-ui", "simple",
        "-nowriteconfig", "-noautosave", "-pluginspath", str(directory),
        "-rompath", str(directory / "roms"), "-cfg_directory", str(directory / "cfg"),
        "-nvram_directory", str(directory / "nvram"), "-inipath", str(directory),
    ]
    options = {"joystickprovider", "keyboardprovider", "joystick_map", "joystick_deadzone",
               "joystick_saturation", "joystick_threshold", "steadykey", "multikeyboard"}
    for line in config.splitlines():
        entry = line.split(maxsplit=1)
        if len(entry) != 2 or entry[0] not in options:
            continue
        key, value = entry[0], entry[1].strip().strip('"')
        if key in {"steadykey", "multikeyboard"}:
            args.append(("-" if value == "1" else "-no") + key)
        elif value:
            args += ["-" + key, value]
    return args


class Capture:
    def __init__(self, executable, game=""):
        from ddr_hue.mame import core as mame

        if game and not mame.SET_NAME.fullmatch(game):
            raise ValueError("Invalid MAME game name.")
        exe = Path(executable).resolve(strict=True)
        self.folder = tempfile.TemporaryDirectory(prefix="ddr-hue-capture-")
        self.directory = Path(self.folder.name)
        self.events = queue.SimpleQueue()
        self.focused = False
        env = dict(os.environ, DDR_CAPTURE_DIR=str(self.directory))
        try:
            usage = mame.query(exe, "-showusage")
            config = mame.query(exe, *([game] if game else []), "-showconfig")
            args = capture_command(exe, self.directory, usage, config)
            shutil.copyfile(CAPTURE, self.directory / "boot.lua")
            self.process = subprocess.Popen(
                args, cwd=exe.parent, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                creationflags=mame.NO_WINDOW,
            )
        except (OSError, ValueError, subprocess.SubprocessError):
            self.folder.cleanup()
            raise
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()

    def set_focus(self, enabled):
        if enabled == self.focused:
            return
        path = self.directory / "focused.txt"
        if enabled:
            path.touch()
        else:
            path.unlink(missing_ok=True)
        self.focused = enabled

    def read(self):
        with self.process.stdout as pipe:
            for line in pipe:
                fields = line.decode("utf-8", errors="replace").strip().split("\t")
                try:
                    if len(fields) == 4 and fields[0] == "DDR-DEVICE":
                        self.events.put(("device", int(fields[1]),
                                         bytes.fromhex(fields[2]).decode("utf-8", "replace"),
                                         bytes.fromhex(fields[3]).decode("utf-8", "replace")))
                    elif fields == ["DDR-CAPTURE-READY"]:
                        self.events.put(("ready",))
                    elif len(fields) == 3 and fields[0] == "DDR-CAPTURE":
                        self.events.put(("capture", fields[1], fields[2]))
                    elif "LUA ERROR" in fields[0]:
                        self.events.put(("error", fields[0]))
                except ValueError:
                    continue
        self.process.wait()
        self.events.put(("closed",))

    def arm(self, request, *, allow_skip=False):
        temporary = self.directory / "request.tmp"
        temporary.write_text(f"{request}\n{int(allow_skip)}\n", encoding="ascii")
        temporary.replace(self.directory / "request.txt")

    def close(self):
        if self.process.poll() is None:
            try:
                self.process.terminate()
            except ProcessLookupError:
                pass
        def cleanup():
            self.process.wait()
            self.reader.join(timeout=1)
            self.folder.cleanup()
        threading.Thread(target=cleanup, daemon=False).start()
