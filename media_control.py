"""Short-lived AT-SPI access to one identified single-tab Firefox private window."""

import json
import sys
import re
from urllib.parse import parse_qs, urlsplit

from controls import A, children, root


def video_page(uri, video):
    parts = urlsplit(uri)
    return (
        parts.scheme == "https"
        and parts.netloc == "www.youtube.com"
        and parts.path == "/watch"
        and parse_qs(parts.query).get("v") == [video]
    )


def walk(node, limit=600):
    queue = [node]
    for item in queue:
        role = item.get_role_name()
        yield item, role
        if len(queue) < limit and role not in ("password text", "document web"):
            queue.extend(children(item))


def document(top, landing, video):
    tabs = []
    documents = []
    for item, role in walk(top):
        if role == "page tab":
            tabs.append(item)
        if role == "document web":
            uri = item.get_document_attribute_value("DocURL") or ""
            if uri == landing or video_page(uri, video):
                documents.append((item, uri == landing))
    if len(tabs) != 1 or len(documents) != 1:
        raise ValueError("Keep the original video window open with just one tab.")
    return documents[0]


def seconds(clock):
    parts = clock.split(":")
    if not 2 <= len(parts) <= 3 or not all(p.isdigit() for p in parts):
        raise ValueError("Unrecognized playback clock.")
    result = 0
    for part in parts:
        result = result * 60 + int(part)
    return result


def inspect(top, landing, video, action):
    page, home = document(top, landing, video)
    if action == "close":
        buttons = [
            node
            for node, role in walk(top)
            if role in ("button", "push button") and node.get_name() == "Close tab"
        ]
        if len(buttons) != 1 or not buttons[0].do_action(0):
            raise ValueError("Could not close the single video tab.")
        return {"state": "closing"}
    if action == "verify":
        return {"state": "ready" if home else "video"}
    # A private YouTube visit can load a short-lived theme redirect with real
    # player controls. Wait for the final document before sending Play.
    if not home and "themeRefresh" in parse_qs(
        urlsplit(page.get_document_attribute_value("DocURL")).query
    ):
        return {"state": "loading"}
    for child in children(page):
        for item, role in walk(child):
            if role not in ("link", "push button", "button", "slider"):
                continue
            name = item.get_name() or ""
            if home and role == "link" and name == "Play on YouTube" and action == "open":
                if not item.do_action(0):
                    raise ValueError("Firefox declined the video link.")
                return {"state": "opening"}
            if home:
                continue
            if role in ("button", "push button") and name in (
                "Play (k)",
                "Pause (k)",
                "Pause keyboard shortcut k",
                "Play keyboard shortcut k",
            ):
                state = "playing" if name.startswith("Pause") else "paused"
                if (action, state) in (("play", "paused"), ("pause", "playing")):
                    if not item.do_action(0):
                        raise ValueError("The player declined the command.")
                    return {"state": "sent"}
                if action != "position":
                    return {"state": state}
            # The seek slider can expose a hover preview instead of elapsed time.
            if (
                action == "position"
                and "ytp-time-contents" in item.get_attributes().get("class", "").split()
            ):
                counter = A.Text.get_text(item, 0, -1)
                match = re.fullmatch(r"\s*([0-9:]+)\s*/\s*([0-9:]+)\s*", counter)
                if match:
                    return {"position": seconds(match[1]), "duration": seconds(match[2])}
    return {"state": "loading"}


def main(request):
    A.set_timeout(400, 800)
    win = request["window"]
    top = root(A.get_desktop(0), dict(win, unique=False))
    if top is None:
        raise ValueError("Could not identify the Firefox window.")
    return inspect(top, request["landing"], request["video"], request["action"])


if __name__ == "__main__":
    try:
        print(json.dumps(main(json.load(sys.stdin))))
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}))
    except Exception:
        print(json.dumps({"error": "Firefox accessibility is unavailable."}))
