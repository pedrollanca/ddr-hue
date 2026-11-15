"""Persistent user preferences and per-light rendering."""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent
LEGACY_DATA_DIR = Path(os.getenv("LOCALAPPDATA") or Path.home() / ".config") / "DDR-Hue"
SETTINGS_FILE = DATA_DIR / "settings.json"
PAIRING_FILE = DATA_DIR / "pairing.json"
DEFAULTS = dict(mame="", game="", host="127.0.0.1", overlay=False,
                bridge="", area="", area_cache={}, cabinet_layout="Auto", lights=[], known_outputs={}, profiles=[], profile="", shared_controllers=[], shared_profile="")
MODES = ("Single", "Marquee", "Blend", "First priority", "Second priority", "Shared color")


def migrate_local_data(directory, legacy_directory):
    """Copy existing user settings beside the launcher without overwriting local edits."""
    if directory.resolve() == legacy_directory.resolve():
        return
    for name in ("settings.json", "pairing.json"):
        old = legacy_directory / name
        new = directory / name
        if old.is_file() and not new.exists():
            try:
                with old.open("rb") as source, new.open("xb") as destination:
                    shutil.copyfileobj(source, destination)
            except FileExistsError:
                pass
    profiles = legacy_directory / "controller-profiles"
    if profiles.is_dir() and not (directory / profiles.name).exists():
        shutil.copytree(profiles, directory / profiles.name)


def load(path: Path, defaults=None):
    result = dict(defaults or {})
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return result
    if not isinstance(data, dict):
        raise ValueError(f"Expected an object in {path.name}")
    result.update(data)
    return result


def save(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=2, ensure_ascii=False)
            file.write("\n")
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def new_light(target="", name="New light", preset="Single"):
    light = dict(target=target, name=name, mode=preset, first="", second="",
                 color_a="#FFC894", color_b="#BA65FF", level_a=100, level_b=100)
    if preset == "Marquee":
        light.update(first="Marquee left", second="Marquee right", level_a=50)
    elif preset == "Blend":
        light.update(first="Woofer neon", second="Top neon", color_a="#3DFFCF",
                     level_a=75, level_b=75)
    return light


def validate_light(light):
    if light["mode"] not in MODES:
        raise ValueError("Choose a light behavior.")
    for key in ("color_a", "color_b"):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", light[key]):
            raise ValueError("Use an RGB color such as #FFC894.")
    for key in ("level_a", "level_b"):
        if not 0 <= light[key] <= 100:
            raise ValueError("Brightness must be between 0 and 100.")
    if light["mode"] == "Marquee" and light["level_a"] > light["level_b"]:
        raise ValueError("The one-input marquee level must be at or below the two-input level.")


def rgb(color: str, level: int) -> tuple[int, int, int]:
    return tuple(round(int(color[i:i + 2], 16) * level / 100) for i in (1, 3, 5))


def light_rgb(light, values):
    from ddr_hue.mame.core import signal

    first = signal(light["first"], values)
    second = signal(light["second"], values)
    mode = light["mode"]
    black = (0, 0, 0)
    if mode == "Marquee":
        return rgb(light["color_a"], light["level_b"] if first and second
                   else light["level_a"] if first or second else 0)
    a = rgb(light["color_a"], light["level_a"])
    b = rgb(light["color_b"], light["level_b"])
    if mode == "Single":
        return a if first else black
    if mode == "Shared color":
        return a if first or second else black
    if first and second:
        if mode == "Blend":
            return tuple(round((x + y) / 2) for x, y in zip(a, b))
        return b if mode == "Second priority" else a
    return a if first else b if second else black
