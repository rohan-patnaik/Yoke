import asyncio
import base64
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import voice
import yoke


def call(cid, code):
    return {"toolCall": {"functionCalls": [
        {"name": "propose", "id": cid, "args": {"id": code}},
    ]}}


class VoiceTests(unittest.TestCase):
    def setUp(self):
        self.menu = yoke.actions(*yoke.sandbox())
        self.queue = voice.Proposals(self.menu)
        output = redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def test_interruption(self):
        self.queue.receive(call("one", "a1"))
        self.queue.receive({"serverContent": {"interrupted": True}})
        self.assertIsNone(self.queue.pending)
        self.queue.receive(call("two", "a3"))
        self.assertEqual(self.queue.pending, self.menu["a3"])

    def test_one_tool_request_at_a_time(self):
        setup = voice.setup(self.menu)["setup"]
        declarations = setup["tools"][0]["functionDeclarations"]
        self.assertEqual({d["name"]: d["behavior"] for d in declarations},
                         {"propose": "BLOCKING", "cancel": "BLOCKING"})
        self.queue.receive(call("first", "a1"))
        self.queue.receive({"toolCall": {"functionCalls": [{"id": "next", "name": "cancel"}]}})
        self.assertIsNone(self.queue.pending)

    def test_canceled_id(self):
        self.queue.receive({"toolCallCancellation": {"ids": ["one"]}})
        self.queue.receive(call("one", "a1"))
        self.assertIsNone(self.queue.pending)

    def test_duplicate_or_unknown(self):
        self.queue.receive(call("one", "a1"))
        self.queue.receive(call("one", "a1"))
        self.assertIsNone(self.queue.pending)
        self.queue.receive(call("two", "delete"))
        self.assertIsNone(self.queue.pending)

    def test_no_multiple_actions(self):
        event = call("one", "a1")
        event["toolCall"]["functionCalls"].extend(call("two", "a3")["toolCall"]["functionCalls"])
        replies = self.queue.receive(event)
        self.assertEqual(len(replies["toolResponse"]["functionResponses"]), 2)
        self.assertIsNone(self.queue.pending)

    def test_sandbox_cannot_dispatch(self):
        with (patch.object(yoke, "hypr") as hypr, patch("sys.stderr", new_callable=io.StringIO),
              patch("sys.argv", ["yoke", "--sandbox", "--apply", "--local", "a1"]),
              self.assertRaises(SystemExit)):
            yoke.main()
        hypr.assert_not_called()

    def test_sandbox_no_desktop(self):
        with (patch.object(yoke, "hypr") as hypr, patch.object(yoke, "post") as post,
              patch("sys.argv", ["yoke", "--sandbox", "--local", "a1"])):
            yoke.main()
        hypr.assert_not_called()
        post.assert_not_called()

    @patch.object(yoke, "post")
    def test_neon_boundaries(self, post):
        post.return_value = {"status": "completed", "steps": [
            {"type": "model_output", "content": [{"type": "text", "text": '{"action":"a3"}'}]}]}
        self.assertEqual(yoke.neon("move terminal", self.menu, None, "test"), self.menu["a3"])
        body = post.call_args.args[1]
        self.assertFalse(body["store"])
        self.assertEqual(body["generation_config"]["max_output_tokens"], 500)
        self.assertNotIn("0x1", json.dumps(body))
        post.return_value["status"] = "incomplete"
        self.assertIsNone(yoke.neon("move terminal", self.menu, None, "test"))

    def test_refuse_non_image(self):
        with patch.object(yoke, "post") as post, self.assertRaises(ValueError):
            yoke.neon("test", self.menu, __file__, "test")
        post.assert_not_called()


class LocalTransportTest(unittest.IsolatedAsyncioTestCase):
    async def test_late_correction_cannot_change_reviewed_action(self):
        menu = yoke.actions(*yoke.sandbox())
        finish = asyncio.get_running_loop().create_future()
        stream = asyncio.StreamReader()
        stream_ended = asyncio.Event()

        class Socket:
            async def __aiter__(self):
                try:
                    yield json.dumps(call("one", "a1"))
                    yield json.dumps(call("two", "a3"))
                    await asyncio.Future()
                finally:
                    stream_ended.set()

            async def send(self, data):
                pass

        def review(action):
            if not finish.done():
                finish.set_result(action)

        with self.assertRaisesRegex(ValueError, "changed during review"):
            await voice.session(Socket(), menu, stream, finish, review)
        await asyncio.wait_for(stream_ended.wait(), 1)

    async def test_panel_cancellation_clears_preview(self):
        menu = yoke.actions(*yoke.sandbox())
        changes = []
        state = voice.Proposals(menu, changes.append)
        state.receive(call("one", "a1"))
        state.receive({"toolCallCancellation": {"ids": ["one"]}})
        self.assertEqual(changes, [menu["a1"], None])

    async def test_five_rehearsals(self):
        try:
            from websockets.asyncio.server import serve
            from websockets.asyncio.client import connect
        except ImportError:
            self.skipTest("Optional Live dependency missing")
        menu = yoke.actions(*yoke.sandbox())
        for run in range(5):
            with self.subTest(run=run + 1):
                end = asyncio.get_running_loop().create_future()
                async def simulated_google(ws):
                    try:
                        setup = json.loads(await ws.recv())["setup"]
                        self.assertEqual(setup["model"], "models/gemini-4-live")
                        await ws.send('{"setupComplete":{}}')
                        audio = json.loads(await ws.recv())["realtimeInput"]["audio"]
                        self.assertEqual(base64.b64decode(audio["data"]), bytes(3200))
                        for identifier, target in (("first", "a1"), ("correction", "a3")):
                            await ws.send(json.dumps(call(identifier, target)))
                            reply = json.loads(await ws.recv())["toolResponse"]["functionResponses"][0]
                            self.assertEqual(reply["response"]["status"], "preview")
                            if identifier == "first":
                                await ws.send('{"serverContent":{"interrupted":true}}')
                        end.set_result(True)
                        await ws.wait_closed()
                    except Exception as exc:
                        if not end.done():
                            end.set_exception(exc)
                stream = asyncio.StreamReader()
                stream.feed_data(bytes(3200))
                async with serve(simulated_google, "127.0.0.1", 0) as server:
                    port = server.sockets[0].getsockname()[1]
                    async with connect(f"ws://127.0.0.1:{port}", proxy=None) as ws:
                        await ws.send(json.dumps(voice.setup(menu)))
                        self.assertIn("setupComplete", json.loads(await ws.recv()))
                        with redirect_stdout(io.StringIO()), patch.object(yoke, "hypr") as hypr:
                            selected = await asyncio.wait_for(voice.session(ws, menu, stream, end), 3)
                        self.assertEqual(selected, menu["a3"])
                        hypr.assert_not_called()
