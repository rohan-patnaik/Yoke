# Yoke user guide

[Quick start and installation](../README.md)

Control Linux applications by speaking or typing. Yoke runs a GTK 4 overlay on Hyprland. Gemini Live can read selected windows, choose an action, see the updated windows and continue a task. The local controller validates requests against window identities and a fixed set of operations. A separate fast path handles a small set of visual commands.

## Start here

```sh
./yoke --doctor           # offline dependency checks
./yoke --test             # offline test suite
./yoke --rehearse         # live, automatic, limited to two disposable sample apps
./yoke --session          # preview with your windows, also the default
./yoke --session --apply  # review and approve individual desktop steps
./yoke --session --apply --continuous --shortcut --project "$PWD"
```

### Try a complete task

1. Start `./yoke --rehearse` from a numbered Hyprland workspace. Atlas and Notebook open beside one another. Both are real GTK windows. On a monocle workspace Yoke can float its own two rehearsal windows so that both are visible. The notebook's contents disappear when you quit.
2. Select **Speak**, wait for **Mic on**, then say “Read weekly visits in Atlas. Add a task in Notebook to review that many visits, then check it off.” Alternatively, type the request and press Enter.
3. Check for a completed item containing **18,420**. Try “Put Notebook on the left and Atlas on the right”, “Make Notebook larger”, then “Undo”. The window controls work on one display. Moving between monitors requires both to have eligible numbered workspaces.
4. **Stop** or Escape with the overlay focused cancels pending work. An already submitted step can finish. Undo applies to window moves and layouts only. For tiled windows, restoration hands placement back to the compositor.

### Voice control in Firefox

Run `./yoke --media --apply --hands-free --conversation` and choose **Speak · 5 turns** once. Wait for **Mic on** before each request. For a rehearsal, try these in order.

1. “Open Firefox.”
2. “Play Never Gonna Give You Up by Rick Astley on YouTube.”
3. “Close it.”
4. “Open the file manager.”
5. “Stop, never mind.”

The first request opens a new private Firefox window with a local Yoke page. The second opens the configured video in that tab. For a different video, ask “Search YouTube for instrumental jazz” from a fresh private window. Yoke searches YouTube in the browser and plays the first direct watch link. Check the result, since it may differ from your intended recording. Close that window before another search. Yoke checks YouTube’s elapsed-time display for advancing playback. It can also pause and resume. Close is limited to that session’s single private video tab. Changing the page or adding tabs can cause the command to be refused. Files opens the Yoke project folder in Nautilus. Closing the Yoke bar leaves any open applications running.

**Scope and privacy.** Media mode sends your instruction, configured title, session status and recent action summaries to Gemini Live. It sends no screen images or personal browser history. Google and YouTube still receive the normal requests associated with these actions. Use an initialized English Firefox profile with private browsing and AT-SPI available. YouTube sign-in, consent, advertisements, layout changes or slow loading can interrupt the demo. If a command returns no action, check the current window before asking again.

- Omit `--hands-free` to review each action. Omit both `--hands-free` and `--apply` to preview only.
- For an exact default use `--video-id` with an 11-character YouTube ID and `--video-title` with its spoken title. A spoken search sends a query to YouTube. No YouTube developer key is required. The model cannot supply an arbitrary destination in media mode.
- `--conversation` enables the existing five-turn option for media, session and rehearsal modes. The microphone stays off until **Speak**. Consecutive turns reuse a Live connection. A spoken stop during a listening turn can cancel the sequence. Enable **Listen locally for “stop” or “change”** to interrupt work between spoken turns. Use the Stop button whenever necessary. An already submitted browser action may finish.

### Using the compact bar

- Type a command and press Enter, or select **Speak**. The amber waveform follows the microphone level. **Finish** ends a voice clip early.
- Select **Change** or press **Ctrl+L** while Yoke has keyboard focus to interrupt and start another instruction. A pending approval is dismissed. A desktop operation already submitted must settle before the next command. Review completed steps before retrying.
- The clock opens **Recent actions** for the last 12 completed steps. The settings button opens the voice options. Escape closes the open drawer first. The bar starts at the top. Use the arrow to move it if it covers a target. Position, caption visibility, pause length and first-run status persist in the Yoke preferences file. Microphone and sharing permissions are never saved there.
- Use the window count button to change which windows Gemini can see. The history clears when you confirm the new selection or close the session.

