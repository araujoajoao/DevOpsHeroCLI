#!/usr/bin/env python3
"""Render every DevOpsHero app icon from one master artwork.

Master: assets/icon-artwork.png, a 1024x1024 full-bleed square: the universal
DevOpsHero logo (graduation cap + laptop + infinity, the one in the GitHub README)
on the slate-navy plate. Each platform then gets the same picture in its own format:

  Desktop  assets/app-icon.png      macOS squircle 824/1024 with shadow, transparent outside
           assets/icon.svg          the same, wrapped in SVG (Linux .desktop / .deb)
           (.icns / .ico are built from app-icon.png by scripts/build_icons.sh)
  iOS      devopshero-ios-swiftui/.../AppIcon-1024.png   full-bleed, opaque (iOS applies its mask)
  Expo     devopshero-mobile/assets/icon.png            full-bleed, opaque
           android-icon-foreground.png / -background.png / -monochrome.png  (adaptive icon)
           splash-icon.png, icon-circle.png (in-app emblem), favicon.png
"""
from __future__ import annotations

import base64
import io
import math
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
MASTER = ROOT / "assets" / "icon-artwork.png"
MOBILE = ROOT / "devopshero-mobile" / "assets"
IOS_ICON = ROOT / "devopshero-ios-swiftui" / "Sources" / "Resources" / "Assets.xcassets" / "AppIcon.appiconset" / "AppIcon-1024.png"

CANVAS = 1024
TILE = 824            # Apple macOS icon grid: 824pt tile centred on a 1024 canvas
OFFSET = (CANVAS - TILE) // 2
SS = 4                # supersampling for smooth edges
PLATE_TOP, PLATE_BOTTOM = (23, 32, 61), (13, 27, 56)   # plate gradient of the master
ANDROID_LOGO = 0.52   # logo size inside the 108dp adaptive layer (safe zone is 66dp)


def squircle_mask(size: int, tile: float, inset: float = 0, n: float = 5.0, steps: int = 720) -> Image.Image:
    """Superellipse |x|^n + |y|^n = 1 (continuous corner curvature), centred."""
    big = size * SS
    r = (tile - 2 * inset) * SS / 2
    c0 = big / 2
    pts = []
    for i in range(steps):
        t = 2 * math.pi * i / steps
        ct, st = math.cos(t), math.sin(t)
        pts.append((c0 + math.copysign(abs(ct) ** (2 / n), ct) * r, c0 + math.copysign(abs(st) ** (2 / n), st) * r))
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).polygon(pts, fill=255)
    return m.resize((size, size), Image.LANCZOS)


def plate(size: int) -> Image.Image:
    bg = Image.new("RGB", (size, size))
    d = ImageDraw.Draw(bg)
    for y in range(size):
        t = y / (size - 1)
        d.line([(0, y), (size, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(PLATE_TOP, PLATE_BOTTOM)))
    return bg


def logo_alpha(art: Image.Image) -> Image.Image:
    """Alpha of the logo alone: everything not reachable as plate from the border."""
    diff = ImageChops.difference(art, plate(art.width)).convert("L")
    keep = diff.point(lambda v: 255 if v > 18 else 0)          # 255 = differs from plate
    ImageDraw.floodfill(keep, (0, 0), 128, thresh=0)           # plate connected to the border
    alpha = keep.point(lambda v: 0 if v == 128 else 255)
    return alpha.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(1.2))


def desktop(art: Image.Image) -> Image.Image:
    canvas = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    mask = squircle_mask(CANVAS, TILE)
    shadow = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    shadow.putalpha(mask.point(lambda a: int(a * 0.45)))
    shadow = shadow.transform(shadow.size, Image.AFFINE, (1, 0, 0, 0, 1, -12)).filter(ImageFilter.GaussianBlur(18))
    canvas.alpha_composite(shadow)
    full = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    full.paste(art.resize((TILE, TILE), Image.LANCZOS), (OFFSET, OFFSET))
    tile = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    tile.paste(full, (0, 0), mask)
    rim_alpha = mask.copy()
    rim_alpha.paste(0, (0, 0), squircle_mask(CANVAS, TILE, inset=3))
    rim = Image.new("RGBA", (CANVAS, CANVAS), (255, 255, 255, 0))
    rim.putalpha(rim_alpha.point(lambda a: int(a * 0.10)))
    tile.alpha_composite(rim)
    canvas.alpha_composite(tile)
    return canvas


