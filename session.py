"""Yoke's multi-step voice and text session, rendered on a Wayland layer."""

import asyncio
import math
import signal

from panel import Gtk, Gdk, Layer, Pango, GLibEventLoop
from appearance import STYLE, draw_mark, draw_wave
import cairo
import demo
import desktop
import pilot
import preferences
from shortcut import Binding
import yoke


def label(text="", name="notice", width=58):
    return Gtk.Label(
        label=text,
        name=name,
        xalign=0,
        wrap=True,
        max_width_chars=width,
        wrap_mode=Pango.WrapMode.WORD_CHAR,
        selectable=False,
    )


def button(title, fn, name="normal"):
    btn = Gtk.Button(label=title, name=name)
    btn.connect("clicked", lambda *_: fn())
    return btn


def marker(monitor, x, y):
    monitors = Gdk.Display.get_default().get_monitors()
    output = next((m for m in monitors if m.get_connector() == monitor["name"]), None)
    if output is None:
        raise ValueError("Cannot identify the monitor for this point.")
    win = Gtk.Window(decorated=False, resizable=False)
    Layer.init_for_window(win)
    Layer.set_namespace(win, "yoke-marker")
    Layer.set_layer(win, Layer.Layer.OVERLAY)
    Layer.set_monitor(win, output)
    for edge, offset in [(Layer.Edge.LEFT, x - monitor["x"]), (Layer.Edge.TOP, y - monitor["y"])]:
        Layer.set_anchor(win, edge, True)
        Layer.set_margin(win, edge, offset - 32)
    Layer.set_exclusive_zone(win, -1)
    area = Gtk.DrawingArea(content_width=64, content_height=64)

    def draw(_, cr, *args):
        for size, color in [(7, (0.1, 0.1, 0.12)), (4, (1, 0.8, 0.315))]:
            cr.set_line_width(size)
            cr.set_source_rgb(*color)
            cr.arc(32, 32, 22, 0, math.tau)
            cr.stroke()
        cr.arc(32, 32, 4, 0, math.tau)
        cr.fill()

    area.set_draw_func(draw)
    win.set_child(area)
    win.connect("map", lambda *_: win.get_surface().set_input_region(cairo.Region()))
    win.present()
    return win


