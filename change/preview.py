"""What apps show when somebody shares the link of a search: its title, and two pictures side by side. They do not run the page,
so the title and the picture have to be in the HTML that the server sends."""
import functools
import html
import io
import os
import re

from PIL import Image, ImageDraw, ImageFont

FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "font", "PlusJakartaSans.ttf")
DARK, WIDE, HIGH, PANEL = "#12121a", 1200, 630, 500


def font(size, weight):
    f = ImageFont.truetype(FONT, size)
    f.set_variation_by_axes([weight])
    return f


def wrap(text, f, most):
    lines = [""]
    for word in text.split():
        longer = f"{lines[-1]} {word}".strip()
        if f.getlength(longer) <= most or not lines[-1]:
            lines[-1] = longer
        else:
            lines.append(word)
    return lines


@functools.lru_cache(100)  # about 10 MB
def draw(base, title, under, left, right, labels):
    """base: the file of the general preview. Its logo and credit stay, and the rest is painted over. left, right: JPEG bytes."""
    im = Image.open(base).convert("RGB")
    d = ImageDraw.Draw(im)
    d.rectangle([0, 130, PANEL - 1, 540], fill=DARK)
    for size in range(51, 23, -3):
        f = font(size, 700)
        lines = wrap(title, f, PANEL - 100)
        if len(lines) <= 5 and max(map(f.getlength, lines)) <= PANEL - 100:
            break
    lines, step = lines[:7], round(size * 1.12)
    y = 325 - (len(lines) * step + 44) // 2
    for line in lines:
        d.text((64, y), line, font=f, fill="white")
        y += step
    d.text((64, y + 20), under, font=font(24, 400), fill="#cfcfd2")
    half = (WIDE - PANEL) // 2
    for x, picture, label in ((PANEL, left, labels[0]), (PANEL + half, right, labels[1])):
        p = Image.open(io.BytesIO(picture)).resize((700, 700), Image.LANCZOS)
        im.paste(p.crop(((700 - half) // 2, (700 - HIGH) // 2, (700 + half) // 2, (700 + HIGH) // 2)), (x, 0))
        size = 26
        while size > 18 and font(size, 700).getlength(label) > half - 86:
            size -= 2
        f = font(size, 700)
        while f.getlength(label) > half - 86:
            label = label.rstrip("…")[:-1].rstrip() + "…"
        d.rounded_rectangle([x + 28, 559, x + 58 + f.getlength(label), 602], 8, fill=DARK)
        d.text((x + 43, 580), label, font=f, fill="white", anchor="lm")
    d.rectangle([PANEL + half - 2, 0, PANEL + half + 1, HIGH], fill="white")
    im.save(out := io.BytesIO(), "JPEG", quality=88)
    return out.getvalue()


def tags(page, title, about, url, image, alt):
    """The page with the title and picture of one search. Titles come from what strangers typed, so everything is escaped."""
    page = re.sub(r"<title>.*?</title>", lambda _: f"<title>{html.escape(title)} | Similar Earth</title>", page, count=1)
    for name, value in {"og:title": title, "og:description": about, "og:url": url, "og:image": image, "og:image:alt": alt}.items():
        page, n = re.subn(rf'(<meta property="{name}" content=")[^"]*"', lambda m: m[1] + html.escape(value) + '"', page, count=1)
        assert n, name
    return page
