import asyncio
import io
import json
import struct
import unittest
from unittest.mock import AsyncMock, Mock, patch

import desktop
import pilot
import pointer
import targets
import yoke


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.m, self.c = yoke.sandbox()
        for i, w in enumerate(self.c):
            w.update(
                pid=i + 100, title="Private title", size=[600, 400], at=[i * 600, 0], floating=False
            )
        for m in self.m:
            m.update(x=-1280, y=0, reserved=[0, 0, 0, 0])
        self.d = desktop.Desktop(self.c[:1])
        self.d.windows = {"w1": self.c[0]}
        self.d.screens = {m["id"]: m for m in self.m}

    def test_only_selected_windows_and_no_private_metadata(self):
        with (
            patch("yoke.read_state", return_value=(self.m, self.c)),
            patch("desktop.run_control", return_value={}) as scan,
        ):
            view = self.d.observe()
            self.assertEqual(list(scan.call_args.args[0]), ["w1"])
            self.assertEqual(list(view["windows"]), ["w1"])
            self.assertNotIn("Private title", json.dumps(view))
            self.assertNotIn("0x1", json.dumps(view))

    def test_reused_address_and_changed_pid(self):
        for changes in [
            dict(pid=1000),
            dict(stableId="reused"),
            dict(hidden=True),
            dict(visible=False),
            dict(pinned=True),
            dict(mapped=False),
        ]:
            with patch("yoke.read_state", return_value=(self.m, [self.c[0] | changes])):
                with self.assertRaises(ValueError):
                    self.d.current("w1")

    def test_invalid_requests_never_dispatch(self):
        with patch("desktop.dispatch") as run, patch("desktop.subprocess.run") as launch:
            for step in [
                ("focus", "w2", ""),
                ("layout", "w1", "shell"),
                ("launch", "x;pwd", ""),
                ("key", "w1", "ctrl+q"),
                ("workspace", "", "1;pwd"),
                ("workspace", "", "0"),
                ("tap", "w1", "1200,450"),
                ("pair", "w1", "w1"),
                ("fill", "w1", "hello"),
                ("drag", "w1", "1,2,3,5000"),
                ("move", "w1", "unknown"),
            ]:
                with self.assertRaises(ValueError, msg=str(step)):
                    self.d.perform(*step)
            run.assert_not_called()
            launch.assert_not_called()

    def test_demo_cannot_launch_or_switch(self):
        desk = desktop.Desktop([], children={})
        for op, tag, value in [("workspace", "", "5"), ("launch", "code", "")]:
            with self.assertRaises(ValueError):
                desk.perform(op, tag, value)

    def test_geometry_and_scaled_negative_origin(self):
        left = desktop.placement(self.m[0], "left")
        right = desktop.placement(self.m[0], "right")
        self.assertEqual(left, (-1268, 12, 622, 696))
        self.assertEqual(right, (-634, 12, 622, 696))
        w = dict(self.c[0], at=[-1000, 300])
        self.assertEqual(desktop.coords(w, "500,500"), [(-700, 500)])
        self.assertEqual(desktop.coords(w, "100,200,500,600", True), [(-940, 380), (-700, 540)])

    def test_layout_change_invalidates_approval(self):
        with patch.object(self.d, "current", return_value=self.c[0] | dict(at=[200, 100])):
            with self.assertRaisesRegex(ValueError, "resized"):
                self.d.perform("layout", "w1", "larger")

    def test_stale_undo_does_not_move_anything(self):
        self.d.history.append((self.d.windows, {"w1": desktop.geometry(self.c[0])}))
        with (
            patch.object(self.d, "current", return_value=self.c[0] | dict(at=[11, 1])),
            patch.object(self.d, "restore") as restore,
        ):
            with self.assertRaisesRegex(ValueError, "Undo"):
                self.d.perform("undo")
            restore.assert_not_called()

    def test_selection_limit(self):
        with self.assertRaises(ValueError):
            desktop.Desktop(self.c * 3)

    def test_pointer_frame_on_wire(self):
        self.assertEqual(
            pointer.packet(5, 2, 123, 272, 1), struct.pack("=IIIII", 5, 20 << 16 | 2, 123, 272, 1)
        )

    def test_pointer_needs_an_image(self):
        with (
            patch.object(self.d, "checked", return_value=self.c[0]),
            self.assertRaisesRegex(ValueError, "image"),
        ):
            self.d.gesture("w1", [(100, 100)])

    def test_region_validation(self):
        try:
            import cairo
            import numpy  # noqa: F401
        except ImportError:
            self.skipTest("Optional image stack unavailable")

        def png(changed):
            surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 600, 400)
            ctx = cairo.Context(surface)
            ctx.set_source_rgb(1, 1, 1)
            for row in range(3):
                ctx.rectangle(35, 40 + row * 65, 110, 44)
            ctx.fill()
            if changed:
                ctx.set_source_rgb(0, 0, 0)
                ctx.rectangle(50, 50, 20, 20)
                ctx.fill()
            out = io.BytesIO()
            surface.write_to_png(out)
            return surface, out.getvalue()

        surface, before = png(False)
        _, after = png(True)
        self.assertEqual(len(targets.rectangles(surface)), 3)
        self.assertTrue(targets.unchanged(before, after, self.c[0], (250, 250)))
        self.assertFalse(targets.unchanged(before, after, self.c[0], (60, 60)))


