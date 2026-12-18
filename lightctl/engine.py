"""Lighting engine: cues with crossfades, programmer, effects, masters, 40 Hz output."""
import json
import threading
import time

from .beat import BeatClock
from .effects import DEFAULT_RATE, EFFECTS
from .fixtures import Fixture, parse_color

FPS = 40


def _lerp(a, b, t):
    return a + (b - a) * t


class Engine:
    def __init__(self, fixtures, driver, groups=None, cues=None, bpm=120.0):
        self.fixtures = {f.id: f for f in fixtures}
        self.order = [f.id for f in fixtures]
        self.driver = driver
        self.groups = dict(groups or {})
        self.groups.setdefault("all", list(self.order))
        self.cues = cues or []
        self.clock = BeatClock(bpm)
        self.lock = threading.RLock()
        self.master = 1.0
        self.blackout = False
        self.cue_index = -1
        self.programmer = {}          # fid -> attrs (manual overrides, LTP)
        self.effects = {}             # id -> dict(name, group, rate, depth, params)
        self._fx_seq = 0
        self._from, self._to = {}, {}
        self._t0, self._fade = 0.0, 0.0
        self._thread = None
        self._run = False
        self.frames = 0

    # ---------- selection / state helpers ----------
    def select(self, target):
        if target in self.groups:
            return list(self.groups[target])
        if target in self.fixtures:
            return [target]
        raise KeyError(f"unknown fixture or group '{target}'")

    @staticmethod
    def _expand(attrs):
        out = dict(attrs)
        if "color" in out:
            r, g, b = parse_color(out.pop("color"))
            out.update(red=r, green=g, blue=b, white=out.get("white", 0.0))
        return out

    def _cue_state(self, cue):
        state = {fid: {} for fid in self.order}
        for target, attrs in cue.get("state", {}).items():
            for fid in self.select(target):
                state[fid].update(self._expand(attrs))
        return state

    def _current(self, now):
        t = 1.0 if self._fade <= 0 else min(1.0, (now - self._t0) / self._fade)
        out = {}
        for fid in self.order:
            a, b = self._from.get(fid, {}), self._to.get(fid, {})
            out[fid] = {k: _lerp(a.get(k, 0.0), b.get(k, 0.0), t) for k in set(a) | set(b)}
        return out

    # ---------- cue control ----------
    def go(self, index=None, fade=None):
        with self.lock:
            if not self.cues:
                return None
            idx = (self.cue_index + 1) % len(self.cues) if index is None else index
            if isinstance(idx, str):
                idx = next(i for i, c in enumerate(self.cues) if c["name"] == idx)
            cue = self.cues[idx]
            now = time.monotonic()
            self._from = self._current(now)
            self._to = self._cue_state(cue)
            self._fade = cue.get("fade", 1.0) if fade is None else fade
            self._t0 = now
            self.cue_index = idx
            self.effects = {}
            for fx in cue.get("effects", []):
                self.add_effect(**fx)
            return cue["name"]

    def back(self):
        return self.go((self.cue_index - 1) % len(self.cues))

    # ---------- manual control ----------
    def set(self, target, **attrs):
        with self.lock:
            for fid in self.select(target):
                self.programmer.setdefault(fid, {}).update(self._expand(attrs))

    def release(self, target=None):
        with self.lock:
            for fid in (self.select(target) if target else list(self.programmer)):
                self.programmer.pop(fid, None)

    def add_effect(self, name, group="all", rate=None, depth=1.0, **params):
        if name not in EFFECTS:
            raise KeyError(f"unknown effect '{name}'")
        with self.lock:
            self._fx_seq += 1
            self.effects[self._fx_seq] = dict(name=name, group=group, depth=float(depth),
                                              rate=float(rate or DEFAULT_RATE[name]), params=params)
            return self._fx_seq

    def stop_effect(self, fx_id=None):
        with self.lock:
            if fx_id is None:
                self.effects.clear()
            else:
                self.effects.pop(int(fx_id), None)

    # ---------- rendering ----------
    def compute(self, now=None):
        """Return {fid: attrs} after cue + programmer + effects + masters."""
        now = time.monotonic() if now is None else now
        with self.lock:
            state = self._current(now)
            for fid, a in self.programmer.items():
                state[fid].update(a)
            beats = self.clock.beats(now)
            for fx in self.effects.values():
                ids = self.select(fx["group"])
                fn, depth = EFFECTS[fx["name"]], fx["depth"]
                for i, fid in enumerate(ids):
                    base = state[fid]
                    for k, v in fn(beats / fx["rate"], i, len(ids), fx["params"]).items():
                        if k == "dimmer":
                            base[k] = base.get(k, 0.0) * (1 - depth) + v * depth \
                                if "dimmer" in fx["params"].get("replace", ()) \
                                else base.get(k, 1.0) * (1 - depth + depth * v)
                        else:
                            base[k] = _lerp(base.get(k, 0.0), v, depth)
            m = 0.0 if self.blackout else self.master
            out = {}
            for fid, a in state.items():
                f = self.fixtures[fid]
                a = dict(a)
                a.setdefault("dimmer", 1.0 if fid in self.programmer or self.effects else a.get("dimmer", 0.0))
                d = a["dimmer"] * m
                if f.has_dimmer:
                    a["dimmer"] = d
                else:                      # virtual dimmer on RGB-only fixtures
                    for c in ("red", "green", "blue"):
                        a[c] = a.get(c, 0.0) * d
                out[fid] = a
            return out

    def render(self, now=None):
        out = self.compute(now)
        bufs = {}
        for fid, attrs in out.items():
            f = self.fixtures[fid]
            f.encode(attrs, bufs.setdefault(f.universe, bytearray(512)))
        for u, buf in bufs.items():
            self.driver.send(u, bytes(buf))
        self.frames += 1
        return bufs

    # ---------- loop ----------
    def start(self):
        self._run = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        step = 1.0 / FPS
        nxt = time.monotonic()
        while self._run:
            try:
                self.render()
            except Exception as e:               # keep the show running
                print("render error:", e)
            nxt += step
            time.sleep(max(0.0, nxt - time.monotonic()))

    def stop(self):
        self._run = False
        if self._thread:
            self._thread.join(timeout=1)
        self.driver.close()

    def status(self):
        with self.lock:
            return {"cue": self.cue_index, "cues": [c["name"] for c in self.cues],
                    "bpm": round(self.clock.bpm, 1), "master": self.master,
                    "blackout": self.blackout, "groups": list(self.groups),
                    "effects": {k: dict(v) for k, v in self.effects.items()},
                    "effect_names": list(EFFECTS), "fixtures": self.order}


def load_show(path, driver_factory):
    with open(path) as fh:
        show = json.load(fh)
    from .fixtures import PROFILES
    PROFILES.update(show.get("profiles", {}))
    fixtures = [Fixture(f["id"], f["profile"], f["address"], f.get("universe", 0))
                for f in show["fixtures"]]
    eng = Engine(fixtures, driver_factory(fixtures, show.get("output", {})),
                 show.get("groups"), show.get("cues"), show.get("bpm", 120))
    return eng
