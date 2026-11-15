"""Deterministic cabinet and Hue channel diagnostics."""
from dataclasses import dataclass

from ddr_hue.mame.cabinets import SOLO_DIRECTIONS, STANDARD_DIRECTIONS
from ddr_hue.mame.core import SIGNALS
from ddr_hue.settings import light_rgb

STEP_SECONDS = 1.0
CHASE_COLOR = (64, 50, 37)
BLACK = (0, 0, 0)


@dataclass(frozen=True)
class Step:
    label: str
    active: tuple[str, ...] = ()
    target: str = ""


def output_name(binding):
    if binding.startswith("Raw: "):
        return binding[5:]
    return SIGNALS[binding][0][0] if binding in SIGNALS else binding


def sequence(lights, physical=False, *, solo=False):
    stage = (tuple(f"P1 {direction}" for direction in SOLO_DIRECTIONS) if solo else
             tuple(f"P{player} {direction}" for player in (1, 2) for direction in STANDARD_DIRECTIONS))
    ordered = (
        "Marquee left", "Marquee right", "Top neon", "Woofer neon",
        "Left cabinet high", "Left cabinet low", "Right cabinet high", "Right cabinet low",
        "P1 Start", *(() if solo else ("P2 Start",)), *stage,
    )
    steps = [Step("All off")]
    steps.extend(Step(binding, (output_name(binding),)) for binding in ordered[:2])
    steps.extend((
        Step("Both marquee lamps", tuple(map(output_name, ordered[:2]))),
        Step("Marquee off"),
        *(Step(binding, (output_name(binding),)) for binding in ordered[2:4]),
        Step("Both neon lamps", tuple(map(output_name, ordered[2:4]))),
        Step("Neon off"),
        *(Step(binding, (output_name(binding),)) for binding in ordered[4:]),
    ))
    covered = {name for step in steps for name in step.active}
    for light in lights:
        for field in ("first", "second"):
            name = output_name(light[field])
            if name and name not in covered:
                steps.append(Step(f"Extra output: {name}", (name,)))
                covered.add(name)
    if physical:
        steps.append(Step("All off before the channel check"))
        steps.extend(Step(f"Channel check: {light['name']}", target=light["target"]) for light in lights)
    steps.append(Step("All off"))
    return tuple(steps)


class Demo:
    def __init__(self, lights, started, physical=False, *, solo=False):
        self.physical = physical
        self.steps = sequence(lights, physical, solo=solo)
        self.started = started
        self.names = tuple(dict.fromkeys(name for step in self.steps for name in step.active))

    def frame(self, now):
        position = max(0, int((now - self.started) / STEP_SECONDS))
        if self.physical and position >= len(self.steps):
            return None
        index = position % len(self.steps)
        step = self.steps[index]
        values = {name: int(name in step.active) for name in self.names}
        return index + 1, step, values


def colors_for_step(lights, step, values):
    """Use actual mappings except for the independent, dim channel check."""
    if step.target:
        return {light["target"]: CHASE_COLOR if light["target"] == step.target else BLACK
                for light in lights}
    return {light["target"]: light_rgb(light, values) for light in lights}

class ManualTest:
    """Temporary control state for clickable cabinet lamps and direct Hue checks."""
    physical = True

    def __init__(self, lamp_names, lights):
        # Older cabinets publish speaker and start under these names.
        self.aliases = {"Woofer neon": "speaker", "P1 Start": "start lamp"}
        self.targets = {light["target"] for light in lights}
        self.active = set()
        self.direct = set()
        self.set_lamps(lamp_names)

    def set_lamps(self, names):
        self.outputs = {name: output_name(name) for name in names}
        self.active.intersection_update(self.outputs)

    @staticmethod
    def toggle_in(group, name):
        if name in group:
            group.remove(name)
        else:
            group.add(name)

    def toggle_lamp(self, name):
        if name in self.outputs:
            self.toggle_in(self.active, name)

    def toggle_channel(self, target):
        if target in self.targets:
            self.toggle_in(self.direct, target)

    def clear(self):
        self.active.clear()
        self.direct.clear()

    def values(self):
        result = {output: int(name in self.active) for name, output in self.outputs.items()}
        result.update({output: int(name in self.active) for name, output in self.aliases.items()
                       if name in self.outputs})
        return result

    def colors(self, lights, values):
        return {light["target"]: CHASE_COLOR if light["target"] in self.direct else light_rgb(light, values)
                for light in lights}
