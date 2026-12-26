"""Build every Auralis brand asset from the canonical signal mark.

Run with the backend virtualenv (Pillow + numpy):

    backend\\.venv\\Scripts\\python.exe scripts\\build_brand_assets.py

Outputs
-------
brand/auralis-logo.svg                         canonical vector logo
frontend/public/favicon.svg, favicon.ico       browser favicons
frontend/public/favicon-16x16.png ...          PWA / touch icons
frontend/public/manifest.webmanifest           web app manifest
desktop/build/icon.ico, icon.png               Electron window / exe icon
installer/assets/auralis.ico                   Setup.exe / Uninstall icon
installer/assets/wizard-large-{W}x{H}.bmp      Inno Setup wizard illustrations (24-bit BMP)
installer/assets/wizard-small-{S}x{S}.bmp      Inno Setup corner marks (32-bit BMP, straight alpha)

No Inno Setup artwork is referenced anywhere: every pixel in the installer
comes from this script.
"""

from __future__ import annotations

import io
import json
import math
import os
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]

APP_NAME = "Auralis"
VERSION = "1.0.0"

# ---------------------------------------------------------------------------
# Exact geometry of the Auralis signal mark (64 x 64 grid)
# ---------------------------------------------------------------------------
BAR_CENTERS = (15.5, 24.5, 33.5, 42.5, 51.5)
BAR_TOPS = (26.0, 18.0, 11.0, 20.0, 27.0)
BAR_HEIGHTS = (12.0, 28.0, 42.0, 24.0, 10.0)
BAR_WIDTH = 5.0
TILE_RADIUS = 0.29

INK = (7, 8, 10)
INK_SOFT = (11, 14, 19)
PAPER = (244, 242, 236)
MUTED = (154, 157, 170)
FAINT = (127, 130, 144)
LIME = (232, 255, 106)
LIME_PALE = (212, 224, 160)


# ---------------------------------------------------------------------------
# Fonts: decompress the bundled Instrument fonts to TTF when fontTools is
# available; otherwise fall back to Windows system fonts.
# ---------------------------------------------------------------------------
def _font_dirs() -> list[Path]:
    dirs = [
        Path(os.environ.get("TEMP", "")) / "opencode" / "brandfonts",
        Path(os.environ.get("TEMP", "")) / "opencode" / "pytools",
    ]
    return dirs


def _ensure_fonts() -> dict[str, Path]:
    out_dir = _font_dirs()[0]
    out_dir.mkdir(parents=True, exist_ok=True)
    wanted = {
        "serif": ("InstrumentSerif-Regular.ttf", "@fontsource/instrument-serif/files/instrument-serif-latin-400-normal.woff2"),
        "serif_italic": ("InstrumentSerif-Italic.ttf", "@fontsource/instrument-serif/files/instrument-serif-latin-400-italic.woff2"),
        "sans": ("InstrumentSans-VF.ttf", "@fontsource-variable/instrument-sans/files/instrument-sans-latin-wght-normal.woff2"),
        "mono": ("JetBrainsMono-VF.ttf", "@fontsource-variable/jetbrains-mono/files/jetbrains-mono-latin-wght-normal.woff2"),
    }
    resolved: dict[str, Path] = {}
    tools = _font_dirs()[1]
    if tools.is_dir() and str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    for key, (name, rel) in wanted.items():
        target = out_dir / name
        if not target.exists():
            try:
                from fontTools.ttLib import TTFont  # type: ignore

                src = ROOT / "frontend" / "node_modules" / rel
                font = TTFont(str(src))
                font.flavor = None
                font.save(str(target))
            except Exception:
                target = Path("")
        resolved[key] = target
    return resolved


FONTS = _ensure_fonts()
FONT_CACHE: dict[tuple[str, int, str | None], ImageFont.FreeTypeFont] = {}


def _fallback(kind: str) -> str:
    win = Path(r"C:\Windows\Fonts")
    if kind == "serif" or kind == "serif_italic":
        return str(win / "georgiai.ttf" if kind == "serif_italic" else win / "georgia.ttf")
    if kind == "mono":
        return str(win / "consola.ttf")
    return str(win / "seguisb.ttf")


def font(kind: str, px: int, variation: str | None = None) -> ImageFont.FreeTypeFont:
    key = (kind, px, variation)
    if key in FONT_CACHE:
        return FONT_CACHE[key]
    path = FONTS.get(kind)
    if not path or not str(path) or not Path(path).exists():
        f = ImageFont.truetype(_fallback(kind), px)
    else:
        f = ImageFont.truetype(str(path), px)
        if variation:
            try:
                f.set_variation_by_name(variation)
            except Exception:
                pass
    FONT_CACHE[key] = f
    return f


