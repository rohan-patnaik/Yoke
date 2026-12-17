"""Cancellation boundaries for the session bar. No display or network required."""

import asyncio
import threading
import unittest
from unittest.mock import Mock

import pilot

try:
    from session import Session
except (ImportError, OSError):
    Session = None


@unittest.skipIf(Session is None, "GTK layer shell unavailable")
class SteeringTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.ui = Session.__new__(Session)
        self.ui.player = None
        self.ui.history = []
        self.ui.busy = True
        self.ui.editing = False
        self.ui.stop_listening = False
        self.ui.trace = Mock()
        self.ui.entry = Mock()
        self.ui.desk = Mock()
        self.ui.desk.describe.return_value = "Focus Atlas"
        self.ui.desk.controls = {}
        self.ui.set_phase = Mock()
        self.ui.apply = True
        self.ui.children = None
        self.step = pilot.Step("focus", "w1", "")

    async def test_change_while_reviewing_does_not_apply(self):
        self.ui.task = asyncio.create_task(self.ui.execute(self.step))
        await asyncio.sleep(0)
        self.ui.set_phase.assert_called_with("approve", "Focus Atlas")
        self.ui.redirect()
        with self.assertRaises(asyncio.CancelledError):
            await self.ui.task
        self.assertTrue(self.ui.editing)
        self.ui.desk.perform.assert_not_called()
        self.assertFalse(self.ui.history)

    async def test_change_waits_for_submitted_action_and_remembers_it(self):
        started = asyncio.Event()
        release = threading.Event()
        loop = asyncio.get_running_loop()

        def perform(*_):
            loop.call_soon_threadsafe(started.set)
            if not release.wait(3):
                raise TimeoutError()
            return "Focused"

        self.ui.desk.perform.side_effect = perform
        self.ui.task = asyncio.create_task(self.ui.execute(self.step, approved=True))
        try:
            await asyncio.wait_for(started.wait(), 1)
            self.ui.redirect()
            await asyncio.sleep(0)
            self.assertFalse(self.ui.task.done())
            self.ui.stop_task()
        finally:
            release.set()
        with self.assertRaises(asyncio.CancelledError):
            await self.ui.task
        self.ui.desk.perform.assert_called_once()
        self.assertEqual(self.ui.history, ["Focus Atlas · Focused"])

    async def test_immediate_change_returns_to_entry(self):
        self.ui.task = asyncio.create_task(self.ui.turns("anything"))
        self.ui.redirect()
        with self.assertRaises(asyncio.CancelledError):
            await self.ui.task
        self.ui.before_start_cancel(self.ui.task)
        self.assertFalse(self.ui.busy)
        self.ui.entry.grab_focus.assert_called_once()

    async def test_recent_actions_bounded(self):
        for i in range(20):
            self.ui.remember(str(i), "done")
        self.assertEqual(len(self.ui.history), 12)
        self.assertEqual(self.ui.history[0], "8 · done")
