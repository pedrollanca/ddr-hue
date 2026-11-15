"""Cabinet layouts and panel directions shared by preview and demos."""
import re

LAYOUTS = ("Auto", "Standard", "Solo")
SOLO_DIRECTIONS = ("up", "up-right", "right", "down", "left", "up-left")
STANDARD_DIRECTIONS = ("up", "right", "down", "left")


def cabinet_layout(preference, game="", title=""):
    if preference in ("Standard", "Solo"):
        return preference
    solo_title = re.search(r"\bsolo\b", title, re.IGNORECASE)
    return "Solo" if solo_title or game.startswith(("ddrs2k", "ddrsbm")) else "Standard"
