"""Keychron Hall-effect boards: live key travel over the VIA raw-HID interface.

Protocol (Keychron qmk_firmware fork, keyboards/keychron/common/analog_matrix):
32-byte reports on usage page 0xFF60 / usage 0x61.
  VIA  0x04 layer row col          -> keycode at [4]<<8 | [5]
  AMC  0xA9 0x01                   -> analog firmware version (reply[0] == 0xA9 if supported)
  AMC  0xA9 0x30 row col           -> [2]=status, [5]=travel 0.1 mm, [6]=travel raw (0.1 mm / 6)
Only read commands are ever sent: nothing is written to the board.
"""
import threading

from . import hidraw

KEYCHRON_VID = 0x3434
RAW_PAGE, RAW_USAGE = 0xFF60, 0x61
FULL_TRAVEL_RAW = 240  # 4.0 mm in 1/60 mm units
MAX_ROWS, MAX_COLS = 8, 24
BATCH = 16             # pipelined requests per batch
REPLY_TIMEOUT_MS = 20  # a reply takes ~1-2 ms; a lost one must not stall the pad loop


class KeychronHE:
    def __init__(self, dev):
        self.dev = dev
        self.name = dev.info["product"]
        self.lock = threading.Lock()  # one request in flight; replies matched on their echo
        self.matrix = {}  # hid usage -> (row, col)

    @classmethod
    def find(cls, skip=None):
        """First Keychron raw-HID interface with analog firmware. Paths that answered without analog
        support are added to `skip` so later searches do not wait on them again."""
        skip = set() if skip is None else skip
        for d in hidraw.enumerate_devices():
            if d["vid"] == KEYCHRON_VID and d["usage_page"] == RAW_PAGE and d["usage"] == RAW_USAGE \
                    and d["path"] not in skip:
                kb = cls(hidraw.HidDevice(d))
                if kb.analog_version() is not None:
                    kb.read_matrix()
                    return kb
                skip.add(d["path"])
                kb.close()
        return None

    def request(self, payload, timeout_ms=100):
        echo = bytes(payload[:2] if payload[0] == 0xA9 else payload[:1])
        with self.lock:
            self.dev.write(payload)
            for _ in range(8):  # skip stray reports (another app on the same interface)
                r = self.dev.read(timeout_ms)
                if r is None:
                    return None
                if r.startswith(echo):
                    return r
        return None

    def analog_version(self):
        r = self.request([0xA9, 0x01])
        return r[2] if r and r[0] == 0xA9 else None

    def keycode(self, layer, row, col):
        r = self.request([0x04, layer, row, col])
        return (r[4] << 8 | r[5]) if r and r[:4] == bytes([0x04, layer, row, col]) else 0

    def read_matrix(self):
        """Map basic keycodes (= HID usages) to matrix positions.
        Keychron layers: 0 Mac base, 2 Windows base; Windows first."""
        self.matrix = {}
        for layer in (2, 0):
            for row in range(MAX_ROWS):
                for col in range(MAX_COLS):
                    kc = self.keycode(layer, row, col)
                    if 0x04 <= kc <= 0xE7:
                        self.matrix.setdefault(0x31 if kc == 0x32 else kc, (row, col))  # ISO '#' shares scan code 0x2B
        return self.matrix

    def travels(self, usages):
        """{usage: travel 0..1} for the usages on the board. Requests are pipelined
        (about 1.2 ms per key instead of 2.1); replies echo row/col in bytes 3-4."""
        positions = [self.matrix[u] for u in usages if u in self.matrix]
        out = {}
        with self.lock:
            # batches stay under Windows' 32 queued input reports
            for i in range(0, len(positions), BATCH):
                out.update(self._batch(positions[i:i + BATCH]))
        return out

    def _batch(self, positions):
        want = {pos: self.matrix_usage(pos) for pos in positions}
        pending, out = set(want), {}
        self.dev.flush()  # replies left over from a timed-out batch would read as fresh
        for row, col in positions:
            self.dev.write([0xA9, 0x30, row, col])
        for _ in range(len(want) + 8):
            if not pending:
                break
            r = self.dev.read(REPLY_TIMEOUT_MS)
            if r is None:
                break
            if len(r) < 7 or r[:2] != b"\xa9\x30" or (r[3], r[4]) not in pending:
                continue  # stray report from another app on the same interface
            pending.discard((r[3], r[4]))
            if r[2] == 0:
                out[want[(r[3], r[4])]] = min(1.0, r[6] / FULL_TRAVEL_RAW)
        return out

    def matrix_usage(self, pos):
        return next(u for u, p in self.matrix.items() if p == pos)

    def close(self):
        self.dev.close()
