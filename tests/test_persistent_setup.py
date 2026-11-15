import json
import unittest
from unittest.mock import Mock

from ddr_hue import hue
from ddr_hue.mame.cabinets import cabinet_layout
from ddr_hue.ui.controller_editor import ControllerEditor
from ddr_hue.lighting_demo import Demo
from ddr_hue.mame.shared_controls import guided_actions


class PersistentSetupTests(unittest.TestCase):
    def test_cached_area_survives_json_roundtrip_and_is_scoped_to_bridge(self):
        area = hue.Area("area", "DDR", (hue.Channel(0, "a:0", "Marquee"), hue.Channel(7, "b:0", "Speaker")))
        cache = json.loads(json.dumps(hue.cache_areas("192.0.2.1", [area])))
        self.assertEqual(hue.saved_areas(cache, "192.0.2.1"), [area])
        self.assertEqual(hue.saved_areas(cache, "192.0.2.2"), [])

    def test_auto_layout_and_manual_override(self):
        self.assertEqual(cabinet_layout("Auto", "ddrs2k"), "Solo")
        self.assertEqual(cabinet_layout("Auto", "ddr4ms", "Dance Dance Revolution 4th Mix Solo"), "Solo")
        self.assertEqual(cabinet_layout("Auto", "dsem2", "Dancing Stage Euro Mix 2"), "Standard")
        self.assertEqual(cabinet_layout("Standard", "ddrs2k"), "Standard")
        self.assertEqual(cabinet_layout("Solo", "dsem2"), "Solo")

    def test_solo_demo_checks_diagonals_without_player_two(self):
        demo = Demo([], started=0, solo=True)
        self.assertTrue({"foot 1p up-left", "foot 1p up-right"} <= set(demo.names))
        self.assertFalse(any(name.startswith("foot 2p ") for name in demo.names))

    def test_guided_capture_includes_service_controls_and_solo_extras(self):
        common = ("Up", "Down", "Left", "Right", "Start", "Select left", "Select right", "Coin")
        self.assertEqual(guided_actions(), common)
        self.assertEqual(guided_actions(solo=True), common[:4] + ("Up-left", "Up-right") + common[4:])

    def test_guided_skip_advances_without_changing_a_binding(self):
        editor = ControllerEditor.__new__(ControllerEditor)
        editor.pending = ("request", "Start")
        editor.guided = True
        editor.skip = Mock()
        editor.mappings = {"Start": Mock()}
        editor.advance = Mock()
        editor.accept("request", "SKIP")
        editor.mappings["Start"].set.assert_not_called()
        editor.advance.assert_called_once_with("Start skipped")
        self.assertIsNone(editor.pending)