# ---------------------------------------------------------------------------
# Raster helpers
# ---------------------------------------------------------------------------
def _lerp_stops(t: np.ndarray, stops: list[tuple[float, tuple[int, int, int]]]) -> np.ndarray:
    out = np.zeros(t.shape + (3,), dtype=np.float32)
    for (p0, c0), (p1, c1) in zip(stops[:-1], stops[1:]):
        mask = (t >= p0) & (t <= p1 if p1 == 1.0 else t < p1)
        local = np.clip((t - p0) / max(p1 - p0, 1e-6), 0, 1)
        for ch in range(3):
            out[..., ch] = np.where(mask, c0[ch] + (c1[ch] - c0[ch]) * local, out[..., ch])
    return out


def _add_glow(rgb: np.ndarray, cx: float, cy: float, rx: float, ry: float, color: tuple[int, int, int], strength: float) -> np.ndarray:
    h, w = rgb.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)
    falloff = np.clip(1.0 - d, 0.0, 1.0) ** 2.2 * strength
    out = rgb.astype(np.float32) + falloff[..., None] * np.array(color, dtype=np.float32)
    return np.clip(out, 0, 255)


def _rounded_mask(size: int, radius: float) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    return mask


def render_logo_tile(size: int, ss: int = 2, margin: float = 0.0, opaque_square: bool = False) -> Image.Image:
    """Render the Auralis app tile at ``size`` px as RGBA."""
    work = max(256, size * ss)
    pad = int(round(work * margin))
    tile = work - 2 * pad
    yy, xx = np.mgrid[0:tile, 0:tile].astype(np.float32)
    t = (xx / max(tile - 1, 1) + yy / max(tile - 1, 1)) / 2.0
    rgb = _lerp_stops(t, [(0.0, (24, 28, 38)), (0.45, (13, 16, 22)), (1.0, (5, 6, 8))])
    rgb = _add_glow(rgb, tile * 0.5, tile * 0.54, tile * 0.46, tile * 0.46, (232, 255, 106), 0.11)
    canvas = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

    radius = tile * TILE_RADIUS
    if opaque_square:
        mask = Image.new("L", (tile, tile), 255)
    else:
        mask = _rounded_mask(tile, radius)

    # Inner hairline highlight for depth.
    line = Image.new("RGBA", (tile, tile), (0, 0, 0, 0))
    ldraw = ImageDraw.Draw(line)
    inset = max(1, int(round(tile * 0.012)))
    ldraw.rounded_rectangle(
        [inset, inset, tile - 1 - inset, tile - 1 - inset],
        radius=max(1, radius - inset),
        outline=(255, 255, 255, 26),
        width=max(1, int(round(tile * 0.006))),
    )
    canvas = Image.alpha_composite(canvas, Image.composite(line, Image.new("RGBA", (tile, tile), (0, 0, 0, 0)), mask))

    # Signal bars with a soft top-to-bottom lime gradient.
    unit = tile / 64.0
    bar_layer = Image.new("RGBA", (tile, tile), (0, 0, 0, 0))
    grad_t = yy / max(tile - 1, 1)
    bar_rgb = _lerp_stops(grad_t, [(0.0, (246, 255, 190)), (0.5, (232, 255, 106)), (1.0, (214, 240, 74))])
    bar_img = Image.fromarray(np.clip(bar_rgb, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    bar_mask = Image.new("L", (tile, tile), 0)
    mdraw = ImageDraw.Draw(bar_mask)
    for cx, top, height in zip(BAR_CENTERS, BAR_TOPS, BAR_HEIGHTS):
        x0 = (cx - BAR_WIDTH / 2) * unit
        x1 = (cx + BAR_WIDTH / 2) * unit
        y0 = top * unit
        y1 = (top + height) * unit
        mdraw.rounded_rectangle([x0, y0, x1, y1], radius=(BAR_WIDTH / 2) * unit, fill=255)
    bar_layer = Image.composite(bar_img, bar_layer, bar_mask)
    canvas = Image.alpha_composite(canvas, bar_layer)
    canvas.putalpha(mask)

    if pad:
        full = Image.new("RGBA", (work, work), (0, 0, 0, 0))
        full.alpha_composite(canvas, (pad, pad))
        canvas = full
    return canvas.resize((size, size), Image.LANCZOS)


def tracked_text(draw: ImageDraw.ImageDraw, center: tuple[float, float], text: str, fnt: ImageFont.FreeTypeFont, fill, tracking: float = 0.0) -> None:
    widths = [draw.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + tracking * max(len(text) - 1, 0)
    x = center[0] - total / 2
    for ch, w in zip(text, widths):
        draw.text((x, center[1]), ch, font=fnt, fill=fill, anchor="lm")
        x += w + tracking


# ---------------------------------------------------------------------------
# ICO + BMP writers
# ---------------------------------------------------------------------------
def write_ico(path: Path, images: dict[int, Image.Image]) -> None:
    blobs: list[tuple[int, bytes]] = []
    for size in sorted(images):
        buf = io.BytesIO()
        images[size].save(buf, format="PNG", optimize=True)
        blobs.append((size, buf.getvalue()))
    header = struct.pack("<HHH", 0, 1, len(blobs))
    offset = 6 + 16 * len(blobs)
    entries = b""
    payload = b""
    for size, blob in blobs:
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), offset)
        payload += blob
        offset += len(blob)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + entries + payload)


