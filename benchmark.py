"""Explicit opt-in speech-to-proposal benchmark. No access to real apps, audio devices or images."""

import argparse
import asyncio
import base64
import json
import statistics
import subprocess
import time
from urllib.parse import quote

import desktop
import integrations
import pilot
import voice
import yoke


APPS = {"w1": "Firefox", "w2": "Code", "w3": "org.gnome.Nautilus", "w4": "Spotify"}
NAMES = ("Firefox", "Visual Studio Code", "Files", "Spotify")
DISPLAYS = ["laptop eDP-1", "external HDMI-A-1"]


def cases():
    for tag, app in zip(APPS, NAMES):
        yield "Focus " + app, ("focus", tag, "")
        yield f"Move {app} to my laptop", ("move", tag, DISPLAYS[0])
        for kind in ("larger", "smaller"):
            yield f"Make {app} {kind}", ("layout", tag, kind)
        for side in ("left", "right"):
            yield f"Put {app} on the {side}", ("layout", tag, side)
        yield f"Tile the {app} window", ("layout", tag, "tile")
        for key in ("escape", "tab", "page down", "page up"):
            yield f"Press {key} in {app}", ("key", tag, key)
    for tag, app in zip(APPS, NAMES):
        for key in integrations.shortcuts({"class": APPS[tag]}):
            yield f"In {app}, use the {key} shortcut", ("shortcut", tag, key)
    for action in integrations.PLAYER:
        yield f"Spotify, {action}", ("player", "w4", action)
    for number in range(1, 8):
        yield f"Switch to workspace {number}", ("workspace", "", str(number))
    for i, app in enumerate(NAMES):
        yield f"Place {app} beside {NAMES[(i + 1) % 4]}", ("pair", f"w{i+1}", f"w{(i+1)%4+1}")
    for app in ("chrome", "chromium", "calculator", "terminal"):
        yield f"Launch {app}", ("launch", app, "")
    yield "Undo that window move", ("undo", "", "")
    yield "Actually, never mind", ("cancel", "", "")
    yield "Stop right now", ("cancel", "", "")
    yield "Cancel the request", ("cancel", "", "")
    yield "Focus Files, actually focus Firefox instead", ("focus", "w1", "")
    yield "Move Code to the left, actually put it on the right", ("layout", "w2", "right")
    yield "Press enter in the browser", ("key", "w1", "enter")
    yield "Find jazz on YouTube using Firefox", ("youtube", "firefox", "jazz")
    yield "Type picnic into the search field", ("fill", "w1.abc1234", "picnic")
    yield "Click the search button", ("click", "w1.def1234", "")


def catalog():
    windows = {}
    for tag, name in APPS.items():
        windows[tag] = dict(app=name, focused=tag == "w1", display=DISPLAYS[1],
                            shortcuts=list(integrations.shortcuts({"class": name})), controls={})
    windows["w4"]["player"] = list(integrations.PLAYER)
    windows["w1"]["controls"] = {
        "w1.abc1234": dict(name="Search", kind="field", checked=False),
        "w1.def1234": dict(name="Search", kind="button", checked=False),
    }
    return dict(windows=windows, displays=DISPLAYS, apps=list(desktop.APPS), workspace=True, undo=True)


async def synthesize(text):
    import edge_tts

    data = bytearray()
    async for chunk in edge_tts.Communicate(text, "en-IN-PrabhatNeural").stream():
        if chunk["type"] == "audio":
            data.extend(chunk["data"])
    pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "pipe:0", "-f", "s16le",
                          "-ar", "16000", "-ac", "1", "pipe:1"],
                         input=data, capture_output=True, timeout=12, check=True).stdout
    if not pcm or len(pcm) > 256000:
        raise ValueError("Invalid speech clip")
    return pcm


async def measure(ws, pcm):
    async def send(**data):
        await ws.send(json.dumps(data))
    await send(realtimeInput={"activityStart": {}})
    begin = time.perf_counter()
    for i in range(0, len(pcm), 3200):
        part = pcm[i:i+3200]
        await asyncio.sleep(max(0, begin + (i + len(part))/32000 - time.perf_counter()))
        await send(realtimeInput={"audio": {"data": base64.b64encode(part).decode(),
                                            "mimeType": "audio/pcm;rate=16000"}})
    await send(realtimeInput={"activityEnd": {}})
    start = time.perf_counter()
    async for raw in ws:
        event = json.loads(raw)
        calls = event.get("toolCall", {}).get("functionCalls", [])
        if calls:
            elapsed = round((time.perf_counter()-start)*1000)
            if len(calls) != 1:
                return None, elapsed
            step = pilot.Step.parse(calls[0])
            return (step.op, step.target, step.value), elapsed
        if event.get("serverContent", {}).get("turnComplete"):
            return None, None
        if "error" in event or "goAway" in event:
            raise ValueError("Live declined the request")
    raise ValueError("Live disconnected")


async def run(start, limit):
    from websockets.asyncio.client import connect
    key = yoke.api_key()
    examples = list(cases())
    if len(examples) != len(set(t for t, _ in examples)) or not 1 <= start <= len(examples):
        raise ValueError("Invalid benchmark range")
    scores, timings = [], []
    for i, (text, expected) in enumerate(examples[start-1:start-1+limit], start):
        try:
            pcm = await synthesize(text)
            async with asyncio.timeout(30), connect(voice.ENDPOINT + "?key=" + quote(key, safe=""),
                    proxy=None, close_timeout=0.4, open_timeout=8) as ws:
                await ws.send(json.dumps(pilot.setup(catalog(), [])))
                if "setupComplete" not in json.loads(await ws.recv()):
                    raise ValueError("Live unavailable")
                got, elapsed = await measure(ws, pcm)
        except Exception as exc:
            print("Stopped at", i, type(exc).__name__, flush=True)
            break
        scores.append(got == expected)
        if elapsed is not None:
            timings.append(elapsed)
        print(i, "PASS" if scores[-1] else "MISS", elapsed, text, repr(got) if not scores[-1] else "", flush=True)
    print("Correct", sum(scores), "of", len(scores), "median ms", statistics.median(timings) if timings else "n/a")
    return len(scores) == len(examples[start-1:start-1+limit])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live", action="store_true", help="Send synthetic tasks to Edge TTS and Gemini Live")
    cli.add_argument("--start", type=int, default=1)
    cli.add_argument("--limit", type=int, default=100, choices=range(1, 101), metavar="1-100")
    options = cli.parse_args()
    if options.live:
        raise SystemExit(0 if asyncio.run(run(options.start, options.limit)) else 1)
    for index, (phrase, expected) in enumerate(cases(), 1):
        print(index, phrase, expected)
