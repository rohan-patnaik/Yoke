"""GTK 4 layer surface for reviewing one Yoke proposal at a time."""
import asyncio
import ctypes
import io
import signal
import time

import cairo
import gi

# Layer shell must load before GTK initializes its Wayland backend.
ctypes.CDLL("libgtk4-layer-shell.so.0", mode=ctypes.RTLD_GLOBAL)
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.events import GLibEventLoop
from gi.repository import Gdk, Gtk, Gtk4LayerShell as Layer, Pango

import demo
import fast as quick
import vision
import voice
import yoke
from appearance import STYLE, draw_mark, draw_wave


def draw_preview(_, cr, width, height, surface):
    w, h = surface.get_width(), surface.get_height()
    scale = min(width / w, height / h)
    cr.translate((width - w*scale)/2, (height - h*scale)/2)
    cr.scale(scale, scale)
    cr.set_source_surface(surface, 0, 0)
    cr.paint()


class Panel:
    def __init__(self, sandbox, allow_apply, children=None, hands_free=False, fast=False):
        self.sandbox = sandbox
        self.allow_apply = allow_apply and not sandbox
        self.mode = "Sandbox" if sandbox else "Desktop" if self.allow_apply else "Preview"
        self.children = children
        self.fast = fast
        self.hands_free = bool(hands_free and children and self.allow_apply)
        if children:
            self.mode = "Demo · Auto" if self.hands_free else "Demo" if self.allow_apply else "Demo · Preview"
        if self.fast:
            self.mode += " · Fast"
        self.frames = []
        self.menu = {}
        self.closed = asyncio.Event()
        self.task = None
        self.finish = None
        self.pending = None
        self.listening_at = None
        self.window = Gtk.Window(title="Yoke", resizable=False, decorated=False)
        Layer.init_for_window(self.window)
        Layer.set_namespace(self.window, "yoke")
        Layer.set_layer(self.window, Layer.Layer.OVERLAY)
        Layer.set_keyboard_mode(self.window, Layer.KeyboardMode.ON_DEMAND)
        Layer.set_anchor(self.window, Layer.Edge.BOTTOM, True)
        Layer.set_margin(self.window, Layer.Edge.BOTTOM, 28)
        self.window.connect("close-request", self.close)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self.key)
        self.window.add_controller(keys)

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, name="body")
        body.set_size_request(472, -1)
        self.window.set_child(body)
        header = Gtk.Box(spacing=8)
        body.append(header)
        mark = Gtk.DrawingArea(content_width=23, content_height=23, valign=Gtk.Align.CENTER)
        mark.set_draw_func(draw_mark)
        header.append(mark)
        header.append(Gtk.Label(label="Yoke", name="title"))
        self.status = Gtk.Label(name="status", xalign=1, hexpand=True)
        header.append(self.status)
        self.levels = [0.] * 18
        self.wave = Gtk.DrawingArea(content_width=78, content_height=24)
        self.wave.set_draw_func(lambda a,cr,w,h: draw_wave(a, cr, w, h, self.levels))
        header.append(self.wave)
        close = Gtk.Button(icon_name="window-close-symbolic", name="close", tooltip_text="Close Yoke")
        close.connect("clicked", lambda *_: self.close())
        header.append(close)

        self.gallery = Gtk.Box(spacing=8, homogeneous=True)
        body.append(self.gallery)
        self.note = Gtk.Label(name="note", xalign=0)
        body.append(self.note)
        row = Gtk.Box(spacing=10)
        body.append(row)
        self.look = Gtk.Button(icon_name="camera-photo-symbolic",
                               tooltip_text="Preview eligible windows locally")
        self.look.connect("clicked", lambda *_: self.preview())
        row.append(self.look)
        self.entry = Gtk.Entry(hexpand=True, placeholder_text="Move Firefox to my laptop", max_length=450)
        self.entry.connect("changed", lambda *_: self.set_button())
        self.entry.connect("activate", lambda *_: self.start() if self.entry.get_text().strip() else None)
        row.append(self.entry)
        self.message = Gtk.Label(name="message", hexpand=True, xalign=0, wrap=True,
                                 max_width_chars=30, wrap_mode=Pango.WrapMode.WORD_CHAR)
        row.append(self.message)
        self.cancel = Gtk.Button(label="Cancel")
        self.cancel.connect("clicked", lambda *_: self.reset())
        row.append(self.cancel)
        self.primary = Gtk.Button(name="primary")
        self.primary.connect("clicked", lambda *_: self.activate())
        row.append(self.primary)
        self.ready()

    def show(self, phase, status, message="", button=None, warn=False):
        self.phase = phase
        self.wave.set_visible(phase=="clip")
        self.status.set_css_classes(["hot"] if phase in ("listening","clip") else [])
        if phase != "clip":
            self.levels = [0.] * 18
        self.status.set_text(f"{self.mode}   ·   {status}")
        self.message.set_text(message)
        editing = phase in ("idle", "images")
        self.message.set_visible(not editing)
        self.gallery.set_visible(phase == "images")
        self.note.set_visible(phase == "images")
        self.look.set_visible(phase == "idle" and not self.sandbox and not self.children and not self.fast)
        if phase == "images":
            move = any(a.destination for a in self.menu.values())
            example = "Focus the falling chart" if self.children else "Describe a window"
            self.entry.set_placeholder_text(example)
            if self.children and not move:
                self.status.set_text(f"{self.mode}   ·   Focus only · Mic off")
        else:
            self.entry.set_placeholder_text("Move Firefox to my laptop")
        self.message.set_css_classes(["warn"] if warn else [])
        self.entry.set_visible(editing)
        self.cancel.set_visible(phase in ("waiting", "listening", "review", "images", "clip", "auto"))
        self.primary.set_sensitive(True)
        self.primary.set_visible(button is not None)
        if button:
            self.primary.set_label(button)

    async def meter(self, frame, level):
        self.levels = self.levels[1:] + [min(1., level*1.8)]
        self.wave.queue_draw()

    def set_button(self):
        if self.phase == "idle":
            self.primary.set_label("Send" if self.entry.get_text().strip() else "Speak")
        elif self.phase == "images":
            selected = sum(check.get_active() for _, check in self.frames)
            self.primary.set_sensitive(selected > 0)
            self.primary.set_label("Share + send" if self.entry.get_text().strip() else "Share + speak")
            if self.fast and not self.entry.get_text().strip():
                suffix = " · No countdown" if self.hands_free else ""
                self.note.set_text(f"{selected} images to Google  ·  Voice stays local{suffix}")
            else:
                self.note.set_text(f"Share {selected} of {len(self.frames)} images with Google plus your text or voice.")

    def clear_images(self):
        self.frames.clear()
        self.menu = {}
        while tile := self.gallery.get_first_child():
            self.gallery.remove(tile)

    def ready(self):
        self.clear_images()
        self.pending = None
        self.listening_at = None
        self.entry.set_text("")
        self.show("idle", "Gemini · Mic off", button="Speak")
        if self.children or self.fast:
            self.entry.set_visible(False)
            self.message.set_visible(True)
            self.message.set_text("Atlas and Orbit only" if self.children else "Visual commands")
            self.primary.set_label("Preview charts" if self.children else "Choose windows")

    def key(self, _, keyval, *args):
        if keyval != Gdk.KEY_Escape:
            return False
        if self.phase == "idle":
            self.close()
        else:
            self.reset()
        return True

    def close(self, *_):
        self.closed.set()
        return True

    def reset(self):
        if self.task and not self.task.done():
            self.task.cancel()
        if self.finish and not self.finish.done():
            self.finish.cancel()
        self.ready()

    def activate(self):
        if self.phase == "idle" and (self.children or self.fast):
            self.preview()
        elif self.phase in ("idle", "images"):
            self.start()
        elif self.phase == "clip" and not self.finish.done():
            self.finish.set_result(True)
            self.show("waiting", "Stopping microphone", "Preparing request…")
        elif self.phase == "listening" and self.pending and not self.finish.done():
            self.finish.set_result(self.pending)
            self.show("waiting", "Stopping microphone", "Finishing review…")
        elif self.phase == "review" and self.allow_apply:
            self.commit(self.pending)
        elif self.phase == "moved":
            try:
                action = yoke.reverse_move(self.pending)
                if action is None:
                    raise ValueError("Window or workspace changed. Undo canceled.")
                self.commit(action, undo=True)
            except Exception as exc:
                self.error(exc)
        else:
            self.ready()

    def commit(self, action, undo=False):
        if not self.allow_apply or not action:
            return
        try:
            yoke.apply_action(action, demo_children=self.children)
            if action.destination and not undo:
                self.show("moved", "Move verified", f"{action.app} is on {action.target_name}", "Undo")
                self.cancel.set_label("Done")
                self.cancel.set_visible(True)
            else:
                self.show("done", "Verified", "Window moved back" if undo else action.description(), "Done")
        except Exception as exc:
            self.error(exc)

    def error(self, exc):
        self.pending = None
        self.clear_images()
        message = str(exc) if type(exc) is ValueError else "Couldn’t complete that request. Check the connection and try again."
        self.show("done", "Stopped", message, "Back", warn=True)

    def preview(self):
        if self.sandbox or self.phase != "idle" or (self.task and not self.task.done()):
            return
        self.cancel.set_label("Cancel")
        self.show("waiting", "Local only · Mic off", "Reading windows…")
        self.task = asyncio.create_task(self.capture())

    async def capture(self):
        try:
            if self.children:
                monitors, clients = await demo.wait_for_charts(self.children, yoke.read_state)
            else:
                monitors, clients = await asyncio.to_thread(yoke.read_state)
            self.menu = yoke.actions(monitors, clients, visual=True)
            if self.children and len({a.identity for a in self.menu.values()}) != 2:
                raise ValueError("Show both charts on a numbered workspace.")
            if self.fast:
                await asyncio.to_thread(quick.load_model)
            images = await asyncio.to_thread(vision.capture, self.menu, clients)
            for frame in images:
                tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, name="tile")
                surface = cairo.ImageSurface.create_from_png(io.BytesIO(frame.png))
                picture = Gtk.DrawingArea(content_width=80, content_height=100)
                picture.set_draw_func(draw_preview, surface)
                tile.append(picture)
                label = Gtk.Label(label=frame.app, ellipsize=Pango.EllipsizeMode.END, max_width_chars=10)
                check = Gtk.CheckButton(active=bool(self.children), tooltip_text=frame.app)
                check.set_child(label)
                check.connect("toggled", lambda *_: self.set_button())
                tile.append(check)
                self.gallery.append(tile)
                self.frames.append((frame, check))
            self.show("images", "Decision 2 · Mic off", button="Share + speak")
            self.set_button()
        except Exception as exc:
            self.error(exc)

    def start(self):
        if self.phase not in ("idle", "images") or (self.task and not self.task.done()):
            return
        text = self.entry.get_text().strip()
        self.cancel.set_label("Cancel")
        if self.phase == "images":
            frames = [frame for frame, check in self.frames if check.get_active()]
            if not frames:
                return
            self.task = asyncio.create_task(self.visual_request(text, frames, self.menu))
            self.clear_images()
            self.show("waiting", "Mic off", "Checking selection…")
            return
        if self.children or self.fast:
            return
        self.show("waiting", "Mic off", "Checking windows…")
        self.task = asyncio.create_task(self.request(text))

    async def check_windows(self, subset):
        current = yoke.actions(*await asyncio.to_thread(yoke.read_state), visual=True)
        if any(a not in current.values() for a in subset.values()):
            raise ValueError("Window list changed. Nothing sent.")

    async def visual_request(self, text, frames, menu):
        try:
            key = await asyncio.to_thread(yoke.api_key)
            if self.fast and not text:
                selected = {frame.identity for frame in frames}
                subset = {k: a for k, a in menu.items() if a.identity in selected}
                await self.check_windows(subset)
                self.finish = asyncio.get_running_loop().create_future()
                self.show("clip", "Local mic", "Listening…", "Finish")
                action = await quick.listen(
                    frames, subset, key, self.finish,
                    lambda: self.show("waiting", "Mic off", "Matching the images…"), meter=self.meter)
                if self.hands_free and action:
                    self.pending = action
                    self.commit(action)
                else:
                    self.review(action)
                return
            command = text
            if not text:
                self.finish = asyncio.get_running_loop().create_future()
                self.show("clip", "Mic on · Up to 8s", "Pause to send…", "Send now")
                command = yoke.audio_input(await voice.record_clip(self.finish, stream=self.meter))
            self.show("waiting", "Decision 2 · Mic off", "Matching the images…")
            body, subset = vision.request(command, frames, menu)
            await self.check_windows(subset)
            reply = await asyncio.to_thread(yoke.decide, body, key)
            action = yoke.choose(reply, subset)
            if self.hands_free and action:
                self.pending = action
                for seconds in (2, 1):
                    self.show("auto", f"Applying in {seconds}s", action.description())
                    await asyncio.sleep(1)
                self.commit(action)
            else:
                self.review(action)
        except Exception as exc:
            self.error(exc)

    def review(self, action):
        if not action:
            raise ValueError("No clear match. Describe one window and display.")
        self.pending = action
        if self.allow_apply:
            self.show("review", "Review · Mic off", action.description(), "Apply")
        else:
            self.show("done", "Preview · Mic off", action.description(), "Done")

    def listening(self, action=None):
        if self.finish.done():
            return
        self.pending = action
        if self.listening_at is None:
            self.listening_at = time.monotonic()
            asyncio.get_running_loop().call_soon(self.countdown, self.finish)
        self.show("listening", self.live_status(), action.description() if action else "Listening…",
                  "Review" if action else None)

    def live_status(self):
        left = max(0, 30 - int(time.monotonic() - self.listening_at))
        return f"Mic on   ·   {left}s left"

    def countdown(self, finish):
        if finish is not self.finish or finish.done() or self.phase != "listening":
            return
        self.status.set_text(f"{self.mode}   ·   {self.live_status()}")
        asyncio.get_running_loop().call_later(1, self.countdown, finish)

    async def request(self, text):
        try:
            monitors, clients = yoke.sandbox() if self.sandbox else await asyncio.to_thread(yoke.read_state)
            menu = yoke.actions(monitors, clients)
            if not menu:
                raise ValueError("No window to move or focus. Use numbered workspaces and unmaximize a window.")
            key = await asyncio.to_thread(yoke.api_key)
            if text:
                self.show("waiting", "Decision 2 · Mic off", "Finding the window…")
                reply = await asyncio.to_thread(yoke.decide, yoke.payload(text, menu), key)
                action = yoke.choose(reply, menu)
            else:
                self.show("waiting", "Mic off", "Connecting to Gemini Live…")
                self.finish = asyncio.get_running_loop().create_future()
                action = await voice.stream_live(menu, key, finish=self.finish,
                                                on_ready=self.listening, on_change=self.listening)
            self.review(action)
        except Exception as exc:
            self.error(exc)


async def main(sandbox, allow_apply, children=None, hands_free=False, fast=False):
    Gtk.init()
    display = Gdk.Display.get_default()
    if not display or not Layer.is_supported():
        raise ValueError("Yoke requires a Wayland compositor with layer shell support.")
    provider = Gtk.CssProvider()
    provider.load_from_data(STYLE)
    Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
    panel = Panel(sandbox, allow_apply, children, hands_free, fast)
    loop = asyncio.get_running_loop()
    signals = (signal.SIGTERM, signal.SIGHUP)
    for sig in signals:
        loop.add_signal_handler(sig, panel.close)
    try:
        panel.window.present()
        if children:
            panel.preview()
        await panel.closed.wait()
    finally:
        for sig in signals:
            loop.remove_signal_handler(sig)
        if panel.task and not panel.task.done():
            panel.task.cancel()
            await asyncio.gather(panel.task, return_exceptions=True)
        panel.window.destroy()


def run(sandbox, allow_apply, children=None, hands_free=False, fast=False):
    with asyncio.Runner(loop_factory=GLibEventLoop) as runner:
        runner.run(main(sandbox, allow_apply, children, hands_free, fast))
