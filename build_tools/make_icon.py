"""Draws build_tools/icon.ico from the same shapes as ui/logo.svg (needs Pillow; only run when the logo changes).

    python build_tools/make_icon.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
TOP, BOTTOM, WHITE, GOLD = (63, 124, 255), (31, 82, 224), (255, 255, 255, 255), (255, 178, 36, 255)


def draw(size: int) -> Image.Image:
    n = size * 8  # drawn large, then scaled down
    k = n / 64
    small = size <= 24  # fewer pixels: heavier strokes, tighter corners
    img = Image.new("RGBA", (n, n))
    grad = Image.new("RGBA", (1, n))
    for y in range(n):
        grad.putpixel((0, y), tuple(round(a + (b - a) * y / n) for a, b in zip(TOP, BOTTOM)) + (255,))
    mask = Image.new("L", (n, n))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, n - 1, n - 1), (12 if small else 15) * k, fill=255)
    img.paste(grad.resize((n, n)), (0, 0), mask)
    d = ImageDraw.Draw(img)

    def stroke(points, width, color):
        r = width * k / 2
        pts = [(x * k, y * k) for x, y in points]
        d.line(pts, fill=color, width=round(2 * r))
        for x, y in pts:
            d.ellipse((x - r, y - r, x + r, y + r), fill=color)

    tri = [(18, 15), (46, 15), (32, 33)] if small else [(20.5, 17.5), (43.5, 17.5), (32, 34.5)]
    d.polygon([(x * k, y * k) for x, y in tri], fill=WHITE)
    stroke([*tri, tri[0]], 7, WHITE)
    import math
    x0, x1, y0, y1, c, w = (13, 51, 40, 51, 5, 8) if small else (15.5, 48.5, 39.5, 49, 6, 6.5)
    arc = lambda cx, a, b: [(cx + c * math.cos(math.radians(t)), y1 - c + c * math.sin(math.radians(t))) for t in range(a, b, -6)]  # noqa: E731
    stroke([(x0, y0), *arc(x0 + c, 180, 90), *arc(x1 - c, 90, 0), (x1, y0)], w, GOLD)
    return img.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    sizes = [256, 128, 64, 48, 40, 32, 24, 20, 16]
    imgs = [draw(s) for s in sizes]
    imgs[0].save(HERE / "icon.ico", sizes=[(s, s) for s in sizes], append_images=imgs[1:])
    print("icon.ico:", (HERE / "icon.ico").stat().st_size, "bytes")
