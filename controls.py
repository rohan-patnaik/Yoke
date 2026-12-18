"""Short-lived AT-SPI worker. Only examine the selected process and top-level."""

import json
import sys
import time
import warnings

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi as A, GLib  # noqa: E402

warnings.filterwarnings("ignore", category=DeprecationWarning)
ERRORS = (GLib.Error, RuntimeError, AttributeError, TypeError)
CLICK = {"click", "press", "toggle", "activate", "jump", "open", "check"}
ROLES = {
    "button",
    "push button",
    "toggle button",
    "check box",
    "radio button",
    "menu item",
    "page tab",
    "link",
    "combo box",
    "list item",
    "switch",
}


def children(el):
    for index in range(min(el.get_child_count(), 100)):
        child = el.get_child_at_index(index)
        if child:
            yield child


def root(desktop, window):
    # A browser can expose several documents from the same process.
    apps = []
    for app in children(desktop):
        try:
            if app.get_process_id() == window["pid"]:
                apps.extend(children(app))
        except ERRORS:
            continue
    if len(apps) == 1 and window["unique"]:
        return apps[0]
    match = [e for e in apps if e.get_name() and e.get_name() == window["title"]]
    return match[0] if len(match) == 1 else None


def describe(el, path, size):
    state = el.get_state_set()
    has = state.contains
    if not has(A.StateType.VISIBLE) or not has(A.StateType.SENSITIVE):
        return
    role = el.get_role_name()
    if role == "password text":
        return
    name = (el.get_name() or "").strip()[:96]
    if has(A.StateType.EDITABLE) and "EditableText" in el.get_interfaces():
        kind = "field"
    elif role == "scroll bar" and has(A.StateType.VERTICAL):
        kind = "scroll"
    elif role in ROLES and name:
        kind = "button"
    else:
        return
    r = el.get_extents(A.CoordType.WINDOW)
    if (
        r.width <= 0
        or r.height <= 0
        or not (0 <= r.x + r.width // 2 < size[0] and 0 <= r.y + r.height // 2 < size[1])
    ):
        return
    return dict(
        kind=kind,
        role=role,
        name=name or role,
        path=path,
        checked=has(A.StateType.CHECKED),
        rect=[r.x, r.y, r.width, r.height],
    )


def scan(top, size):
    until = time.monotonic() + 0.5
    queue = [(top, [])]
    result = []
    for el, path in queue:
        if time.monotonic() > until or len(result) >= 50:
            break
        try:
            item = describe(el, path, size)
            if item:
                result.append(item)
            if len(queue) < 350 and len(path) < 14 and el.get_role_name() != "password text":
                queue.extend((child, path + [i]) for i, child in enumerate(children(el)))
        except ERRORS:
            continue
    return result


def replace_text(field, value):
    if not field.set_text_contents(value):
        raise ValueError("The field refused the edit.")
    # Firefox acknowledges the accessibility request before publishing its new text.
    for _ in range(10):
        if A.Text.get_text(field, 0, -1) == value:
            return "Text verified"
        time.sleep(0.03)
    raise ValueError("Text changed but could not be verified.")


def invoke(top, size, item, value):
    el = top
    for i in item["path"]:
        el = el.get_child_at_index(i)
    if describe(el, item["path"], size) != item:
        raise ValueError("Control changed. Look again.")
    if item["kind"] == "field":
        return replace_text(el, value)
    if item["kind"] == "scroll":
        before = el.get_current_value()
        delta = size[1] * 0.55 * (1 if value == "down" else -1)
        target = max(el.get_minimum_value(), min(el.get_maximum_value(), before + delta))
        if target == before:
            return "Already at the edge"
        if not el.set_current_value(target) or el.get_current_value() == before:
            raise ValueError("The app refused scrolling.")
        return "Scrolled"
    for i in range(el.get_n_actions()):
        if el.get_action_name(i).lower() in CLICK:
            if not el.do_action(i):
                raise ValueError("The app refused activation.")
            return "Activated"
    return "pointer"


def main(data):
    A.init()
    A.set_timeout(300, 600)
    desktop = A.get_desktop(0)
    results = {}
    for tag, window in data["windows"].items():
        try:
            top = root(desktop, window)
            if "item" in data:
                return invoke(top, window["size"], data["item"], data["value"])
            results[tag] = scan(top, window["size"]) if top else []
        except ERRORS:
            results[tag] = []
    return results


if __name__ == "__main__":
    try:
        print(json.dumps(main(json.load(sys.stdin))))
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}))
