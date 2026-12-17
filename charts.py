"""Two synthetic GTK windows for rehearsing visual commands."""

import math
import sys

import cairo
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk


def draw(_, cr, width, height, rising):
    def ink(color):
        cr.set_source_rgb(*[int(color[i : i + 2], 16) / 255 for i in (0, 2, 4)])

    def text(x, y, value, size, color, bold=False):
        cr.select_font_face("Adwaita Sans", 0, int(bold))
        cr.set_font_size(size)
        ink(color)
        cr.move_to(x, y)
        cr.show_text(value)

    ink("152523")
    cr.paint()
    scale = min(1.3, width / 440, height / 510)
    cr.scale(scale, scale)
    w = width / scale
    h = min(480, height / scale - 155)
    accent = "76e5ba" if rising else "ff906d"
    ink(accent)
    for i, length in enumerate((10, 17, 24)):
        cr.rectangle(29 + 8 * i, 47 - length, 5, length)
    cr.fill()
    text(60, 46, "Atlas" if rising else "Orbit", 21, "f6fbf6", True)
    text(w - 111, 43, "Demo data", 15, "abc3ba")
    text(29, 108, "Weekly visits", 20, "abc3ba")
    text(26, 164, "18,420" if rising else "6,140", 54, "f6fbf6", True)
    text(224, 157, "+ 24.6%" if rising else "− 18.2%", 18, accent, True)
    left, right, top, bottom = 30, w - 31, 205, h - 58
    for i in range(5):
        y = top + i * (bottom - top) / 4
        ink("2b403c")
        cr.set_line_width(1)
        cr.move_to(left, y)
        cr.line_to(right, y)
        cr.stroke()
    series = [
        0.08,
        0.15,
        0.23,
        0.17,
        0.35,
        0.31,
        0.38,
        0.48,
        0.57,
        0.49,
        0.56,
        0.75,
        0.66,
        0.72,
        0.88,
        0.95,
    ]
    if not rising:
        series = [1 - x for x in series]
    points = [
        (left + (right - left) * i / (len(series) - 1), bottom - v * (bottom - top))
        for i, v in enumerate(series)
    ]
    cr.move_to(*points[0])
    for (a, b), (x, y) in zip(points, points[1:]):
        cr.curve_to((a + x) / 2, b, (a + x) / 2, y, x, y)
    line = cr.copy_path()
    cr.line_to(right, bottom)
    cr.line_to(left, bottom)
    cr.close_path()
    ink(accent)
    rgb = cr.get_source().get_rgba()[:3]
    shade = cairo.LinearGradient(0, top, 0, bottom)
    shade.add_color_stop_rgba(0, *rgb, 0.36)
    shade.add_color_stop_rgba(1, *rgb, 0.01)
    cr.set_source(shade)
    cr.fill()
    cr.append_path(line)
    ink(accent)
    cr.set_line_width(3.5)
    cr.set_line_cap(1)
    cr.stroke()
    cr.arc(x, y, 6, 0, math.tau)
    cr.fill_preserve()
    ink("152523")
    cr.set_line_width(2)
    cr.stroke()
    for i, month in enumerate(("Jan", "Apr", "Jul", "Oct", "Dec")):
        text(left + i * (right - left - 27) / 4, bottom + 31, month, 14, "abc3ba")
    text(29, h + 28, "Traffic overview   /   Last 12 months", 15, "abc3ba")


def main(name):
    if name not in ("Atlas", "Orbit"):
        raise ValueError("Unknown demo window")
    GLib.set_prgname(name)
    Gtk.init()
    window = Gtk.Window(title=name)
    window.set_default_size(520, 640)
    area = Gtk.DrawingArea()
    area.set_draw_func(draw, name == "Atlas")
    window.set_child(area)
    loop = GLib.MainLoop()
    window.connect("close-request", lambda *_: loop.quit())
    window.present()
    loop.run()


if __name__ == "__main__":
    main(sys.argv[1])