def write_bmp_24(path: Path, image: Image.Image) -> None:
    rgb = image.convert("RGB")
    w, h = rgb.size
    px = np.asarray(rgb)[::-1]  # bottom-up
    row = w * 3
    pad = (-row) % 4
    data = bytearray()
    for y in range(h):
        data += px[y].astype(np.uint8).tobytes()
        if pad:
            data += b"\x00" * pad
    file_header = struct.pack("<2sIHHI", b"BM", 14 + 40 + len(data), 0, 0, 54)
    info = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, len(data), 2835, 2835, 0, 0)
    path.write_bytes(file_header + info + bytes(data))


def write_bmp_32(path: Path, image: Image.Image) -> None:
    rgba = image.convert("RGBA")
    w, h = rgba.size
    arr = np.asarray(rgba)[::-1]  # bottom-up RGBA
    bgra = arr[:, :, [2, 1, 0, 3]].astype(np.uint8).tobytes()
    file_header = struct.pack("<2sIHHI", b"BM", 14 + 40 + len(bgra), 0, 0, 54)
    info = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 32, 0, len(bgra), 2835, 2835, 0, 0)
    path.write_bytes(file_header + info + bgra)


# ---------------------------------------------------------------------------
# Wizard artwork
# ---------------------------------------------------------------------------
LARGE_SIZES = [(202, 386), (269, 515), (336, 643), (403, 772), (430, 824), (498, 953), (534, 1022)]
SMALL_SIZES = [58, 77, 97, 116, 124, 143, 159]