def android_layers(art: Image.Image, alpha: Image.Image, size: int = 512):
    bbox = alpha.getbbox()
    logo = art.convert("RGBA")
    logo.putalpha(alpha)
    logo = logo.crop(bbox)
    scale = ANDROID_LOGO * size / max(logo.size)
    logo = logo.resize((round(logo.width * scale), round(logo.height * scale)), Image.LANCZOS)
    pos = ((size - logo.width) // 2, (size - logo.height) // 2)
    fg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    fg.alpha_composite(logo, pos)
    # Monochrome (themed icons): the logo's bright strokes as a white silhouette.
    lum = logo.convert("L").point(lambda v: 255 if v > 95 else 0)
    strokes = ImageChops.multiply(lum, logo.getchannel("A")).filter(ImageFilter.GaussianBlur(0.8))
    mono = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    mono_alpha = Image.new("L", (size, size), 0)
    mono_alpha.paste(strokes, pos)
    mono.putalpha(mono_alpha)
    return fg, plate(size), mono


def main() -> int:
    if not MASTER.exists():
        print(f"missing {MASTER}", file=sys.stderr)
        return 1
    art = Image.open(MASTER).convert("RGB").resize((CANVAS, CANVAS), Image.LANCZOS)
    written = []

    def save(img: Image.Image, path: Path) -> None:
        img.save(path, optimize=True)
        written.append(str(path.relative_to(ROOT)))

    # Desktop
    desk = desktop(art)
    save(desk, ROOT / "assets" / "app-icon.png")
    buf = io.BytesIO()
    desk.resize((512, 512), Image.LANCZOS).save(buf, format="PNG", optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode()
    svg = ROOT / "assets" / "icon.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        'viewBox="0 0 1024 1024" width="1024" height="1024">\n'
        "  <!-- Generated by scripts/render_app_icon.py. Do not edit by hand. -->\n"
        f'  <image width="1024" height="1024" xlink:href="data:image/png;base64,{b64}"/>\n'
        "</svg>\n"
    )
    written.append(str(svg.relative_to(ROOT)))

    # iOS (SwiftUI) and Expo: full-bleed, opaque; the OS applies the rounded mask.
    save(art, IOS_ICON)
    save(art, MOBILE / "icon.png")

    # Android adaptive icon
    fg, bg, mono = android_layers(art, logo_alpha(art))
    save(fg, MOBILE / "android-icon-foreground.png")
    save(bg, MOBILE / "android-icon-background.png")
    save(mono, MOBILE / "android-icon-monochrome.png")

    # Splash (shown on the dark launch background), in-app emblem and web favicon
    save(desktop(art).crop((OFFSET - 8, OFFSET - 8, CANVAS - OFFSET + 8, CANVAS - OFFSET + 8)).resize((1024, 1024), Image.LANCZOS),
         MOBILE / "splash-icon.png")
    circle = Image.new("L", (CANVAS * SS, CANVAS * SS), 0)
    ImageDraw.Draw(circle).ellipse([0, 0, CANVAS * SS - 1, CANVAS * SS - 1], fill=255)
    emblem = art.convert("RGBA")
    emblem.putalpha(circle.resize((CANVAS, CANVAS), Image.LANCZOS))
    save(emblem, MOBILE / "icon-circle.png")
    save(art.resize((48, 48), Image.LANCZOS), MOBILE / "favicon.png")

    print("wrote:\n  " + "\n  ".join(written))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
