import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ddr_hue.mame import core as mame
from ddr_hue.mame.controller_profiles import create_profile, profile_directory, seed_profile


class ControllerProfileTests(unittest.TestCase):
    def test_names_and_paths_are_independent(self):
        stick = create_profile([], "Joystick")
        pad = create_profile([stick], "L-TEK")
        self.assertNotEqual(profile_directory("profiles", stick["id"]),
                            profile_directory("profiles", pad["id"]))
        with self.assertRaises(ValueError):
            create_profile([stick], "joystick")
        with self.assertRaises(ValueError):
            profile_directory("profiles", "../unrelated")

    def test_seed_keeps_existing_profile_changes_and_original_cfg(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            original, profile = root / "cfg", root / "pad"
            original.mkdir()
            (original / "default.cfg").write_text("keyboard", encoding="utf-8")
            (original / "ddr3mk.cfg").write_text("existing game settings", encoding="utf-8")
            seed_profile(profile, original, "ddr3mk")
            self.assertEqual((profile / "ddr3mk.cfg").read_text(), "existing game settings")
            (profile / "ddr3mk.cfg").write_text("pad mapping", encoding="utf-8")
            seed_profile(profile, original, "ddr3mk")
            self.assertEqual((profile / "ddr3mk.cfg").read_text(), "pad mapping")
            self.assertEqual((original / "ddr3mk.cfg").read_text(), "existing game settings")

    def test_launch_uses_selected_profiles_cfg_directory_and_enables_joystick(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            exe = root / "mame.exe"
            exe.touch()
            original = root / "game cfg"
            original.mkdir()
            (original / "default.cfg").touch()
            profile = root / "USB pad"
            with patch("ddr_hue.mame.core.query", return_value='cfg_directory   "game cfg"\n') as query:
                with patch("ddr_hue.mame.core.subprocess.Popen") as spawn:
                    mame.launch(str(exe), "ddr3mk", False, profile=profile)
                    args, = spawn.call_args.args
                    self.assertEqual(args[-3:], ["-cfg_directory", str(profile), "-joystick"])
            query.assert_called_once_with(exe.resolve(), "ddr3mk", "-showconfig")
            self.assertTrue((profile / "default.cfg").is_file())