class Session:
    def __init__(self, children, apply, player=None, auto=False, project=None):
        prefs = preferences.read()
        self.project = project
        self.welcomed = prefs.get("welcomed", False)
        self.at_top = prefs.get("top", True)
        self.requests = []
        self.restart_voice = False
        self.live_text = ""
        self.player = player
        self.auto = auto
        self.children = children
        self.apply = apply
        self.task = self.confirm = self.finish = self.desk = None
        self.closed = asyncio.Event()
        self.history = []
        self.choices = []
        self.levels = [0.0] * 19
        self.busy = False
        self.stop_listening = False
        self.window = Gtk.Window(title="Yoke", resizable=False, decorated=False)
        Layer.init_for_window(self.window)
        Layer.set_namespace(self.window, "yoke-session")
        Layer.set_layer(self.window, Layer.Layer.OVERLAY)
        Layer.set_keyboard_mode(self.window, Layer.KeyboardMode.ON_DEMAND)
        edge = Layer.Edge.TOP if self.at_top else Layer.Edge.BOTTOM
        Layer.set_anchor(self.window, edge, True)
        Layer.set_margin(self.window, edge, 8)
        self.window.connect("close-request", self.close)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self.key)
        self.window.add_controller(keys)
        self.mode = "Rehearsal" if children else "Review" if apply else "Preview"
        if player:
            self.mode = "Media · Auto" if auto else "Media · " + self.mode
        self.editing = False
        self.phase = "loading"
        box = Gtk.Box(name="session", orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_size_request(380, -1)
        self.window.set_child(box)
        header = Gtk.Box(spacing=5)
        box.append(header)
        mark = Gtk.DrawingArea(content_width=22, content_height=22, valign=Gtk.Align.CENTER)
        mark.set_draw_func(draw_mark)
        header.append(mark)
        header.append(label("Yoke", "title"))
        header.append(
            Gtk.Separator(
                name="divider",
                orientation=Gtk.Orientation.VERTICAL,
                valign=Gtk.Align.CENTER,
                margin_start=5,
                margin_end=5,
            )
        )
        self.status = Gtk.Label(name="status", xalign=0, hexpand=True)
        header.append(self.status)
        self.pick = button("Windows", self.choose, "scope")
        self.pick.set_tooltip_text("Change the shared windows")
        header.append(self.pick)

        def icon(symbol, title, callback, toggle=False):
            cls = Gtk.ToggleButton if toggle else Gtk.Button
            btn = cls(name="quiet", icon_name=symbol + "-symbolic", tooltip_text=title)
            btn.update_property([Gtk.AccessibleProperty.LABEL], [title])
            btn.connect("toggled" if toggle else "clicked", callback)
            header.append(btn)
            return btn

        self.log = icon("document-open-recent", "Recent actions", self.toggle_drawer, True)
        self.settings = icon("preferences-system", "Voice settings", self.toggle_drawer, True)
        self.anchor = icon("go-up", "Move Yoke to the top", self.switch_edge)
        if self.at_top:
            self.anchor.set_icon_name("go-down-symbolic")
            self.anchor.set_tooltip_text("Move Yoke to the bottom")
        icon("window-close", "Close Yoke", self.close)
        self.caption = label("", "caption", 40)
        self.caption.set_visible(False)
        box.append(self.caption)
        self.message = label("", "message", 42)
        box.append(self.message)
        self.options = Gtk.Box(name="options", orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.scroll = Gtk.ScrolledWindow(max_content_height=194, propagate_natural_height=True)
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_child(self.options)
        box.append(self.scroll)
        self.images = Gtk.CheckButton(label="Include screenshots of selected windows")
        self.images.set_active(True)
        box.append(self.images)
        self.trace = label("", "trace", 40)
        self.details = Gtk.Box(name="drawer", orientation=Gtk.Orientation.VERTICAL, spacing=5)
        self.repeat = Gtk.CheckButton(label="Listen after each answer, up to five turns")
        self.continuous = Gtk.CheckButton(label="Keep listening until I stop")
        self.repeat.connect("toggled", self.listen_mode)
        self.continuous.connect("toggled", self.listen_mode)
        self.interrupt = Gtk.CheckButton(label="Listen locally for “stop” or “change” while acting")
        self.interrupt.set_tooltip_text("Requires the optional Vosk model. Say change, then wait for Mic on.")
        self.captions = Gtk.CheckButton(label="Show live captions")
        self.captions.set_active(prefs.get("captions", True))
        self.captions.connect("toggled", self.save_preferences)
        self.long_pauses = Gtk.CheckButton(label="Wait one second for me to continue")
        self.long_pauses.set_tooltip_text("Allow a longer pause during a command. Finish still works immediately.")
        self.long_pauses.set_active(prefs.get("long_pauses", False))
        self.long_pauses.connect("toggled", self.save_preferences)
        for setting in (self.repeat, self.continuous, self.interrupt, self.long_pauses, self.captions):
            self.details.append(setting)
        self.details.append(button("Clear conversation", self.forget))
        self.details.append(
            label(
                "Media mode sends commands and recent steps to Gemini Live. No screenshots."
                if player
                else "Gemini Live receives your requests, selected controls and any enabled screenshots."
            )
        )
        box.append(self.details)
        self.events = Gtk.Box(name="drawer", orientation=Gtk.Orientation.VERTICAL, spacing=9)
        self.timeline = Gtk.ScrolledWindow(max_content_height=170, propagate_natural_height=True)
        self.timeline.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.timeline.set_child(self.events)
        box.append(self.timeline)
        box.append(self.trace)
        self.note = label(width=40)
        box.append(self.note)

        self.entry = Gtk.Entry(
            hexpand=True, max_length=500, width_chars=10, placeholder_text="Ask Yoke to do something…"
        )
        self.entry.update_property([Gtk.AccessibleProperty.LABEL], ["Desktop command"])
        self.entry.connect(
            "activate", lambda *_: self.start() if self.entry.get_text().strip() else None
        )
        self.entry.connect("changed", lambda *_: self.update())
        row = Gtk.Box(spacing=7)
        box.append(row)
        self.spinner = Gtk.Spinner(width_request=19, valign=Gtk.Align.CENTER)
        self.active = label("", "activity", 18)
        self.active.set_hexpand(True)
        self.wave = Gtk.DrawingArea(
            content_width=76, content_height=30, hexpand=True, valign=Gtk.Align.CENTER
        )
        self.wave.set_draw_func(lambda a, cr, w, h: draw_wave(a, cr, w, h, self.levels))
        self.go = button("Speak", self.start, "primary")
        self.stop = button("Stop", self.stop_task, "stop")
        self.ok = button("Apply", self.approve, "primary")
        self.done = button("Finish", self.end_clip)
        self.undo = button("Undo", self.reverse)
        self.steer = button("Change", self.redirect)
        self.steer.set_tooltip_text("Stop this task and give a new instruction (Ctrl+L)")
        self.refresh = button("Refresh", self.choose)
        self.go_text = Gtk.Label()
        self.go_icon = Gtk.Image()
        content = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER)
        content.append(self.go_icon)
        content.append(self.go_text)
        self.go.set_child(content)
        for b in [
            self.entry,
            self.spinner,
            self.active,
            self.wave,
            self.undo,
            self.refresh,
            self.go,
            self.steer,
            self.done,
            self.ok,
            self.stop,
        ]:
            row.append(b)
        self.set_phase("loading", "Looking for windows…")

    def save_preferences(self, *_):
        try:
            preferences.save(top=self.at_top, captions=self.captions.get_active(),
                             welcomed=self.welcomed, long_pauses=self.long_pauses.get_active())
        except OSError:
            self.message.set_text("Preferences could not be saved.")
            self.message.set_visible(True)

    def listen_mode(self, sender):
        if sender.get_active():
            other = self.repeat if sender is self.continuous else self.continuous
            other.set_active(False)
        self.update()

    def forget(self, *_):
        if self.busy:
            return
        self.requests.clear()
        self.history.clear()
        self.live_text = ""
        self.caption.set_text("")
        self.trace.set_text("")
        self.settings.set_active(False)
        self.set_phase("ready", "Conversation cleared")

    def toggle_voice(self):
        if self.busy:
            self.stop_task()
        elif self.phase == "ready" and not self.entry.get_text().strip():
            self.start()

    def transcript(self, words):
        self.live_text = words.strip()
        self.caption.set_text(self.live_text)
        self.caption.set_visible(bool(self.live_text) and self.captions.get_active())

    def switch_edge(self, *_):
        self.at_top = not self.at_top
        self.save_preferences()
        for edge, active in [(Layer.Edge.BOTTOM, not self.at_top), (Layer.Edge.TOP, self.at_top)]:
            Layer.set_anchor(self.window, edge, active)
            Layer.set_margin(self.window, edge, 8 if active else 0)
        self.anchor.set_icon_name("go-down-symbolic" if self.at_top else "go-up-symbolic")
        title = "Move Yoke to the bottom" if self.at_top else "Move Yoke to the top"
        self.anchor.set_tooltip_text(title)
        self.anchor.update_property([Gtk.AccessibleProperty.LABEL], [title])

    def toggle_drawer(self, sender):
        if sender.get_active():
            (self.log if sender is self.settings else self.settings).set_active(False)
        self.details.set_visible(self.settings.get_active())
        self.timeline.set_visible(self.log.get_active())
        if self.log.get_active():
            while item := self.events.get_first_child():
                self.events.remove(item)
            for event in reversed(self.history or ["No completed actions yet."]):
                self.events.append(label(event, "history", 49))

    def meter(self, level):
        self.levels = self.levels[1:] + [min(1.0, level * 1.8)]
        self.wave.queue_draw()

    def set_phase(self, phase, message):
        self.phase = phase
        ready = phase == "ready"
        selecting = phase == "select"
        welcome = phase == "welcome"
        self.images.set_visible(selecting)
        self.caption.set_visible(bool(self.live_text) and self.captions.get_active()
                                 and phase in ("mic", "work", "approve"))
        listening = phase == "mic"
        running = phase in ("work", "loading", "stopping")
        approving = phase == "approve"
        if not ready:
            self.log.set_active(False)
            self.settings.set_active(False)
        self.details.set_visible(ready and self.settings.get_active())
        self.timeline.set_visible(ready and self.log.get_active())
        self.settings.set_visible(ready)
        self.log.set_visible(ready)
        self.levels = [0.0] * 19
        self.wave.set_visible(listening)
        self.wave.queue_draw()
        status = (
            "Local only"
            if selecting or welcome
            else "Mic on"
            if listening
            else ("Say stop · Local mic" if self.stop_listening else "Mic off")
        )
        self.status.set_tooltip_text(None)
        self.status.set_text(self.mode + "  ·  " + status)
        self.status.set_css_classes(["hot"] if listening or self.stop_listening else [])
        self.message.set_text(message)
        self.message.set_name("review" if approving else "message")
        self.message.set_visible(bool(message) and (ready or selecting or approving or welcome or phase == "error"))
        self.active.set_wrap(not listening)
        self.active.set_visible(running)
        self.active.set_text("" if listening else message if running else "")
        self.spinner.set_visible(running)
        self.spinner.set_spinning(running)
        self.scroll.set_visible(selecting and bool(self.choices))
        self.entry.set_visible(ready)
        self.entry.set_placeholder_text(
            "New instruction…"
            if self.editing
            else "Try “Add a task called Check lighting”"
            if self.children
            else "Try “Open Firefox”"
            if self.player
            else "Type a command…"
        )
        self.pick.set_visible(ready and not self.children and not self.player)
        self.note.set_visible(selecting or welcome)
        self.trace.set_visible(ready and self.trace.get_text().startswith("Preview"))
        self.go.set_visible(ready or selecting or welcome)
        self.done.set_visible(listening)
        self.steer.set_visible(phase in ("mic", "work", "approve"))
        self.stop.set_visible(phase in ("mic", "work", "approve"))
        self.ok.set_visible(approving)
        self.refresh.set_visible(selecting or phase == "error")
        self.undo.set_visible(bool(ready and self.desk and self.desk.history))
        if ready:
            count = len(self.desk.allowed)
            self.pick.set_label(f"{count} window" + ("" if count == 1 else "s"))
            self.status.set_text(self.mode + "  ·  Mic off")
            self.status.set_tooltip_text(
                "Mic off. Media commands use no screenshots."
                if self.player
                else "Mic off. Your request and chosen controls go to Google."
            )
        self.update()

    def update(self):
        if self.phase == "welcome":
            title, symbol = "Get started", "go-next"
            self.go.set_sensitive(True)
        elif self.phase == "select":
            n = sum(check.get_active() for _, check in self.choices)
            title = "Choose up to 4" if n > 4 else f"Continue ({n})" if n else "Launcher only"
            symbol = "go-next"
            self.go.set_sensitive(n <= 4)
        elif self.phase == "ready":
            typed = bool(self.entry.get_text().strip())
            voice_title = "Speak · 5 turns" if self.repeat.get_active() else "Speak"
            if self.continuous.get_active():
                voice_title = "Speak · Continuous"
            title, symbol = ("Send", "go-up") if typed else (voice_title, "audio-input-microphone")
            self.go.set_sensitive(True)
        else:
            return
        self.go_text.set_text(title)
        self.go_icon.set_from_icon_name(symbol + "-symbolic")
        self.go.update_property([Gtk.AccessibleProperty.LABEL], [title])

    def choose(self):
        if self.busy:
            return
        self.set_phase("loading", "Looking for windows…")
        if not self.welcomed:
            self.note.set_text("Speak turns on your microphone. Gemini Live receives your commands. "
                               "Stop cancels the next action. Review which windows you share.")
            self.set_phase("welcome", "Welcome to Yoke")
            return
        if self.player:
            self.desk = self.player
            self.set_phase("ready", "Search YouTube or play " + self.player.name)
            return
        self.task = asyncio.create_task(self.discover())

    async def discover(self):
        try:
            if self.children:
                state = await demo.wait_for_charts(self.children, yoke.read_state)
            else:
                state = await asyncio.to_thread(yoke.read_state)
            windows = desktop.visible(state, self.children)
            if self.children:
                self.desk = desktop.Desktop(windows, self.children)
                self.set_phase("ready", "")
                return
            self.choices.clear()
            while child := self.options.get_first_child():
                self.options.remove(child)
            for w in windows:
                monitor = next(m for m in state[0] if m["id"] == w["monitor"])
                check = Gtk.CheckButton()
                line = Gtk.Label(
                    label=f"{desktop.appname(w)}   ·   {monitor['name']}   ·   {w['title'][:60]}",
                    xalign=0,
                    ellipsize=Pango.EllipsizeMode.END,
                    max_width_chars=39,
                )
                check.set_child(line)
                check.connect("toggled", lambda *_: self.update())
                self.options.append(check)
                self.choices.append((w, check))
            self.set_phase("select", "Choose up to four windows" if windows else "No eligible windows")
            self.note.set_text(
                "Gemini receives selected control labels and states. Screenshots can include covered content."
                + (f" Project access · {self.project}" if self.project else "")
            )
        except Exception as e:
            self.set_phase("error", str(e) if type(e) is ValueError else "Window discovery failed.")

    def key(self, _, key, keycode, state):
        if key in (Gdk.KEY_l, Gdk.KEY_L) and state & Gdk.ModifierType.CONTROL_MASK:
            if self.busy:
                self.redirect()
            elif self.phase == "ready":
                self.entry.grab_focus()
            return True
        if key != Gdk.KEY_Escape:
            return False
        if self.log.get_active() or self.settings.get_active():
            self.log.set_active(False)
            self.settings.set_active(False)
        elif self.busy:
            self.stop_task()
        else:
            self.close()
        return True

    def close(self, *_):
        self.closed.set()
        return True

    def redirect(self):
        if self.busy:
            self.editing = True
            self.stop_task()

    def stop_task(self):
        if self.busy and self.task and not self.task.done() and not self.task.cancelling():
            self.task.cancel()
            self.set_phase("stopping", "Stopping…")

    def approve(self):
        if self.phase == "approve" and self.confirm and not self.confirm.done():
            self.confirm.set_result(True)

    def end_clip(self):
        if self.finish and not self.finish.done():
            self.finish.set_result(True)

    def start(self):
        if self.phase == "welcome":
            self.welcomed = True
            self.save_preferences()
            self.choose()
            return
        if self.phase == "select":
            windows = [w for w, check in self.choices if check.get_active()]
            self.desk = desktop.Desktop(windows, project=self.project, images=self.images.get_active())
            self.requests.clear()
            self.history.clear()
            self.trace.set_text("")
            self.set_phase("ready", "" if windows else "Open an app or switch workspaces")
            return
        if self.busy or self.phase != "ready":
            return
        text = self.entry.get_text().strip()
        self.entry.set_text("")
        self.transcript("")
        self.busy = True
        self.editing = False
        self.trace.set_text("")
        self.set_phase("work", "Connecting to Gemini Live…")
        self.task = asyncio.create_task(self.turns(text))
        self.task.add_done_callback(self.before_start_cancel)

    def reverse(self):
        if self.busy or not self.desk.history:
            return
        self.busy = True
        self.editing = False
        self.set_phase("work", "Restoring layout…")
        self.task = asyncio.create_task(self.turns("", undo=True))
        self.task.add_done_callback(self.before_start_cancel)

    def before_start_cancel(self, task):
        if self.task is task and task.cancelled() and self.busy:
            self.busy = False
            self.set_phase("ready", "Stopped")
            if self.editing:
                self.entry.grab_focus()

    def listening(self, active):
        if self.phase != "stopping":
            self.set_phase(
                "mic" if active else "work",
                "Listening…  Pause to finish."
                if active
                else "Understanding request…"
                if self.player
                else "Reading the windows…",
            )

    async def execute_auto(self, step):
        return await self.execute(step, approved=True)

    async def execute(self, step, approved=False):
        op, tag, value = step.op, step.target, step.value
        desc = self.desk.describe(op, tag, value)
        if op in ("point", "tap", "drag"):
            w = self.desk.checked(tag)
            x, y = desktop.coords(w, value, op == "drag")[0]
            ring = marker(self.desk.screens[w["monitor"]], x, y)
            try:
                self.set_phase("work", desc)
                await asyncio.sleep(1.6 if op == "point" else 0.8)
            finally:
                ring.destroy()
            if op == "point":
                return "Highlighted " + desktop.appname(w)
        if not self.apply:
            self.trace.set_text("Preview · " + desc)
            return None
        if not self.children and not approved:
            self.confirm = asyncio.get_running_loop().create_future()
            hint = None
            if tag in self.desk.controls and self.desk.controls[tag][1]["role"] == "visual":
                key, item = self.desk.controls[tag]
                w = self.desk.checked(key)
                x, y, width, height = item["rect"]
                hint = marker(
                    self.desk.screens[w["monitor"]],
                    w["at"][0] + x + width // 2,
                    w["at"][1] + y + height // 2,
                )
            self.set_phase("approve", desc)
            try:
                await self.confirm
            finally:
                if hint:
                    hint.destroy()
        self.set_phase("work", desc)
        if op in ("tap", "click", "drag"):
            await asyncio.sleep(0.1)
        if self.player:
            self.player.stopped.clear()
        # The confirmation shows the full destination. Keep local absolute paths out of context.
        if op == "project":
            desc = f"Open in {tag} · {value}"
        operation = asyncio.create_task(asyncio.to_thread(self.desk.perform, op, tag, value))
        try:
            result = await asyncio.shield(operation)
        except asyncio.CancelledError:
            # A submitted desktop step must settle before another request can start.
            if self.player:
                self.player.stopped.set()
            try:
                self.remember(desc, await operation)
            except InterruptedError:
                pass
            raise
        self.remember(desc, result)
        self.set_phase("work", result if self.player else result + " · Checking for the next step…")
        return result

    def remember(self, desc, result):
        self.history.append(desc + " · " + result)
        del self.history[:-12]

    def local_mic(self):
        self.stop_listening = True
        self.status.set_css_classes(["hot"])
        self.status.set_text("Local mic · Say stop or change")

    def voice_redirect(self):
        if self.busy and self.phase in ("work", "approve"):
            self.restart_voice = True
            self.stop_task()

    async def turns(self, text, undo=False):
        result = "Stopped"
        try:
            if undo:
                result = await self.execute(pilot.Step("undo", "", ""), approved=True)
                return
            stop_mic = None
            if not text and self.interrupt.get_active():
                import fast

                await asyncio.to_thread(fast.load_model)
                stop_mic = self.local_mic
            continuous = not text and self.continuous.get_active()
            remaining = 5 if not text and self.repeat.get_active() else 1
            async with pilot.Conversation(self.transcript) as channel:
                while continuous or remaining:
                    self.finish = asyncio.get_running_loop().create_future()
                    self.transcript("")
                    context = self.requests[-3:] + self.history[-3:]
                    result = await pilot.run(
                        self.desk, context, text,
                        self.execute_auto if self.auto and self.player else self.execute,
                        self.listening, self.meter, self.finish, stop_mic,
                        conversation=channel, continuous=continuous, redirect=self.voice_redirect,
                        long_pauses=self.long_pauses.get_active(),
                    )
                    self.stop_listening = False
                    if result in ("Canceled", "Stopped"):
                        break
                    if text or self.live_text:
                        self.requests.append("Previous request: " + (text or self.live_text))
                        del self.requests[:-3]
                    remaining -= 1
                    if continuous or remaining:
                        self.set_phase("work", result)
                        await asyncio.sleep(0.18)
        except asyncio.CancelledError:
            result = "Stopped. No further steps will run."
        except Exception as exc:
            result = (
                str(exc)
                if type(exc) is ValueError
                else "Session stopped. Check the desktop and connection."
            )
        finally:
            self.busy = False
            self.stop_listening = False
            if self.restart_voice and not self.closed.is_set():
                self.restart_voice = False
                self.set_phase("ready", "Listening for your correction…")
                self.start()
            elif self.editing:
                self.set_phase("ready", "Stopped. Enter a new instruction.")
                self.entry.grab_focus()
            else:
                self.set_phase("ready", result or "Ready")


async def main(children, apply, player=None, auto=False, conversation=False,
               continuous=False, shortcut=False, project=None):
    Gtk.init()
    if not Layer.is_supported():
        raise ValueError("Yoke needs Wayland layer shell.")
    provider = Gtk.CssProvider()
    provider.load_from_data(STYLE)
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, 810)
    ui = Session(children, apply, player, auto, project)
    ui.repeat.set_active(conversation)
    ui.continuous.set_active(continuous)
    loop = asyncio.get_running_loop()
    binding = Binding(loop, ui.toggle_voice) if shortcut else None
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        loop.add_signal_handler(sig, ui.close)
    ui.window.present()
    ui.choose()
    try:
        await ui.closed.wait()
    finally:
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            loop.remove_signal_handler(sig)
        if ui.task and not ui.task.done():
            if not ui.task.cancelling():
                ui.task.cancel()
            await asyncio.gather(ui.task, return_exceptions=True)
        ui.window.destroy()
        if binding:
            binding.close()


def run(children=None, apply=False, player=None, auto=False, conversation=False, **options):
    with asyncio.Runner(loop_factory=GLibEventLoop) as runner:
        runner.run(main(children, apply, player, auto, conversation, **options))