### Use personal windows

Choose up to four windows. A local title helps you distinguish two windows of the same app. **Continue** selects them locally. **Speak** or **Send** starts sharing the control catalog and any enabled window images with Google. An image may include content hidden behind other windows. Avoid private content. Closing the overlay ends the session.

Without **Apply**, the first proposed change is previewed. A temporary point marker can still appear. With `--session --apply`, review each change before selecting **Apply**. Fill replaces the field's text. Clicking, key presses and dragging can have lasting consequences. Treat recommendations from screen content as untrusted. Never approve a request involving credentials, payments, sending, publishing or destructive changes. The prompt discourages such requests but cannot guarantee that the model recognizes them. Stop when in doubt.

Select **Launcher only** with no windows checked to request an app launch or switch to a numbered workspace. Installed launch options are Chrome, Chromium, Firefox, VS Code, Ghostty, Files, Calculator, VLC and Spotify. New windows are never added to an existing share automatically. Use the window count button to update the selection and clear the action history.

### Application controls

- **Firefox, Chrome and Chromium** support new and adjacent tabs, back, forward, reload, find, address bar and zoom. A reviewed HTTPS address or YouTube search opens through the selected browser application. Its profile decides which window opens. Check the URL before approving. Use media mode for a private search and playback.
- **Files** supports Home, Parent folder, Back, Forward, Find, Location and tab shortcuts. **VS Code** supports Quick Open, Explorer, project search, Find, next and previous editor, sidebar visibility and a new file. Keyboard layouts and custom keybindings can change the result.
- Add `--project /absolute/path/to/project` to open a named existing file in VS Code or directory in Files. Try “Open README.md from this project in VS Code.” The project name is shared. Yoke excludes absolute paths, hidden components and symlinks within the project. Review the full local destination. Opening an app does not grant it screen access.
- **Spotify** supports play, pause, next and previous for a selected desktop player whose MPRIS owner matches the window process. Some packaging arrangements use another process and will be refused.
- Use the window picker to add new windows. An app launch does not imply the new document was verified. When a target moves or changes before input is sent, Yoke can refresh the catalog and re-plan once. An uncertain result stops the chain rather than replaying the action.

### Voice and screen sharing

Start with the microphone off. **Speak** enables one request, five turns with `--conversation`, or repeated listening with `--continuous`. Stop or close Yoke to end a continuous session. The microphone can hear nearby people. In continuous mode an energy threshold gates the start of each clip locally, retaining roughly 240 ms of onset audio. Ambient noise can trigger it. Each utterance ends after half a second of silence, **Finish**, or eight seconds. If you pause between clauses, turn on **Wait one second for me to continue** in voice settings. This gives you an extra half second to finish a thought. **Finish** still ends the clip immediately. Between voice turns Yoke reuses the Gemini connection and refreshes the catalog. A disconnection during a request stops the task.

Enable **Listen locally for “stop” or “change”** with Vosk installed to interrupt work after speaking. Say “change”, pause until the mic indicator appears and then give the replacement request. These words can be missed. The Stop button, Escape and the optional global shortcut are independent of recognition. A submitted operation can complete while stopping. Each task allows eight steps and 90 seconds including approval, excluding the local wait for speech.

Use `--shortcut` to register **Super + Ctrl + Y** only while Yoke is running. Press once when ready to speak, or while busy to stop. It cannot approve actions, submit typed text or bypass window selection. It refuses conflicting bindings. It does not edit compositor configuration. Restart Yoke after reloading Hyprland configuration.

Uncheck **Include screenshots** before Continue for controls-only sharing. This disables pointer actions. Control labels may still contain sensitive information. Use **Clear conversation** to discard the recent instruction and action summaries. Yoke keeps the three most recent requests and up to twelve action summaries locally, sending up to three recent summaries and three instructions at setup. The active Live connection also retains its conversation context. The microphone and captions are distinct. Hiding captions does not disable audio transcription.

