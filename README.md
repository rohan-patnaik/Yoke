# <img src="docs/yoke.svg" width="36" height="36" alt="" align="absmiddle"> Yoke

**Control your Linux desktop by voice or text.** Yoke is an experimental open-source alternative to OpenAI’s Skydive for [Hyprland](https://hypr.land/). Choose which windows to share, speak in English, and review what Yoke proposes before it acts.

> “Read weekly visits in Atlas. Add a task in Notebook to review that many visits, then check it off.”

Try this with the two sample apps. Yoke reads a chart, switches to a different window and updates a checklist. You can interrupt a task and change the instruction.

[Interactive example](https://rohan-patnaik.github.io/Yoke/) · [Quick start](#quick-start) · [User guide](docs/guide.md) · [Latency measurements](docs/guide.md#measured-latency) · [MIT license](LICENSE)

## Quick start

### Try an offline preview

Use Python 3.11 or newer on Linux. The sandbox commands below use fictional windows and need no API key, desktop access or microphone.

```sh
git clone https://github.com/rohan-patnaik/Yoke.git
cd Yoke
./yoke --sandbox --inspect
./yoke --sandbox --local a1
```

`--local a1` previews a move of Firefox from a simulated external display to the laptop.

### Connect voice control

Use a running Hyprland session with Lua dispatchers, GTK 4, GTK4 Layer Shell, PyGObject with `gi.events`, Pycairo, AT-SPI 2, NumPy, GdkPixbuf, PipeWire, `gtk-launch`, `secret-tool` and a version of `grim` with window capture (`-T`). See the [installation notes](docs/guide.md#installation).

```sh
# Pick a new directory on a trusted Linux filesystem.
./install --with-live "$HOME/yoke-runtime"
./yoke --doctor
./yoke --test
```

Get a [Gemini API key](https://aistudio.google.com/apikey) and check your project’s [pricing and quota](https://aistudio.google.com/docs/pricing). Store it at the password prompt. The launcher uses this dedicated keyring entry.

```sh
secret-tool store --label="Yoke Gemini API" application yoke service gemini-api
./yoke --rehearse
```

Start on a numbered workspace. Click **Speak**, wait for **Mic on**, and try the Atlas request above. Rehearsal can act automatically inside its two disposable windows. Look for **18,420** in the completed task.

If you already supply `GEMINI_API_KEY` through a credential manager, run `python3 -B yoke.py --rehearse` instead.

## What you can try

| Command | What happens |
| --- | --- |
| `./yoke --session` | Select real windows and preview a proposed action. |
| `./yoke --session --apply` | Review each step before moving windows, activating controls, typing or dragging. |
| `./yoke --media --apply --conversation` | Search YouTube in a new private Firefox window, play the first result, pause, resume or close that window. |
| `./yoke --session --apply --shortcut --continuous` | Use Super + Ctrl + Y to start or stop a voice session. Review individual changes. |
| `./yoke --session --apply --project "$PWD"` | Open README.md in VS Code, browse project folders and arrange selected windows. |
| `./yoke --demo --apply --hands-free --fast` | Try “Focus the window with the falling chart” on two sample charts. Requires the [optional local speech model](docs/guide.md#fast-visual-voice-commands). |

**Privacy and control.** The microphone starts off. Cloud sessions send your instructions, selected control descriptions and any enabled screenshots to Google. You can turn off screenshots in the picker. A selected window can include obscured content. Keep sensitive windows out of the selection. Press **Stop** to cancel further steps. A step already in progress can finish. Undo covers window layout changes only.

## How it works

- [Gemini 4 Live](https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-4-live-gemini-4-live-translate/) handles conversational tasks. Yoke checks each proposed action locally and refreshes the selected windows between steps.
- [Gemini Decision 2](https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-decision-2/) handles bounded choices. Fast mode analyzes selected images while Vosk recognizes a small vocabulary locally.
- Hyprland, GTK, PipeWire and AT-SPI provide the window, interface, audio and accessibility controls. Applications vary in how many controls they expose.

**About the demo.** The edited showcase uses synthetic speech, prepared windows, a caption design preview and custom routines for the puppy drawing and illustrated Word file. The Gmail clip is a replay. The commands above are the supported ways to try the public prototype. It currently targets Linux with Hyprland. Windows and macOS would need their own desktop integrations.

## Reliability

[Voice benchmark](docs/benchmark.md) · [Application controls](docs/guide.md#application-controls) · [Voice and privacy](docs/guide.md#voice-and-screen-sharing)

## Contributing

Try the sandbox first, then run `./yoke --test` before submitting a change. For bug reports, include your Hyprland version, the mode you used and a minimal example with fictional data. Leave out API keys, personal screenshots and private window titles.
