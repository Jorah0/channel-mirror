"""Draws every icon (needs Pillow; developer tool, not part of the app):  python brand/make_icons.py

icon.ico and icon.png (the program), android/res (the Android app), and brand/ (SVGs, PNGs, web, preview).
The phone web app paints the same mark itself (remote_icon in cmlib/remote.py).

The mark: a 5x5 grid of keys lit as an M. Left half blue (left channel), right half orange (right channel), the white
middle key is the mirror line. Each size is laid out on whole pixels, so 16 px is as sharp as 1024 px.
"""
import io
import struct
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageFont

OUT = Path(__file__).parent
ROOT = OUT.parent
RES = ROOT / "android" / "res"
MARK = ("X...X", "XX.XX", "X.X.X", "X...X", "X...X")
TOP, BOTTOM = (34, 46, 68), (15, 22, 36)  # the tile, top to bottom
LEFT, MID, RIGHT = (76, 194, 255), (255, 255, 255), (255, 148, 71)
UNLIT = (255, 255, 255, 22)
ICO = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
SMALL = {16: (3, 2, 2, (2, 2, 2, 3, 3)), 20: (4, 2, 2, (3, 3, 2, 3, 3)), 24: (4, 3, 4, (4, 3, 4, 4, 3)),
         32: (6, 4, 4, (5, 5, 4, 5, 5))}  # too small for gaps: solid strokes (outer, inner, middle width; row heights)
DENSITY = {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}


def colour(col):
    return LEFT if col < 2 else MID if col == 2 else RIGHT


def grid(size, cover):
    """(key, gap, tile) in whole pixels: the mark covers about `cover` of size and sits exactly in the middle of tile
    (tile = size, or one pixel less when no even fit is near)."""
    best = None
    for key in range(1, size // 5 + 1):
        for gap in range(1, key + 1):
            total = 5 * key + 4 * gap
            tile = size if (size - total) % 2 == 0 else size - 1
            if total + 2 > tile:
                continue
            cost = abs(total / size - cover) * 4 + abs(gap / key - 0.17) + (0.12 if tile != size else 0)
            if best is None or cost < best[0]:
                best = cost, key, gap, tile
    return best[1:]


def keys(size, cover):
    """(tile, [(x, y, width, height, column, lit)])"""
    if size in SMALL:
        outer, inner, mid, rows = SMALL[size]
        cols = (outer, inner, mid, inner, outer)
        left, top = (size - sum(cols)) // 2, (size - sum(rows)) // 2
        cells = []
        for r in range(5):
            for c in range(5):
                tall = rows[r] + (rows[r + 1] // 2 if 0 < c < 4 and r < 4 else 0)  # the diagonals overlap: one stroke
                cells.append((left + sum(cols[:c]), top + sum(rows[:r]), cols[c], tall, c, MARK[r][c] == "X"))
        return size, cells
    key, gap, tile = grid(size, cover)
    at = (tile - 5 * key - 4 * gap) // 2
    return tile, [(at + c * (key + gap), at + r * (key + gap), key, key, c, MARK[r][c] == "X") for r in range(5) for c in range(5)]


def rounded(size, boxes):
    """A mask with the rounded boxes [(x0, y0, x1, y1, radius)] (edges smoothed: drawn at 8x)."""
    n = 8 if size <= 256 else 4
    m = Image.new("L", (size * n, size * n), 0)
    d = ImageDraw.Draw(m)
    for x0, y0, x1, y1, r in boxes:
        d.rounded_rectangle((x0 * n, y0 * n, x1 * n - 1, y1 * n - 1), r * n, fill=255)
    m = m.resize((size, size), Image.BOX)
    if len(boxes) == 1:  # Pillow's corners aren't quite alike: make them so
        part = m.crop(tuple(boxes[0][:4]))
        m.paste(ImageChops.lighter(part, part.transpose(Image.FLIP_LEFT_RIGHT)), tuple(boxes[0][:2]))
    return m


def tile_fill(size):
    strip = Image.new("RGB", (1, size))
    for y in range(size):
        t = y / max(1, size - 1)
        strip.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(TOP, BOTTOM)))
    return strip.resize((size, size)).convert("RGBA")


