import asyncio
import contextlib
import io
import json
import subprocess
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

import demo
import vision
import voice
import yoke


class VisualTests(unittest.TestCase):
    def setUp(self):
        self.monitors, self.windows = yoke.sandbox()
        for index, client in enumerate(self.windows):
            client.update(size=[1280, 720], stableId=f"private-{index}",
                          title="secret document", pid=100+index)
        self.menu = yoke.actions(self.monitors, self.windows)
        self.png = b"\x89PNG\r\n\x1a\n" + b"test"

    @patch("vision.subprocess.check_output")
    def test_only_one_capture_per_window(self, run):
        run.return_value = self.png
        frames = vision.capture(self.menu, self.windows)
        self.assertEqual([f.app for f in frames], ["Firefox", "Terminal"])
        self.assertEqual(run.call_count, 2)
        for index, call in enumerate(run.call_args_list):
            self.assertEqual(call.args[0], ["grim", "-T", f"private-{index}", "-s", "0.50000", "-"])

    @patch("vision.subprocess.check_output")
    def test_no_screen_fallback(self, run):
        run.side_effect = subprocess.CalledProcessError(1, "grim")
        with self.assertRaisesRegex(ValueError, "capture failed"):
            vision.capture(self.menu, self.windows)
        run.assert_called_once()

    @patch("vision.subprocess.check_output")
    def test_identity_limit_and_invalid_data(self, run):
        self.windows[0]["address"] = "0xaaa"
        with self.assertRaises(ValueError):
            vision.capture(self.menu, self.windows)
        too_many = {i: replace(self.menu["a0"], identity=str(i)) for i in range(5)}
        with self.assertRaises(ValueError):
            vision.capture(too_many, self.windows)
        run.assert_not_called()
        run.return_value = b"not an image"
        with self.assertRaises(ValueError):
            vision.capture(yoke.actions(self.monitors, self.windows), self.windows)

    def test_only_selected_images_and_operations_leave_device(self):
        frame = vision.Frame("private-1", "Terminal", self.png)
        body, subset = vision.request("Focus the graph", [frame], self.menu)
        self.assertEqual(len(subset), 2)
        self.assertTrue(all(a.app == "Terminal" for a in subset.values()))
        self.assertEqual([block["type"] for block in body["input"]], ["text", "image", "text", "text"])
        for private in ("Firefox", "private-", "secret document", "0x2"):
            self.assertNotIn(private, json.dumps(body))
        criteria = body["questions"]["action"]["criteria"]
        self.assertEqual(set(criteria), set(subset) | {"skip"})
        for key in subset:
            self.assertTrue(criteria[key].startswith("Window 1:"))

    def test_audio_is_last_and_order_matters(self):
        frames = [vision.Frame(w["stableId"], w["class"], self.png) for w in reversed(self.windows)]
        body, _ = vision.request(yoke.audio_input(bytes(8000)), frames, self.menu)
        self.assertEqual(body["input"][-1]["type"], "audio")
        self.assertEqual(body["input"][2]["text"], "Window 2")
        self.assertTrue(body["questions"]["action"]["criteria"]["a0"].startswith("Window 2:"))

    def test_empty_duplicate_and_unknown_selection(self):
        frame = vision.Frame("private-0", "Firefox", self.png)
        for selection in ([], [frame, frame], [replace(frame, identity="gone")]):
            with self.assertRaises(ValueError):
                vision.request("focus", selection, self.menu)

    def test_only_demo_child_pid_and_class(self):
        child = Mock(pid=100)
        child.poll.return_value = None
        clients = [self.windows[0], dict(self.windows[0], pid=101),
                   dict(self.windows[1], pid=100)]
        self.assertEqual(demo.owned({"Firefox": child}, clients), [self.windows[0]])
        child.poll.return_value = 0
        self.assertEqual(demo.owned({"Firefox": child}, clients), [])

    @patch("demo.subprocess.Popen")
    def test_demo_cleanup_on_exception(self, popen):
        children = [Mock(), Mock()]
        popen.side_effect = children
        for child in children:
            child.poll.return_value = None
        with self.assertRaisesRegex(ValueError, "abort"), demo.charts():
            raise ValueError("abort")
        for child in children:
            child.terminate.assert_called_once()
            child.wait.assert_called_once()

    def test_one_screen_includes_active_window_for_comparison(self):
        self.windows[0]["focusHistoryID"] = 0
        screens = self.monitors[1:]
        self.assertEqual(len(yoke.actions(screens, self.windows)), 1)
        menu = yoke.actions(screens, self.windows, visual=True)
        self.assertEqual(len(menu), 2)
        self.assertTrue(all(a.destination is None for a in menu.values()))

    @patch("demo.subprocess.Popen")
    def test_cli_cannot_enable_auto_on_personal_windows(self, launch):
        for flags in (["--panel", "--apply", "--hands-free"], ["--demo", "--hands-free"],
                      ["--demo", "--sandbox"]):
            with patch("sys.argv", ["yoke", *flags]), contextlib.redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit) as e:
                yoke.main()
            self.assertEqual(e.exception.code, 2)
        launch.assert_not_called()


class ClipTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.stream = asyncio.StreamReader()
        self.finish = asyncio.get_running_loop().create_future()
        self.tone = b"\x00\x08"*800
        self.quiet = bytes(1600)

    async def test_stop_at_pause(self):
        command = self.tone * 8 + self.quiet * 10
        self.stream.feed_data(command + self.tone)
        self.assertEqual(await voice.clip(self.stream, self.finish), command)

    async def test_hard_limit(self):
        self.stream.feed_data(self.tone * 200)
        self.assertEqual(len(await voice.clip(self.stream, self.finish)), 8*32000)

    async def test_silence(self):
        self.stream.feed_data(self.quiet * 160)
        with self.assertRaisesRegex(ValueError, "No speech"):
            await voice.clip(self.stream, self.finish)

    async def test_stop_before_speech(self):
        self.finish.set_result(True)
        with self.assertRaises(ValueError):
            await voice.clip(self.stream, self.finish)

    async def test_broken_mic(self):
        self.stream.feed_eof()
        with self.assertRaises(ValueError):
            await voice.clip(self.stream, self.finish)
