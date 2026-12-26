"""Draws Bawk's logo, a hen whose comb is a sound level, and every icon file made from it.

    uv run --with pillow python design/logo.py

Each letter is a dot: W light, R red. Small icons have a drawing of their own, because fine dots
turn to mush there."""

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).parents[1]
GROUND, COLOURS = "#121212", {"W": "#F2F2F0", "R": "#FF4D38"}
LARGE = """
...R........
.R.R.R......
.R.R.R.R....
.WWWWWWW....
WWWWWWWWW...
WWWWWW.WWWW.
WWWWWWWWWWWW
WWWWWWWWW...
WWWWWWWWWW..
WWWWWWWWWWW.
WWWWWWWW....
WWWWWWWW....
"""
SMALL = """
..R.....
R.R.R...
WWWWW...
WWWW.WW.
WWWWWWWW
WWWWWW..
WWWWWWW.
WWWWW...
"""


def dots(drawing: str) -> list[tuple[int, int, str]]:
    rows = drawing.split()
    return [(x, y, COLOURS[c]) for y, row in enumerate(rows) for x, c in enumerate(row) if c != "."]


def icon(
    size: int, ground: str | None = GROUND, room: float = 0.62, corner: float = 0.18
) -> Image.Image:
    """`room` is the part of the picture that the hen fills."""
    small = size <= 48
    drawing = SMALL if small else LARGE
    count = len(drawing.split())
    if small:
        cell = max(1, round(size * max(room, 0.75) / count))
        image = Image.new("RGBA", (size, size))
        pen = ImageDraw.Draw(image)
        if ground:
            pen.rounded_rectangle((0, 0, size - 1, size - 1), max(1, round(size * corner)), ground)
        at = (size - cell * count) // 2
        gap = 1 if cell >= 4 else 0
        for x, y, colour in dots(drawing):
            left, top = at + x * cell, at + y * cell
            pen.rectangle((left, top, left + cell - 1 - gap, top + cell - 1 - gap), colour)
        return image
    big = size * 4
    image = Image.new("RGBA", (big, big))
    pen = ImageDraw.Draw(image)
    if ground:
        pen.rounded_rectangle((0, 0, big - 1, big - 1), big * corner, ground)
    cell = big * room / count
    at = (big - cell * count) / 2
    for x, y, colour in dots(drawing):
        left, top = at + (x + 0.08) * cell, at + (y + 0.08) * cell
        pen.ellipse((left, top, left + cell * 0.84, top + cell * 0.84), colour)
    return image.resize((size, size), Image.Resampling.LANCZOS)


def svg() -> str:
    circles = "".join(
        f'<circle cx="{x + 0.5}" cy="{y + 0.5}" r=".42" fill="{colour}"/>'
        for x, y, colour in dots(LARGE)
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-3.7 -3.7 19.4 19.4" role="img" aria-label="Bawk">'
        f'<rect x="-3.7" y="-3.7" width="19.4" height="19.4" rx="3.5" fill="{GROUND}"/>{circles}</svg>\n'
    )


def svg_small() -> str:
    squares = "".join(
        f'<rect x="{x + 0.08}" y="{y + 0.08}" width=".84" height=".84" fill="{colour}"/>'
        for x, y, colour in dots(SMALL)
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1.4 -1.4 10.8 10.8">'
        f'<rect x="-1.4" y="-1.4" width="10.8" height="10.8" rx="1.8" fill="{GROUND}"/>'
        f"{squares}</svg>\n"
    )


def android() -> str:
    """The front of an adaptive icon: the middle 66 of 108 are always seen."""
    cell = 4.1
    at = (108 - cell * 12) / 2
    paths = ""
    for x, y, colour in dots(LARGE):
        left, middle, r = at + (x + 0.08) * cell, at + (y + 0.5) * cell, cell * 0.42
        paths += (
            f'    <path android:fillColor="{colour}" android:pathData="M{left:.2f},{middle:.2f}'
            f'a{r:.2f},{r:.2f} 0,1 0,{2 * r:.2f} 0a{r:.2f},{r:.2f} 0,1 0,-{2 * r:.2f} 0" />\n'
        )
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="108dp"'
        ' android:height="108dp" android:viewportWidth="108" android:viewportHeight="108">\n'
        f"{paths}</vector>\n"
    )


def store_images(folder: Path) -> None:
    """What a Microsoft Store package needs. The plain ones have the package's own ground."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, wide, high in (
        ("Square44x44Logo", 44, 44),
        ("Square71x71Logo", 71, 71),
        ("Square150x150Logo", 150, 150),
        ("Square310x310Logo", 310, 310),
        ("Wide310x150Logo", 310, 150),
        ("StoreLogo", 50, 50),
    ):
        for scale in (100, 125, 150, 200, 400):
            w, h = round(wide * scale / 100), round(high * scale / 100)
            image = Image.new("RGBA", (w, h))
            side = min(w, h)
            hen = icon(side, ground=None, room=0.75 if wide == 44 else 0.5)
            image.paste(hen, ((w - side) // 2, (h - side) // 2))
            image.save(folder / f"{name}.scale-{scale}.png")
    for size in (16, 24, 32, 48, 256):
        for form in ("", "_altform-unplated", "_altform-lightunplated"):
            image = icon(size) if form else icon(size, ground=None, room=0.8)
            image.save(folder / f"Square44x44Logo.targetsize-{size}{form}.png")


def main() -> None:
    (ROOT / "design" / "logo.svg").write_text(svg())
    (ROOT / "windows/bawk/ui/logo.svg").write_text(svg_small())
    icon(512).save(ROOT / "design" / "logo.png")
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    images = [icon(size) for size in sizes]
    images[-1].save(
        ROOT / "windows/bawk/bawk.ico",
        append_images=images[:-1],
        sizes=[(size, size) for size in sizes],
    )
    (ROOT / "android/app/src/main/res/drawable/ic_launcher_dots.xml").write_text(android())
    store_images(ROOT / "windows/package/images")


if __name__ == "__main__":
    main()
