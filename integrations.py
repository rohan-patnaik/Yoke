"""App-specific, reviewed desktop operations. Never interpolate user text into shortcuts."""

from pathlib import Path
import re
import subprocess
from urllib.parse import urlencode, urlsplit

CLASSES = {
    "code": ("code", "com.microsoft.vscode"),
    "chrome": ("google-chrome", "com.google.chrome"),
    "chromium": ("chromium", "org.chromium.chromium"),
    "firefox": ("firefox", "org.mozilla.firefox"),
    "files": ("org.gnome.nautilus", "nautilus"),
    "spotify": ("spotify", "com.spotify.client"),
    "terminal": ("com.mitchellh.ghostty", "ghostty"),
}
BROWSERS = ("firefox", "chrome", "chromium")
SHORTCUTS = {
    "browser": {
        "new tab": ("CTRL", "t"), "next tab": ("CTRL", "Page_Down"),
        "previous tab": ("CTRL", "Page_Up"), "back": ("ALT", "Left"),
        "forward": ("ALT", "Right"), "find": ("CTRL", "f"),
        "address bar": ("CTRL", "l"), "reload": ("CTRL", "r"),
        "zoom in": ("CTRL", "equal"), "zoom out": ("CTRL", "minus"),
    },
    "code": {
        "quick open": ("CTRL", "p"), "explorer": ("CTRL SHIFT", "e"),
        "search project": ("CTRL SHIFT", "f"), "find": ("CTRL", "f"),
        "next editor": ("CTRL", "Page_Down"), "previous editor": ("CTRL", "Page_Up"),
        "toggle sidebar": ("CTRL", "b"), "new file": ("CTRL", "n"),
    },
    "files": {
        "home": ("ALT", "Home"), "parent folder": ("ALT", "Up"),
        "back": ("ALT", "Left"), "forward": ("ALT", "Right"),
        "find": ("CTRL", "f"), "new tab": ("CTRL", "t"),
        "location": ("CTRL", "l"), "next tab": ("CTRL", "Page_Down"),
        "previous tab": ("CTRL", "Page_Up"),
    },
}
PLAYER = {"play": "Play", "pause": "Pause", "next": "Next", "previous": "Previous"}


def app(window):
    name = window["class"].casefold()
    return next((k for k, ids in CLASSES.items() if name in ids), None)


def shortcuts(window):
    key = app(window)
    return SHORTCUTS.get("browser" if key in BROWSERS else key, {})


def public_url(value):
    if not value.isascii() or not value.isprintable() or " " in value or "\\" in value:
        raise ValueError("Use a printable HTTPS site address.")
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not re.fullmatch(
        r"(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,63}", parsed.netloc
    ) or parsed.netloc.lower().endswith((".local", ".localhost", ".internal"))):
        raise ValueError("Use an HTTPS site with no credentials or custom port.")
    return value


def youtube(query):
    if not query.strip() or not query.isprintable() or len(query) > 140:
        raise ValueError("Supply a short YouTube search.")
    return "https://www.youtube.com/results?" + urlencode({"search_query": query})


def project_path(root, value, folder):
    if root is None or not value or not value.isprintable():
        raise ValueError("Choose a project with --project first.")
    rel = Path(value)
    if rel.is_absolute() or any(part.startswith(".") for part in rel.parts):
        raise ValueError("Use a visible relative project path.")
    path = root
    for part in rel.parts:
        path = path / part
        if path.is_symlink():
            raise ValueError("Project links are excluded.")
    if not path.is_relative_to(root) or not (path.is_dir() if folder else path.is_file()):
        raise ValueError("Project item unavailable. Check the name.")
    return path


def spotify(window, value):
    # Pin the bus destination to the unique owner before checking its process.
    from gi.repository import Gio, GLib

    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    def lookup(method, name):
        reply = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                              "org.freedesktop.DBus", method, GLib.Variant("(s)", (name,)),
                              None, Gio.DBusCallFlags.NO_AUTO_START, 1500, None)
        return reply.unpack()[0]

    try:
        owner = lookup("GetNameOwner", "org.mpris.MediaPlayer2.spotify")
        if lookup("GetConnectionUnixProcessID", owner) != window["pid"]:
            raise ValueError("Spotify player does not match the selected window.")
        bus.call_sync(owner, "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player",
                      PLAYER[value], None, None, Gio.DBusCallFlags.NO_AUTO_START, 2000, None)
    except GLib.Error:
        raise ValueError("Spotify did not confirm the request. Check playback.") from None
    return "Spotify accepted " + value


def launch(desktop_id, argument):
    subprocess.run(["gtk-launch", desktop_id, str(argument)], check=True, timeout=5,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
