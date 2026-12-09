#!/usr/bin/env python3
"""tools/logo/make_logo.py -- the site's logo files from the GLACIER logo (glacier-logo-source.jpg).

    python3 tools/logo/make_logo.py        # writes docs/site/assets/logo/glacier-logo-{light,dark}.png

The banner on the home page, cropped to the artwork, in two versions: light (the logo's own
colours, the JPEG noise removed) and dark (for the site's dark scheme). Both are a palette
swap: every pixel is matched to the blend of the two logo colours it lies between, and that
blend is rebuilt from the target palette, so anti-aliased edges stay smooth. The mountain marks
(header, favicon) are hand-drawn SVGs next to the PNGs, from the same geometry.

In the dark version the mountains themselves are drawn from their geometry (the same as the
SVG marks, supersampled): at the caps three colours meet, which a pair blend cannot unmix.
"""
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "docs" / "site" / "assets" / "logo"
CROP = (433, 207, 1567, 1007)          # the artwork (x 483-1516, y 257-957) plus 50 px
TEXT_Y = 740 - CROP[1]                 # below: the wordmark and the tagline

#            background        navy           ice blue         snow          wave          slate
SOURCE = [(242, 246, 249), (24, 60, 94), (120, 204, 238), (255, 255, 255), (40, 125, 175), (88, 110, 133)]
LIGHT = SOURCE
DARK_ART = [(20, 38, 58), (90, 134, 178), (120, 204, 238), (255, 255, 255), (40, 125, 175), (160, 180, 200)]
DARK_TEXT = [(20, 38, 58), (232, 238, 244), (120, 204, 238), (255, 255, 255), (40, 125, 175), (160, 180, 200)]


# The colour pairs that meet in the logo, by region (source coordinates): a pixel may only be a
# blend of colours that touch there. Snow is near the background in colour, and the slate grey of
# the tagline lies near background-navy blends; allowing those pairs everywhere turns the shapes'
# edges white or grey in the dark version.
SHAPES = [(0, 1), (1, 2), (2, 4), (1, 4)]               # background-navy, navy-ice, the waves
CAPS = SHAPES + [(1, 3), (2, 3)]                         # + snow (on navy, above the stripe)
CAP_BOXES = [(690, 250, 806, 362), (1100, 428, 1172, 488), (1300, 428, 1372, 488)]
SLATE = [(0, 5)]                                         # the axis labels, the tagline
REGIONS = [                                              # (y0, y1, pairs), source y
    (0, 680, SHAPES), (680, 725, SLATE), (725, 905, [(0, 1)]), (905, 1100, SLATE)]


def decompose_pairs(img, pairs):
    """For every pixel: the pair of palette colours (from `pairs`) and the blend t it lies
    closest to."""
    P = np.array(SOURCE, float)
    best = np.full(img.shape[:2], np.inf)
    pair_i = np.zeros(img.shape[:2], int)
    pair_j = np.zeros(img.shape[:2], int)
    tt = np.zeros(img.shape[:2])
    for i, j in pairs:
        d = P[j] - P[i]
        t = np.clip(((img - P[i]) @ d) / (d @ d), 0, 1)
        r = np.linalg.norm(img - (P[i] + t[..., None] * d), axis=2)
        m = r < best
        best[m], pair_i[m], pair_j[m], tt[m] = r[m], i, j, t[m]
    return pair_i, pair_j, tt


