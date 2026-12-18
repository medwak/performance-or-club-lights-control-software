import argparse
import sys
import time

from .drivers import SimulatorDriver, make_driver
from .engine import load_show
from .server import dispatch, serve

HELP = """commands: go | back | cue <n> | master <0-1> | bpm <n> | tap | blackout
          fx <name> [group] | fxstop | color <group> <#hex> | release | status | quit"""


def main(argv=None):
    ap = argparse.ArgumentParser(prog="lightctl", description="Club / performance lighting controller")
    ap.add_argument("show", help="show file (JSON)")
    ap.add_argument("--output", help="sim | artnet | sacn | enttec (overrides show file)")
    ap.add_argument("--host", help="Art-Net/sACN destination IP")
    ap.add_argument("--port", help="serial port for enttec")
    ap.add_argument("--web", type=int, metavar="PORT", help="start web control surface")
    ap.add_argument("--audio", action="store_true", help="beat-detect from default input device")
    ap.add_argument("--live", action="store_true", help="paint fixtures in the terminal (sim)")
    ap.add_argument("--duration", type=float, help="run N seconds then exit (no console)")
    a = ap.parse_args(argv)

    def factory(fixtures, out):
        kind = a.output or out.get("type", "sim")
        return make_driver(kind, host=a.host or out.get("host"), port=a.port or out.get("port"),
                           fixtures=fixtures, live=a.live)

    eng = load_show(a.show, factory)
    eng.start()
    eng.go(0)
    if a.web:
        serve(eng, a.web)
        print(f"web UI on http://0.0.0.0:{a.web}")
    if a.audio:
        from .beat import AudioBeat
        AudioBeat(eng.clock).start()
    try:
        if a.duration:
            time.sleep(a.duration)
            return 0
        print(HELP)
        for line in sys.stdin:
            p = line.split()
            if not p:
                continue
            try:
                if p[0] in ("quit", "exit"):
                    break
                elif p[0] == "status":
                    print(eng.status())
                elif p[0] == "cue":
                    print(eng.go(int(p[1])))
                elif p[0] == "fx":
                    print(eng.add_effect(p[1], p[2] if len(p) > 2 else "all"))
                elif p[0] == "color":
                    eng.set(p[1], color=p[2], dimmer=1.0)
                elif p[0] in ("master", "bpm"):
                    dispatch(eng, {"cmd": p[0], "value": float(p[1])})
                else:
                    print(dispatch(eng, {"cmd": p[0]}) or "")
            except Exception as e:
                print("error:", e)
    except KeyboardInterrupt:
        pass
    finally:
        eng.blackout = True
        eng.render()
        eng.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
