#!/usr/bin/env python3
"""
LWIR Output HEX / RAW Image Viewer & Multi-Panel Comparison Exporter (Zero External Dependencies)

Converts 16-bit LWIR simulation .hex (ASCII, 4 hex chars/line) or .raw (16-bit LE)
files into 8-bit Grayscale or 24-bit Ironbow pseudo-color PNG images using only
the Python standard library (struct + zlib).

Supports single-image export as well as 2-panel or N-panel side-by-side Raw vs.
Processed visual comparisons with crisp per-panel header banners (title + DN range).

Examples:
  # Single RTL output HEX to Ironbow PNG:
  python3 scripts/view_hex_image.py sim_out/top_boson_bpr.hex --colormap ironbow

  # 2-panel Raw vs. Compiled-Core BPR comparison:
  python3 scripts/view_hex_image.py vectors/boson_640x512_16b/sensor_raw.hex \
      --compare sim_out/top_boson_bpr.hex \
      --labels "Sensor RAW (16-bit)" "Compiled-Core NUC+BPR" \
      --colormap ironbow --out sim_out/boson_raw_vs_bpr_ironbow.png

  # 3-panel Full-Chip Pipeline comparison (RAW -> BPR -> Display Out):
  python3 scripts/view_hex_image.py vectors/boson_640x512_16b/sensor_raw.hex \
      --compare sim_out/top_boson_bpr.hex sim_out/top_boson_disp.hex \
      --labels "1. Sensor RAW" "2. Compiled-Core BPR" "3. Full-Chip Display Out" \
      --colormap ironbow --out sim_out/boson_raw_bpr_disp_ironbow.png
"""

from __future__ import annotations

import argparse
import platform
import shutil
import struct
import subprocess
import zlib
from pathlib import Path
from typing import Dict, List, Tuple

# Compact 5x7 uppercase/ASCII bitmap font for zero-dependency panel captions
FONT_5X7: Dict[str, Tuple[str, ...]] = {
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
    "!": ("00100", "00100", "00100", "00100", "00100", "00000", "00100"),
    "%": ("11001", "11010", "00100", "00100", "01011", "10011", "00000"),
    "(": ("00010", "00100", "01000", "01000", "01000", "00100", "00010"),
    ")": ("01000", "00100", "00010", "00010", "00010", "00100", "01000"),
    "+": ("00000", "00100", "00100", "11111", "00100", "00100", "00000"),
    ",": ("00000", "00000", "00000", "00000", "00110", "00100", "01000"),
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    "/": ("00001", "00010", "00100", "00100", "01000", "10000", "00000"),
    ":": ("00000", "01100", "01100", "00000", "01100", "01100", "00000"),
    "[": ("01110", "01000", "01000", "01000", "01000", "01000", "01110"),
    "]": ("01110", "00010", "00010", "00010", "00010", "00010", "01110"),
    "_": ("00000", "00000", "00000", "00000", "00000", "00000", "11111"),
    ">": ("10000", "01000", "00100", "00010", "00100", "01000", "10000"),
    "=": ("00000", "00000", "11111", "00000", "11111", "00000", "00000"),
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11100", "10010", "10001", "10001", "10001", "10010", "11100"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01110"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "J": ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
}


def load_pixels(path: Path) -> List[int]:
    if path.suffix.lower() == ".raw":
        data = path.read_bytes()
        count = len(data) // 2
        return list(struct.unpack(f"<{count}H", data[: count * 2]))
    lines = path.read_text(encoding="ascii").splitlines()
    return [int(line.strip(), 16) for line in lines if line.strip()]


def infer_geometry(n_pixels: int, width: int | None, height: int | None) -> Tuple[int, int]:
    if width and height:
        return width, height
    if n_pixels == 640 * 512:
        return 640, 512
    if n_pixels == 640 * 480:
        return 640, 480
    raise ValueError(
        f"Cannot auto-detect geometry for {n_pixels} pixels; please pass --width and --height."
    )


