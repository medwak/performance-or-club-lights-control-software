import time
from lightctl.drivers import ArtNetDriver, SACNDriver, SimulatorDriver
from lightctl.engine import load_show
from lightctl.fixtures import Fixture


def make():
    sim = {}
    def fac(fx, out):
        sim["d"] = SimulatorDriver(fx)
        return sim["d"]
    return load_show("show.json", fac), sim["d"]


def test_cue_levels_and_fade():
    e, d = make()
    e.go(1, fade=0)
    b = e.render()[0]
    assert b[0] == round(0.7 * 255) and b[1] == 255 and b[2] == 0x5a
    e.go(4, fade=10)           # blackout, long fade: still lit right after
    assert e.render()[0][0] > 150


def test_master_blackout():
    e, d = make()
    e.go(3, fade=0)
    assert max(e.render()[0]) > 0
    e.blackout = True
    buf = e.render()[0]
    assert buf[0] == 0 and buf[200] == 0 and buf[100 + 5] == 0   # hardware dimmers zero


def test_virtual_dimmer_and_16bit():
    f = Fixture("m", "moving_head", 1)
    out = bytearray(512)
    f.encode({"pan": 0.5, "dimmer": 1}, out)
    assert out[0] == 128 and out[1] in (0, 255) and out[5] == 255


def test_effect_moves():
    e, d = make()
    e.go(2, fade=0)
    a = e.compute(10.0)["par1"]["red"]
    b = e.compute(10.0 + 3.0)["par1"]["red"]
    assert a != b


def test_protocol_packets():
    p = ArtNetDriver.packet(1, bytes(512), 5)
    assert p[:8] == b"Art-Net\x00" and len(p) == 18 + 512 and p[14] == 1
    s = SACNDriver().packet(1, bytes(512), 0)
    assert len(s) == 638 and s[4:16] == b"ASC-E1.17\x00\x00\x00"
