# Voice command benchmark

On December 18, 2026, Gemini 4 Live proposed the expected operation, target **and** value on **96 of 100** distinct English commands. Median time from the end of audio submission to the first tool proposal was **224 ms**. The 95th percentile was **424 ms** (nearest rank). All 100 cases returned a tool proposal.

This measures speech interpretation with a fixed app catalog. It excludes generating speech, establishing a connection, microphone buffering, silence detection, screenshots, review time, execution and verification. It cannot establish desktop success rates or performance with human voices. Each case uses a fresh connection to isolate instructions. The interactive app reuses connections during a conversation.

## Where it missed

| Spoken command | First proposal | Expected |
| --- | --- | --- |
| Make Files smaller | Asked which files to resize | Shrink the Files window |
| Place Files beside Spotify | Launch VLC | Pair Files with Spotify |
| Place Spotify beside Firefox | Firefox on the left | Spotify on the left |
| Find jazz on YouTube using Firefox | Browser window ID | Firefox application ID |

The pair cases expect the first named app on the left, even though the spoken command leaves the order implicit. The last proposal would have been rejected by the local controller. The VLC proposal illustrates why review matters.

## Reproduce

Run `python3 -B benchmark.py` to inspect all commands and expected actions offline. The benchmark uses four fictional windows and never dispatches a proposal. It streams synthetic Indian English speech at 16 kHz in real time. A correct answer must match all three expected fields exactly. The measured run used Edge TTS 7.4.2 with the Prabhat voice, FFmpeg and websockets 17.4.

The live option sends the test phrases to Microsoft's speech service and synthetic audio plus the catalog to Google. Check quota and billing before running. Use a Python environment with the packages above and a configured Yoke keyring entry.

```sh
YOKE_KEYRING=1 python3 -B benchmark.py --live --limit 1
YOKE_KEYRING=1 python3 -B benchmark.py --live
```

The live runner stops on a service failure. Use `--start N` to resume at a particular case. Latency and outcomes vary by network, model, utterance and service load.