Session requests send any enabled window images, app and monitor names, control labels and states, launcher choices, recent action summaries and your current command. These can include typed values. The app keeps them in process memory. The cloud provider's data and billing terms still apply. No cloud fallback is attempted if Gemini Live fails. The simpler panel and fast modes below have separate sharing behavior.

### What works and what can fail

- The session supports focus, cross-display moves, side-by-side layout, grow, shrink, tiling, undo, numbered workspace switching, launching, accessible field edits, button activation, scrollbar control, a limited set of keys, on-screen pointing, taps and drags.
- AT-SPI is preferred for supported controls. Yoke uses a short-lived worker scoped to the selected process and window. Accessibility support varies. Text entry needs an exposed editable field. Some custom-drawn apps instead get local numbered regions. Position estimates can be wrong, especially on unlabelled surfaces. Check the highlighted location before approving. A point indicates the model's estimate.
- Window moves and accessible text edits have local checks. A sent click, key or drag does not prove the goal succeeded. **Gemini** marks model replies. Verify the application itself. A changed region or overlapping panel can cancel a gesture. The agent does not have general shell access.
- This is a Linux prototype. It uses snapshots per step, bounded turns and a fixed set of actions. It cannot continuously interpret everything on screen, guarantee arbitrary app workflows, or restore edits across applications. The 167 ms result below applies only to the constrained fast demo.

### Installation

Use a recent Hyprland with Lua dispatchers (tested on 0.57.2), Python 3.11+, GTK 4, PyGObject with `gi.events`, Pycairo, GTK4 Layer Shell, AT-SPI 2, NumPy, GdkPixbuf, grim with `-T`, PipeWire, gtk-launch and libsecret's secret-tool. Install the pinned Live transport in [requirements-live.txt](../requirements-live.txt) into the Python environment running Yoke. The optional local speech model is documented below. Run `./yoke --doctor` before trying a session.

The launcher uses a dedicated keyring item. Alternatively, use `python3 -B yoke.py --session` with a Gemini API key supplied by a credential manager. No keys or downloaded models are bundled. Check your project's pricing and quota before sharing. Run `./install` to link an existing environment. For a one-command Live installation with system GTK already available, run `./install --with-live /absolute/new/directory` from a permanent checkout. Choose a trusted Linux filesystem that supports executables and links. The parent must exist. This creates the environment and caches inside that directory using uv or Python venv and pip. It writes a Python interpreter path in the Yoke configuration directory and links the launcher at `~/.local/bin/yoke`. An unavailable configured interpreter stops startup. Remove only that Python path setting to revert to the system interpreter. Credentials and optional Vosk setup are separate.

## Single-action modes

The original panel and CLI offer smaller, one-action requests. These routes let the model select a menu item. The agent session described above also supports multi-step interaction and pointer coordinates.

## Visual demo

Run this on a numbered Hyprland workspace. Yoke opens two real GTK windows with synthetic charts. Only those two child processes are eligible in demo mode. Closing Yoke also closes the charts.

```sh
./yoke --demo                       # preview only
./yoke --demo --apply               # review before applying
./yoke --demo --apply --hands-free  # wait two seconds, then act on the demo charts
```

Select **Share + speak** and describe a chart without naming the app. Try “Focus the window with the falling chart.” To demonstrate a move, start on the external screen with a numbered workspace visible on the laptop too. Say “Move the window with the falling chart to my laptop.” Orbit should move and Atlas should stay. Choose **Undo** to bring Orbit back. A named or reserved laptop workspace stays outside the demo. With just one eligible screen, use focus commands.

The demo starts with both chart previews checked. No images leave the machine until you share. You can type and use **Share + send** instead. In this mode, hands-free means one automatic action after initiating the request. **Cancel** during the countdown prevents the action. There is no always-on listener. Desktop and sandbox modes reject the hands-free flag.

## Fast visual voice commands

```sh
./yoke --demo --apply --hands-free --fast
./yoke --panel --fast --apply
```

The first command lets the demo move its own charts immediately after matching a spoken command. **There is no countdown for fast demo voice commands.** The second command keeps the Apply review for personal windows. Preview-only versions work without `--apply` and `--hands-free`.