def stretch_to_u8(pixels: List[int], p_low: float = 1.0, p_high: float = 99.0) -> Tuple[List[int], int, int]:
    """Auto-level 16-bit DN values to 0..255 using percentile stretch."""
    s = sorted(pixels)
    n = len(s)
    lo = s[max(0, min(n - 1, int(n * p_low / 100.0)))]
    hi = s[max(0, min(n - 1, int(n * p_high / 100.0)))]
    if hi <= lo:
        hi = lo + 1
    span = hi - lo
    out = [0] * n
    for i, v in enumerate(pixels):
        if v <= lo:
            out[i] = 0
        elif v >= hi:
            out[i] = 255
        else:
            out[i] = ((v - lo) * 255) // span
    return out, lo, hi


def ironbow_rgb(y: int) -> Tuple[int, int, int]:
    """Piecewise-linear Ironbow thermal palette matching lwir_osd_disp.v."""
    if y < 32:
        r = 0
    elif y < 160:
        r = (y - 32) * 2
    else:
        r = 255

    g = 0 if y < 128 else min(255, (y - 128) * 2)

    if y < 96:
        b = min(255, y * 2)
    elif y < 192:
        b = min(255, (192 - y) * 2)
    else:
        b = min(255, (y - 192) * 4)

    return r, g, b


def build_rgb_buffer(u8_px: List[int], colormap: str) -> bytes:
    if colormap == "gray":
        buf = bytearray(len(u8_px) * 3)
        for i, y in enumerate(u8_px):
            o = i * 3
            buf[o] = y
            buf[o + 1] = y
            buf[o + 2] = y
        return bytes(buf)

    lut = [ironbow_rgb(v) for v in range(256)]
    buf = bytearray(len(u8_px) * 3)
    for i, y in enumerate(u8_px):
        r, g, b = lut[y]
        o = i * 3
        buf[o] = r
        buf[o + 1] = g
        buf[o + 2] = b
    return bytes(buf)


def draw_text(
    canvas: bytearray,
    canvas_w: int,
    canvas_h: int,
    x0: int,
    y0: int,
    text: str,
    color: Tuple[int, int, int],
    scale: int = 2,
) -> None:
    """Render crisp ASCII text onto an RGB bytearray using FONT_5X7."""
    r, g, b = color
    cx = x0
    for ch in text.upper():
        glyph = FONT_5X7.get(ch, FONT_5X7[" "])
        for row_idx, row_bits in enumerate(glyph):
            for col_idx, bit in enumerate(row_bits):
                if bit != "1":
                    continue
                for dy in range(scale):
                    py = y0 + row_idx * scale + dy
                    if py < 0 or py >= canvas_h:
                        continue
                    row_off = py * canvas_w * 3
                    for dx in range(scale):
                        px = cx + col_idx * scale + dx
                        if 0 <= px < canvas_w:
                            o = row_off + px * 3
                            canvas[o] = r
                            canvas[o + 1] = g
                            canvas[o + 2] = b
        cx += 6 * scale


def render_panels(
    panels: List[Tuple[bytes, str, str]],
    panel_w: int,
    panel_h: int,
    show_header: bool = True,
) -> Tuple[int, int, bytes]:
    """Compose 1..N panels horizontally with optional header captions (title + stats)."""
    n_panels = len(panels)
    gap = 10 if n_panels > 1 else 0
    header_h = 48 if show_header else 0
    out_w = panel_w * n_panels + gap * (n_panels - 1)
    out_h = header_h + panel_h

    # Dark slate background (#181C24)
    bg = bytes([24, 28, 36])
    canvas = bytearray(bg * (out_w * out_h))

    if show_header:
        # Subtle 1px divider line below header
        div_y = header_h - 1
        div_off = div_y * out_w * 3
        canvas[div_off : div_off + out_w * 3] = bytes([68, 76, 92] * out_w)

    row_b = panel_w * 3
    for idx, (rgb_buf, title, subtitle) in enumerate(panels):
        x_start = idx * (panel_w + gap)
        if show_header:
            draw_text(canvas, out_w, out_h, x_start + 12, 8, title, (240, 246, 255), scale=2)
            draw_text(canvas, out_w, out_h, x_start + 12, 28, subtitle, (165, 185, 210), scale=1)
        for y in range(panel_h):
            dst = ((header_h + y) * out_w + x_start) * 3
            src = y * row_b
            canvas[dst : dst + row_b] = rgb_buf[src : src + row_b]

    return out_w, out_h, bytes(canvas)


