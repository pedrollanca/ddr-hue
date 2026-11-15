"""Isolated MAME configuration folders for named controller setups."""
import shutil
import uuid
from pathlib import Path


def create_profile(profiles, name):
    label = name.strip()
    if not label or len(label) > 48:
        raise ValueError("Enter a profile name of 1 to 48 characters.")
    if label.casefold() == "mame defaults" or any(
        item["name"].casefold() == label.casefold() for item in profiles
    ):
        raise ValueError("Choose a different profile name.")
    return {"id": uuid.uuid4().hex, "name": label}


def profile_directory(root, profile_id):
    return Path(root) / uuid.UUID(profile_id).hex


def seed_profile(directory, original, game):
    """Copy only the relevant MAME configs, preserving all previously saved profile edits."""
    directory.mkdir(parents=True, exist_ok=True)
    for name in ("default", game):
        source = original / f"{name}.cfg"
        target = directory / source.name
        if source.is_file() and not target.exists():
            with source.open("rb") as saved:
                try:
                    output = target.open("xb")
                except FileExistsError:
                    continue
                with output:
                    shutil.copyfileobj(saved, output)
