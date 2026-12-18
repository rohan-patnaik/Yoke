"""Offline regression tests. No keys, microphone, desktop input or disk fixtures."""

import asyncio
import json
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, Mock, patch

import benchmark
import demo
import desktop
import integrations
import media
import pilot
import preferences
import voice
from test_session import Socket, event, tool


class ConversationTests(unittest.IsolatedAsyncioTestCase):
    async def test_two_turns_one_setup_fresh_catalog_and_captions(self):
        done = {"serverContent": {"turnComplete": True}}
        ws = Socket([{"serverContent": {"inputTranscription": {"text": "Hi"}}},
                     event(tool("1", "finish", "", "hello")), done,
                     event(tool("2", "finish", "", "bye")), done])
        captions = []
        desk = Mock(allowed={})
        with patch("yoke.api_key", return_value="fixture"):
            connector = Mock()
            connector.return_value.__aenter__ = AsyncMock(return_value=ws)
            connector.return_value.__aexit__ = AsyncMock(return_value=False)
            async with pilot.Conversation(captions.append) as channel:
                for turn in (1, 2):
                    sock = await channel.connect(desk, connector)
                    await pilot.exchange(sock, desk, {"turn": turn}, None, [], "hello",
                                         AsyncMock(), None, channel)
                desk.allowed["w1"] = ("changed",)
                with self.assertRaisesRegex(ValueError, "Sharing changed"):
                    await channel.connect(desk, connector)
        connector.assert_called_once()
        connector.return_value.__aexit__.assert_awaited_once()
        self.assertEqual(captions, ["Hi"])
        self.assertEqual(sum("setup" in m for m in ws.sent), 1)
        self.assertEqual(sum("toolResponse" in m for m in ws.sent), 2)
        update, = [m["clientContent"] for m in ws.sent
                   if "clientContent" in m and not m["clientContent"]["turnComplete"]]
        self.assertIn('"turn": 2', update["turns"][0]["parts"][0]["text"])

    async def test_extra_call_after_finish_never_executes(self):
        ws = Socket([event(tool("1", "finish")), event(tool("2"))])
        execute = AsyncMock()
        async with pilot.Conversation() as channel:
            with self.assertRaisesRegex(ValueError, "after completion"):
                await pilot.exchange(ws, Mock(), {}, None, [], "focus", execute, None, channel)
        execute.assert_not_called()

    async def test_reobserve_once_before_dispatch(self):
        ws = Socket([event(tool("1")), event(tool("2")), event(tool("3"))])
        execute = AsyncMock(side_effect=desktop.StaleTarget("moved"))
        with patch("pilot.observe", new=AsyncMock(return_value=({"windows": {}}, None))) as observe, \
             patch("asyncio.sleep", new=AsyncMock()):
            with self.assertRaisesRegex(ValueError, "changed again"):
                await pilot.exchange(ws, Mock(), {}, None, [], "move", execute, None)
            observe.assert_awaited_once()
            self.assertIn("No action taken", str(ws.sent[-1]))

    async def test_no_retry_after_uncertain_mutation(self):
        execute = AsyncMock(side_effect=ValueError("verification failed"))
        ws = Socket([event(tool("1")), event(tool("2"))])
        with self.assertRaisesRegex(ValueError, "verification failed"):
            await pilot.exchange(ws, Mock(), {}, None, [], "move", execute, None)
        execute.assert_awaited_once()

    async def test_optional_pause_keeps_spoken_correction_in_same_turn(self):
        speech, quiet = b'\x30\x08' * 320, bytes(640)
        # A roughly 830 ms pause split a two-sentence command during a live run.
        audio = speech * 40 + quiet * 41 + speech * 50 + quiet * 50
        for enabled in (False, True):
            stream = asyncio.StreamReader()
            stream.feed_data(audio)
            stream.feed_eof()
            got = await voice.clip(stream, asyncio.Future(), long_pauses=enabled)
            self.assertEqual(got, audio if enabled else speech * 40 + quiet * 25)

    async def test_long_pause_preserves_finish_and_eight_second_limit(self):
        speech = b'\x30\x08' * 320
        for frames in (20, 400):
            finish = asyncio.Future()
            stream = asyncio.StreamReader()
            stream.feed_data(speech * 410)
            counter = 0

            async def count(frame, level):
                nonlocal counter
                counter += 1
                if counter == frames and frames < 400:
                    finish.set_result(True)

            got = await voice.clip(stream, finish, long_pauses=True, stream_audio=count)
            self.assertEqual(got, speech * frames)

    async def test_idle_audio_is_not_forwarded(self):
        quiet, speech = bytes(640), b'\x30\x08' * 320
        source = asyncio.StreamReader()
        source.feed_data(quiet * 650 + speech * 20 + quiet * 25)
        source.feed_eof()
        finish = asyncio.get_running_loop().create_future()
        got = await voice.clip(voice.WakeStream(source, finish), finish)
        self.assertEqual(got, quiet * 9 + speech * 20 + quiet * 25)

    async def test_no_network_or_capture_before_voice_in_continuous_mode(self):
        try:
            import websockets.asyncio.client
        except ImportError:
            self.skipTest("optional transport")
        ready = asyncio.Event()
        async def idle(*args, **kwargs):
            ready.set()
            await asyncio.Future()
        with patch("voice.record_clip", new=idle), patch("pilot.observe") as observe, \
             patch("websockets.asyncio.client.connect") as connect:
            task = asyncio.create_task(pilot.run(Mock(), [], "", AsyncMock(), Mock(), Mock(),
                                                  asyncio.Future(), continuous=True))
            await asyncio.wait_for(ready.wait(), 1)
            await asyncio.sleep(.03)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            observe.assert_not_called()
            connect.assert_not_called()


