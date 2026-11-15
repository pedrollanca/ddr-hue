"""One-time controller capture using MAME's own input provider and saved device IDs."""
import os
import queue
import re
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
CAPTURE = Path(__file__).with_name("CaptureInputs.lua")
SHARED = Path(__file__).with_name("SharedInputs.lua")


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


class Capture:
    def __init__(self, executable, game):
        import mame

        if not mame.SET_NAME.fullmatch(game):
            raise ValueError("Select a DDR game for the capture window.")
        exe = Path(executable).resolve(strict=True)
        self.folder = tempfile.TemporaryDirectory(prefix="ddr-hue-capture-")
        self.directory = Path(self.folder.name)
        self.events = queue.SimpleQueue()
        env = dict(os.environ, DDR_CAPTURE_DIR=str(self.directory))
        try:
            self.process = subprocess.Popen([
                str(exe), game, "-joystick", "-window", "-nomaximize", "-resolution", "640x480",
                "-skip_gameinfo", "-noautosave", "-nowriteconfig", "-sound", "none",
                "-output", "none", "-cfg_directory", str(self.directory / "cfg"),
                "-nvram_directory", str(self.directory / "nvram"),
                "-autoboot_script", str(CAPTURE),
            ], cwd=exe.parent, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                creationflags=mame.NO_WINDOW)
        except OSError:
            self.folder.cleanup()
            raise
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()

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

    def arm(self, request, label, *, allow_skip=False):
        temporary = self.directory / "request.tmp"
        temporary.write_text(f"{request}\n{label}\n{int(allow_skip)}\n", encoding="ascii")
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
