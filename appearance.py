"""Shared drawing and styling for Yoke's GTK controls."""

import math


STYLE = b"""
window { background: transparent; color: #f6f6f4; font: 14px "Adwaita Sans", sans-serif; }
#body, #session { background: #191a1c; border: 1px solid #47484c; border-radius: 20px;
    margin: 14px; padding: 10px 12px 12px; box-shadow: 0 5px 12px #0007; }
#session { border-radius: 25px; padding: 10px 13px 13px; margin: 8px 12px 12px; }
#session #caption { font-size: 17px; font-weight: 650; color: #fff9e8; padding: 3px 4px; }
#session button { min-height: 34px; padding: 0 10px; border-radius: 17px; }
#session button#quiet { min-height: 26px; min-width: 26px; padding: 0; }
#session button#scope { padding: 0 6px; min-height: 25px; }
#session entry { min-height: 36px; border-radius: 18px; }
#title { font-size: 17px; font-weight: 820; letter-spacing: -0.45px; }
#status, #notice, #note, #mode { font-size: 13px; color: #c3c5c9; }
#mode { font-size: 12px; color: #aeb0b4; }
#message, #review, #activity { font-size: 15px; font-weight: 570; }
#review, #status.hot { color: #ffcf61; }
#message.warn { color: #ffb09c; }
#trace { color: #a6dbbb; font-size: 13px; }
#tile, #drawer, #options { background: #252629; border-radius: 12px; padding: 8px 10px; }
#drawer checkbutton, #options checkbutton { padding: 5px 0; }
checkbutton check { margin-right: 7px; border-radius: 5px; background: #36373a; border: 1px solid #67696e; }
checkbutton check:checked { background: #ffcc50; border-color: #ffcc50; color: #17181a; }
#tile checkbutton { font-size: 13px; font-weight: 600; }
button, entry { border: none; background-image: none; box-shadow: none; text-shadow: none;
    color: #f6f6f4; border-radius: 12px; }
button { padding: 0 14px; min-height: 40px; font-weight: 680; background: #303135; }
button:hover { background: #424448; }
button:focus-visible, checkbutton:focus-visible, entry:focus-within {
    outline: 2px solid #ffcf61; outline-offset: 1px; }
button:disabled { opacity: .45; }
button#primary { background: #ffcc50; color: #201b0e; }
button#primary:hover { background: #ffdb83; }
button#primary:active { background: #edb330; }
button#stop { background: #50312e; color: #ffc0ab; }
button#stop:hover { background: #673b35; }
button#close, button#quiet { padding: 0; min-width: 26px; min-height: 26px;
    border-radius: 8px; background: transparent; color: #c3c5c9; }
button#quiet:checked, button#quiet:hover, button#close:hover { background: #37383c; color: white; }
button#quiet:checked { color: #ffcc50; }
button#scope { padding: 0 7px; min-height: 26px; background: #2d2f32;
    border-radius: 8px; color: #dedfe2; font-size: 12px; }
button#scope:hover { background: #414347; }
entry { background: #282a2e; padding: 0 12px; min-height: 42px; font-size: 15px; caret-color: #ffcc50; }
entry placeholder { color: #b5b7bb; opacity: 1; }
entry selection { background: #665322; color: #fff; }
#history { color: #dfdfe2; font-size: 13px; }
#divider { background: #414246; min-width: 1px; min-height: 13px; }
"""


def draw_mark(_, cr, width, height):
    """A split stem with a separate sun on the right branch."""
    cr.save()
    cr.scale(width / 28, height / 28)
    cr.set_source_rgb(1, 0.80, 0.315)
    cr.set_line_width(5.6)
    cr.set_line_cap(1)
    cr.move_to(4, 5)
    cr.curve_to(4, 15, 14, 10, 14, 20)
    cr.line_to(14, 24)
    cr.move_to(14, 20)
    cr.curve_to(14, 15, 17, 14, 19, 13)
    cr.stroke()
    cr.arc(23, 5, 3.65, 0, math.tau)
    cr.fill()
    cr.restore()


def draw_wave(_, cr, width, height, levels):
    cr.set_source_rgb(1, 0.8, 0.315)
    cr.set_line_cap(1)
    cr.set_line_width(2.8)
    for index, level in enumerate(levels):
        x = (index + 0.5) * width / len(levels)
        half = 1 + (height / 2 - 3) * level**0.64
        cr.move_to(x, height / 2 - half)
        cr.line_to(x, height / 2 + half)
    cr.stroke()