def tool(cid, op="focus", target="w1", value=""):
    return {"id": cid, "name": "act", "args": {"op": op, "target": target, "value": value}}


def event(*calls):
    return {"toolCall": {"functionCalls": list(calls)}}


class Socket:
    def __init__(self, events):
        self.events = iter(events)
        self.sent = []

    async def send(self, raw):
        self.sent.append(json.loads(raw))

    async def recv(self):
        return '{"setupComplete":{}}'

    def __aiter__(self):
        return self

    async def __anext__(self):
        value = next(self.events, None)
        if value is None:
            raise StopAsyncIteration
        return json.dumps(value)


class PilotTests(unittest.IsolatedAsyncioTestCase):
    async def run_turn(self, events, text="Please focus the chart", result="OK"):
        self.socket = Socket(events)
        self.execute = AsyncMock(return_value=result)
        self.desk = Mock()
        self.desk.observe.return_value = {"fresh": True, "windows": {"w1": {}}}
        with (
            patch("pilot.picture", return_value={"video": {"mimeType": "image/jpeg", "data": "image"}}),
            patch("asyncio.sleep", new=AsyncMock()),
        ):

            async def request(audio):
                return await pilot.exchange(
                    self.socket,
                    self.desk,
                    {},
                    pilot.picture(self.desk),
                    [],
                    text,
                    self.execute,
                    audio,
                )

            return await pilot.with_input(
                text, asyncio.get_running_loop().create_future(), Mock(), Mock(), request
            )

    async def test_typed_image_and_follow_up(self):
        answer = await self.run_turn([event(tool("1")), event(tool("2", "finish", "", "done"))])
        self.assertEqual(answer, "Gemini · done")
        self.execute.assert_awaited_once_with(pilot.Step("focus", "w1", ""))
        self.desk.observe.assert_called_once()
        parts = self.socket.sent[1]["clientContent"]["turns"][0]["parts"]
        self.assertIn("inlineData", parts[0])
        self.assertTrue(
            self.socket.sent[-1]["toolResponse"]["functionResponses"][0]["response"]["catalog"]["fresh"]
        )

    async def test_parallel_calls_declined(self):
        with self.assertRaisesRegex(ValueError, "simultaneous"):
            await self.run_turn([event(tool("1"), tool("2"))])
        self.execute.assert_not_called()

    async def test_duplicate_refused(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            await self.run_turn([event(tool("1")), event(tool("1"))])
        self.execute.assert_awaited_once()

    async def test_refusal_stops_chain(self):
        self.assertEqual(
            await self.run_turn([event(tool("1")), event(tool("2"))], result=None), "Stopped"
        )
        self.execute.assert_awaited_once()
        self.desk.observe.assert_not_called()

    async def test_step_budget(self):
        with self.assertRaisesRegex(ValueError, "Eight"):
            await self.run_turn([event(tool(str(i))) for i in range(10)])
        self.assertEqual(self.execute.await_count, 8)

    async def test_interruption_before_action(self):
        for data in [
            {"toolCallCancellation": {}},
            {"serverContent": {"interrupted": True}},
            {"error": {}},
        ]:
            with self.assertRaisesRegex(ValueError, "interrupted"):
                await self.run_turn([data, event(tool("1"))])
            self.execute.assert_not_called()

    async def test_unknown_operation(self):
        with self.assertRaises(ValueError):
            await self.run_turn([event(tool("1", "execute"))])
        self.execute.assert_not_called()

    async def test_microphone_sends_separate_turn(self):
        async def record(finish, stream):
            await stream(bytes(640), 0.3)

        with patch("voice.record_clip", new=record):
            answer = await self.run_turn([event(tool("1", "cancel"))], text="")
        self.assertEqual(answer, "Canceled")
        self.assertEqual(
            [next(iter(data["realtimeInput"])) for data in self.socket.sent[1:]],
            ["activityStart", "video", "audio", "activityEnd"],
        )
        self.execute.assert_not_called()


class EarlyVoiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_buffer_preserves_order_before_connection(self):
        status = []
        levels = []
        captured = asyncio.Event()

        async def mic(finish, stream):
            await stream(b"start", 0.2)
            await stream(b"end", 0.6)
            captured.set()

        async def slow_setup(audio):
            await asyncio.wait_for(captured.wait(), 1)
            self.assertEqual(status, [True, False])
            self.assertEqual([await audio.get() for _ in range(3)], [b"start", b"end", None])
            return "ok"

        with patch("voice.record_clip", new=mic):
            result = await pilot.with_input("", None, status.append, levels.append, slow_setup)
        self.assertEqual(result, "ok")
        self.assertEqual(levels, [0.2, 0.6])

    async def test_connection_failure_releases_mic(self):
        started = asyncio.Event()
        closed = asyncio.Event()

        async def mic(finish, stream):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                closed.set()

        async def reject(audio):
            await started.wait()
            raise ValueError("No connection")

        with patch("voice.record_clip", new=mic), self.assertRaisesRegex(ValueError, "No connection"):
            await pilot.with_input("", None, Mock(), Mock(), reject)
        self.assertTrue(closed.is_set())

    async def test_cancel_during_setup_cleans_up_both_tasks(self):
        started = asyncio.Event()
        ended = []

        async def mic(finish, stream):
            try:
                await stream(b"buffered", 0.8)
                await asyncio.Event().wait()
            finally:
                ended.append("mic")

        async def waiting(audio):
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                ended.append("socket")

        with patch("voice.record_clip", new=mic):
            job = asyncio.create_task(pilot.with_input("", None, Mock(), Mock(), waiting))
            await started.wait()
            job.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await job
        self.assertCountEqual(ended, ["mic", "socket"])

    async def test_text_uses_no_mic(self):
        action = AsyncMock()
        with patch("voice.record_clip") as mic:
            await pilot.with_input("hello", None, Mock(), Mock(), action)
            mic.assert_not_called()
            action.assert_awaited_once_with(None)

    async def test_lost_selection_before_sending(self):
        desk = Mock()
        desk.observe.return_value = {"windows": {}}
        with patch("pilot.picture") as capture, self.assertRaisesRegex(ValueError, "unavailable"):
            await pilot.observe(desk, initial=True)
        capture.assert_not_called()

    async def test_workspace_switch_may_leave_empty_view(self):
        desk = Mock()
        desk.observe.return_value = {"windows": {}}
        desk.windows = {}
        self.assertEqual(await pilot.observe(desk), ({"windows": {}}, None))