Click **Share + speak** to send the selected window images to Gemini Decision 2 immediately. It classifies each image while Vosk recognizes the command on this computer. Fast voice mode sends no microphone audio, transcripts, window titles, app labels or local window IDs to Google. Image content itself may be sensitive. Canceling stops the action but cannot recall images already sent. A failed match stops locally. There is no automatic fallback to cloud audio. Typed requests still use the regular Google text and image path with its usual review or demo countdown.

Fast voice uses a small English vocabulary. Examples include “Move the window with the falling chart to my laptop,” “Focus the rising graph,” and “Switch to the terminal.” You can ask for a rising or falling line chart, terminal, editor, spreadsheet, map or document. Use “laptop” or “external monitor” for moves. Yoke requires a complete command with confident word scores, one matching image and one eligible action. For free-form descriptions or Live corrections, omit `--fast`.

A matching partial transcript allows a 120 ms pause to end recording. Yoke checks the final transcript again before acting. Other pauses use a 500 ms threshold. This can cut off a correction after an otherwise complete sentence. A local microphone, background noise, accents and short commands can change the result. The session ends at eight seconds. **Finish** ends it manually.

Install [requirements-fast.txt](../requirements-fast.txt) in the Python environment with GTK, extract [vosk-model-small-en-us-0.15](https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip) and set `YOKE_SPEECH_MODEL` to the extracted model directory containing `am/final.mdl`. Fast mode loads the model at preview time. It never downloads a model during recording.

### Measured latency

In an isolated two-display Hyprland session, synthetic speech was fed at 16 kHz in real time. Both modes used the free Gemini Decision 2 API and real GTK chart windows. The benchmark timed the end of the last voiced 20 ms audio frame through the compositor's confirmation of the correct window, workspace and monitor. Display scanout and physical microphone buffering are outside this measurement.

- The original hands-free demo took a median 4,153 ms across three runs, including a two-second countdown. Its median proposal took about 2,118 ms.
- Fast mode took a median 167 ms across ten runs, ranging from 162 to 172 ms. All ten moves and undos passed. Median time from Share to confirmation, including speech, was 3.316 seconds. These measurements start after the local preview has loaded.
- Gemini took 780–1,526 ms in the fast runs. Its image analysis finished during speech each time. Short utterances or a slower network can leave some of that wait after speech.

## Visual requests on your desktop

Open `./yoke --panel` or `./yoke --panel --apply` and choose the camera icon. Yoke captures one image of each eligible window locally using `grim -T` and Hyprland's stable window IDs. Up to four eligible windows are supported. The panel starts with all personal windows unchecked. Select only windows you are comfortable sending to Google. Windows can include content normally obscured by another window. The local previews are small, so check the original window for private content before sharing.

