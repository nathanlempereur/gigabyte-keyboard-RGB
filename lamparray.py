"""Accès HID LampArray minimal via hidraw (aucune écriture sur disque)."""
import fcntl
import os
import struct
from pathlib import Path

VENDOR_ID = 0x0414
# PIDs connus du clavier (le firmware/BIOS peut le changer, ex. 8104 -> 8105).
# Tout autre PID du vendeur exposant LampArray est aussi accepté.
KNOWN_PIDS = (0x8105, 0x8104)


def _hid_ids(uevent: str):
    """Extrait (vid, pid) de la ligne HID_ID=bus:vid:pid d'un uevent."""
    for line in uevent.splitlines():
        if line.startswith("HID_ID="):
            try:
                _, vid, pid = line[7:].split(":")
                return int(vid, 16), int(pid, 16)
            except ValueError:
                break
    return None, None
RANGE_UPDATE, CONTROL = 0x60, 0x70  # usages de la page Lighting (0x59)


def report_ids(desc: bytes) -> dict:
    """Associe l'usage de chaque collection LampArray à son Report ID."""
    ids, stack, page, usage, report_id, i = {}, [], 0, 0, 0, 0
    while i < len(desc):
        prefix = desc[i]
        if prefix == 0xFE:  # item long
            i += 3 + desc[i + 1]
            continue
        size = (0, 1, 2, 4)[prefix & 3]
        value = int.from_bytes(desc[i + 1:i + 1 + size], "little")
        tag = prefix & 0xFC
        if tag == 0x04:
            page = value
        elif tag == 0x84:
            report_id = value
        elif tag == 0x08:
            usage = value & 0xFFFF
        elif tag == 0xA0:  # début de collection
            stack.append((page, usage))
        elif tag == 0xC0 and stack:
            stack.pop()
        elif tag == 0xB0 and stack and stack[-1][0] == 0x59:  # Feature
            ids[stack[-1][1]] = report_id
        i += 1 + size
    return ids


class LampArray:
    def __init__(self, path: str, ids: dict):
        self.path, self.ids = path, ids
        self.pid = None
        self.fd = None

    @classmethod
    def find(cls):
        found = []
        for node in sorted(Path("/sys/class/hidraw").glob("hidraw*")):
            try:
                vid, pid = _hid_ids((node / "device/uevent").read_text())
                if vid != VENDOR_ID:
                    continue
                ids = report_ids((node / "device/report_descriptor").read_bytes())
            except OSError:
                continue
            if RANGE_UPDATE in ids and CONTROL in ids:
                found.append((pid, cls(f"/dev/{node.name}", ids)))
        if not found:
            return None
        # Priorité aux PIDs connus, sinon le premier trouvé.
        found.sort(key=lambda item: (KNOWN_PIDS.index(item[0])
                                     if item[0] in KNOWN_PIDS
                                     else len(KNOWN_PIDS)))
        device = found[0][1]
        device.pid = found[0][0]
        return device

    def writable(self) -> bool:
        return os.access(self.path, os.R_OK | os.W_OK)

    def _feature(self, data: bytes):
        # HIDIOCSFEATURE(len)
        fcntl.ioctl(self.fd, 0xC0004806 | (len(data) << 16), data)

    def open(self):
        if self.fd is None:
            self.fd = os.open(self.path, os.O_RDWR)
        self._feature(bytes([self.ids[CONTROL], 0]))  # mode Host

    def set_color(self, r: int, g: int, b: int, intensity: int):
        # flags=1 (mise à jour complète), lampes 0 à 0
        self._feature(struct.pack("<BBHHBBBB", self.ids[RANGE_UPDATE],
                                  1, 0, 0, r, g, b, intensity))

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
