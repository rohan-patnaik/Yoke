"""Short-lived AT-SPI access to one identified single-tab Firefox private window."""

import json
import sys
import re
from urllib.parse import parse_qs, urlsplit

from controls import A, children, root, replace_text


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


def results_page(uri, query):
    parsed = urlsplit(uri)
    return bool(query and parsed.scheme == "https" and parsed.netloc == "www.youtube.com"
                and parsed.path == "/results"
                and parse_qs(parsed.query).get("search_query") == [query])


def search(page, query):
    fields, buttons = [], []
    for child in children(page):
        for item, role in walk(child, 2200):
            if role == "entry" and item.get_name() == "Video keywords":
                fields.append(item)
            if role in ("button", "push button") and item.get_name() == "Search YouTube":
                buttons.append(item)
    if len(fields) != 1 or len(buttons) != 1:
        raise ValueError("Search controls unavailable.")
    field = fields[0]
    replace_text(field, query)
    if not buttons[0].do_action(0):
        raise ValueError("Search refused.")
    return {"state": "searching"}


def first_video(page, expected=None):
    # Only accept a direct watch link. Skip channels, Shorts and advertising redirects.
    for child in children(page):
        for item, role in walk(child, 2200):
            if role != "link" or not item.get_name():
                continue
            link = item.get_hyperlink()
            uri = link.get_uri(0) if link else ""
            if not uri:
                continue
            vid = parse_qs(urlsplit(uri).query).get("v", [""])[0]
            if not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid) or not video_page(uri, vid):
                continue
            if expected:
                if vid != expected or not item.do_action(0):
                    raise ValueError("Search results changed. Playback canceled.")
            return {"video": vid}
    return {"state": "loading"}


def document(top, landing, video, query=None):
    tabs = []
    documents = []
    for item, role in walk(top):
        if role == "page tab":
            tabs.append(item)
        if role == "document web":
            uri = item.get_document_attribute_value("DocURL") or ""
            if uri == landing or video_page(uri, video) or results_page(uri, query):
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


def inspect(top, landing, video, action, query=None):
    page, home = document(top, landing, video, query)
    results = results_page(page.get_document_attribute_value("DocURL"), query)
    if action == "search" and home and query:
        return search(page, query)
    if results and action in ("candidate", "select"):
        return first_video(page, video if action == "select" else None)
    if action in ("search", "candidate", "select"):
        return {"state": "loading"}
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
        return {"state": "ready" if home else "results" if results else "video"}
    if results:
        return {"state": "loading"}
    # A private YouTube visit can load a short-lived theme redirect with real
    # player controls. Wait for the final document before sending Play.
    if not home and "themeRefresh" in parse_qs(
        urlsplit(page.get_document_attribute_value("DocURL")).query
    ):
        return {"state": "loading"}
    for child in children(page):
        for item, role in walk(child, 2200):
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
    return inspect(top, request["landing"], request["video"], request["action"], request.get("query"))


if __name__ == "__main__":
    try:
        print(json.dumps(main(json.load(sys.stdin))))
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}))
    except Exception:
        print(json.dumps({"error": "Firefox accessibility is unavailable."}))
