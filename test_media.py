"""Offline checks for the opt-in media session and its Firefox scope."""

import unittest
from unittest.mock import Mock, patch

import desktop
import media
import pilot

try:
    import media_control as controller
except ImportError:
    controller = None

VIDEO = media.DEFAULT_VIDEO
WATCH = f"https://www.youtube.com/watch?v={VIDEO}"


def window(sid="one", title="Yoke test — Mozilla Firefox Private Browsing"):
    return {"pid": 101, "address": "0x123", "stableId": sid, "class": "Firefox", "title": title}


class MediaTests(unittest.TestCase):
    def setUp(self):
        self.d = media.MediaDesk()

    def test_video_selection_is_data_not_a_url(self):
        for value in ("", WATCH, "abc&v=x", VIDEO + "?", VIDEO + "/"):
            with self.assertRaises(ValueError):
                media.MediaDesk(value)
        with self.assertRaises(ValueError):
            media.MediaDesk(VIDEO, "name\nline")

    def test_no_screen_or_browser_data_in_prompt(self):
        with patch("media.clients") as clients:
            view = self.d.observe()
            self.assertIsNone(pilot.picture(self.d, view))
            clients.assert_not_called()
        self.assertEqual(view["windows"], {})
        self.assertEqual(set(view["media"]), {"video", "private_window", "last_app"})
        setup = pilot.setup(view, [])["setup"]
        props = setup["tools"][0]["functionDeclarations"][0]["parameters"]["properties"]
        self.assertEqual(set(props["op"]["enum"]), set(media.OPS))
        self.assertNotIn("enum", props["target"])

    def test_separate_tool_surface(self):
        call = {"id": "1", "name": "act", "args": {"op": "close"}}
        with self.assertRaises(ValueError):
            pilot.Step.parse(call)
        self.assertEqual(pilot.Step.parse(call, media.OPS).op, "close")
        for op, target, value in [
            ("launch", "terminal", ""),
            ("play", "", WATCH),
            ("close", "w1", ""),
            ("key", "w1", "enter"),
            ("fill", "w1", "data"),
            ("launch", "files", "/tmp"),
        ]:
            with self.assertRaises(ValueError), patch("media.launch") as launch:
                self.d.perform(op, target, value)
            launch.assert_not_called()

    def test_window_reuse_never_selects_existing_browser(self):
        win = window()
        before = {desktop.fingerprint(win)}
        self.assertIsNone(media.new_window(before, [win], {"firefox"}, lambda _: True))
        with self.assertRaisesRegex(ValueError, "More than one"):
            media.new_window(before, [window("two"), window("three")], {"firefox"}, lambda _: True)

    def test_close_rejects_reused_address_or_changed_process(self):
        for changed in [dict(pid=44), dict(stableId="two"), dict(address="0x13"), {"class": "other"}]:
            self.d.identity = desktop.fingerprint(window())
            self.d.last_app = "firefox"
            with (
                patch("media.clients", return_value=[window() | changed]),
                patch("media.subprocess.run") as run,
            ):
                with self.assertRaises(ValueError):
                    self.d.perform("close")
                run.assert_not_called()

    def test_close_rejects_ambiguous_title_and_non_private_window(self):
        self.d.identity = desktop.fingerprint(window())
        for windows in ([window(), window("two")], [window(title="Other — Mozilla Firefox")]):
            with patch("media.clients", return_value=windows), self.assertRaises(ValueError):
                self.d.current()

    def test_close_after_switching_to_files_declined(self):
        self.d.last_app = "files"
        with self.assertRaises(ValueError):
            self.d.describe("close", "", "")

    def test_no_silent_replay_of_failed_mutation(self):
        self.d.current = Mock(return_value=window())
        self.d.control = Mock(side_effect=[{"state": "video"}, ValueError("uncertain")])
        with self.assertRaisesRegex(ValueError, "uncertain"):
            self.d.playback("play")
        self.assertEqual(self.d.control.call_count, 2)
        with self.assertRaisesRegex(ValueError, "Read-only"):
            self.d.read_player("play")

    def test_verification_requires_counter_to_advance(self):
        with patch.object(self.d, "read_player", side_effect=[{}, {"position": 0}, {"position": 1}]):
            self.assertIsNone(self.d.advanced(0))
            self.assertIsNone(self.d.advanced(0))
            self.assertEqual(self.d.advanced(0), 1)

    def test_stop_prevents_play_during_page_load(self):
        self.d.current = Mock(return_value=window())
        calls = []

        def control(action):
            calls.append(action)
            if action == "open":
                self.d.stopped.set()
            return {"state": "ready"}

        self.d.control = control
        with self.assertRaises(InterruptedError):
            self.d.playback("play")
        self.assertEqual(calls, ["verify", "open"])


@unittest.skipUnless(controller, "AT-SPI not installed")
class BrowserTests(unittest.TestCase):
    def test_reject_mismatched_host_and_video(self):
        self.assertTrue(controller.video_page(WATCH + "&themeRefresh=1", VIDEO))
        for bad in (
            WATCH + "&v=another",
            WATCH.replace("youtube.com", "youtube.com.example"),
            WATCH.replace("https", "http"),
            WATCH.replace("/watch", "/redirect"),
            WATCH[:-1],
        ):
            self.assertFalse(controller.video_page(bad, VIDEO))

    def test_clock_parsing(self):
        self.assertEqual(controller.seconds("1:04:02"), 3842)
        self.assertEqual(controller.seconds("0:00"), 0)
        with self.assertRaises(ValueError):
            controller.seconds("LIVE")

    def test_document_membership_before_close(self):
        doc = Mock()
        doc.get_document_attribute_value.return_value = WATCH
        tab = (Mock(), "page tab")
        for nodes in ([tab, tab, (doc, "document web")], [tab], [(doc, "document web")]):
            with patch.object(controller, "walk", return_value=nodes), self.assertRaises(ValueError):
                controller.inspect(None, "file:///origin", VIDEO, "close")
        with patch.object(controller, "walk", return_value=[tab, (doc, "document web")]):
            self.assertEqual(
                controller.inspect(None, "file:///origin", VIDEO, "verify"), {"state": "video"}
            )
