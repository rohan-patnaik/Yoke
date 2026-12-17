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


async def wait_for_charts(children, read_state):
    for _ in range(40):
        monitors, clients = await asyncio.to_thread(read_state)
        selected = owned(children, clients)
        if len(selected) == len(children) and all(c["visible"] for c in selected):
            return monitors, selected
        if any(p.poll() is not None for p in children.values()):
            break
        await asyncio.sleep(.1)
    raise ValueError("Couldn’t find both demo windows. Close and restart the demo.")
