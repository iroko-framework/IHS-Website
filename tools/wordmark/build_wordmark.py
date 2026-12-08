"""Rebuild the homepage masthead GIF from the names table.

Usage, from the repo root:
    python tools/wordmark/build_wordmark.py            build the GIF and update index.html
    python tools/wordmark/build_wordmark.py --preview  also write a still sheet of every name
    python tools/wordmark/build_wordmark.py --dry-run  check the table and fonts, write nothing

Edit tools/wordmark/names.md to add, remove, reorder or relabel names.
Needs Pillow (pip install pillow). No other packages.

What stays fixed is in base.png: the tree, the rule, "Historical Society",
the tagline and the URL. This script only draws the rotating name and the
tradition label onto that plate, using the same fonts, colors, sizes and
timing as the original October 2026 GIF.
"""

import argparse
import datetime
import re
import sys
import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
TABLE = HERE / "names.md"
BASE = HERE / "base.png"
FONT_NAME = HERE / "fonts" / "Cinzel.ttf"          # weight 700
FONT_LABEL = HERE / "fonts" / "EBGaramond-Italic.ttf"  # weight 400
OUT_GIF = REPO / "assets" / "og-home-animated.gif"
INDEX = REPO / "index.html"
PREVIEW = HERE / "preview.png"

# Layout, in GIF pixels (the card is 1200 x 630).
CENTER_X = 739.5        # center of "Historical Society"
TAIL_WIDTH = 625        # ink width of "Historical Society"
CUSHION = 11            # each name sits this far inside "Historical Society" on each side
NAME_BASELINE = 252
LABEL_BASELINE = 395
ANCHOR_SIZE = 117       # Iroko
ALT_MAX_RATIO = 0.68    # other names are at most about two-thirds of Iroko
ALT_TRACK = 0.09        # letter spacing for other names, in em
LONG_TRACK = 0.04       # tighter spacing for a multi-word name that still overruns
LABEL_SIZE = 32
LABEL_LEADING = 36    # baseline-to-baseline distance for a label split with <br>

# Colors.
BG = (30, 74, 39)
CREAM = (236, 233, 207)
SAGE = (166, 188, 151)
ANCHOR_LABEL = (204, 208, 181)

# Timing, in milliseconds.
HOLD_ANCHOR = 2600
HOLD = 1600
FADE_STEP = 50
FADE_STEPS = 6          # 5 frames out, one empty frame, 5 frames in
EVERY = 3               # the anchor returns before every group of this many names


def fail(msg):
    sys.exit("build_wordmark: " + msg)


def read_table():
    if not TABLE.exists():
        fail(f"cannot find {TABLE}")
    rows = []
    for raw in TABLE.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not cells or re.fullmatch(r":?-{3,}:?", cells[0]) or cells[0].lower() == "name":
            continue
        while len(cells) < 3:
            cells.append("")
        name, label, show = cells[0], cells[1], cells[2].lower() or "yes"
        if show not in ("yes", "no"):
            fail(f"show must be yes or no, not '{cells[2]}' (row for {name})")
        if not name:
            fail("a row has an empty name")
        if len(re.split(r"<br\s*/?>", label, flags=re.I)) > 2:
            fail(f"a label can have at most one <br> (row for {name})")
        if show == "yes":
            rows.append((unicodedata.normalize("NFC", name), unicodedata.normalize("NFC", label)))
    if len(rows) < 2:
        fail("the table needs at least two names with show = yes")
    return rows


def load(path, size, weight):
    if not path.exists():
        fail(f"cannot find font {path}")
    f = ImageFont.truetype(str(path), size)
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def missing_glyphs(path, text):
    """Characters the font cannot draw. Uses fontTools when installed, else a rendering check."""
    chars = sorted({c for c in text if not c.isspace()})
    try:
        from fontTools.ttLib import TTFont
        cmap = TTFont(str(path)).getBestCmap()
        return [c for c in chars if ord(c) not in cmap]
    except ImportError:
        f = ImageFont.truetype(str(path), 40)

        def render(c):
            im = Image.new("L", (90, 90), 0)
            ImageDraw.Draw(im).text((20, 65), c, font=f, fill=255, anchor="ls")
            return im.tobytes()

        notdef = render("")  # a private-use code point no font here maps
        return [c for c in chars if render(c) == notdef]


def ink_width(font, text, track):
    """Width of the drawn letters with tracking, ignoring the trailing space."""
    l, _, r, _ = font.getbbox(text, anchor="ls")
    return (r - l) + track * max(0, len(text) - 1)


def draw_tracked(draw, font, text, baseline, track, fill):
    """Draw text centered on CENTER_X with extra space between letters."""
    l, _, r, _ = font.getbbox(text, anchor="ls")
    width = (r - l) + track * max(0, len(text) - 1)
    x0 = CENTER_X - width / 2 - l
    for i, ch in enumerate(text):
        x = x0 + font.getlength(text[:i]) + track * i
        draw.text((x, baseline), ch, font=font, fill=fill, anchor="ls")


