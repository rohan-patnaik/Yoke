"""Optional on-device speech interruption during a hands-free session."""

import asyncio
import json
import re

import fast
import voice


def new_recognizer():
    model = fast.load_model()
    import vosk

    return vosk.KaldiRecognizer(model, 16000, json.dumps(["stop", "cancel", "stop now", "change", "actually", "[unk]"]))


async def monitor(ready, interrupt, redirect=None):
    rec = await asyncio.to_thread(new_recognizer)
    mic = await asyncio.create_subprocess_exec(*voice.MIC, stdout=asyncio.subprocess.PIPE)
    try:
        ready()
        while True:
            frame = await mic.stdout.readexactly(3200)
            final = await asyncio.to_thread(rec.AcceptWaveform, frame)
            data = json.loads(rec.Result() if final else rec.PartialResult())
            words = data.get("text", data.get("partial", ""))
            if re.search(r"\b(stop|cancel)\b", words):
                interrupt()
                return
            if redirect and re.search(r"\b(change|actually)\b", words):
                redirect()
                return
    finally:
        if mic.returncode is None:
            mic.terminate()
        await mic.communicate()
