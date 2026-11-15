import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ddr_hue.lighting_demo import BLACK, CHASE_COLOR, STEP_SECONDS, Demo, colors_for_step
from ddr_hue.settings import new_light
from ddr_hue.ui.app import App


class LightingDemoTests(unittest.TestCase):
    def setUp(self):
        marquee = new_light("marquee", "Marquee", "Marquee")
        neon = new_light("neon", "Speaker", "Blend")
        extra = new_light("extra", "Pad")
        extra["first"] = "Raw: extra lamp"
        self.lights = [marquee, neon, extra]

    def test_pattern_has_off_individual_combined_and_extra_steps(self):
        demo = Demo(self.lights, 0)
        frames = {}
        for index, phase in enumerate(demo.steps):
            _, _, values = demo.frame(index * STEP_SECONDS)
            frames[phase.label] = colors_for_step(self.lights, phase, values)
        self.assertEqual(frames["All off"], dict.fromkeys(("marquee", "neon", "extra"), BLACK))
        self.assertEqual(frames["Marquee left"]["marquee"], (128, 100, 74))
        self.assertEqual(frames["Marquee right"]["marquee"], (128, 100, 74))
        self.assertEqual(frames["Both marquee lamps"]["marquee"], (255, 200, 148))
        self.assertNotEqual(frames["Both neon lamps"]["neon"], frames["Woofer neon"]["neon"])
        self.assertNotEqual(frames["Extra output: extra lamp"]["extra"], BLACK)
        self.assertEqual(demo.frame(len(demo.steps) * STEP_SECONDS)[1].label, "All off")

    def test_physical_check_isolates_each_channel_and_finishes(self):
        demo = Demo(self.lights, 0, physical=True)
        checks = [step for step in demo.steps if step.target]
        for step, light in zip(checks, self.lights, strict=True):
            self.assertEqual(step.target, light["target"])
            colors = colors_for_step(self.lights, step, {})
            self.assertEqual(list(colors.values()).count(CHASE_COLOR), 1)
            self.assertEqual(colors[light["target"]], CHASE_COLOR)
        self.assertIsNone(demo.frame(len(demo.steps) * STEP_SECONDS))

    def test_app_sends_demo_colors_and_releases_stream_at_end(self):
        app = App.__new__(App)
        app.config = {"lights": self.lights}
        app.demo = Demo(self.lights, 0, physical=True)
        stream = app.stream = Mock(connected=True)
        app.pending = None
        app.closing = False
        app.mame_status = Mock()
        app.hue_status = Mock()
        app.live_hue_label = Mock()
        app.demo_label = Mock()
        app.test_label = Mock()
        app.root = Mock()
        app.worker = Mock()
        app.current_outputs = Mock(side_effect=AssertionError("Live MAME should be ignored"))
        app.next_preview = float("inf")
        with patch("ddr_hue.ui.app.time", SimpleNamespace(monotonic=lambda: 3.1)):
            app.tick()
        self.assertEqual(stream.send.call_args.args[0]["marquee"], (255, 200, 148))
        with patch("ddr_hue.ui.app.time", SimpleNamespace(monotonic=lambda: 100.0)):
            app.tick()
        stream.send.assert_called_once()
        self.assertIsNone(app.stream)
        self.assertIsNone(app.demo)
        app.worker.submit.assert_called_once_with(stream.stop)