class Policies(unittest.TestCase):
    def setUp(self):
        self.d = desktop.Desktop([], project=Path(__file__).resolve().parent)
        self.d.apps = ["firefox", "code", "files"]
        self.d.windows = {"w1": {"class": "Firefox"}, "w2": {"class": "Code"},
                          "w3": {"class": "org.gnome.Nautilus"}, "w4": {"class": "Spotify"}}

    def test_project_scope(self):
        self.assertIn("README.md", self.d.describe("project", "code", "README.md"))
        self.assertIn("files", self.d.describe("project", "files", "."))
        for name in ("../etc/passwd", ".git/config", "/etc/passwd", "docs", "", "no-such-item"):
            with self.assertRaises(ValueError):
                self.d.describe("project", "code", name)
        with patch.object(Path, "is_symlink", return_value=True), self.assertRaises(ValueError):
            self.d.describe("project", "code", "README.md")
        self.d.project = None
        with self.assertRaises(ValueError):
            self.d.describe("project", "code", "README.md")

    def test_shortcut_is_app_specific(self):
        for tag, action in (("w1", "next tab"), ("w2", "quick open"), ("w3", "parent folder")):
            self.assertIn(action, self.d.describe("shortcut", tag, action))
        for op, target, value in (("shortcut", "w3", "quick open"), ("shortcut", "w1", "CTRL+W"),
                                  ("shortcut", "w7", "find"), ("player", "w2", "pause"),
                                  ("player", "w4", "quit"), ("youtube", "terminal", "jazz")):
            with self.assertRaises(ValueError):
                self.d.describe(op, target, value)
        self.assertIn("pause", self.d.describe("player", "w4", "pause"))

    def test_browser_destination(self):
        self.assertIn("github.com", self.d.describe("navigate", "firefox", "https://github.com/"))
        for address in ("file:///etc/hosts", "javascript:alert(1)", "https://localhost",
                        "https://site.com@other.org", "https://127.0.0.1", "https://user:pass@x.org",
                        "http://example.org", "https://example.org:8443", "https://a.org\\@evil.org"):
            with self.assertRaises(ValueError):
                self.d.describe("navigate", "firefox", address)
        self.assertEqual(integrations.youtube("a&b + c"), "https://www.youtube.com/results?search_query=a%26b+%2B+c")

    def test_limited_rehearsal(self):
        self.d.children = {}
        for action in (("shortcut", "w1", "next tab"), ("navigate", "firefox", "https://example.org"),
                       ("player", "w4", "play"), ("project", "code", "README.md")):
            with self.assertRaises(ValueError):
                self.d.describe(*action)

    def test_no_picture_when_unchecked(self):
        self.d.share_images = False
        with patch("vision.capture") as capture:
            self.assertIsNone(pilot.picture(self.d))
            capture.assert_not_called()

    def test_preferences_have_no_permission_grants(self):
        with patch("preferences.location") as location:
            location.return_value.read_text.return_value = json.dumps(
                dict(continuous=True, captions=False, images=True, history=["a"], top=1, welcomed=True))
            self.assertEqual(preferences.read(), dict(captions=False, welcomed=True))

    def test_pair_approval_identifies_each_side(self):
        self.assertEqual(self.d.describe("pair", "w1", "w2"), "Left · Firefox    Right · Code")
        self.assertEqual(self.d.describe("pair", "w2", "w1"), "Left · Code    Right · Firefox")

    def test_pointer_refused_without_screenshot_grant(self):
        self.d.share_images = False
        for op in ("tap", "drag", "point"):
            with self.assertRaisesRegex(ValueError, "screenshot"):
                self.d.describe(op, "w1", "100,100")

    def test_monocle_arranges_only_demo_processes(self):
        children = {"Atlas": Mock(pid=21), "Notebook": Mock(pid=22)}
        for process in children.values():
            process.poll.return_value = None
        monitor = dict(activeWorkspace={"id": 1}, specialWorkspace={"name": ""}, x=0, y=0,
                       width=1440, height=900, scale=1, reserved=[0]*4)
        windows = [dict(workspace={"id": 1}, pid=pid, stableId=str(pid), address=hex(pid),
                        floating=False, fullscreen=int(pid == 22), **{"class": name})
                   for name, pid in [("Atlas", 21), ("Notebook", 22), ("Atlas", 23)]]
        state = Mock(return_value=([monitor], windows))
        with patch("yoke.hypr", return_value='[{"id":1,"tiledLayout":"monocle"}]'), \
             patch("desktop.dispatch") as submit:
            demo.reveal_pair(children, windows[:2], [monitor], state)
            self.assertEqual(submit.call_count, 7)
            self.assertNotIn("address:0x17", str(submit.call_args_list))
            submit.reset_mock()
            state.return_value = ([monitor], windows[1:])
            with self.assertRaisesRegex(ValueError, "changed"):
                demo.reveal_pair(children, windows[:2], [monitor], state)
            submit.assert_not_called()

    def test_benchmark_is_distinct(self):
        samples = list(benchmark.cases())
        self.assertEqual(len(samples), 100)
        self.assertEqual(len({t for t, _ in samples}), 100)
        self.assertTrue(all(action[0] in desktop.OPS for _, action in samples))


