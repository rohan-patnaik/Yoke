"""Local dependency checks. No recording, screen images or credentials."""

import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys


def run():
    checks = []
    for binary in ("hyprctl", "grim", "pw-record", "gtk-launch", "secret-tool"):
        checks.append((binary, bool(shutil.which(binary))))
    for module in ("websockets", "gi", "cairo", "numpy"):
        checks.append((module, importlib.util.find_spec(module) is not None))
    if shutil.which("grim"):
        result = subprocess.run(["grim", "-h"], capture_output=True, text=True, timeout=3)
        checks.append(("Window-only capture option", "-T " in result.stdout + result.stderr))
    if shutil.which("hyprctl"):
        result = subprocess.run(["hyprctl", "version"], capture_output=True, text=True, timeout=3)
        checks.append(
            ("Hyprland session", result.returncode == 0 and bool(os.getenv("WAYLAND_DISPLAY")))
        )
    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            "import panel; import gi; gi.require_version('Atspi','2.0'); from gi.repository import Atspi",
        ],
        cwd=Path(__file__).parent,
        capture_output=True,
        timeout=12,
    )
    checks.append(("GTK 4, layer shell and AT-SPI bindings", proc.returncode == 0))
    for name, ok in checks:
        print("OK     " if ok else "MISSING", name)
    model = os.environ.get("YOKE_SPEECH_MODEL")
    local = importlib.util.find_spec("vosk") and model and (Path(model) / "am/final.mdl").is_file()
    print("Optional local speech", "installed" if local else "unavailable")
    print("Offline only. Device permissions, Gemini, quota and individual apps are untested.")
    return all(ok for _, ok in checks)
