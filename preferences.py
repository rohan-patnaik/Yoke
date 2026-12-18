"""Per-user UI preferences. Never persist grants, app names, history or speech."""

import json
import os
from pathlib import Path
import tempfile


def location():
    return Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "yoke" / "preferences.json"


def read():
    try:
        data = json.loads(location().read_text())
        if isinstance(data, dict):
            return {k: data[k] for k in ("top", "captions", "welcomed", "long_pauses") if type(data.get(k)) is bool}
    except (OSError, ValueError):
        pass
    return {}


def save(*, top, captions, welcomed, long_pauses=False):
    path = location()
    path.parent.mkdir(exist_ok=True, parents=True, mode=0o700)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as out:
        json.dump(dict(top=top, captions=captions, welcomed=welcomed,
                       long_pauses=long_pauses), out)
    os.replace(out.name, path)
