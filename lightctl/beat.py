"""Tempo: BeatClock with tap-tempo, plus optional live audio beat detection."""
import threading
import time


class BeatClock:
    def __init__(self, bpm=120.0):
        self.bpm = bpm
        self._t0 = time.monotonic()
        self._taps = []

    def beats(self, now=None):
        now = time.monotonic() if now is None else now
        return (now - self._t0) * self.bpm / 60.0

    def set_bpm(self, bpm):
        bpm = min(300.0, max(40.0, float(bpm)))
        cur = self.beats()                       # keep beat position continuous
        self.bpm = bpm
        self._t0 = time.monotonic() - cur * 60.0 / bpm

    def sync(self):
        """Snap the next beat to NOW (downbeat)."""
        self._t0 = time.monotonic()

    def tap(self):
        now = time.monotonic()
        if self._taps and now - self._taps[-1] > 2.0:
            self._taps = []
        self._taps.append(now)
        self._taps = self._taps[-8:]
        if len(self._taps) >= 2:
            iv = [b - a for a, b in zip(self._taps, self._taps[1:])]
            self.set_bpm(60.0 / (sum(iv) / len(iv)))
        self.sync()
        return self.bpm


class AudioBeat(threading.Thread):
    """Onset detection on the low band of an input device -> bpm + phase sync.

    Needs: pip install sounddevice numpy. Raises ImportError if unavailable.
    """
    def __init__(self, clock, device=None):
        super().__init__(daemon=True)
        import numpy as np
        import sounddevice as sd
        self.np, self.sd, self.clock, self.device = np, sd, clock, device
        self.running = True
        self.onsets = []
        self.prev = None
        self.avg = 0.0

    def _cb(self, indata, frames, t, status):
        np = self.np
        spec = np.abs(np.fft.rfft(indata[:, 0] * np.hanning(frames)))
        low = spec[1:max(2, int(len(spec) * 150 / 22050 * 2))].sum()   # ~< 300 Hz
        flux = 0.0 if self.prev is None else max(0.0, low - self.prev)
        self.prev = low
        self.avg = 0.95 * self.avg + 0.05 * flux
        now = time.monotonic()
        if flux > 2.2 * self.avg + 1e-3 and (not self.onsets or now - self.onsets[-1] > 0.25):
            self.onsets.append(now)
            self.onsets = self.onsets[-16:]
            if len(self.onsets) >= 8:
                iv = sorted(b - a for a, b in zip(self.onsets, self.onsets[1:]))
                med = iv[len(iv) // 2]
                bpm = 60.0 / med
                while bpm < 80:
                    bpm *= 2
                while bpm > 180:
                    bpm /= 2
                self.clock.set_bpm(bpm)
            # nudge phase toward the onset (gentle, avoids jumps)
            frac = self.clock.beats(now) % 1.0
            err = frac if frac < 0.5 else frac - 1.0
            self.clock._t0 += err * 0.25 * 60.0 / self.clock.bpm

    def run(self):
        with self.sd.InputStream(device=self.device, channels=1, samplerate=44100,
                                 blocksize=1024, callback=self._cb):
            while self.running:
                time.sleep(0.2)

    def stop(self):
        self.running = False
