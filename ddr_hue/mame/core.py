"""MAME catalog, output capture, and cabinet-independent signal bindings."""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path

SNAPSHOT = Path(__file__).with_name("assets") / "Snapshot.lua"
FULL_CABINET_WITH_PADS = "Full cabinet (with pads)"
ARTWORK_VIEWS = {
    FULL_CABINET_WITH_PADS: "DDR System 573 Cabinet Lighting",
    "Full cabinet (no pads)": "DDR System 573 Cabinet Lighting (No Pads)",
    "Woofer + marquee": "DDR Hue Widescreen Marquee",
    "Woofer + top neon": "DDR Hue Widescreen Neon",
}
ARTWORK_OUTPUT_PREFIX = "ddr_hue_overlay:"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SET_NAME = re.compile(r"[a-zA-Z0-9_]+")
TITLE = re.compile(r'(\w+)\s+"((?:Dance Dance Revolution|Dancing Stage|DDRMAX)[^"]*)"')
SIGNALS = {
    "Marquee left": (("halogen 1",), ("body left high", "body left low")),
    "Marquee right": (("halogen 2",), ("body right high", "body right low")),
    "Top neon": (("neon top",),),
    "Woofer neon": (("neon woofer",), ("speaker",)),
    "Left cabinet high": (("body left high",),),
    "Left cabinet low": (("body left low",),),
    "Right cabinet high": (("body right high",),),
    "Right cabinet low": (("body right low",),),
    "P1 Start": (("lamp0",), ("start lamp",)),
    "P2 Start": (("lamp1",),),
}
for player in (1, 2):
    for direction in ("up", "left", "right", "down"):
        SIGNALS[f"P{player} {direction}"] = ((f"foot {player}p {direction}",),)

# Solo's extra panels are only live if the selected driver exposes their lamp outputs.
for direction in ("up-left", "up-right"):
    SIGNALS[f"P1 {direction}"] = ((f"foot 1p {direction}",),)

OUTPUT_RECORD = re.compile(r"(.+?)\s*=\s*(-?\d+)\s*$")


def query(exe: Path, *arguments: str) -> str:
    result = subprocess.run(
        [str(exe), *arguments], cwd=exe.parent, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=20,
        check=True, creationflags=NO_WINDOW,
    )
    return result.stdout


def config_directory(exe: Path, game: str) -> Path:
    config = query(exe, game, "-showconfig")
    match = re.search(r"^cfg_directory[ \t]+(.+)$", config, re.M)
    configured = match[1].strip().strip('"') if match else "cfg"
    return exe.parent / os.path.expandvars(os.path.expanduser(configured))


def catalog(executable: str) -> list[tuple[str, str]]:
    exe = Path(executable).resolve(strict=True)

    config = query(exe, "-showconfig")
    match = re.search(r"^rompath[ \t]+(.+)$", config, re.M)
    rompath = match[1] if match else "roms"
    sets = set()
    for folder in rompath.split(";"):
        folder = folder.strip().strip('"')
        if not folder:
            continue
        # MAME uses semicolon-separated paths, relative to its working directory.
        import os
        root = exe.parent / os.path.expandvars(os.path.expanduser(folder))
        if root.is_dir():
            sets.update(
                (item.name if item.is_dir() else item.stem).casefold()
                for item in root.iterdir()
                if item.is_dir() or item.suffix.lower() in {".zip", ".7z"}
            )
    if not sets:
        return []
    games = [
        (match[1], match[2])
        for line in query(exe, "-listfull").splitlines()
        if (match := TITLE.fullmatch(line.rstrip())) and match[1].casefold() in sets
    ]
    return sorted(games, key=lambda entry: entry[1].casefold())


def launch(executable: str, game: str, overlay: bool | str, *, profile: Path | None = None, shared_profiles=()) -> subprocess.Popen:
    if not SET_NAME.fullmatch(game):
        raise ValueError("Choose a valid MAME game.")
    exe = Path(executable).resolve(strict=True)
    args = [str(exe), game, "-output", "network", "-autoboot_script", str(SNAPSHOT)]
    if profile is not None:
        from ddr_hue.mame.controller_profiles import seed_profile

        if not (profile / "default.cfg").exists() or not (profile / f"{game}.cfg").exists():
            seed_profile(profile, config_directory(exe, game), game)
        args += ["-cfg_directory", str(profile), "-joystick"]
    artwork_view = ARTWORK_VIEWS.get(FULL_CABINET_WITH_PADS if overlay is True else overlay)
    if artwork_view:
        args += [
            "-artpath", str(SNAPSHOT.parent),
            "-override_artwork", "ddr_hue_widescreen",
            "-noartwork_crop",
            "-view0", artwork_view,
        ]
    env = dict(os.environ, DDR_HUE_VIEW=artwork_view) if artwork_view else None
    folder = None
    try:
        if shared_profiles:
            if profile is not None:
                raise ValueError("Choose a shared controller or a legacy MAME profile.")
            from ddr_hue.mame.controller_profiles import seed_profile
            from ddr_hue.mame.shared_controls import SHARED, write_profiles

            folder = tempfile.TemporaryDirectory(prefix="ddr-hue-inputs-")
            temporary_cfg = Path(folder.name) / "cfg"
            seed_profile(temporary_cfg, config_directory(exe, game), game)
            args += ["-cfg_directory", str(temporary_cfg), "-nowriteconfig"]
            shared = Path(folder.name) / "profiles.lua"
            write_profiles(shared, shared_profiles)
            env = dict(env if env is not None else os.environ,
                       DDR_INPUT_SCRIPT=str(SHARED), DDR_SHARED_INPUTS=str(shared))
            if "-joystick" not in args:
                args.append("-joystick")
        process = subprocess.Popen(args, cwd=exe.parent, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, creationflags=NO_WINDOW, env=env)
    except (OSError, ValueError, subprocess.SubprocessError):
        if folder:
            folder.cleanup()
        raise
    process.ddr_input_folder = folder
    return process


def snapshot(line: bytes) -> dict[str, int] | None:
    fields = line.rstrip(b"\r\n").split(b"\t")
    if fields[0] != b"DDR-OUTPUTS":
        return None
    output = {}
    for field in fields[1:]:
        try:
            key, value = field.split(b"=", 1)
            output[bytes.fromhex(key.decode("ascii")).decode("utf-8")] = int(value)
        except (ValueError, UnicodeError):
            continue
    return output


class NetworkRecords:
    def __init__(self):
        self.pending = b""
        self.values = {}

    def feed(self, chunk: bytes) -> None:
        records = re.split(rb"[\r\n\x00]", self.pending + chunk)
        self.pending = records.pop()
        if len(self.pending) > 65536:
            self.pending = b""
        for record in records:
            text = record.decode("utf-8", errors="replace").strip()
            if text.partition("=")[0].strip().casefold() in {"mame_start", "mame_stop"}:
                self.values.clear()
            elif match := OUTPUT_RECORD.fullmatch(text):
                if not match[1].startswith(ARTWORK_OUTPUT_PREFIX):
                    self.values[match[1]] = int(match[2])


def signal(name: str, values: dict[str, int]) -> bool | None:
    """Resolve a logical signal from the currently running cabinet's output names."""
    if not name:
        return None
    if name.startswith("Raw: "):
        key = name[5:]
        return bool(values[key]) if key in values else None
    for group in SIGNALS.get(name, ((name,),)):
        if any(key in values for key in group):
            return any(bool(values.get(key, 0)) for key in group)
    return None
