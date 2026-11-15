import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from ddr_hue import hue
from ddr_hue.lighting_demo import Demo
from ddr_hue.mame.cabinets import cabinet_layout
from ddr_hue.mame.shared_controls import guided_actions
from ddr_hue.settings import migrate_local_data
from ddr_hue.ui.controller_editor import ControllerEditor


class PersistentSetupTests(unittest.TestCase):
    def test_cached_area_survives_json_roundtrip_and_is_scoped_to_bridge(self):
        area = hue.Area("area", "DDR", (hue.Channel(0, "a:0", "Marquee"), hue.Channel(7, "b:0", "Speaker")))
        cache = json.loads(json.dumps(hue.cache_areas("192.0.2.1", [area])))
        self.assertEqual(hue.saved_areas(cache, "192.0.2.1"), [area])
        self.assertEqual(hue.saved_areas(cache, "192.0.2.2"), [])

    def test_settings_migrate_beside_launcher_without_overwriting_local_copy(self):
        with TemporaryDirectory() as directory:
            old = Path(directory) / "profile"
            new = Path(directory) / "app"
            old.mkdir()
            new.mkdir()
            (old / "settings.json").write_text('{"game":"ddr3mk"}', encoding="utf-8")
            (old / "pairing.json").write_text('{"test":"fixture"}', encoding="utf-8")
            (new / "settings.json").write_text('{"game":"ddrmax"}', encoding="utf-8")
            (old / "controller-profiles").mkdir()
            migrate_local_data(new, old)
            self.assertEqual(json.loads((new / "settings.json").read_text())["game"], "ddrmax")
            self.assertEqual(json.loads((new / "pairing.json").read_text())["test"], "fixture")
            self.assertTrue((old / "pairing.json").exists())
            self.assertTrue((new / "controller-profiles").is_dir())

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
        editor.pending = ("request", "Start", False)
        editor.guided = True
        editor.skip = Mock()
        editor.mappings = {"Start": Mock()}
        editor.advance = Mock()
        editor.accept("request", "SKIP")
        editor.mappings["Start"].set.assert_not_called()
        editor.advance.assert_called_once_with("Start skipped")
        self.assertIsNone(editor.pending)