def render_wizard_large_master() -> Image.Image:
    """Hero illustration at 2x the largest wizard area (1068 x 2044)."""
    DW, DH = 534, 1022  # design units (largest DPI bucket)
    S = 2
    W, H = DW * S, DH * S
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    ty = yy / (H - 1)
    bg = _lerp_stops(ty, [(0.0, (6, 7, 10)), (0.42, (11, 14, 20)), (1.0, (6, 7, 9))])
    bg = _add_glow(bg, W * 0.5, H * 0.215, W * 0.72, H * 0.30, (232, 255, 106), 0.125)
    bg = _add_glow(bg, W * 0.5, H * 0.70, W * 0.85, H * 0.20, (255, 138, 91), 0.035)
    img = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    draw = ImageDraw.Draw(img, "RGBA")

    # Oversized ghost bars behind everything: the mark as architecture.
    ghost = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(ghost)
    for i, (top, height) in enumerate(((22, 32), (15, 44), (8, 56), (17, 40), (24, 26))):
        cx = (BAR_CENTERS[i] + 3.5) * S * 2.2 * DW / 64.0 / 2.2  # spread across the panel
        cx = DW * S * (0.5 + (i - 2) * 0.178)
        y0 = (112 + top * 1.4) * S
        y1 = (112 + (top + height) * 1.4) * S
        gdraw.rounded_rectangle([cx - 17 * S, y0, cx + 17 * S, y1], radius=17 * S, fill=(255, 255, 255, 9))
    img = Image.alpha_composite(img, ghost)
    draw = ImageDraw.Draw(img, "RGBA")

    # Foreground soft aura + logo tile.
    halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    hdraw = ImageDraw.Draw(halo)
    cx = W * 0.5
    cy = 222 * S
    hdraw.ellipse([cx - 118 * S, cy - 118 * S, cx + 118 * S, cy + 118 * S], fill=(232, 255, 106, 26))
    halo = halo.filter(ImageFilter.GaussianBlur(34 * S))
    img = Image.alpha_composite(img, halo)
    draw = ImageDraw.Draw(img, "RGBA")

    logo_size = 150 * S
    logo = render_logo_tile(logo_size, ss=1)
    img.alpha_composite(logo, (int(cx - logo_size / 2), int(cy - logo_size / 2)))
    draw = ImageDraw.Draw(img, "RGBA")

    # Wordmark.
    serif = font("serif", 88 * S)
    tracked_text(draw, (cx, 392 * S), "AURALIS", serif, (*PAPER, 255), tracking=11 * S)

    # Kicker.
    kicker = font("sans", 15 * S, "SemiBold")
    tracked_text(draw, (cx, 452 * S), "AI VOICE STUDIO", kicker, (*LIME, 235), tracking=5.6 * S)

    # Rule.
    draw.rounded_rectangle([cx - 28 * S, 482 * S, cx + 28 * S, 484.6 * S], radius=1.3 * S, fill=(232, 255, 106, 150))

    # Tagline.
    italic = font("serif_italic", 31 * S)
    tagline = "Your words, beautifully voiced."
    draw.text((cx, 540 * S), tagline, font=italic, fill=(224, 221, 211, 242), anchor="mm")

    # Voice waveform illustration (deterministic, symmetric envelope with life).
    bars = 43
    x0 = (DW - 308) / 2
    pitch = 308 / bars
    wave_y = 704
    rng = np.random.default_rng(7)
    jitter = rng.uniform(0.72, 1.0, bars)
    for i in range(bars):
        k = (i - (bars - 1) / 2) / ((bars - 1) / 2)  # -1..1
        envelope = math.exp(-(k * 2.05) ** 2) * 0.88 + 0.12
        ripple = 0.72 + 0.28 * abs(math.sin(i * 0.61 + 0.4)) * abs(math.cos(i * 0.23))
        h = 12 + 132 * envelope * ripple * jitter[i]
        bx = (x0 + pitch * (i + 0.5)) * S
        bw = 3.6 * S
        edge = min(1.0, abs(k) + 0.18)
        alpha = int(238 - 190 * edge ** 1.35)
        col = (232, 255, 106, alpha) if i % 2 == 0 else (212, 232, 96, alpha)
        y_a = (wave_y - h / 2) * S
        y_b = (wave_y + h / 2) * S
        draw.rounded_rectangle([bx - bw / 2, y_a, bx + bw / 2, y_b], radius=bw / 2, fill=col)

    # Version pill.
    mono = font("sans", 12 * S, "SemiBold")
    pill_text = f"VERSION {VERSION}"
    tracked_text(draw, (cx, 902 * S), pill_text, mono, (210, 213, 222, 235), tracking=3.2 * S)
    pill_w = 156 * S
    draw.rounded_rectangle(
        [cx - pill_w / 2, 880 * S, cx + pill_w / 2, 924 * S],
        radius=22 * S,
        outline=(255, 255, 255, 44),
        width=max(1, int(1.2 * S)),
    )

    # Footer.
    foot = font("sans", 11 * S, "Medium")
    tracked_text(draw, (cx, 956 * S), "TEXT TO SPEECH  ·  MASTERING  ·  LIBRARY", foot, (*FAINT, 235), tracking=1.6 * S)
    return img


