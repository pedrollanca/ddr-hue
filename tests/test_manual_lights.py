import unittest
from unittest.mock import Mock

from ddr_hue.lighting_demo import BLACK, CHASE_COLOR, ManualTest
from ddr_hue.settings import new_light
from ddr_hue.ui.app import App


class ManualTestCases(unittest.TestCase):
    def setUp(self):
        self.marquee = new_light("marquee", "Marquee", "Marquee")
        self.speaker = new_light("speaker", "Speaker")
        self.speaker["first"] = "Raw: speaker"
        self.lights = [self.marquee, self.speaker]
        labels = ("Marquee left", "Marquee right", "Woofer neon", "P2 up")
        self.manual = ManualTest(labels, self.lights)

    def frame(self):
        return self.manual.colors(self.lights, self.manual.values())

    def test_cabinet_clicks_use_the_saved_mapping_and_exact_legacy_speaker(self):
        self.manual.toggle_lamp("Marquee left")
        self.assertEqual(self.frame()["marquee"], (128, 100, 74))
        self.manual.toggle_lamp("Marquee right")
        self.assertEqual(self.frame()["marquee"], (255, 200, 148))
        self.manual.toggle_lamp("Woofer neon")
        self.assertNotEqual(self.frame()["speaker"], BLACK)
        self.manual.toggle_lamp("Woofer neon")
        self.assertEqual(self.frame()["speaker"], BLACK)

    def test_direct_check_does_not_toggle_cabinet_lamps_and_all_off_clears_both(self):
        self.manual.toggle_lamp("Marquee left")
        self.manual.toggle_channel("speaker")
        self.assertEqual(self.frame(), {"marquee": (128, 100, 74), "speaker": CHASE_COLOR})
        self.assertEqual(self.manual.values()["speaker"], 0)
        self.manual.toggle_channel("speaker")
        self.assertEqual(self.frame()["speaker"], BLACK)
        self.manual.toggle_channel("speaker")
        self.manual.clear()
        self.assertEqual(self.frame(), {"marquee": BLACK, "speaker": BLACK})

    def test_switching_to_solo_clears_hidden_player_two_lamps(self):
        self.manual.toggle_lamp("P2 up")
        self.manual.set_lamps(("Marquee left", "P1 up-left"))
        self.manual.set_lamps(("Marquee left", "P2 up"))
        self.assertEqual(self.manual.values()["foot 2p up"], 0)

    def test_gui_tick_sends_manual_frame_without_using_live_mame(self):
        app = App.__new__(App)
        app.config = {"lights": self.lights}
        app.demo = self.manual
        app.stream = Mock(connected=True)
        app.pending = None
        app.closing = False
        app.mame_status = Mock()
        app.root = Mock()
        app.next_preview = float("inf")
        app.current_outputs = Mock(side_effect=AssertionError("manual test should ignore MAME"))
        # The click handler schedules an immediate preview refresh.
        app.update_preview = Mock()
        app.toggle_test_lamp("Marquee left")
        app.demo.toggle_channel("speaker")
        app.tick()
        app.stream.send.assert_called_once_with({"marquee": (128, 100, 74), "speaker": CHASE_COLOR})

    def test_start_live_hue_switches_from_test_to_mame_signals_on_same_stream(self):
        app = App.__new__(App)
        app.config = {"lights": self.lights}
        app.demo = self.manual
        app.stream = Mock(connected=True)
        app.pending = None
        app.closing = False
        app.root = Mock()
        app.next_preview = float("inf")
        app.live_hue_label = Mock()
        app.hue_status = Mock()
        app.current_outputs = Mock(return_value={"body left high": 1, "speaker": 0})

        def clear_demo():
            app.demo = None

        app.clear_demo = clear_demo
        app.toggle_live_hue()
        app.tick()

        app.current_outputs.assert_called_once()
        app.stream.send.assert_called_once_with({"marquee": (128, 100, 74), "speaker": BLACK})