def draw(size, shape="tile", cover=0.72, mono=False):
    """shape: "tile" = rounded square, "full" = square to the edges (the system cuts it), "mark" = only the keys."""
    img = Image.new("RGBA", (size, size), 0)
    tile, cells = keys(size, cover)
    if shape != "mark":
        mask = (rounded(size, [(0, 0, tile, tile, tile * 0.225)]) if shape == "tile" else Image.new("L", (size, size), 255))
        img.paste(tile_fill(size), (0, 0), mask)
    groups = {}
    for x, y, w, h, c, lit in cells:
        if lit or (size >= 40 and not mono and shape != "mark"):
            fill = (255, 255, 255, 255) if mono else (*colour(c), 255) if lit else UNLIT
            groups.setdefault(fill, []).append((x, y, x + w, y + h, w * 0.24 if size not in SMALL else 0))
    for fill, boxes in groups.items():
        layer = Image.new("RGBA", (size, size), fill[:3] + (0,))
        layer.putalpha(rounded(size, boxes).point(lambda v, a=fill[3]: v * a // 255))
        img = Image.alpha_composite(img, layer)
    return img


def svg(shape="tile", mono=False):
    size = 1024
    tile, cells = keys(size, 0.72)
    hexa = lambda c: "#%02x%02x%02x" % tuple(c)
    body = []
    if shape != "mark":
        body.append(f'<defs><linearGradient id="g" x2="0" y2="1"><stop stop-color="{hexa(TOP)}"/><stop offset="1" '
                    f'stop-color="{hexa(BOTTOM)}"/></linearGradient></defs><rect width="{tile}" height="{tile}" '
                    f'rx="{tile * 0.225:g}" fill="url(#g)"/>')
    for x, y, k, _, c, lit in cells:
        if lit or (shape != "mark" and not mono):
            fill = ('fill="currentColor"' if mono else f'fill="{hexa(colour(c))}"' if lit else
                    f'fill="#fff" fill-opacity="{UNLIT[3] / 255:.3f}"')
            body.append(f'<rect x="{x}" y="{y}" width="{k}" height="{k}" rx="{k * 0.24:g}" {fill}/>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}">' + "\n".join(body) + "</svg>\n"


def ico(path, sizes):
    """An .ico with each size drawn for itself (Pillow's own writer would shrink the biggest one instead)."""
    pics = []
    for s in sizes:
        buf = io.BytesIO()
        draw(s).save(buf, "PNG", optimize=True)
        pics.append(buf.getvalue())
    head, at = struct.pack("<HHH", 0, 1, len(sizes)), 6 + 16 * len(sizes)
    for s, p in zip(sizes, pics):
        head += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(p), at)
        at += len(p)
    path.write_bytes(head + b"".join(pics))


def sheet(path):
    """One picture of the set, on light and dark."""
    w, h = 1280, 640
    img = Image.new("RGBA", (w, h), (243, 243, 243, 255))
    d = ImageDraw.Draw(img)
    d.rectangle((0, h // 2, w, h), fill=(32, 32, 32, 255))
    font = ImageFont.truetype("segoeui.ttf", 15)
    for top, ink in ((0, (60, 60, 60)), (h // 2, (200, 200, 200))):
        x = 30
        for s in (256, 128, 64, 48, 32, 24, 20, 16):
            img.alpha_composite(draw(s), (x, top + 24 + (256 - s)))
            d.text((x, top + 286), str(s), ink, font)
            x += s + 26
        big = draw(16).resize((128, 128), Image.NEAREST)  # the smallest one, enlarged
        img.alpha_composite(big, (x + 10, top + 152))
        d.text((x + 10, top + 286), "16 enlarged 8x", ink, font)
        phone = draw(160, "full", 0.6)
        mask = rounded(160, [(0, 0, 160, 160, 80)])
        img.paste(phone, (x + 170, top + 120), mask)
        d.text((x + 170, top + 286), "Android", ink, font)
    img.convert("RGB").save(path)


def main():
    for sub in ("png", "web"):
        (OUT / sub).mkdir(exist_ok=True)
    ico(ROOT / "icon.ico", ICO)
    draw(128).save(ROOT / "icon.png")  # what the app's first-time setup screen shows
    for s in (*ICO, 512, 1024):
        draw(s).save(OUT / "png" / f"icon-{s}.png", optimize=True)
    for name, text in (("icon", svg()), ("mark", svg("mark")), ("mark-mono", svg("mark", mono=True))):
        (OUT / f"{name}.svg").write_text(text, encoding="utf-8", newline="\n")
    ico(OUT / "web" / "favicon.ico", (16, 32, 48))
    draw(180, "full").save(OUT / "web" / "apple-touch-icon.png")
    for s in (192, 512):
        draw(s).save(OUT / "web" / f"icon-{s}.png")
        draw(s, "full", 0.54).save(OUT / "web" / f"maskable-{s}.png")  # inside the safe circle (80 %)
    for name, k in DENSITY.items():
        d = RES / f"mipmap-{name}"
        d.mkdir(exist_ok=True)
        draw(round(48 * k)).save(d / "ic_launcher.png")
        for layer, mono in (("foreground", False), ("monochrome", True)):  # 108 dp, 66 dp of it always seen
            draw(round(108 * k), "mark", 0.42, mono).save(d / f"ic_launcher_{layer}.png")
        tile_fill(round(108 * k)).save(d / "ic_launcher_background.png")
    d = RES / "mipmap-anydpi-v26"
    d.mkdir(exist_ok=True)
    (d / "ic_launcher.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
        + "".join(f'    <{n} android:drawable="@mipmap/ic_launcher_{n}" />\n' for n in ("background", "foreground", "monochrome"))
        + "</adaptive-icon>\n", encoding="utf-8", newline="\n")
    sheet(OUT / "preview.png")

    # check: every size mirrors exactly, left to right, and the safe areas hold
    for s in ICO:
        tile, _ = keys(s, 0.72)
        a = draw(s).getchannel("A").crop((0, 0, tile, tile))
        assert list(a.tobytes()) == list(a.transpose(Image.FLIP_LEFT_RIGHT).tobytes()), s
        lit = {(x, y, w) for x, y, w, _, c, on in keys(s, 0.72)[1] if on}
        assert {(tile - x - w, y, w) for x, y, w in lit} == lit, s
    for s, cover, safe in ((512, 0.54, 0.80), (432, 0.42, 66 / 108)):  # the mark's corners stay inside the circle
        _, cells = keys(s, cover)
        x, y = cells[0][:2]
        assert ((s / 2 - x) ** 2 + (s / 2 - y) ** 2) ** 0.5 <= s * safe / 2, (s, cover)
    data = (ROOT / "icon.ico").read_bytes()
    assert struct.unpack_from("<H", data, 4)[0] == len(ICO)
    print("icons ok")


if __name__ == "__main__":
    main()
