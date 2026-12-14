"""Generate crisp Campus Notebook PWA PNG icons (highlighter-yellow square + ink pen-stroke 'S')."""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

HIGHLIGHTER = (255, 210, 63, 255)  # #FFD23F
INK = (30, 42, 68, 255)  # #1E2A44


def _cubic(p0: tuple[float, float], p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float], t: float) -> tuple[float, float]:
    u = 1.0 - t
    x = u**3 * p0[0] + 3 * u**2 * t * p1[0] + 3 * u * t**2 * p2[0] + t**3 * p3[0]
    y = u**3 * p0[1] + 3 * u**2 * t * p1[1] + 3 * u * t**2 * p2[1] + t**3 * p3[1]
    return x, y


def _dist_seg(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    len_sq = dx * dx + dy * dy
    if len_sq == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / len_sq))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _encode_png(width: int, height: int, rgba: bytearray) -> bytes:
    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)
        start = y * stride
        raw.extend(rgba[start : start + stride])

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")


def render_icon(size: int, *, maskable: bool = False) -> bytes:
    """Render a `size x size` RGBA PNG icon with highlighter yellow background and ink pen-stroke S."""
    scale = 0.62 if maskable else 0.78
    # Upper and lower cubic curves forming a natural pen-stroke 'S' in normalized [0..1] coords
    upper = ((0.68, 0.28), (0.58, 0.16), (0.30, 0.18), (0.31, 0.34))
    middle = ((0.31, 0.34), (0.32, 0.50), (0.69, 0.49), (0.69, 0.67))
    lower = ((0.69, 0.67), (0.69, 0.84), (0.38, 0.85), (0.30, 0.72))

    pts: list[tuple[float, float]] = []
    for curve in (upper, middle, lower):
        for i in range(40):
            nx, ny = _cubic(*curve, i / 39.0)
            sx = (0.5 + (nx - 0.5) * (scale / 0.78)) * size
            sy = (0.5 + (ny - 0.5) * (scale / 0.78)) * size
            pts.append((sx, sy))

    stroke_radius = size * (0.048 if not maskable else 0.040)
    border_width = 0 if maskable else max(2.0, size * 0.035)
    rgba = bytearray(size * size * 4)

    for y in range(size):
        for x in range(size):
            px = x + 0.5
            py = y + 0.5
            on_border = (
                border_width > 0
                and (px < border_width or px > size - border_width or py < border_width or py > size - border_width)
            )
            if on_border:
                r, g, b, a = INK
            else:
                min_d = 1e9
                for idx in range(len(pts) - 1):
                    d = _dist_seg(px, py, pts[idx][0], pts[idx][1], pts[idx + 1][0], pts[idx + 1][1])
                    min_d = min(min_d, d)
                # Soft 1px anti-aliased edge between ink and highlighter fill
                cov = max(0.0, min(1.0, (stroke_radius + 0.75 - min_d) / 1.5))
                r = round(HIGHLIGHTER[0] * (1.0 - cov) + INK[0] * cov)
                g = round(HIGHLIGHTER[1] * (1.0 - cov) + INK[1] * cov)
                b = round(HIGHLIGHTER[2] * (1.0 - cov) + INK[2] * cov)
                a = 255
            pos = (y * size + x) * 4
            rgba[pos : pos + 4] = bytes((r, g, b, a))

    return _encode_png(size, size, rgba)


def main() -> None:
    out_dir = Path(__file__).resolve().parent.parent / "web" / "public" / "icons"
    out_dir.mkdir(parents=True, exist_ok=True)
    specs = [
        ("icon-192.png", 192, False),
        ("icon-512.png", 512, False),
        ("icon-maskable-512.png", 512, True),
        ("apple-touch-icon.png", 180, False),
    ]
    for name, sz, maskable in specs:
        (out_dir / name).write_bytes(render_icon(sz, maskable=maskable))
        print(f"Generated {out_dir / name}")

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect x="3" y="3" width="58" height="58" rx="8" fill="#FFD23F" stroke="#1E2A44" stroke-width="4"/>'
        '<path d="M43 19C36 12 20 14 20 23C20 32 44 31 44 42C44 51 26 52 20 45" '
        'fill="none" stroke="#1E2A44" stroke-width="5.5" stroke-linecap="round"/>'
        "</svg>\n"
    )
    (out_dir.parent / "favicon.svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
