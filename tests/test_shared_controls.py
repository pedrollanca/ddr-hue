import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from ddr_hue.mame import core as mame
from ddr_hue.mame.shared_controls import (
    capture_command,
    guided_bindings,
    keyboard_token,
    lua_string,
    normalized_binding,
    write_profiles,
)
from ddr_hue.ui.app import App


class SharedControlsTests(unittest.TestCase):
    def profile(self, identity="hid-device", player=1):
        return dict(id="test", name="Pad", device=identity, player=player,
                    bindings={"Up": "JOY:HAT1UP", "Up-left": "KEYCODE_A"})

    def test_capture_command_has_no_game_and_preserves_input_provider(self):
        folder = Path("isolated capture")
        exe = Path("mame.exe")
        config = "joystickprovider dinput\nkeyboardprovider rawinput\nmultikeyboard 0\nrompath real-roms"
        for flag in ("-global_inputs", "-background_input"):
            command = capture_command(exe, folder, f"{flag} description", config)
            self.assertEqual(command[:4], [str(exe), "-noreadconfig", "-video", "none"])
            self.assertIn(flag, command)
            self.assertEqual(command[command.index("-joystickprovider") + 1], "dinput")
            self.assertIn("-nomultikeyboard", command)
            self.assertEqual(command[command.index("-rompath") + 1], str(folder / "roms"))
            self.assertNotIn("real-roms", command)
        with self.assertRaises(ValueError):
            capture_command(exe, folder, "", config)

    def test_attached_capture_keeps_joystick_provider_and_polls_keyboard(self):
        usage = "-global_inputs  global input\n-attach_window  attach to window"
        command = capture_command(Path("mame.exe"), Path("capture"), usage,
                                  "keyboardprovider rawinput\njoystickprovider winhybrid",
                                  attached_window=1234)
        self.assertEqual(command[command.index("-attach_window") + 1], "1234")
        self.assertEqual(command[command.index("-joystickprovider") + 1], "winhybrid")
        self.assertEqual(command[command.index("-keyboardprovider") + 1], "dinput")
        self.assertNotIn("rawinput", command)
        self.assertIn("-window", command)
        self.assertIn("-nomouse", command)
        self.assertIn("-nolightgun", command)

    def test_direction_alternatives_are_optional_and_only_affect_arrows(self):
        standard = guided_bindings()
        alternate = guided_bindings(alternates=True)
        solo = guided_bindings(solo=True, alternates=True)
        self.assertEqual([item for item in alternate if not item[1]], standard)
        self.assertEqual([key for key, enabled in alternate if enabled], ["Up", "Down", "Left", "Right"])
        self.assertIn(("Up-left", True), solo)
        self.assertNotIn(("Coin", True), solo)

    def test_keyboard_fallback_uses_mame_tokens(self):
        self.assertEqual(keyboard_token("a"), "KEYCODE_A")
        self.assertEqual(keyboard_token("Return"), "KEYCODE_ENTER")
        self.assertEqual(keyboard_token("Right"), "KEYCODE_RIGHT")
        self.assertEqual(keyboard_token("F8"), "KEYCODE_F8")
        self.assertIsNone(keyboard_token("not-a-key"))

    def test_device_is_saved_without_transient_joystick_number(self):
        self.assertEqual(normalized_binding("JOYCODE_4_HAT1UP", {4: ("hid-device", "Pad")}),
                         ("JOY:HAT1UP", "hid-device", "Pad"))
        self.assertEqual(normalized_binding("KEYCODE_A", {}), ("KEYCODE_A", "", ""))
        with self.assertRaises(ValueError):
            normalized_binding("JOYCODE_3_BUTTON1", {})
        with self.assertRaises(ValueError):
            normalized_binding("JOYCODE_1_BUTTON1", {1: ("same", "A"), 2: ("SAME", "B")})

    def test_profile_file_escapes_hardware_data_and_includes_diagonal(self):
        with TemporaryDirectory() as directory:
            path = Path(directory, "profiles.lua")
            profile = self.profile(r'ID\" & \ joystíck')
            write_profiles(path, [profile])
            data = path.read_text(encoding="ascii")
            self.assertIn(lua_string(profile["device"]), data)
            self.assertIn(lua_string("Up-left"), data)
            self.assertNotIn(profile["device"], data)

    def test_profile_keeps_both_direction_tokens_for_mame(self):
        with TemporaryDirectory() as directory:
            path = Path(directory, "profiles.lua")
            profile = self.profile()
            profile["alternates"] = {"Up": "JOY:BUTTON1", "Coin": "JOY:BUTTON2"}
            write_profiles(path, [profile])
            data = path.read_text(encoding="ascii")
            self.assertIn(lua_string("JOY:HAT1UP\tJOY:BUTTON1"), data)
            self.assertNotIn(lua_string("Coin"), data)

    def test_auto_profile_order_and_explicit_selection(self):
        app = App.__new__(App)
        keyboard = dict(self.profile(""), id="keyboard")
        pad = self.profile()
        app.config = {"shared_profile": "auto", "shared_controllers": [keyboard, pad]}
        self.assertEqual(app.shared_profiles_for_launch(), [pad, keyboard])
        app.config["shared_profile"] = "keyboard"
        self.assertEqual(app.shared_profiles_for_launch(), [keyboard])

    def test_shared_launch_keeps_config_overrides_in_temporary_directory(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            exe = folder / "mame.exe"
            exe.touch()
            original = folder / "cfg"
            original.mkdir()
            (original / "ddrs2k.cfg").write_text("original", encoding="utf-8")
            profile = self.profile()
            with patch("ddr_hue.mame.core.config_directory", return_value=original):
                with patch("ddr_hue.mame.core.subprocess.Popen", return_value=Mock()) as spawn:
                    process = mame.launch(str(exe), "ddrs2k", False, shared_profiles=[profile])
            try:
                args = spawn.call_args.args[0]
                cfg = Path(args[args.index("-cfg_directory") + 1])
                self.assertNotEqual(cfg, original)
                self.assertEqual((cfg / "ddrs2k.cfg").read_text(), "original")
                self.assertIn("-nowriteconfig", args)
                self.assertIn("-joystick", args)
                self.assertTrue(Path(spawn.call_args.kwargs["env"]["DDR_SHARED_INPUTS"]).is_file())
            finally:
                process.ddr_input_folder.cleanup()