def build_wizard_assets(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    master = render_wizard_large_master()
    for w, h in LARGE_SIZES:
        resized = master.resize((w, h), Image.LANCZOS).convert("RGB")
        write_bmp_24(out_dir / f"wizard-large-{w}x{h}.bmp", resized)
    for s in SMALL_SIZES:
        # Render the tile at 4x then downsample for crisp corners and bars.
        tile = render_logo_tile(s, ss=4, margin=0.02)
        write_bmp_32(out_dir / f"wizard-small-{s}x{s}.bmp", tile)
    # Preview PNG for review (not referenced by the installer).
    master.resize((534, 1022), Image.LANCZOS).save(out_dir / "_preview-wizard-large.png")
    render_logo_tile(159, ss=4, margin=0.02).save(out_dir / "_preview-wizard-small.png")


# ---------------------------------------------------------------------------
# Canonical SVG logo
# ---------------------------------------------------------------------------
def build_logo_svg() -> str:
    bars = "\n".join(
        f'    <rect x="{cx - 2.5:g}" y="{top:g}" width="5" height="{height:g}" rx="2.5" fill="url(#bar)"/>'
        for cx, top, height in zip(BAR_CENTERS, BAR_TOPS, BAR_HEIGHTS)
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="512" height="512" role="img" aria-label="Auralis">
  <title>Auralis — AI Voice Studio</title>
  <defs>
    <linearGradient id="tile" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#181C26"/>
      <stop offset="0.45" stop-color="#0D1016"/>
      <stop offset="1" stop-color="#050608"/>
    </linearGradient>
    <linearGradient id="bar" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#F6FFBE"/>
      <stop offset="0.5" stop-color="#E8FF6A"/>
      <stop offset="1" stop-color="#D6F04A"/>
    </linearGradient>
    <radialGradient id="glow" cx="0.5" cy="0.54" r="0.46">
      <stop offset="0" stop-color="#E8FF6A" stop-opacity="0.16"/>
      <stop offset="1" stop-color="#E8FF6A" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect width="64" height="64" rx="18.56" fill="url(#tile)"/>
  <rect width="64" height="64" rx="18.56" fill="url(#glow)"/>
  <rect x="0.8" y="0.8" width="62.4" height="62.4" rx="17.8" fill="none" stroke="#FFFFFF" stroke-opacity="0.1" stroke-width="0.8"/>
  <g>
{bars}
  </g>
</svg>
"""


# ---------------------------------------------------------------------------
# Main build
# ---------------------------------------------------------------------------
def main() -> None:
    brand_dir = ROOT / "brand"
    brand_dir.mkdir(exist_ok=True)
    (brand_dir / "auralis-logo.svg").write_text(build_logo_svg(), encoding="utf-8", newline="\n")

    # Favicon SVG mirrors the canonical vector logo.
    public_dir = ROOT / "frontend" / "public"
    public_dir.mkdir(parents=True, exist_ok=True)
    (public_dir / "favicon.svg").write_text(build_logo_svg(), encoding="utf-8", newline="\n")

    # App icons (tile with transparent corners).
    ico_sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    ico_images = {s: render_logo_tile(s, ss=4 if s <= 64 else 2) for s in ico_sizes}
    write_ico(public_dir / "favicon.ico", {k: ico_images[k] for k in (16, 20, 24, 32, 40, 48, 64)})
    write_ico(ROOT / "desktop" / "build" / "icon.ico", ico_images)
    (ROOT / "installer" / "assets").mkdir(parents=True, exist_ok=True)
    write_ico(ROOT / "installer" / "assets" / "auralis.ico", ico_images)
    render_logo_tile(512, ss=2).save(ROOT / "desktop" / "build" / "icon.png")
    render_logo_tile(1024, ss=2).save(brand_dir / "auralis-icon-1024.png")

    # PWA / touch icons.
    render_logo_tile(16, ss=4).save(public_dir / "favicon-16x16.png")
    render_logo_tile(32, ss=4).save(public_dir / "favicon-32x32.png")
    # Apple touch icons are opaque squares (iOS masks the corners itself).
    touch = Image.new("RGB", (180, 180), INK)
    touch.paste(render_logo_tile(164, ss=2, opaque_square=True).convert("RGB"), (8, 8))
    touch.save(public_dir / "apple-touch-icon.png")
    render_logo_tile(192, ss=2).save(public_dir / "icon-192.png")
    render_logo_tile(512, ss=2).save(public_dir / "icon-512.png")
    maskable = Image.new("RGB", (512, 512), (9, 11, 15))
    # Soft glow + centered tile inside the 80% safe zone.
    glow = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([106, 106, 406, 406], fill=(232, 255, 106, 34))
    glow = glow.filter(ImageFilter.GaussianBlur(46))
    maskable = Image.alpha_composite(maskable.convert("RGBA"), glow)
    inner = render_logo_tile(330, ss=2)
    maskable.alpha_composite(inner, (91, 91))
    maskable.convert("RGB").save(public_dir / "icon-maskable-512.png")

    manifest = {
        "name": "Auralis — AI Voice Studio",
        "short_name": "Auralis",
        "description": "Studio-mastered text-to-speech with 14 directed voice templates, 300+ neural voices and broadcast-ready mastering.",
        "version": VERSION,
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#07080a",
        "theme_color": "#07080a",
        "icons": [
            {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }
    (public_dir / "manifest.webmanifest").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")

    # Installer illustrations (all BMP, all custom).
    build_wizard_assets(ROOT / "installer" / "assets")

    print("Brand assets built:")
    for folder in (brand_dir, public_dir, ROOT / "desktop" / "build", ROOT / "installer" / "assets"):
        print(f"  {folder.relative_to(ROOT)}/")
        for p in sorted(folder.iterdir()):
            if p.is_file() and (p.name.startswith(("wizard-", "favicon", "icon", "apple", "auralis", "manifest", "_preview"))):
                print(f"    {p.name:34s} {p.stat().st_size:>9,d} bytes")


if __name__ == "__main__":
    main()
