# lightctl – club / performance lighting control

Python 3.9+, no required dependencies (optional: `pyserial` for Enttec USB, `numpy sounddevice` for audio beat detection).

    python -m lightctl show.json --live                  # simulator, fixtures painted in terminal
    python -m lightctl show.json --output artnet --host 192.168.1.50 --web 8080
    python -m lightctl show.json --output sacn --web 8080
    python -m lightctl show.json --output enttec --port /dev/ttyUSB0 --audio

Open `http://<ip>:8080` on a phone for cue buttons, master, tempo/tap, effects and colour.
Console commands: go, back, cue N, master 0-1, bpm N, tap, blackout, fx NAME [group], fxstop, color GROUP #hex, release.

Features: DMX patching (8/16-bit, custom profiles in show file), cue list with crossfades, groups,
13 beat-synced effects (rainbow, chase, bounce, pulse, strobe, pan/tilt circle...), tap tempo + audio beat sync,
grand master, blackout, outputs: simulator, Art-Net, sACN/E1.31, Enttec DMX USB Pro.
Edit `show.json` to match your rig (fixtures, addresses, groups, cues). Tests: `python -m pytest tests`.
