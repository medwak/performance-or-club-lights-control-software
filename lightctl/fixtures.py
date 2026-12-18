"""Fixture profiles and patching.

Every attribute is a float 0..1. A profile is an ordered list of DMX channel
names. Names ending in `_fine` give 16-bit resolution to the attribute before it.
"""
from dataclasses import dataclass, field

PROFILES = {
    "rgb_par":      ["red", "green", "blue"],
    "rgbw_par":     ["dimmer", "red", "green", "blue", "white", "strobe"],
    "dimmer":       ["dimmer"],
    "led_bar_rgb":  ["dimmer", "red", "green", "blue", "strobe"],
    "strobe":       ["dimmer", "strobe"],
    "moving_head":  ["pan", "pan_fine", "tilt", "tilt_fine", "speed", "dimmer",
                     "strobe", "red", "green", "blue", "white", "zoom"],
}
STROBE_MIN = 10  # most fixtures: DMX 0-9 = open (no strobe), 10-255 = slow..fast


def parse_color(value):
    """'#rrggbb' or (r,g,b) 0..1 -> (r,g,b) floats."""
    if isinstance(value, str):
        v = value.lstrip("#")
        return tuple(int(v[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    return tuple(float(x) for x in value)


@dataclass
class Fixture:
    id: str
    profile: str
    address: int                 # 1-based DMX start address
    universe: int = 0
    channels: list = field(default_factory=list)

    def __post_init__(self):
        if not self.channels:
            self.channels = PROFILES[self.profile]
        if not 1 <= self.address <= 512 - len(self.channels) + 1:
            raise ValueError(f"fixture {self.id}: address {self.address} does not fit in universe")

    @property
    def has_dimmer(self):
        return "dimmer" in self.channels

    def encode(self, attrs, out):
        """Write attrs (name -> 0..1) into the 512-byte bytearray `out`."""
        base = self.address - 1
        for i, ch in enumerate(self.channels):
            if ch.endswith("_fine"):
                continue
            v = min(1.0, max(0.0, attrs.get(ch, 0.0)))
            if ch == "strobe":
                out[base + i] = 0 if v <= 0.001 else int(STROBE_MIN + v * (255 - STROBE_MIN))
            elif i + 1 < len(self.channels) and self.channels[i + 1] == ch + "_fine":
                n = int(round(v * 65535))
                out[base + i], out[base + i + 1] = n >> 8, n & 0xFF
            else:
                out[base + i] = int(round(v * 255))

    def rgb_preview(self, attrs):
        """Approximate emitted colour (r,g,b 0..255) for the simulator."""
        d = attrs.get("dimmer", 1.0) if self.has_dimmer else 1.0
        w = attrs.get("white", 0.0) if "white" in self.channels else 0.0
        r, g, b = (min(1.0, attrs.get(c, 0.0) + w) * d for c in ("red", "green", "blue")) \
            if "red" in self.channels else (d, d, d)
        return int(r * 255), int(g * 255), int(b * 255)
