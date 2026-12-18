"""Output drivers: simulator, Art-Net, sACN (E1.31) and Enttec DMX USB Pro."""
import socket
import struct
import sys
import uuid


class Driver:
    def send(self, universe: int, data: bytes): ...
    def close(self): ...


class SimulatorDriver(Driver):
    """Keeps the last frame per universe; optionally paints fixtures in the terminal."""
    def __init__(self, fixtures=None, live=False):
        self.frames = {}
        self.fixtures = fixtures or []
        self.live = live
        self._n = 0

    def send(self, universe, data):
        self.frames[universe] = bytes(data)
        self._n += 1
        if self.live and self._n % 2 == 0:
            self.paint()

    def paint(self):
        cells = []
        for f in self.fixtures:
            buf = self.frames.get(f.universe, bytes(512))
            a = {}
            for i, ch in enumerate(f.channels):
                a[ch] = buf[f.address - 1 + i] / 255.0
            r, g, b = f.rgb_preview(a)
            cells.append(f"\x1b[48;2;{r};{g};{b}m  \x1b[0m")
        sys.stdout.write("\r" + " ".join(cells) + "  ")
        sys.stdout.flush()


class ArtNetDriver(Driver):
    """Art-Net 4 ArtDmx over UDP 6454. host may be a broadcast address."""
    def __init__(self, host="255.255.255.255", port=6454):
        self.addr = (host, port)
        self.seq = 0
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)

    @staticmethod
    def packet(universe, data, seq=0):
        data = bytes(data)
        if len(data) % 2:
            data += b"\x00"
        return (b"Art-Net\x00" + struct.pack("<H", 0x5000) + struct.pack(">H", 14)
                + bytes([seq, 0, universe & 0xFF, (universe >> 8) & 0x7F])
                + struct.pack(">H", len(data)) + data)

    def send(self, universe, data):
        self.seq = (self.seq % 255) + 1
        self.sock.sendto(self.packet(universe, data, self.seq), self.addr)

    def close(self):
        self.sock.close()


class SACNDriver(Driver):
    """sACN / E1.31 over multicast (or unicast if host given)."""
    def __init__(self, host=None, source="lightctl", priority=100):
        self.host, self.priority = host, priority
        self.name = source.encode()[:63].ljust(64, b"\x00")
        self.cid = uuid.uuid4().bytes
        self.seq = {}
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 8)

    def packet(self, universe, data, seq):
        data = bytes(data).ljust(512, b"\x00")[:512]
        dmp = struct.pack(">HBBHHH", 0x7000 | 523, 0x02, 0xA1, 0, 1, 513) + b"\x00" + data
        fram = (struct.pack(">HI", 0x7000 | 600, 4) + self.name
                + struct.pack(">BHBBH", self.priority, 0, seq, 0, universe) + dmp)
        root = (struct.pack(">HH", 0x0010, 0) + b"ASC-E1.17\x00\x00\x00"
                + struct.pack(">HI", 0x7000 | 622, 4) + self.cid + fram)
        return root

    def send(self, universe, data):
        seq = self.seq[universe] = (self.seq.get(universe, -1) + 1) & 0xFF
        dest = self.host or f"239.255.{universe >> 8}.{universe & 0xFF}"
        self.sock.sendto(self.packet(universe, data, seq), (dest, 5568))

    def close(self):
        self.sock.close()


class EnttecProDriver(Driver):
    """Enttec DMX USB Pro (or compatible) on a serial port. One universe."""
    def __init__(self, port="/dev/ttyUSB0"):
        import serial  # pip install pyserial
        self.ser = serial.Serial(port, 57600, timeout=0.1, write_timeout=0.5)

    def send(self, universe, data):
        payload = b"\x00" + bytes(data).ljust(512, b"\x00")[:512]
        self.ser.write(b"\x7e\x06" + struct.pack("<H", len(payload)) + payload + b"\xe7")

    def close(self):
        self.ser.close()


def make_driver(kind, **kw):
    kind = kind.lower()
    if kind in ("sim", "simulator"):
        return SimulatorDriver(**{k: v for k, v in kw.items() if k in ("fixtures", "live")})
    if kind == "artnet":
        return ArtNetDriver(kw.get("host") or "255.255.255.255")
    if kind == "sacn":
        return SACNDriver(kw.get("host"))
    if kind in ("enttec", "usb"):
        return EnttecProDriver(kw.get("port") or "/dev/ttyUSB0")
    raise ValueError(f"unknown output '{kind}'")