def plan_names(rows):
    """Work out font, tracking and color for each name, as the website script does."""
    target = TAIL_WIDTH - 2 * CUSHION
    anchor_name = rows[0][0]
    af = load(FONT_NAME, ANCHOR_SIZE, 700)
    letters = len(anchor_name)
    l, _, r, _ = af.getbbox(anchor_name, anchor="ls")
    a_track = max(0.0, (target - (r - l)) / max(1, letters - 1))
    plans = {(anchor_name, True): (af, a_track)}

    alts = list(dict.fromkeys(n for n, _ in rows[1:]))  # a name may repeat with different labels
    single = [n for n in alts if " " not in n] or alts
    size = ANCHOR_SIZE * ALT_MAX_RATIO
    for _ in range(3):  # converge on the size that fits the widest single-word name
        f = load(FONT_NAME, round(size), 700)
        widest = max(ink_width(f, n, ALT_TRACK * size) for n in single)
        size = min(size * target / widest, ANCHOR_SIZE * ALT_MAX_RATIO)
    size = int(size)
    for n in alts:
        f = load(FONT_NAME, size, 700)
        track = ALT_TRACK * size
        if ink_width(f, n, track) > target + 0.5:
            track = LONG_TRACK * size
            s = size
            while ink_width(f, n, track) > target + 0.5 and s > 10:
                s -= 1
                f = load(FONT_NAME, s, 700)
                track = LONG_TRACK * s
        plans[(n, False)] = (f, track)
    return plans


def frame(base, plans, label_font, name, label, is_anchor, alpha):
    img = base.copy()
    if alpha <= 0:
        return img
    layer = Image.new("RGB", img.size, BG)
    mask = Image.new("L", img.size, 0)
    font, track = plans[(name, is_anchor)]
    name_color = CREAM if is_anchor else SAGE
    for target, fill in ((layer, name_color), (mask, int(255 * alpha))):
        draw_tracked(ImageDraw.Draw(target), font, name, NAME_BASELINE, track, fill)
    if label:
        lc = ANCHOR_LABEL if is_anchor else SAGE
        lines = [part.strip() for part in re.split(r"<br\s*/?>", label, flags=re.I)]
        for target, fill in ((layer, lc), (mask, int(255 * alpha))):
            d = ImageDraw.Draw(target)
            for k, line in enumerate(lines):
                d.text((CENTER_X, LABEL_BASELINE + k * LABEL_LEADING), line, font=label_font,
                       fill=fill, anchor="ms")
    img.paste(layer, (0, 0), mask)
    return img


def sequence(rows):
    """Play order: anchor (no label), then groups of EVERY names, each group after the anchor with its label."""
    anchor, anchor_label = rows[0]
    order = [(anchor, "", True)]
    for i, (n, lab) in enumerate(rows[1:]):
        if i and i % EVERY == 0:
            order.append((anchor, anchor_label, True))
        order.append((n, lab, False))
    return order


def bump_version(stamp):
    html = INDEX.read_text(encoding="utf-8")
    new, count = re.subn(r'assets/og-home-animated\.gif(\?v=[^"\']*)?', f"assets/og-home-animated.gif?v={stamp}", html)
    if count == 0:
        print("note: index.html does not reference og-home-animated.gif; left unchanged")
        return
    INDEX.write_text(new, encoding="utf-8", newline="")
    print(f"index.html: GIF version set to {stamp} ({count} reference{'s' if count > 1 else ''})")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--preview", action="store_true", help="also write tools/wordmark/preview.png")
    ap.add_argument("--dry-run", action="store_true", help="check the table and fonts, write nothing")
    args = ap.parse_args()

    rows = read_table()
    bad = missing_glyphs(FONT_NAME, "".join(n for n, _ in rows))
    bad_l = missing_glyphs(FONT_LABEL, "".join(re.sub(r"<br\s*/?>", "", l, flags=re.I) for _, l in rows))
    if bad or bad_l:
        msg = []
        if bad:
            msg.append("the name font has no glyph for " + " ".join(f"{c} (U+{ord(c):04X})" for c in bad))
        if bad_l:
            msg.append("the label font has no glyph for " + " ".join(f"{c} (U+{ord(c):04X})" for c in bad_l))
        fail("; ".join(msg))

    plans = plan_names(rows)
    label_font = load(FONT_LABEL, LABEL_SIZE, 400)
    order = sequence(rows)
    print(f"{len(rows) - 1} names plus the anchor {rows[0][0]}; {len(order)} showings per loop")
    if args.dry_run:
        for n, lab, a in order:
            print(f"  {'*' if a else ' '} {n}  [{lab}]")
        return

    base = Image.open(BASE).convert("RGB")
    frames, durs = [], []
    k = FADE_STEPS
    for i, (n, lab, is_a) in enumerate(order):
        frames.append(frame(base, plans, label_font, n, lab, is_a, 1.0))
        durs.append(HOLD_ANCHOR if is_a else HOLD)
        for s in range(k - 1, 0, -1):          # fade out
            frames.append(frame(base, plans, label_font, n, lab, is_a, s / k))
            durs.append(FADE_STEP)
        frames.append(base.copy())             # empty frame
        durs.append(FADE_STEP)
        nn, nl, na = order[(i + 1) % len(order)]
        for s in range(1, k):                  # fade in the next name
            frames.append(frame(base, plans, label_font, nn, nl, na, s / k))
            durs.append(FADE_STEP)

    OUT_GIF.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(OUT_GIF, save_all=True, append_images=frames[1:], duration=durs, loop=0, optimize=True)
    kb = OUT_GIF.stat().st_size // 1024
    secs = sum(durs) / 1000
    print(f"wrote {OUT_GIF.relative_to(REPO)} ({len(frames)} frames, {secs:.1f} s loop, {kb} KB)")
    bump_version(datetime.datetime.now().strftime("%Y%m%d%H%M"))

    if args.preview:
        stills = [frame(base, plans, label_font, n, lab, a, 1.0) for n, lab, a in order]
        w, h = 600, 315
        cols = 3
        sheet = Image.new("RGB", (w * cols, h * ((len(stills) + cols - 1) // cols)), BG)
        for i, im in enumerate(stills):
            sheet.paste(im.resize((w, h), Image.LANCZOS), ((i % cols) * w, (i // cols) * h))
        sheet.save(PREVIEW)
        print(f"wrote {PREVIEW.relative_to(REPO)} (not for committing)")


if __name__ == "__main__":
    main()
