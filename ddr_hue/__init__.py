"""Read the checked-in version, or the build version embedded in a release ZIP."""
from importlib.resources import files

__version__ = files(__package__).joinpath("VERSION").read_text(encoding="ascii").strip()
