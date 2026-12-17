"""A disposable, accessible rehearsal workspace. No network or file writes."""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk, GLib  # noqa: E402

STYLE = b"""
window { background: #f7f4ec; color: #152523; font-family: "Adwaita Sans", sans-serif; }
#headline { font-weight: 760; font-size: 32px; letter-spacing: -1px; }
#caption { font-weight: 650; font-size: 14px; color: #516161; }
entry:focus-within { outline: 2px solid #287963; outline-offset: 0; }
entry { border: 1px solid #d4d9d0; font-size: 16px; padding: 9px 12px; border-radius: 12px; background: white; color: #152523; }
button { border: none; box-shadow: none; padding: 10px 16px; border-radius: 12px; font-weight: bold; color: white; background: #176052; }
checkbutton { padding: 14px 2px; font-size: 17px; border-bottom: 1px solid #d8dad3; }
checkbutton:checked { color: #647275; text-decoration: line-through; }
check { margin-right: 10px; border-radius: 6px; min-width: 19px; min-height: 19px; background: #ecefe6; border: 1px solid #637b76; }
progressbar trough { background: #dde1d7; border: none; min-height: 6px; }
progressbar progress { min-width: 6px; background: #287963; border: none; min-height: 6px; }
#brand { color: #176052; font-size: 20px; font-weight: 750; }
check:checked { background: #176052; color: white; }
"""


def main():
    GLib.set_prgname("Notebook")
    Gtk.init()
    style = Gtk.CssProvider()
    style.load_from_data(STYLE)
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), style, 810)
    window = Gtk.Window(title="Notebook", default_width=510, default_height=630)
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
    for side in ("top", "start", "end", "bottom"):
        getattr(body, "set_margin_" + side)(28)
    window.set_child(body)
    header = Gtk.Box(spacing=8, margin_bottom=10)
    header.append(Gtk.Image(icon_name="accessories-text-editor-symbolic", pixel_size=22))
    header.append(Gtk.Label(label="Notebook", name="brand", xalign=0, hexpand=True))
    header.append(Gtk.Label(label="Rehearsal", name="caption"))
    body.append(header)
    body.append(Gtk.Label(label="Launch checklist", name="headline", xalign=0))
    row = Gtk.Box(spacing=9)
    entry = Gtk.Entry(placeholder_text="New task", hexpand=True, max_length=120)
    entry.update_property([Gtk.AccessibleProperty.LABEL], ["New task"])
    add = Gtk.Button(label="Add task")
    row.append(entry)
    row.append(add)
    body.append(row)
    progress = Gtk.Label(name="caption", xalign=0)
    meter = Gtk.ProgressBar(hexpand=True, valign=Gtk.Align.CENTER)
    summary = Gtk.Box(spacing=14)
    summary.append(progress)
    summary.append(meter)
    body.append(summary)
    scroll = Gtk.ScrolledWindow(vexpand=True)
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.ALWAYS)
    tasks = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    scroll.set_child(tasks)
    body.append(scroll)
    items = []

    def count(*_):
        n = sum(item.get_active() for item in items)
        meter.set_fraction(n / len(items))
        progress.set_text(f"{n} of {len(items)} complete")

    def insert(text):
        item = Gtk.CheckButton(label=text)
        item.connect("toggled", count)
        tasks.prepend(item)
        items.append(item)
        count()

    def create(*_):
        if text := entry.get_text().strip():
            insert(text)
            entry.set_text("")
            scroll.get_vadjustment().set_value(0)

    for text in reversed(
        [
            "Review the chart",
            "Check the microphone",
            "Record the demo",
            "Write the release notes",
            "Test the laptop display",
            "Proofread captions",
            "Edit the video",
            "Check the audio",
            "Review the README",
            "Pick a cover",
            "Draft the announcement",
            "Schedule a rehearsal",
        ]
    ):
        insert(text)
    add.connect("clicked", create)
    entry.connect("activate", create)
    loop = GLib.MainLoop()
    window.connect("close-request", lambda *_: loop.quit())
    window.present()
    loop.run()


if __name__ == "__main__":
    main()