def write_png_rgb(path: Path, width: int, height: int, rgb_bytes: bytes) -> None:
    """Write a standard 24-bit RGB PNG file using only zlib + struct."""
    def png_chunk(chunk_type: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)

    raw_rows = bytearray()
    stride = width * 3
    for y in range(height):
        raw_rows.append(0)  # Filter type 0 (None)
        raw_rows.extend(rgb_bytes[y * stride : (y + 1) * stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)  # 8-bit RGB
    idat = zlib.compress(bytes(raw_rows), level=6)

    png = (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", ihdr)
        + png_chunk(b"IDAT", idat)
        + png_chunk(b"IEND", b"")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def open_image(path: Path) -> None:
    sys_name = platform.system()
    if sys_name == "Darwin":
        subprocess.run(["open", str(path)], check=False)
    elif sys_name == "Linux" and shutil.which("xdg-open"):
        subprocess.run(["xdg-open", str(path)], check=False)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Display/export LWIR 16-bit HEX/RAW outputs & side-by-side comparisons as PNG."
    )
    parser.add_argument("input", type=Path, help="Primary input .hex or .raw image file (e.g., sensor_raw.hex)")
    parser.add_argument(
        "--compare",
        type=Path,
        nargs="+",
        default=None,
        help="One or more additional .hex/.raw files for side-by-side multi-panel comparison",
    )
    parser.add_argument(
        "--labels",
        nargs="+",
        default=None,
        help="Optional per-panel caption titles matching [input, *compare]",
    )
    parser.add_argument("--no-header", action="store_true", help="Disable top caption banner on PNG")
    parser.add_argument("--width", type=int, default=None, help="Image width (auto-detected for 640x512 / 640x480)")
    parser.add_argument("--height", type=int, default=None, help="Image height")
    parser.add_argument("--colormap", choices=("gray", "ironbow"), default="gray", help="Color palette (default: gray)")
    parser.add_argument("--p-low", type=float, default=1.0, help="Lower percentile for contrast stretch (default: 1.0)")
    parser.add_argument("--p-high", type=float, default=99.0, help="Upper percentile for contrast stretch (default: 99.0)")
    parser.add_argument("--out", type=Path, default=None, help="Output PNG path")
    parser.add_argument("--open", action="store_true", help="Open PNG automatically in OS image viewer")
    args = parser.parse_args()

    inputs: List[Path] = [args.input] + (list(args.compare) if args.compare else [])
    labels = list(args.labels) if args.labels else [p.stem for p in inputs]
    if len(labels) < len(inputs):
        labels.extend(p.stem for p in inputs[len(labels) :])

    panels: List[Tuple[bytes, str, str]] = []
    panel_w: int | None = None
    panel_h: int | None = None
    stats_lines: List[str] = []

    for idx, (path, label) in enumerate(zip(inputs, labels)):
        px = load_pixels(path)
        w, h = infer_geometry(len(px), args.width, args.height)
        if panel_w is None:
            panel_w, panel_h = w, h
        elif (w, h) != (panel_w, panel_h):
            raise ValueError(f"Resolution mismatch: {panel_w}x{panel_h} vs {w}x{h} ({path})")
        u8, lo, hi = stretch_to_u8(px, args.p_low, args.p_high)
        rgb = build_rgb_buffer(u8, args.colormap)
        subtitle = f"STRETCH DN [{lo}..{hi}]  MIN={min(px)}  MAX={max(px)}"
        panels.append((rgb, label, subtitle))
        stats_lines.append(f"         Panel {idx + 1} ({label} <- {path.name}): stretch DN [{lo}..{hi}]")

    assert panel_w is not None and panel_h is not None
    out_w, out_h, combined = render_panels(panels, panel_w, panel_h, show_header=not args.no_header)

    if args.out is not None:
        out_path = args.out
    elif len(inputs) == 1:
        out_path = args.input.with_name(f"{args.input.stem}_{args.colormap}.png")
    else:
        suffix = "_vs_".join(p.stem for p in inputs[:3])
        out_path = args.input.with_name(f"{suffix}_{args.colormap}.png")

    write_png_rgb(out_path, out_w, out_h, combined)
    print(f"[Viewer] Saved {len(panels)}-panel PNG ({out_w}x{out_h}, {args.colormap}) -> {out_path}")
    for line in stats_lines:
        print(line)

    if args.open:
        open_image(out_path)


if __name__ == "__main__":
    main()