In standard mode, Yoke sends the selected PNGs, their allowed action labels and one command to [Gemini Decision 2](https://aistudio.google.com/docs/decisions-api). It never falls back to capturing the entire display. The voice option sends one clip after a pause, after **Send now**, or at eight seconds. The pause detector is a simple audio-level heuristic. It can stop early or miss quiet speech. Canceling before submission discards the clip. Canceling while a request is in flight discards the result but cannot recall the upload.

Images are held in memory. The model sees a snapshot. If the contents of a window change later, Yoke still validates its identity and workspace, not the pixels. For fresh images, cancel and reopen the camera. The visual path requires a version of grim supporting `-T` and compatible Wayland image capture protocols. Ordinary text and Live requests do not use window images.

## Floating panel

From this directory, run one of these commands.

```sh
./yoke --panel --sandbox  # fictional Firefox and Terminal windows, preview only
./yoke --panel            # your current window menu, preview only
./yoke --panel --apply    # enable the Apply button for reviewed actions
```

Opening the panel starts no recording and makes no API call. Type a request and press Enter for Decision 2, or click **Speak** to start streaming your microphone to Gemini Live. Both modes send the window menu to Google. Sandbox replaces the window menu with examples. It still uses Google and your microphone when requested.

1. Try “Move Firefox to my laptop.” Once the proposal appears, say “Actually, move Terminal instead.”
2. Click **Review** to stop listening and freeze the proposal. If it changed while stopping, Yoke discards it. **Cancel** or Escape while the panel has focus abandons a request. The close button ends the session.
3. In desktop mode, click **Apply** to send the reviewed action. The panel checks the resulting monitor and workspace. **Undo** moves the same window back if its original workspace is still on the same display. It cannot restore a previous tiling arrangement. **Done** dismisses the result.

The overlay uses GTK 4, PyGObject with `gi.events`, Pycairo and GTK4 Layer Shell. It does not become a target window. The CLI works without the GTK stack. The panel does not need global keyboard shortcuts or permanent compositor changes.

## Rehearse offline

Use Python 3.11 or newer. For the optional Live transport tests, install the package in [requirements-live.txt](../requirements-live.txt) in your own Python environment. The Live transport test skips when that package is missing.

```sh
./yoke --test
./yoke --sandbox --inspect
./yoke --sandbox --local a1
./yoke --inspect
```

With the Live dependency installed, the first command includes five exchanges with a local WebSocket server playing the role of Gemini. It uses silent PCM input, proposes a Firefox move, interrupts it, then proposes moving Terminal. Only the corrected proposal should remain. No microphone, screen capture, Google account or desktop changes are needed.

The sandbox simulates two 1920×1080 displays with 1× and 1.5× scaling. It never reads or controls real windows. It does **not** disable networking or microphone access when a cloud mode is selected. The final command above uses the real local desktop via `hyprctl`.

## Google modes

The launcher looks up the project's dedicated [AI Studio key](https://aistudio.google.com/apikey) in Secret Service via `secret-tool`. The lookup uses the attributes `application=yoke` and `service=gemini-api`. If the keyring is locked or the key is missing, the launcher stops. It ignores ambient API keys to avoid switching projects. Local modes and offline tests need no key.

The following commands send data to Google. The first sends only the example command and fictional window menu. The two microphone modes transmit real microphone input even with simulated windows.

```sh
./yoke --sandbox --ask 'Move Firefox to the laptop'
./yoke --sandbox --mic
./yoke --sandbox --live
```

If you prefer environment variables, run `python3 -B yoke.py` with the same flags and your own `GEMINI_API_KEY` supplied by a credential manager. Never paste credentials into source or shell history.

- **Decision 2** accepts a text request or a single WAV recording. Enter submits the clip, eight seconds submits it automatically, and Ctrl+C cancels while recording. The action and scope checks each have an initial threshold of 0.90. The threshold requires calibration against actual voices.
- **Gemini 4 Live** streams mono 16 kHz microphone audio through PipeWire. Speak a request, wait for the proposal, then correct it. Enter ends capture and reviews the latest displayed proposal. Ctrl+C cancels. An interruption or cancellation event clears the pending action. Sessions stop and discard the preview at 30 seconds or six completed turns. Audio responses are not played. This version supports replacing pending actions, with no automatic undo after execution.
- **Gemini 4 Neon** runs only on an explicit `--neon` command with a paid project. For example, `./yoke --sandbox --neon 'Move the app showing a plot to the laptop' --image demo.png` submits the supplied image with the menu. Use a synthetic PNG or JPEG up to 4 MB with identifiable app labels. Yoke requests low thinking, at most 500 output tokens and no stored interaction. It never captures the screen automatically.

Choose one mode at a time. No silent paid fallback. Cloud modes send app classes, display names and focus state in the menu, plus the input you choose. Even an app class can identify a website. Review the menu and Google's [data terms](https://aistudio.google.com/docs/terms) first. Microphone modes require `pw-record`. Google requests can incur charges. Use short sessions and check the [Spend page](https://aistudio.google.com/spend).

## Real desktop

Omit `--sandbox` to generate proposals from the desktop. To move a window, use two **numbered** active workspaces with an ordinary, unmaximized window. Yoke excludes background, special, named and mirrored workspaces, hides duplicate action labels and skips moves of maximized or fullscreen windows. Empty menus stop before any API call.

On the command line, add `--apply` to offer a single real action. Check the label and type `yes` to execute. A fresh snapshot must still contain the proposal. Local verification checks the window's identity, monitor and resulting workspace or focus. If verification fails, inspect the result before retrying. These single-action modes do not issue application clicks or edits. Use the separate session mode for in-app interaction.
