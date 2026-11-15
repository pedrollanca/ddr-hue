import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ddr_hue import hue
from ddr_hue.mame import core as mame
from ddr_hue.settings import light_rgb, load, new_light, save


class ControllerTests(unittest.TestCase):
    def test_logical_signals_follow_active_cabinet(self):
        marquee = new_light(preset="Marquee")
        self.assertEqual(light_rgb(marquee, {}), (0, 0, 0))
        self.assertEqual(light_rgb(marquee, {"halogen 1": 1}), (128, 100, 74))
        self.assertEqual(light_rgb(marquee, {"body left low": 1}), (128, 100, 74))
        values = {"body left high": 1, "body right low": 1}
        self.assertEqual(light_rgb(marquee, values), (255, 200, 148))
        values["halogen 1"] = 0
        self.assertEqual(light_rgb(marquee, values), (128, 100, 74))
        self.assertTrue(mame.signal("Woofer neon", {"speaker": 1}))
        self.assertIsNone(mame.signal("Top neon", {"speaker": 1}))

    def test_extra_lights_and_settings_roundtrip(self):
        light = new_light("extra:0", "Pad")
        light["first"] = "Raw: extra lamp"
        self.assertEqual(light_rgb(light, {"extra lamp": 1}), (255, 200, 148))
        self.assertEqual(light_rgb(light, {"some other lamp": 1}), (0, 0, 0))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            save(path, {"lights": [light]})
            self.assertEqual(load(path)["lights"], [light])

    def test_output_discovery_and_fragmented_attach(self):
        line = b"DDR-OUTPUTS\t" + "foot 1p up".encode().hex().encode() + b"=0\tbad\n"
        self.assertEqual(mame.snapshot(line), {"foot 1p up": 0})
        records = mame.NetworkRecords()
        records.feed(b"mame_start = ddr3mk\0foot 1p ")
        records.feed(b"up = 1\r\nextra lamp=-1\0")
        self.assertEqual(records.values, {"foot 1p up": 1, "extra lamp": -1})
        records.feed(b"mame_stop = 0\0")
        self.assertFalse(records.values)

    def test_channel_assignment_survives_channel_id_change(self):
        member = {"service": {"rid": "service-a"}, "index": 2}
        area = {"channels": [{"channel_id": 7, "members": [member]}]}
        channel, = hue.area_channels(area, {"service-a": "device-a"}, {"device-a": "Light"}, {})
        self.assertEqual(channel.target, "service-a:2")
        area["channels"][0]["channel_id"] = 1
        changed, = hue.area_channels(area, {}, {}, {})
        self.assertEqual(changed.target, channel.target)
        self.assertEqual(changed.id, 1)

    def test_launch_passes_selected_game_to_mame(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "arcade" / "mame.exe"
            exe.parent.mkdir()
            exe.touch()
            with patch("ddr_hue.mame.core.subprocess.Popen") as spawn:
                mame.launch(str(exe), "ddr3mk", True)
            args, = spawn.call_args.args
            self.assertEqual(args[:4], [str(exe.resolve()), "ddr3mk", "-output", "network"])
            self.assertIn(str(mame.SNAPSHOT), args)
            self.assertIn("DDR System 573 Cabinet Lighting", args)


if __name__ == "__main__":
    unittest.main()
