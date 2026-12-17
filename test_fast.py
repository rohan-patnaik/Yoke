import asyncio
from dataclasses import replace
import json
from unittest.mock import Mock, patch
import unittest

import fast
import vision
import voice
import yoke


def transcript(text):
    return {"text": text, "result": [{"word": word, "conf": .99} for word in text.split()]}


def category(label):
    return {"type": "choice", "choice": label, "confidence": .99, "probabilities": {label: .99}}


class ResolveTests(unittest.TestCase):
    def setUp(self):
        self.menu = yoke.actions(*yoke.sandbox())
        self.frames = [vision.Frame("0", "Firefox", b"a"), vision.Frame("1", "Terminal", b"b")]
        self.answers = {"w1": category("rising"), "w2": category("falling")}

    def resolve(self, text):
        return fast.resolve(transcript(text), self.answers, self.frames, self.menu)

    def test_content_not_name_or_order_controls_selection(self):
        command = "move the window with the falling chart to my laptop"
        self.assertEqual(self.resolve(command), self.menu["a3"])
        self.frames.reverse()
        self.assertEqual(self.resolve(command), self.menu["a1"])
        self.answers = {"w1": category("terminal"), "w2": category("map")}
        self.assertEqual(self.resolve("switch to the map"), self.menu["a0"])

    def test_negative_unknown_ambiguous_and_incomplete(self):
        for text in ["no move the rising chart to my laptop", "move the chart to my laptop",
                     "move the rising chart", "focus the falling chart instead",
                     "don't focus the falling chart", "focus the rising graph and close it",
                     "focus [unk] falling chart", "focus the falling chart cancel",
                     "move the falling graph to my external monitor"]:
            self.assertIsNone(self.resolve(text), text)
        self.answers["w1"] = category("falling")
        self.assertIsNone(self.resolve("focus the falling chart"))

    def test_uncertain_or_missing(self):
        command = "focus the rising graph"
        words = transcript(command)
        words["result"][0]["conf"] = .65
        self.assertIsNone(fast.resolve(words, self.answers, self.frames, self.menu))
        for changes in [dict(confidence=True), dict(confidence=.89),
                        dict(probabilities={}), dict(type="noul"), dict(choice="bogus")]:
            with patch.dict(self.answers["w2"], changes):
                self.assertIsNone(self.resolve(command))
        del self.answers["w2"]
        self.assertIsNone(self.resolve(command))

    def test_multiple_destinations_rejected(self):
        self.menu["a4"] = replace(self.menu["a1"], target_name="laptop eDP-2", destination=8)
        self.assertIsNone(self.resolve("move the rising graph to the laptop"))

    @patch("fast.yoke.decide")
    def test_sends_only_selected_pixels(self, decide):
        decide.return_value = {"answers": {"w1": category("map")}}
        fast.classify(self.frames[:1], "test")
        body, _ = decide.call_args.args
        self.assertEqual(list(body["questions"]), ["w1"])
        self.assertEqual([b["type"] for b in body["input"]], ["text", "image"])
        self.assertNotIn("Firefox", json.dumps(body))
        self.assertEqual(body["input"][1]["data"], "YQ==")

    def test_demo_owner_must_still_match(self):
        monitors, clients = yoke.sandbox()
        for w in clients:
            w["pid"] = 777
        child = Mock(pid=778)
        child.poll.return_value = None
        with (patch("yoke.read_state", return_value=(monitors, clients)),
              patch("yoke.hypr") as dispatch, self.assertRaisesRegex(ValueError, "changed")):
            yoke.apply_action(self.menu["a1"], demo_children={"Firefox": child})
        dispatch.assert_not_called()


class ListenTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.frames = [vision.Frame("0", "Firefox", b"a")]
        self.menu = yoke.actions(*yoke.sandbox())
        self.rec = Mock()
        self.rec.AcceptWaveform.return_value = False
        self.rec.FinalResult.return_value = json.dumps(transcript("focus the rising chart"))

    async def test_parallel_vision_and_incomplete_pause(self):
        started = asyncio.Event()
        loop = asyncio.get_running_loop()

        def scene(*args):
            loop.call_soon_threadsafe(started.set)
            return {"w1": category("rising")}

        async def record(finish, on_frame, stream=None):
            await asyncio.wait_for(started.wait(), 2)
            self.rec.PartialResult.return_value = '{"partial":"focus the"}'
            self.assertFalse(on_frame(b"pcm", 120))
            self.rec.PartialResult.return_value = '{"partial":"focus the rising chart"}'
            self.assertFalse(on_frame(b"pcm", 60))
            self.assertTrue(on_frame(b"pcm", 120))

        with (patch("fast.recognizer", return_value=self.rec),
              patch("fast.classify", side_effect=scene),
              patch("voice.record_clip", new=record)):
            self.assertEqual(await fast.listen(self.frames, self.menu, "test", None, Mock()),
                             self.menu["a0"])

    async def test_cancel_during_speech_cannot_produce_action(self):
        started = asyncio.Event()
        stopped = Mock()

        async def record(*args, **kwargs):
            started.set()
            await asyncio.Future()

        with (patch("fast.recognizer", return_value=self.rec),
              patch("fast.classify", return_value={"w1": category("rising")}),
              patch("voice.record_clip", new=record)):
            task = asyncio.create_task(fast.listen(self.frames, self.menu, "test", None, stopped))
            await asyncio.wait_for(started.wait(), 2)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.rec.FinalResult.assert_not_called()
            stopped.assert_not_called()

    async def test_stream_ends_on_six_quiet_frames_only_when_complete(self):
        stream = asyncio.StreamReader()
        audio = b"\x00\x10" * 320 * 16 + bytes(640 * 6)
        stream.feed_data(audio + bytes(640 * 20))
        data = await voice.clip(stream, asyncio.get_running_loop().create_future(),
                                on_frame=lambda _, ms: ms >= 120)
        self.assertEqual(data, audio)
