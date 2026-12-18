"""Beat-synced effects. Each returns attrs for one fixture.

fn(phase, i, n, p) -> dict;  phase = position in the cycle (0..1, fractional),
i = fixture index within the target group, n = group size, p = params dict.
"""
import colorsys
import math


def _hsv(h, s=1.0, v=1.0):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return {"red": r, "green": g, "blue": b}


def rainbow(phase, i, n, p):
    return {**_hsv(phase + i / max(n, 1)), "dimmer": 1.0}


def color_cycle(phase, i, n, p):
    return {**_hsv(phase), "dimmer": 1.0}


def pulse(phase, i, n, p):
    return {"dimmer": 0.5 + 0.5 * math.cos(2 * math.pi * phase)}


def chase(phase, i, n, p):
    """Single bright step running along the group with a soft tail."""
    pos = (phase * n) % n
    d = (pos - i) % n
    return {"dimmer": max(0.0, 1.0 - d / max(1.0, p.get("tail", 2.0)))}


def bounce(phase, i, n, p):
    tri = 1 - abs(2 * (phase % 1) - 1)
    pos = tri * (n - 1)
    return {"dimmer": max(0.0, 1.0 - abs(pos - i) / max(1.0, p.get("tail", 1.5)))}


def beat_flash(phase, i, n, p):
    return {"dimmer": max(0.0, 1.0 - (phase % 1) * p.get("decay", 4.0))}


def strobe(phase, i, n, p):
    return {"dimmer": 1.0, "strobe": p.get("speed", 0.6)}


def alternate(phase, i, n, p):
    return {"dimmer": 1.0 if (int(phase * 2) + i) % 2 == 0 else 0.0}


def sparkle(phase, i, n, p):
    # deterministic pseudo-random per step so it is repeatable
    step = int(phase * 8)
    h = (math.sin((step + 1) * 12.9898 + i * 78.233) * 43758.5453) % 1.0
    return {"dimmer": 1.0 if h > 0.7 else 0.0}


def circle(phase, i, n, p):
    """Moving heads: pan/tilt circle, fixtures offset in phase (fan)."""
    a = 2 * math.pi * (phase + i / max(n, 1) * p.get("fan", 0.5))
    r = p.get("size", 0.25)
    return {"pan": 0.5 + r * math.cos(a), "tilt": 0.5 + r * math.sin(a)}


def sweep(phase, i, n, p):
    a = 2 * math.pi * phase
    return {"pan": 0.5 + p.get("size", 0.35) * math.sin(a + i * 0.5), "tilt": p.get("tilt", 0.6)}


EFFECTS = {f.__name__: f for f in (rainbow, color_cycle, pulse, chase, bounce, beat_flash,
                                   strobe, alternate, sparkle, circle, sweep)}
# default beats per cycle for each effect
DEFAULT_RATE = {"rainbow": 16, "color_cycle": 16, "pulse": 1, "chase": 4, "bounce": 8,
                "beat_flash": 1, "strobe": 1, "alternate": 1, "sparkle": 4,
                "circle": 8, "sweep": 8}