class SearchTests(unittest.TestCase):
    def test_different_video_with_exact_search_terms(self):
        d = media.MediaDesk()
        with patch.object(d, "current", return_value=True), patch.object(d, "control") as ctrl, \
             patch.object(d, "playback", return_value="Playing"):
            ctrl.side_effect = [{"state": "ready"}, {"state": "searching"},
                                {"video": "abcdefghijk"}, {"video": "abcdefghijk"}]
            self.assertEqual(d.perform("search", "", "jazz"), "Playing")
            self.assertEqual(d.query, "jazz")
            self.assertEqual(d.video, "abcdefghijk")
            self.assertEqual([c.args[0] for c in ctrl.call_args_list], ["verify", "search", "candidate", "select"])

    def test_changed_result_refused(self):
        d = media.MediaDesk()
        with patch.object(d, "current", return_value=True), patch.object(d, "control") as ctrl, \
             patch.object(d, "playback") as play:
            ctrl.side_effect = [{"state": "ready"}, {}, {"video": "abcdefghijk"}, {"video": "other"}]
            with self.assertRaises(ValueError):
                d.perform("search", "", "jazz")
            play.assert_not_called()

    def test_scoped_selection(self):
        try:
            import media_control as worker
        except ImportError:
            self.skipTest("AT-SPI unavailable")
        uri = integrations.youtube("jazz")
        self.assertTrue(worker.results_page(uri, "jazz"))
        for bad in (uri.replace("www.youtube.com", "youtube.com.foo"), uri + "&search_query=a",
                    uri.replace("results", "redirect"), uri.replace("jazz", "other")):
            self.assertFalse(worker.results_page(bad, "jazz"))
        item = Mock()
        item.get_hyperlink.return_value.get_uri.return_value = "https://www.youtube.com/watch?v=abcdefghijk"
        with patch.object(worker, "children", return_value=[Mock()]), \
             patch.object(worker, "walk", return_value=[(item, "link")]):
            with self.assertRaisesRegex(ValueError, "changed"):
                worker.first_video(Mock(), "alternateID")
            item.do_action.assert_not_called()