def decompose(img):
    """decompose_pairs with the pairs of each region (img is the CROP of the source)."""
    x0, y0 = CROP[0], CROP[1]
    out = [np.zeros(img.shape[:2], int), np.zeros(img.shape[:2], int), np.zeros(img.shape[:2])]
    boxes = [(a, b, c, d, CAPS) for a, b, c, d in CAP_BOXES]
    for ya, yb, pairs in REGIONS:
        boxes.insert(0, (x0, ya, x0 + img.shape[1], yb, pairs))
    for xa, ya, xb, yb, pairs in boxes:                  # the caps last: they win
        sl = (slice(max(ya - y0, 0), max(yb - y0, 0)), slice(max(xa - x0, 0), max(xb - x0, 0)))
        if img[sl].size == 0:
            continue
        parts = decompose_pairs(img[sl], pairs)
        if pairs is CAPS:
            # around the peaks the box holds background too: a pixel nearer the background
            # than the snow is background (or its edge with navy), not snow
            sub = img[sl]
            P = np.array(SOURCE, float)
            near_bg = np.linalg.norm(sub - P[0], axis=2) < np.linalg.norm(sub - P[3], axis=2)
            shapes = decompose_pairs(sub, SHAPES)
            parts = [np.where(near_bg, sp, cp) for sp, cp in zip(shapes, parts)]
        for k, part in enumerate(parts):
            out[k][sl] = part
    return out


ART_Y = 683                            # source y: above it the drawn mountains (dark version)
SS = 4                                 # supersampling of the drawing


def draw_mountains(mountain, snow, ice, wave, axis):
    """The mountains, the stripe, the waves and the axis with its ticks, on the dark background,
    the size of the crop (source coordinates, as glacier-mark.svg)."""
    w, h = CROP[2] - CROP[0], CROP[3] - CROP[1]
    im = Image.new("RGB", (w * SS, h * SS), DARK_ART[0])
    d = ImageDraw.Draw(im)
    P = lambda pts: [((x - CROP[0]) * SS, (y - CROP[1]) * SS) for x, y in pts]
    d.line(P([(497, 666), (1503, 666)]), fill=axis, width=4 * SS)
    for x in (747.5, 1236):
        d.line(P([(x, 666), (x, 679)]), fill=axis, width=4 * SS)
    d.polygon(P([(747.5, 256), (528, 667), (967, 667)]), fill=mountain)
    d.polygon(P([(747.5, 267), (698, 353), (797, 353)]), fill=snow)
    d.polygon(P([(722, 354), (772, 354), (801.5, 664), (693.5, 664)]), fill=ice)
    for y, ww in [(406, 36), (458, 42), (510, 48), (562, 54), (614, 60)]:
        pts = [(747.5 - ww / 2 + ww * k / 40, y - 5 * math.sin(2 * math.pi * k / 40)) for k in range(41)]
        d.line(P(pts), fill=wave, width=int(2.6 * SS), joint="curve")
    d.polygon(P([(1000, 667), (1135.5, 430), (1217, 572), (1254, 572), (1335.5, 430), (1471, 667)]),
              fill=mountain)
    for x in (1135.5, 1335.5):
        d.polygon(P([(x, 440), (x - 24.5, 480), (x + 24.5, 480)]), fill=snow)
    return np.asarray(im.resize((w, h), Image.Resampling.LANCZOS), float)


def rebuild(pi, pj, t, palette):
    Q = np.array(palette, float)
    return Q[pi] + t[..., None] * (Q[pj] - Q[pi])


def main():
    src = Image.open(HERE / "glacier-logo-source.jpg").convert("RGB").crop(CROP)
    img = np.asarray(src, float)
    pi, pj, t = decompose(img)
    light = rebuild(pi, pj, t, LIGHT)
    dark = rebuild(pi, pj, t, DARK_ART)
    dark[TEXT_Y:] = rebuild(pi[TEXT_Y:], pj[TEXT_Y:], t[TEXT_Y:], DARK_TEXT)
    art = ART_Y - CROP[1]
    dark[:art] = draw_mountains((90, 134, 178), (255, 255, 255), (120, 204, 238), (40, 125, 175),
                                (160, 180, 200))[:art]
    for name, arr in (("light", light), ("dark", dark)):
        out = Image.fromarray(np.clip(np.rint(arr), 0, 255).astype(np.uint8))
        out = out.quantize(colors=64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        out.save(OUT / f"glacier-logo-{name}.png", optimize=True)
        print("wrote", OUT / f"glacier-logo-{name}.png")


if __name__ == "__main__":
    main()
