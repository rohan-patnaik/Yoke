"""Local authority for one selected set of Hyprland windows."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

import demo
import integrations
import pointer
import yoke


APPS = {
    "chrome": "google-chrome",
    "chromium": "chromium",
    "code": "com.microsoft.VSCode",
    "firefox": "firefox",
    "files": "org.gnome.Nautilus",
    "terminal": "com.mitchellh.ghostty",
    "calculator": "omacalc",
    "vlc": "vlc",
    "spotify": "spotify",
}
KEYS = {
    "tab": "Tab",
    "escape": "Escape",
    "space": "space",
    "enter": "Return",
    "down": "Down",
    "up": "Up",
    "left": "Left",
    "right": "Right",
    "page down": "Page_Down",
    "page up": "Page_Up",
    "backspace": "BackSpace",
}
OPS = (
    "focus",
    "move",
    "layout",
    "pair",
    "undo",
    "workspace",
    "launch",
    "shortcut",
    "navigate",
    "youtube",
    "project",
    "player",
    "click",
    "fill",
    "scroll",
    "key",
    "point",
    "tap",
    "drag",
    "finish",
    "cancel",
)


def visible(state, children=None):
    monitors, clients = state
    if children is not None:
        clients = demo.owned(children, clients)
    result = []
    for w in clients:
        if (
            not w.get("pid")
            or not re.fullmatch("0x[0-9a-f]+", w["address"])
            or not re.fullmatch("[A-Za-z0-9_-]{1,64}", w.get("stableId", ""))
        ):
            continue
        # Force focus eligibility for discovery, also when on a single screen.
        if yoke.actions(monitors, [dict(w, focusHistoryID=1)], visual=True):
            result.append(w)
    return result


def fingerprint(w):
    return (w["stableId"], w["address"], w["pid"], w["class"])


def geometry(w):
    return (
        w["monitor"],
        w["workspace"]["id"],
        tuple(w["at"]),
        tuple(w["size"]),
        bool(w["floating"]),
        w["fullscreen"],
    )


def appname(w):
    return re.sub(r"[^a-zA-Z0-9_. -]", "", w["class"])[:64] or "Window"


def screen(m):
    return ("laptop " if m["name"].startswith(("eDP", "LVDS")) else "external ") + m["name"]


def area(m):
    width, height = m["width"], m["height"]
    if m.get("transform", 0) % 2:
        width, height = height, width
    left, top, right, bottom = m["reserved"]
    return (
        m["x"] + left + 12,
        m["y"] + top + 12,
        round(width / m["scale"]) - left - right - 24,
        round(height / m["scale"]) - top - bottom - 24,
    )


def placement(m, kind):
    x, y, w, h = area(m)
    if kind == "left":
        return x, y, (w - 12) // 2, h
    if kind == "right":
        return x + (w + 12) // 2, y, (w - 12) // 2, h
    if kind == "larger":
        return x, y, w, h
    if kind == "smaller":
        return x + w // 5, y + h // 5, 3 * w // 5, 3 * h // 5
    raise ValueError("Unknown layout.")


def run_control(windows, clients, **kwargs):
    request = {
        "windows": {
            tag: dict(
                pid=w["pid"],
                title=w["title"],
                size=w["size"],
                unique=sum(c["pid"] == w["pid"] for c in clients) == 1,
            )
            for tag, w in windows.items()
        },
        **kwargs,
    }
    result = subprocess.run(
        [sys.executable, "-B", str(Path(__file__).with_name("controls.py"))],
        input=json.dumps(request),
        text=True,
        capture_output=True,
        timeout=4,
    )
    if result.returncode:
        raise ValueError("Accessibility service unavailable.")
    reply = json.loads(result.stdout)
    if isinstance(reply, dict) and "error" in reply:
        if reply["error"] == "Control changed. Look again.":
            raise StaleTarget(reply["error"])
        raise ValueError(reply["error"])
    if kwargs and not isinstance(reply, str):
        raise ValueError("Control no longer available.")
    return reply


def dispatch(expr):
    if yoke.hypr("dispatch", "hl.dsp." + expr) != "ok":
        raise ValueError("Hyprland refused the operation.")


def selector(w):
    if not re.fullmatch(r"0x[0-9a-f]+", w["address"]):
        raise ValueError("Invalid local address.")
    return "window='address:" + w["address"] + "'"


def wait_for(check):
    for _ in range(20):
        if check():
            return
        time.sleep(0.035)
    raise ValueError("Could not verify the result. Check the window before retrying.")


def coords(w, value, drag=False):
    if not re.fullmatch(r"[0-9]{1,4}(,[0-9]{1,4}){3}" if drag else r"[0-9]{1,4},[0-9]{1,4}", value):
        raise ValueError("Expected normalized points.")
    numbers = [int(n) for n in value.split(",")]
    if not all(0 < n < 1000 for n in numbers):
        raise ValueError("Outside window.")
    return [
        tuple(w["at"][j] + int(w["size"][j] * numbers[i + j] / 1000) for j in range(2))
        for i in range(0, len(numbers), 2)
    ]


def inside(p, start, size):
    return all(a <= n < a + b for n, a, b in zip(p, start, size))


class StaleTarget(ValueError):
    """The requested input was definitely not dispatched."""


class Desktop:
    def __init__(self, selected, children=None, *, project=None, images=True):
        if len(selected) > 4 or len(set(map(fingerprint, selected))) != len(selected):
            raise ValueError("Select up to four distinct windows.")
        self.allowed = {f"w{i}": fingerprint(w) for i, w in enumerate(selected, 1)}
        self.children = children
        self.project = project if children is None else None
        self.share_images = images
        self.history = []
        self.controls = {}
        self.windows = {}
        self.images = {}
        self.screens = {}
        self.apps = (
            []
            if children is not None
            else [
                key
                for key, name in APPS.items()
                if Path(f"/usr/share/applications/{name}.desktop").is_file()
            ]
        )

    def state(self):
        state = yoke.read_state()
        by_id = {fingerprint(w): w for w in visible(state, self.children)}
        windows = {tag: by_id[key] for tag, key in self.allowed.items() if key in by_id}
        return windows, state

    def current(self, tag):
        window = self.state()[0].get(tag)
        if window is None:
            raise ValueError("That window is no longer available.")
        return window

    def observe(self):
        self.images.clear()
        self.windows, (monitors, clients) = self.state()
        self.screens = {
            m["id"]: m
            for m in monitors
            if not m.get("disabled")
            and not m["specialWorkspace"]["name"]
            and m["activeWorkspace"].get("id", 0) > 0
            and m.get("mirrorOf", "none") == "none"
        }
        try:
            controls = run_control(self.windows, clients) if self.windows else {}
        except (ValueError, subprocess.SubprocessError):
            controls = {}
        self.controls = {}
        view = {}
        for tag, w in self.windows.items():
            row = {
                "app": appname(w),
                "display": screen(self.screens[w["monitor"]]),
                "focused": w["focusHistoryID"] == 0,
                "controls": {},
            }
            if self.children is None:
                row["shortcuts"] = list(integrations.shortcuts(w))
                if integrations.app(w) == "spotify":
                    row["player"] = list(integrations.PLAYER)
            for item in controls.get(tag, []):
                token = (
                    tag + "." + hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()[:7]
                )
                self.controls[token] = (tag, item)
                row["controls"][token] = {k: item[k] for k in ("name", "kind", "checked")}
            view[tag] = row
        return {
            "windows": view,
            "displays": [screen(m) for m in self.screens.values()],
            "apps": self.apps,
            "project": self.project.name if self.project else None,
            "workspace": self.children is None,
            "undo": bool(self.history),
        }

    def describe(self, op, target, value):
        if op not in OPS or not isinstance(target, str) or not isinstance(value, str):
            raise ValueError("Unsupported action.")
        if len(value) > 500 or any(ord(ch) < 32 and ch != "\n" for ch in value):
            raise ValueError("Invalid value.")
        if op in ("point", "tap", "drag") and not self.share_images:
            raise ValueError("Pointer input requires screenshot permission.")
        if op == "undo":
            if not self.history:
                raise ValueError("No previous layout or move.")
            return "Undo the last move or layout"
        if op == "launch" and target in self.apps and not value:
            return "Open " + target
        if self.children is None:
            if op in ("navigate", "youtube") and target in integrations.BROWSERS and target in self.apps:
                url = integrations.public_url(value) if op == "navigate" else integrations.youtube(value)
                return f"Open in {target} · {url}"
            if op == "project" and target in ("code", "files") and target in self.apps:
                path = integrations.project_path(self.project, value, target == "files")
                return f"Open in {target} · {path}"
            if target in self.windows:
                win = self.windows[target]
                if op == "shortcut" and value in integrations.shortcuts(win):
                    return f"{appname(win)} · {value}"
                if op == "player" and integrations.app(win) == "spotify" and value in integrations.PLAYER:
                    return "Spotify · " + value
        if op == "workspace" and self.children is None and re.fullmatch("[1-9][0-9]?", value):
            return "Switch to workspace " + value
        if op in ("click", "scroll", "fill") and target in self.controls:
            tag, item = self.controls[target]
            if item["kind"] != {"click": "button", "scroll": "scroll", "fill": "field"}[op]:
                raise ValueError("Control does not support this operation.")
            if item.get("role") == "visual":
                return f"Click numbered region {item['name']} in {appname(self.windows[tag])}"
            if op == "scroll" and value not in ("up", "down"):
                raise ValueError("Unknown scroll direction.")
            if op == "fill" and not value.strip():
                raise ValueError("Missing text.")
            label = appname(self.windows[tag]) + " · " + item["name"]
            return f"{op.title()} {label}" + (" → " + value if value else "")
        if target not in self.windows:
            raise ValueError("Choose a shared window or control.")
        w = self.windows[target]
        name = appname(w)
        if op == "pair" and value in self.windows and value != target:
            return f"Left · {name}    Right · {appname(self.windows[value])}"
        if op == "layout" and value in ("left", "right", "larger", "smaller", "tile"):
            return f"Arrange {name} · {value}"
        if op == "focus":
            return "Focus " + name
        if op == "move" and value in [screen(m) for m in self.screens.values()]:
            return f"Move {name} to {value}"
        if op == "key" and value in KEYS:
            return f"Press {value} in {name}"
        if op in ("point", "tap", "drag"):
            coords(w, value, op == "drag")
            return f"{op.title()} in {name} · {value}"
        raise ValueError("Invalid operation for this window.")

    def checked(self, tag):
        current = self.current(tag)
        if geometry(current) != geometry(self.windows[tag]):
            raise StaleTarget("Window moved or resized. Refresh and try again.")
        return current

    def arrange(self, tag, rect):
        w = self.current(tag)
        sel = selector(w)
        if w["fullscreen"]:
            raise ValueError("Unmaximize the window first.")
        if bool(w["floating"]) != bool(rect):
            action = "set" if rect else "unset"
            dispatch(f"window.float({{{sel},action='{action}'}})")
            wait_for(lambda: bool(self.current(tag)["floating"]) == bool(rect))
        if rect:
            x, y, width, height = rect
            dispatch(f"window.resize({{{sel},x={width},y={height},exact=true}})")
            dispatch(f"window.move({{{sel},x={x},y={y},exact=true}})")

            def settled():
                now = self.current(tag)
                return all(abs(a - b) <= 3 for a, b in zip(now["at"] + now["size"], rect))

            wait_for(settled)

    def move(self, tag, destination):
        w = self.current(tag)
        moves = [
            a
            for a in yoke.actions(*yoke.read_state()).values()
            if a.identity == w["stableId"] and a.target_name == destination
        ]
        if len(moves) != 1:
            raise ValueError("Move unavailable for this window and display.")
        yoke.apply_action(moves[0], demo_children=self.children)

    def restore(self, before):
        for tag, old in before.items():
            current = self.current(tag)
            if current["monitor"] != old["monitor"]:
                self.move(tag, screen(self.screens[old["monitor"]]))
            self.arrange(tag, old["at"] + old["size"] if old["floating"] else None)

    def gesture(self, tag, points):
        import targets
        import vision

        w = self.checked(tag)
        if tag not in self.images:
            raise ValueError("No current image for this gesture.")
        (frame,) = vision.capture(
            {tag: yoke.Action(tag, w["address"], w["stableId"], w["workspace"]["id"])}, [w]
        )
        for point in points:
            if not targets.unchanged(self.images[tag], frame.png, w, point):
                raise StaleTarget("The area changed since preview. Request a fresh look.")
        start, end = points[0], points[-1]
        dispatch("focus({" + selector(w) + "})")

        def warp(p):
            dispatch(f"cursor.move({{x={p[0]},y={p[1]}}})")

        with pointer.pointer() as button:
            warp(start)
            time.sleep(0.05)
            current, (monitors, clients) = self.state()
            if (
                tag not in current
                or geometry(current[tag]) != geometry(w)
                or current[tag]["focusHistoryID"] != 0
            ):
                raise ValueError("Focus changed. Pointer action canceled.")
            cursor = json.loads(yoke.hypr("-j", "cursorpos"))
            if abs(cursor["x"] - start[0]) + abs(cursor["y"] - start[1]) > 2:
                raise ValueError("Pointer moved. Canceled.")
            layers = json.loads(yoke.hypr("-j", "layers"))
            m = self.screens[w["monitor"]]
            levels = layers[m["name"]]["levels"]
            path = [tuple(round(a + (b - a) * i / 12) for a, b in zip(start, end)) for i in range(13)]
            for p in path:
                if not inside(p, w["at"], w["size"]):
                    raise ValueError("Point outside the window.")
                if any(
                    c["visible"]
                    and c["address"] != w["address"]
                    and (c["floating"] or not w["floating"])
                    and inside(p, c["at"], c["size"])
                    for c in clients
                ):
                    raise ValueError("Another window overlaps that point.")
                if any(
                    inside(p, [layer["x"], layer["y"]], [layer["w"], layer["h"]])
                    for level in ("2", "3")
                    for layer in levels.get(level, [])
                ):
                    raise ValueError("A panel covers that point.")
            button(True)
            try:
                time.sleep(0.04)
                if start != end:
                    for p in path[1:]:
                        warp(p)
                        time.sleep(0.012)
            finally:
                button(False)

    def perform(self, op, target="", value=""):
        self.describe(op, target, value)
        if op in ("project", "navigate", "youtube"):
            if op == "project":
                arg = integrations.project_path(self.project, value, target == "files")
            else:
                arg = integrations.public_url(value) if op == "navigate" else integrations.youtube(value)
            integrations.launch(APPS[target], arg)
            return "Open requested. Verify the destination and select any new window."
        if op == "launch":
            subprocess.run(
                ["gtk-launch", APPS[target]],
                timeout=5,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            classes = integrations.CLASSES
            for _ in range(16):
                if any(
                    w["class"].lower() in classes.get(target, (APPS[target].lower(),))
                    for w in visible(yoke.read_state())
                ):
                    return "App visible. Select it before sharing."
                time.sleep(0.1)
            return "Launch requested but no matching window verified."
        if op == "workspace":
            dispatch(f"focus({{workspace={int(value)}}})")
            wait_for(
                lambda: any(
                    m["focused"] and m["activeWorkspace"].get("id") == int(value)
                    for m in yoke.read_state()[0]
                )
            )
            return "Workspace verified"
        if op == "undo":
            before, after = self.history[-1]
            if any(geometry(self.current(t)) != layout for t, layout in after.items()):
                raise ValueError("Layout changed since the move. Undo canceled.")
            self.restore(before)
            self.history.pop()
            return "Restored"
        if op in ("click", "scroll", "fill"):
            tag, item = self.controls[target]
            w = self.checked(tag)
            if item["role"] == "visual":
                result = "pointer"
            else:
                result = run_control({tag: w}, yoke.read_state()[1], item=item, value=value)
            if result == "pointer":
                x, y, a, b = item["rect"]
                self.gesture(tag, [(w["at"][0] + x + a // 2, w["at"][1] + y + b // 2)])
                return "Click sent"
            return result
        w = self.checked(target)
        if op == "player":
            return integrations.spotify(w, value)
        if op in ("focus", "key", "shortcut"):
            dispatch("focus({" + selector(w) + "})")
            wait_for(lambda: self.current(target)["focusHistoryID"] == 0)
            if op == "shortcut":
                mods, key = integrations.shortcuts(w)[value]
                dispatch("send_shortcut({" + selector(self.checked(target)) +
                         f",mods='{mods}',key='{key}'}})")
                return "Shortcut sent"
            if op == "key":
                dispatch("send_shortcut({" + selector(w) + ",mods='',key='" + KEYS[value] + "'})")
                return "Key sent"
            return "Focus verified"
        if op in ("tap", "drag"):
            self.gesture(target, coords(w, value, op == "drag"))
            return "Pointer action sent"
        if op not in ("move", "pair", "layout"):
            raise ValueError("No desktop operation.")
        before = {target: w}
        monitor = self.screens[w["monitor"]]
        if op == "pair":
            before[value] = self.checked(value)
            if before[value]["monitor"] != w["monitor"]:
                raise ValueError("Move both windows to the same display first.")
        if op == "move":
            self.move(target, value)
        else:
            try:
                self.arrange(
                    target,
                    None if value == "tile" else placement(monitor, "left" if op == "pair" else value),
                )
                if op == "pair":
                    self.arrange(value, placement(monitor, "right"))
            except Exception:
                self.restore(before)
                raise
        self.history.append((before, {tag: geometry(self.current(tag)) for tag in before}))
        del self.history[:-12]
        return "Position verified"
