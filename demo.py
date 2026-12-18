"""Launch a pair of owned windows, never arbitrary apps from model text."""
import asyncio
from contextlib import contextmanager
from pathlib import Path
import subprocess
import sys


@contextmanager
def charts(names=("Atlas", "Orbit")):
    children = {}
    try:
        for name in names:
            program = "notebook.py" if name == "Notebook" else "charts.py"
            children[name] = subprocess.Popen(
                [sys.executable, "-B", str(Path(__file__).with_name(program)), name])
        yield children
    finally:
        for child in children.values():
            if child.poll() is None:
                child.terminate()
        for child in children.values():
            try:
                child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def owned(children, clients):
    return [w for w in clients if (child := children.get(w["class"])) is not None
            and child.pid == w["pid"] and child.poll() is None]


def reveal_pair(children, selected, monitors, read_state):
    """Monocle can auto-maximize one child and make the other ineligible."""
    import desktop
    import json
    import yoke

    if len(selected) != 2 or any(c.get("floating") for c in selected):
        return
    ws = selected[0]["workspace"].get("id", 0)
    if ws <= 0 or any(c["workspace"].get("id") != ws for c in selected):
        return
    screen = next((m for m in monitors if m["activeWorkspace"].get("id") == ws), None)
    if not screen or screen["specialWorkspace"]["name"]:
        return
    spaces = json.loads(yoke.hypr("-j", "workspaces"))
    if not any(s.get("id") == ws and s.get("tiledLayout") == "monocle" for s in spaces):
        return

    def checked(original):
        windows = owned(children, read_state()[1])
        for w in windows:
            if (desktop.fingerprint(w) == desktop.fingerprint(original)
                    and w["workspace"].get("id") == ws):
                return w
        raise ValueError("Rehearsal window changed.")

    for original in selected:
        selector = desktop.selector(checked(original))
        desktop.dispatch("window.float({" + selector + ",action='set'})")
    for original in selected:
        w = checked(original)
        if w["fullscreen"] == 1:
            desktop.dispatch("window.fullscreen({" + desktop.selector(w)
                             + ",action='unset',mode='maximized'})")
    for original in selected:
        side = "left" if original["class"] == "Atlas" else "right"
        x, y, width, height = desktop.placement(screen, side)
        sel = desktop.selector(checked(original))
        desktop.dispatch(f"window.resize({{{sel},x={width},y={height},exact=true}})")
        desktop.dispatch(f"window.move({{{sel},x={x},y={y},exact=true}})")


async def wait_for_charts(children, read_state):
    attempted = False
    for attempt in range(40):
        monitors, clients = await asyncio.to_thread(read_state)
        selected = owned(children, clients)
        if len(selected) == len(children) and all(c["visible"] for c in selected):
            return monitors, selected
        if not attempted and attempt >= 6 and len(selected) == len(children):
            attempted = True
            await asyncio.to_thread(reveal_pair, children, selected, monitors, read_state)
        if any(p.poll() is not None for p in children.values()):
            break
        await asyncio.sleep(.1)
    raise ValueError("Couldn’t find both demo windows. Close and restart the demo.")
