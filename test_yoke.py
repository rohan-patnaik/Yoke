import base64
import io
import json
import unittest
import wave
from dataclasses import replace
from unittest.mock import patch

import yoke as k


class WindowTests(unittest.TestCase):
    @patch("yoke.subprocess.run")
    def test_keyring_does_not_mix_accounts(self, lookup):
        lookup.return_value.stdout = "dedicated-test-value\n"
        with patch.dict(k.os.environ, {"YOKE_KEYRING": "1", "GEMINI_API_KEY": "unrelated"}):
            self.assertEqual(k.api_key(), "dedicated-test-value")
            lookup.return_value.stdout = ""
            with self.assertRaises(ValueError):
                k.api_key()
            lookup.side_effect = FileNotFoundError
            with self.assertRaises(ValueError):
                k.api_key()

    @patch("yoke.api_key")
    def test_offline_inspect_never_reads_credentials(self, key):
        with (patch("sys.argv", ["yoke", "--sandbox", "--inspect"]),
              patch("sys.stdout", new_callable=io.StringIO)):
            k.main()
        key.assert_not_called()

    def setUp(self):
        self.screens = [
            dict(id=i, name=name, scale=scale, activeWorkspace=dict(type="normal", id=i+1),
                 specialWorkspace=dict(name=""))
            for i, name, scale in [(0, "eDP-1", 1.5), (1, "HDMI-A-1", 1)]
        ]
        self.client = dict(address="0xabc", stableId="local-id", monitor=1,
                           workspace=dict(type="normal", id=2), hidden=False, visible=True,
                           mapped=True, acceptsInput=True, pinned=False, grouped=[],
                           focusHistoryID=1, fullscreen=0, title="private document",
                           **{"class": "Firefox"})
        self.menu = k.actions(self.screens, [self.client])
        self.reply = {"answers": {
            "scope": {"type": "noul", "noul": .98},
            "action": {"type": "choice", "choice": "a1", "confidence": .97,
                       "probabilities": {"a1": .97, "a0": .02, "skip": .01}},
        }}

    def test_two_displays(self):
        self.assertEqual([a.label for a in self.menu.values()],
                         ["Focus Firefox on external HDMI-A-1",
                          "Move Firefox on external HDMI-A-1 to laptop eDP-1"])
        move = k.choose(self.reply, self.menu)
        self.assertEqual(move.destination, 1)
        self.assertIn('window="address:0xabc"', move.dispatcher())
        self.assertIn('workspace=1,follow=false', move.dispatcher())

    def test_redaction(self):
        body = k.payload("Move Firefox to my laptop", self.menu)
        for private in ("private document", "0xabc", "local-id"):
            self.assertNotIn(private, json.dumps(body))

    def test_audio_encoding(self):
        block, = k.audio_input(bytes(32000))
        with wave.open(io.BytesIO(base64.b64decode(block["data"]))) as wav:
            self.assertEqual((wav.getframerate(), wav.getnchannels(), wav.getsampwidth(),
                              wav.getnframes()), (16000, 1, 2, 16000))

    def test_skip_or_uncertain(self):
        pick = self.reply["answers"]["action"]
        for key, value in [("confidence", .81), ("choice", "skip"), ("choice", "a37"),
                           ("confidence", True), ("confidence", float("nan"))]:
            with patch.dict(pick, {key: value}):
                self.assertIsNone(k.choose(self.reply, self.menu))
        self.reply["answers"]["scope"].update(noul=.01, confidence=.99)
        self.assertIsNone(k.choose(self.reply, self.menu))

    def test_hidden_and_ineligible(self):
        for patch_fields in [dict(visible=False), dict(mapped=False), dict(hidden=True),
                             dict(pinned=True), dict(grouped=["other"]),
                             dict(workspace=dict(type="special", id=2)),
                             dict(workspace=dict(type="normal", id=3))]:
            self.assertFalse(k.actions(self.screens, [self.client | patch_fields]))

    def test_ambiguous(self):
        other = dict(self.client, address="0xdef", stableId="other")
        self.assertFalse(k.actions(self.screens, [self.client, other]))

    def test_excludes_background_destination(self):
        self.screens[0]["activeWorkspace"] = dict(type="normal", name="codex-background")
        self.assertEqual(list(k.actions(self.screens, [self.client])), ["a0"])

    def test_no_model_text_dispatched(self):
        action = replace(self.menu["a1"], address="0xabc; bad")
        with self.assertRaises(ValueError):
            action.dispatcher()

    @patch("yoke.hypr")
    def test_stale_target(self, hypr):
        with patch("yoke.read_state", return_value=(self.screens, [dict(self.client, stableId="new")])):
            with self.assertRaises(ValueError):
                k.apply_action(self.menu["a1"])
        hypr.assert_not_called()

    @patch("yoke.hypr")
    def test_display_replaced_before_apply(self, hypr):
        self.screens[0]["name"] = "DP-9"
        with patch("yoke.read_state", return_value=(self.screens, [self.client])):
            with self.assertRaises(ValueError):
                k.apply_action(self.menu["a1"])
        hypr.assert_not_called()

    def test_undo_requires_exact_return_trip(self):
        move = self.menu["a1"]
        self.assertEqual(move.description(), "Move Firefox to laptop eDP-1")
        moved = dict(self.client, monitor=0, workspace=dict(type="normal", id=1))
        with patch("yoke.read_state", return_value=(self.screens, [moved])):
            reverse = k.reverse_move(move)
            self.assertEqual((reverse.origin, reverse.destination, reverse.identity),
                             (move.destination, move.origin, move.identity))
            self.assertIsNone(k.reverse_move(self.menu["a0"]))
            with patch.dict(moved, {"stableId": "replacement"}):
                self.assertIsNone(k.reverse_move(move))
            self.screens[1]["activeWorkspace"]["id"] = 3
            self.assertIsNone(k.reverse_move(move))

    @patch("yoke.time.sleep")
    def test_wrong_monitor_cannot_pass_verification(self, _):
        wrong = dict(self.client, workspace=dict(type="normal", id=1))
        with (patch("yoke.read_state", return_value=(self.screens, [self.client])),
              patch("yoke.hypr", side_effect=["ok"] + [json.dumps([wrong])] * 10),
              self.assertRaisesRegex(ValueError, "unverified")):
            k.apply_action(self.menu["a1"])

    @patch("yoke.hypr")
    def test_verify(self, hypr):
        with patch("yoke.read_state", return_value=(self.screens, [self.client])):
            for code, change in [("a1", dict(workspace=dict(id=1), monitor=0)),
                                 ("a0", dict(focusHistoryID=0))]:
                hypr.side_effect = ["ok", json.dumps([self.client | change])]
                k.apply_action(self.menu[code])
                hypr.assert_any_call("dispatch", self.menu[code].dispatcher())

    @patch("yoke.decide")
    @patch("yoke.hypr")
    def test_default_is_preview(self, hypr, decide):
        decide.return_value = self.reply
        with (patch("yoke.read_state", return_value=(self.screens, [self.client])),
              patch.dict(k.os.environ, {"GEMINI_API_KEY": "test", "YOKE_KEYRING": "0"}),
              patch("sys.argv", ["yoke", "--ask", "Move Firefox to the laptop"]),
              patch("sys.stdout", new_callable=io.StringIO) as out):
            k.main()
            self.assertIn("Preview only", out.getvalue())
        hypr.assert_not_called()

    @patch("yoke.http.client.HTTPSConnection")
    def test_request(self, connect):
        response = connect.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps(self.reply).encode()
        body = k.payload("Focus Firefox", self.menu)
        self.assertEqual(k.decide(body, "test"), self.reply)
        connect.return_value.request.assert_called_once_with(
            "POST", "/v1beta/decisions", json.dumps(body),
            {"Content-Type": "application/json", "x-goog-api-key": "test"})
        response.status = 429
        with self.assertRaises(ValueError):
            k.decide(body, "test")
