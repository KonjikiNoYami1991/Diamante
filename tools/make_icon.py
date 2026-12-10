"""Generate the original Diamante icon (a faceted gem) as PNG, multi-size ICO (Windows)
and ICNS (macOS app bundle).

Pure standard library (zlib + struct): no image libraries needed. This is a
development-time tool; its outputs are committed in ``diamante/assets/`` and the
application never runs it.

    python tools/make_icon.py
"""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent.parent / "diamante" / "assets"
SIZES = (16, 24, 32, 48, 64, 128, 256)
# ICNS entries holding PNG data: (type, pixel size). The "@2x" types reuse a larger render.
ICNS_TYPES = (
    (b"icp4", 16),
    (b"icp5", 32),
    (b"icp6", 64),
    (b"ic07", 128),
    (b"ic08", 256),
    (b"ic09", 512),
    (b"ic11", 32),  # 16@2x
    (b"ic12", 64),  # 32@2x
    (b"ic13", 256),  # 128@2x
    (b"ic14", 512),  # 256@2x
)
SUPERSAMPLE = 4

# Facets in unit coordinates (x right, y down), each a convex polygon with an RGB colour.
FACETS: list[tuple[list[tuple[float, float]], tuple[int, int, int]]] = [
    ([(0.30, 0.16), (0.70, 0.16), (0.64, 0.40), (0.36, 0.40)], (0xB8, 0xF0, 0xFF)),  # table
    ([(0.06, 0.40), (0.30, 0.16), (0.36, 0.40)], (0x6C, 0xD2, 0xF5)),  # crown left
    ([(0.70, 0.16), (0.94, 0.40), (0.64, 0.40)], (0x34, 0xA4, 0xDC)),  # crown right
    ([(0.06, 0.40), (0.36, 0.40), (0.50, 0.90)], (0x28, 0x8C, 0xCC)),  # pavilion left
    ([(0.36, 0.40), (0.64, 0.40), (0.50, 0.90)], (0x4A, 0xB4, 0xE8)),  # pavilion middle
    ([(0.64, 0.40), (0.94, 0.40), (0.50, 0.90)], (0x14, 0x5A, 0x96)),  # pavilion right
]


def _inside(poly: list[tuple[float, float]], x: float, y: float) -> bool:
    sign = 0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        cross = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)
        if cross != 0:
            s = 1 if cross > 0 else -1
            if sign == 0:
                sign = s
            elif s != sign:
                return False
    return True


def render(size: int) -> bytes:
    """Return RGBA bytes (row-major) of the icon at ``size`` x ``size``."""
    out = bytearray()
    step = 1.0 / (size * SUPERSAMPLE)
    for py in range(size):
        for px in range(size):
            r = g = b = hits = 0
            for sy in range(SUPERSAMPLE):
                y = (py * SUPERSAMPLE + sy + 0.5) * step
                for sx in range(SUPERSAMPLE):
                    x = (px * SUPERSAMPLE + sx + 0.5) * step
                    for poly, colour in FACETS:
                        if _inside(poly, x, y):
                            r += colour[0]
                            g += colour[1]
                            b += colour[2]
                            hits += 1
                            break
            if hits:
                out += bytes((r // hits, g // hits, b // hits, round(255 * hits / SUPERSAMPLE**2)))
            else:
                out += b"\x00\x00\x00\x00"
    return bytes(out)


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(size: int, rgba: bytes) -> bytes:
    stride = size * 4
    raw = b"".join(b"\x00" + rgba[y * stride : (y + 1) * stride] for y in range(size))
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
        + _chunk(b"IDAT", zlib.compress(raw, 9))
        + _chunk(b"IEND", b"")
    )


def ico(images: list[tuple[int, bytes]]) -> bytes:
    """ICO container with PNG-compressed entries (supported since Windows Vista)."""
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = b""
    blobs = b""
    for size, data in images:
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        blobs += data
    return header + entries + blobs


def icns(pngs: dict[int, bytes]) -> bytes:
    """Apple ICNS container: big-endian ``type + length`` records holding PNG data."""
    body = b"".join(
        kind + struct.pack(">I", 8 + len(pngs[size])) + pngs[size] for kind, size in ICNS_TYPES
    )
    return b"icns" + struct.pack(">I", 8 + len(body)) + body


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    images = []
    for size in SIZES:
        images.append((size, png(size, render(size))))
        print(f"rendered {size}x{size}")
    (OUT_DIR / "diamante.ico").write_bytes(ico(images))
    (OUT_DIR / "diamante.png").write_bytes(dict(images)[256])
    pngs = dict(images)
    for size in sorted({s for _, s in ICNS_TYPES} - set(pngs)):
        pngs[size] = png(size, render(size))
        print(f"rendered {size}x{size}")
    (OUT_DIR / "diamante.icns").write_bytes(icns(pngs))
    print(f"written to {OUT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
