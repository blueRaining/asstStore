#!/usr/bin/env python3
"""CoinDesign coin-design helper: masks, cutting AI output to the mask, depth cleanup, background sizing.

Needs Pillow and numpy. Every command prints a short JSON report.

  python coin_tools.py shape   --preset round-coin|hex-coin|trading-card|...   (geometric library shapes)
  python coin_tools.py shape   --kind circle|polygon|star|scallop|gear|rect [--count N] [--depth 0-1]
                               [--round 0-1] [--aspect W/H] [--hole none|top|center] [--hole-size PCT]
                               [--point-top] --out mask.png
  python coin_tools.py polygon --points "x,y x,y ..." [--points "..."]... [--hole "cx,cy,r"]...
                               [--hole-points "x,y x,y ..."]... --out mask.png
                               (0-100 square; several --points outlines are unioned, holes are cut out,
                               everything is refit together to the 8% margin)
  python coin_tools.py svgpath --path "M10 10L90 10..." --out mask.png   (simple M/L/Z paths, 0-100 viewBox)
  python coin_tools.py normalize --in user_mask.png --out mask.png [--keep-largest]   (user-supplied mask)

Every mask command checks that the white area is ONE connected piece. If not, it writes <out>.invalid.png
for inspection, prints an "error" and exits with code 2. Tiny specks are removed automatically.
  python coin_tools.py cut     --art front_raw.png --mask mask.png --out front.png --black front_black.png [--mode mask-only|auto-fit]
  python coin_tools.py depth   --depth front_depth_raw.png --mask mask.png --out front-depth.png [--mode mask-only|auto-fit]

Default mode is mask-only: preserve the source canvas, scale and position; apply the mask only.
Use auto-fit only when a visible alignment error has been confirmed.
  python coin_tools.py background --in bg_raw.png --out background.png
  python coin_tools.py check   --mask mask.png --files front.png back.png front-depth.png back-depth.png background.png
"""
import argparse
import json
import math
import re
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SIZE = 1024
SS = 4  # supersampling for smooth mask edges
MARGIN = 8.0  # percent of the canvas left empty around the shape
BG_SIZE = (1920, 1080)


def report(**kw):
    print(json.dumps(kw, ensure_ascii=False))


# ---------------------------------------------------------------- shape outlines (0-100 space)

TAU = math.pi * 2


def polar(n, fn, offset=-math.pi / 2):
    pts = []
    for i in range(n):
        t = i / n * TAU
        r = fn(t)
        pts.append((math.cos(t + offset) * r, math.sin(t + offset) * r))
    return pts


def round_corners(corners, rnd):
    if rnd <= 0.001:
        return corners
    out = []
    n = len(corners)
    for i in range(n):
        p, c, q = corners[i - 1], corners[i], corners[(i + 1) % n]
        la = math.dist(p, c)
        lb = math.dist(q, c)
        d = min(la, lb) * 0.5 * rnd
        a = (c[0] + (p[0] - c[0]) / la * d, c[1] + (p[1] - c[1]) / la * d)
        b = (c[0] + (q[0] - c[0]) / lb * d, c[1] + (q[1] - c[1]) / lb * d)
        for s in range(11):
            t = s / 10
            u = 1 - t
            out.append((u * u * a[0] + 2 * u * t * c[0] + t * t * b[0], u * u * a[1] + 2 * u * t * c[1] + t * t * b[1]))
    return out


def outline(kind, count, depth, rnd, aspect, point_top):
    count = max(3, round(count))
    if kind == 'circle':
        return [(x * max(1, aspect), y * max(1, 1 / aspect)) for x, y in polar(240, lambda t: 1, 0)]
    if kind == 'polygon':
        off = -math.pi / 2 + (math.pi / count if count % 2 == 0 and not point_top else 0)
        return round_corners(polar(count, lambda t: 1, off), rnd)
    if kind == 'star':
        inner = 1 - 0.75 * min(0.95, max(0.05, depth))
        corners = []
        for i in range(count * 2):
            t = i / (count * 2) * TAU - math.pi / 2
            r = 1 if i % 2 == 0 else inner
            corners.append((math.cos(t) * r, math.sin(t) * r))
        return round_corners(corners, rnd * 0.8)
    if kind == 'scallop':
        d = 0.04 + 0.16 * depth
        return polar(count * 40, lambda t: 1 - d + d * abs(math.cos(t * count / 2)) ** 0.5)
    if kind == 'gear':
        d = 0.08 + 0.2 * depth
        k = 3 + (1 - rnd) * 9

        def gear(t):
            s = math.tanh(math.cos(t * count) * k) / math.tanh(k)
            return 1 - d + d * (s + 1) / 2
        return polar(count * 48, gear)
    if kind == 'rect':
        w, h = min(1, aspect), min(1, 1 / aspect)
        return round_corners([(-w, -h), (w, -h), (w, h), (-w, h)], rnd)
    raise SystemExit(f'unknown kind: {kind}')


def fit(pts, margin=MARGIN):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    span = 100 - margin * 2
    scale = span / max(max(xs) - min(xs), max(ys) - min(ys))
    ox = 50 - (min(xs) + max(xs)) / 2 * scale
    oy = 50 - (min(ys) + max(ys)) / 2 * scale
    return [(x * scale + ox, y * scale + oy) for x, y in pts]


def inside(pts, x, y):
    hit = False
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            hit = not hit
        j = i
    return hit


def top_hole(pts, r):
    """First spot from the top that fits the hole plus a 3% wall."""
    wall = r + 3
    y = 0.0
    while y <= 60:
        if inside(pts, 50, y) and all(inside(pts, 50 + math.cos(a / 16 * TAU) * wall, y + math.sin(a / 16 * TAU) * wall) for a in range(16)):
            return 50, y
        y += 0.5
    return 50, 50


def render_mask(outlines, holes, hole_polys=()):
    """outlines: point lists (0-100), unioned; holes: (cx, cy, r) circles; hole_polys: point lists cut out."""
    n = SIZE * SS
    k = n / 100
    img = Image.new('L', (n, n), 0)
    dr = ImageDraw.Draw(img)
    for pts in outlines:
        dr.polygon([(x * k, y * k) for x, y in pts], fill=255)
    for cx, cy, r in holes:
        dr.ellipse([(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k], fill=0)
    for pts in hole_polys:
        dr.polygon([(x * k, y * k) for x, y in pts], fill=0)
    return img.resize((SIZE, SIZE), Image.LANCZOS)


# ---------------------------------------------------------------- connectivity

SPECK_PX = 64  # white islands smaller than this are resampling noise and get removed silently
NECK_PX = 25  # parts narrower than this (about 2.5% of the canvas) are fragile; warn


def label_runs(binary):
    """4-connected components of a boolean image via row runs + union-find. Returns [(area, [(y, x0, x1), ...]), ...]."""
    parent = []

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    runs = []
    prev = []
    for y in range(binary.shape[0]):
        row = binary[y].astype(np.int8)
        d = np.diff(np.concatenate(([0], row, [0])))
        starts = np.flatnonzero(d == 1)
        ends = np.flatnonzero(d == -1)
        cur = []
        j = 0
        for x0, x1 in zip(starts.tolist(), ends.tolist()):
            rid = len(runs)
            runs.append((y, x0, x1))
            parent.append(rid)
            while j < len(prev) and prev[j][2] <= x0:
                j += 1
            m = j
            while m < len(prev) and prev[m][1] < x1:
                ra, rb = find(rid), find(prev[m][0])
                if ra != rb:
                    parent[ra] = rb
                m += 1
            cur.append((rid, x0, x1))
        prev = cur
    groups = {}
    for rid, run in enumerate(runs):
        groups.setdefault(find(rid), []).append(run)
    comps = [(sum(x1 - x0 for _, x0, x1 in g), g) for g in groups.values()]
    comps.sort(key=lambda c: -c[0])
    return comps


def connectivity(img, keep_largest=False):
    """Removes specks (and, if asked, every island but the largest). Returns (img, info)."""
    arr = np.asarray(img, dtype=np.uint8).copy()
    comps = label_runs(arr > 127)
    if not comps:
        raise SystemExit('mask is empty')
    removed = 0
    islands = []
    for i, (area, runs) in enumerate(comps):
        if i == 0:
            continue
        if area < SPECK_PX or keep_largest:
            for y, x0, x1 in runs:
                arr[y, max(0, x0 - 1):x1 + 1] = 0  # include the anti-aliased rim
            removed += 1
        else:
            ys = [r[0] for r in runs]
            xs0 = [r[1] for r in runs]
            xs1 = [r[2] for r in runs]
            islands.append({'area_px': area, 'bbox': [min(xs0), min(ys), max(xs1), max(ys) + 1]})
    out = Image.fromarray(arr)
    info = {'pieces': 1 + len(islands), 'specks_removed': removed}
    if islands:
        info['error'] = ('the white area is split into separate pieces; every part must join the main body. '
                         'Connect them with bridges, enlarge them until they overlap, or drop them')
        info['islands'] = islands
        return out, info
    eroded = np.asarray(out.point(lambda v: 255 if v > 127 else 0).filter(ImageFilter.MinFilter(NECK_PX)), dtype=np.uint8)
    parts = label_runs(eroded > 127)
    # Thin tips (crown points, antennas) also detach under erosion but are harmless; only a real neck
    # leaves a sizeable second part behind.
    if len(parts) > 1 and parts[1][0] >= 0.02 * parts[0][0]:
        info['warning'] = (f'thin neck: some part is narrower than {NECK_PX}px (~2.5% of the canvas) and may break '
                           'or warp in production; widen the joints')
    return out, info


def mask_report(img, out, keep_largest=False):
    img, info = connectivity(img, keep_largest)
    a = np.asarray(img, dtype=np.float32) / 255
    ys, xs = np.nonzero(a > 0.5)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
    if 'error' in info:
        bad = re.sub(r'(\.png)?$', '.invalid.png', out, count=1)
        img.save(bad)
        report(out=None, preview=bad, **info)
        sys.exit(2)
    img.save(out)
    report(out=out, size=img.size, white_area_pct=round(float(a.mean() * 100), 1), bbox=bbox, **info)


# Same parameters as the shape library on coindesign.online/get-started (shapeGen.ts GEOMETRIC_PRESETS).
PRESETS = {
    'round-coin': dict(kind='circle'),
    'scalloped-coin': dict(kind='scallop', count=16, depth=0.45),
    'hex-coin': dict(kind='polygon', count=6, round=0.12),
    'octagon-coin': dict(kind='polygon', count=8, round=0.1),
    'star-coin': dict(kind='star', count=5, depth=0.5, round=0.25),
    'gear-coin': dict(kind='gear', count=14, depth=0.45, round=0.3),
    'dog-tag': dict(kind='rect', aspect=0.66, round=0.75, hole='top', hole_size=4.5),
    'round-keychain': dict(kind='circle', hole='top', hole_size=5),
    'tag-keychain': dict(kind='rect', aspect=0.5, round=0.5, hole='top', hole_size=5),
    'round-magnet': dict(kind='circle'),
    'postcard-magnet': dict(kind='rect', aspect=1.5, round=0.12),
    'trading-card': dict(kind='rect', aspect=63 / 88, round=0.12),
    'member-card': dict(kind='rect', aspect=85.6 / 54, round=0.16),
    'square-card': dict(kind='rect', aspect=1, round=0.2),
    'hex-card': dict(kind='polygon', count=6, round=0.05),
    'octagon-card': dict(kind='polygon', count=8, round=0.02),
    'oval-card': dict(kind='circle', aspect=0.72),
    'tag-card': dict(kind='rect', aspect=0.58, round=0.3, hole='top', hole_size=3.5),
    'round-pin': dict(kind='circle'),
    'diamond-pin': dict(kind='polygon', count=4, round=0.15, point_top=True),
    'classic-bookmark': dict(kind='rect', aspect=0.25, round=0.35, hole='top', hole_size=2.5),
    'round-pet-tag': dict(kind='circle', hole='top', hole_size=5.5),
    'scalloped-pet-tag': dict(kind='scallop', count=12, depth=0.5, hole='top', hole_size=5.5),
    'round-ball-marker': dict(kind='circle'),
    'scalloped-ball-marker': dict(kind='scallop', count=10, depth=0.5),
    'round-patch': dict(kind='circle'),
    'rect-patch': dict(kind='rect', aspect=1.4, round=0.35),
    'oval-patch': dict(kind='circle', aspect=1.35),
}
SHAPE_DEFAULTS = dict(kind=None, count=6, depth=0.4, round=0.2, aspect=1, hole='none', hole_size=5, point_top=False)


def cmd_shape(a):
    if a.preset:
        if a.preset not in PRESETS:
            raise SystemExit(f'unknown preset {a.preset}; choose from: {", ".join(PRESETS)}')
        for k, v in {**SHAPE_DEFAULTS, **PRESETS[a.preset]}.items():
            setattr(a, k, v)
    if not a.kind:
        raise SystemExit('give --kind or --preset')
    pts = fit(outline(a.kind, a.count, a.depth, a.round, a.aspect, a.point_top))
    holes = []
    if a.hole != 'none':
        cx, cy = top_hole(pts, a.hole_size) if a.hole == 'top' else (50, 50)
        holes.append((cx, cy, a.hole_size))
    mask_report(render_mask([pts], holes), a.out)


def parse_holes(items):
    return [tuple(float(v) for v in h.split(',')) for h in items or []]


def parse_points(s):
    pts = [tuple(float(v) for v in p.split(',')) for p in s.split()]
    if len(pts) < 3:
        raise SystemExit('each outline needs at least 3 points')
    return pts


def cmd_polygon(a):
    outlines = [parse_points(s) for s in a.points]
    hole_polys = [parse_points(s) for s in a.hole_points or []]
    # One transform for everything, fitted to the union of all outlines, so parts keep their relative layout.
    allp = [p for o in outlines for p in o]
    xs = [p[0] for p in allp]
    ys = [p[1] for p in allp]
    scale = (100 - MARGIN * 2) / max(max(xs) - min(xs), max(ys) - min(ys))
    ox = 50 - (min(xs) + max(xs)) / 2 * scale
    oy = 50 - (min(ys) + max(ys)) / 2 * scale
    tf = lambda pts: [(x * scale + ox, y * scale + oy) for x, y in pts]
    holes = [(cx * scale + ox, cy * scale + oy, r * scale) for cx, cy, r in parse_holes(a.hole)]
    mask_report(render_mask([tf(o) for o in outlines], holes, [tf(h) for h in hole_polys]), a.out)


def cmd_svgpath(a):
    """Even-odd fill of M/L/H/V/Z subpaths (absolute or relative). Curves are not supported: sample them as L points."""
    tokens = re.findall(r'[MmLlHhVvZz]|-?\d*\.?\d+(?:e-?\d+)?', a.path)
    subpaths, cur, cmd, x, y, i = [], [], None, 0.0, 0.0, 0
    while i < len(tokens):
        t = tokens[i]
        if t.isalpha():
            cmd = t
            i += 1
            if cmd in 'Zz':
                if cur:
                    subpaths.append(cur)
                    x, y = cur[0]
                cur = []
            continue
        if cmd in 'MmLl':
            dx, dy = float(tokens[i]), float(tokens[i + 1])
            i += 2
            x, y = (x + dx, y + dy) if cmd.islower() else (dx, dy)
            if cmd in 'Mm' and cur:
                subpaths.append(cur)
                cur = []
            cur.append((x, y))
            cmd = {'M': 'L', 'm': 'l'}.get(cmd, cmd)
        elif cmd in 'Hh':
            v = float(tokens[i]); i += 1
            x = x + v if cmd == 'h' else v
            cur.append((x, y))
        elif cmd in 'Vv':
            v = float(tokens[i]); i += 1
            y = y + v if cmd == 'v' else v
            cur.append((x, y))
        else:
            raise SystemExit(f'unsupported path command: {cmd}')
    if cur:
        subpaths.append(cur)
    n = SIZE * SS
    k = n / 100
    acc = np.zeros((n, n), dtype=np.uint8)
    for sp in subpaths:
        layer = Image.new('1', (n, n), 0)
        ImageDraw.Draw(layer).polygon([(px * k, py * k) for px, py in sp], fill=1)
        acc ^= np.asarray(layer, dtype=np.uint8)
    img = Image.fromarray(acc * 255).resize((SIZE, SIZE), Image.LANCZOS)
    mask_report(img, a.out)


def load_mask(path):
    m = Image.open(path)
    if m.size != (SIZE, SIZE):
        m = m.resize((SIZE, SIZE), Image.LANCZOS)
    return np.asarray(m.convert('L'), dtype=np.float32) / 255


def cmd_normalize(a):
    """Accepts white-on-black or a transparent PNG; output is a centred 1024 white-on-black mask."""
    im = Image.open(a.inp)
    rgba = np.asarray(im.convert('RGBA'), dtype=np.float32) / 255
    alpha = rgba[..., 3]
    if (alpha < 0.98).mean() > 0.02:
        val = alpha  # transparent PNG: opaque area is the shape
    else:
        val = rgba[..., :3].mean(axis=2)
        if val[0, :].mean() > 0.5 and val[:, 0].mean() > 0.5:
            val = 1 - val  # black shape on white: invert
    val = np.clip((val - 0.5) * 6 + 0.5, 0, 1)  # push greys to black/white, keep a soft edge
    src = Image.fromarray((val * 255).astype(np.uint8))
    ys, xs = np.nonzero(val > 0.5)
    if not len(xs):
        raise SystemExit('mask is empty')
    src = src.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    span = SIZE * (100 - MARGIN * 2) / 100
    s = span / max(src.size)
    src = src.resize((max(1, round(src.width * s)), max(1, round(src.height * s))), Image.LANCZOS)
    out = Image.new('L', (SIZE, SIZE), 0)
    out.paste(src, ((SIZE - src.width) // 2, (SIZE - src.height) // 2))
    mask_report(out, a.out, a.keep_largest)


# ---------------------------------------------------------------- cutting

def content_box(rgb, alpha):
    """Box of pixels that are neither transparent nor near-black (same rule as the get-started cut tool)."""
    hit = (alpha > 16 / 255) & (rgb.max(axis=2) > 28 / 255)
    ys, xs = np.nonzero(hit)
    if not len(xs):
        return None
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def fit_to_mask(path, mask, gray=False, mode='mask-only'):
    """Load artwork and optionally refit it. mask-only never changes pixel geometry."""
    im = Image.open(path).convert('RGBA')
    if im.size != (SIZE, SIZE):
        raise SystemExit(f'{path}: expected {SIZE}x{SIZE}; got {im.width}x{im.height}. '
                         'Resize/recompose explicitly before masking; automatic resizing is disabled.')
    px = np.asarray(im, dtype=np.float32) / 255
    rgb, alpha = px[..., :3], px[..., 3]
    ys, xs = np.nonzero(mask > 0.5)
    mb = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)
    leak = float(((rgb.max(axis=2) > 40 / 255) & (alpha > 0.5) & (mask < 0.02)).sum() / max(1, (mask < 0.02).sum()) * 100)
    cb = content_box(rgb, alpha)
    info = {'mode': mode, 'refit': False, 'leak_outside_pct_before_cut': round(leak, 2)}

    if mode == 'auto-fit' and cb is not None:
        sw = (mb[2] - mb[0]) / (cb[2] - cb[0])
        sh = (mb[3] - mb[1]) / (cb[3] - cb[1])
        scale = min(sw, sh)
        dx = (mb[0] + mb[2]) / 2 - (cb[0] + cb[2]) / 2 * scale
        dy = (mb[1] + mb[3]) / 2 - (cb[1] + cb[3]) / 2 * scale
        off = max(abs((mb[0] + mb[2]) / 2 - (cb[0] + cb[2]) / 2), abs((mb[1] + mb[3]) / 2 - (cb[1] + cb[3]) / 2))
        close = abs(scale - 1) < 0.01 and off < 4
        sane = 0.85 < scale < 1.18 and leak < 15
        if not close and sane:
            im = im.transform((SIZE, SIZE), Image.AFFINE,
                              (1 / scale, 0, -dx / scale, 0, 1 / scale, -dy / scale),
                              Image.BICUBIC, fillcolor=(0, 0, 0, 255))
            px = np.asarray(im, dtype=np.float32) / 255
            info.update(refit=True, scale=round(scale, 3), shift_px=[round(dx, 1), round(dy, 1)])
        elif not sane:
            info['warning'] = 'artwork does not match the mask; do not force-fit; review or regenerate'
    elif mode == 'mask-only':
        info['geometry_changed'] = False

    inner = mask > 0.5
    dark = (px[..., :3].max(axis=2) < 28 / 255) | (px[..., 3] < 0.1)
    info['empty_inside_pct'] = round(float((dark & inner).sum() / max(1, inner.sum()) * 100), 1)
    return px, info


def cmd_cut(a):
    mask = load_mask(a.mask)
    px, info = fit_to_mask(a.art, mask, mode=a.mode)
    rgb = px[..., :3]
    alpha = mask * px[..., 3]
    Image.fromarray((np.dstack([rgb, alpha]) * 255).round().astype(np.uint8), 'RGBA').save(a.out)
    if a.black:
        # Composite on pure black; preserve RGB values only where the final alpha is visible.
        black = rgb * alpha[..., None]
        Image.fromarray((black * 255).round().astype(np.uint8), 'RGB').save(a.black)
    if info['empty_inside_pct'] > 12:
        info.setdefault('warning', 'large black/empty areas inside the shape; review artwork coverage')
    report(out=a.out, black=a.black, **info)


def cmd_depth(a):
    mask = load_mask(a.mask)
    px, info = fit_to_mask(a.depth, mask, gray=True, mode=a.mode)
    g = px[..., :3] @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    g = g * px[..., 3] * mask
    Image.fromarray((g * 255).round().astype(np.uint8), 'L').save(a.out)
    inner = mask > 0.5
    info.pop('empty_inside_pct', None)
    info['inside_min_max'] = [int(g[inner].min() * 255), int(g[inner].max() * 255)]
    if info['inside_min_max'][1] < 128:
        info.setdefault('warning', 'depth map is very dark; highest areas should approach white')
    report(out=a.out, **info)


def cmd_background(a):
    im = Image.open(a.inp).convert('RGB')
    tw, th = BG_SIZE
    s = max(tw / im.width, th / im.height)  # cover, then centre-crop
    im = im.resize((math.ceil(im.width * s), math.ceil(im.height * s)), Image.LANCZOS)
    l = (im.width - tw) // 2
    t = (im.height - th) // 2
    im.crop((l, t, l + tw, t + th)).save(a.out)
    report(out=a.out, size=[tw, th])


def cmd_check(a):
    mask = load_mask(a.mask)
    vals = np.unique((mask * 255).round())
    _, conn = connectivity(Image.fromarray((mask * 255).round().astype(np.uint8)))
    rows = [{'file': a.mask, 'size': [SIZE, SIZE], 'grey_levels': int(len(vals)), **conn}]
    for f in a.files:
        im = Image.open(f)
        row = {'file': f, 'size': list(im.size), 'mode': im.mode}
        if im.size == (SIZE, SIZE):
            arr = np.asarray(im.convert('RGBA'), dtype=np.float32) / 255
            vis = arr[..., :3].max(axis=2) * arr[..., 3]
            row['visible_outside_mask_pct'] = round(float(((vis > 0.02) & (mask < 0.02)).sum() / max(1, (mask < 0.02).sum()) * 100), 3)
        rows.append(row)
    report(files=rows)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)

    s = sub.add_parser('shape')
    s.add_argument('--preset', help='a geometric shape from the CoinDesign library, e.g. round-coin, trading-card')
    s.add_argument('--kind')
    s.add_argument('--count', type=float, default=6)
    s.add_argument('--depth', type=float, default=0.4)
    s.add_argument('--round', type=float, default=0.2)
    s.add_argument('--aspect', type=float, default=1)
    s.add_argument('--hole', default='none', choices=['none', 'top', 'center'])
    s.add_argument('--hole-size', type=float, default=5)
    s.add_argument('--point-top', action='store_true')
    s.add_argument('--out', required=True)

    s = sub.add_parser('polygon')
    s.add_argument('--points', action='append', required=True)
    s.add_argument('--hole', action='append')
    s.add_argument('--hole-points', action='append')
    s.add_argument('--out', required=True)

    s = sub.add_parser('svgpath')
    s.add_argument('--path', required=True)
    s.add_argument('--out', required=True)

    s = sub.add_parser('normalize')
    s.add_argument('--in', dest='inp', required=True)
    s.add_argument('--out', required=True)
    s.add_argument('--keep-largest', action='store_true', help='drop every island except the largest (ask the user first)')

    s = sub.add_parser('cut')
    s.add_argument('--art', required=True)
    s.add_argument('--mask', required=True)
    s.add_argument('--out', required=True)
    s.add_argument('--black', help='also write a black-background copy (input for the depth step)')
    s.add_argument('--mode', choices=['mask-only', 'auto-fit'], default='mask-only',
                   help='mask-only preserves exact pixel geometry (default); auto-fit applies legacy content-box alignment')

    s = sub.add_parser('depth')
    s.add_argument('--depth', required=True)
    s.add_argument('--mask', required=True)
    s.add_argument('--out', required=True)
    s.add_argument('--mode', choices=['mask-only', 'auto-fit'], default='mask-only',
                   help='mask-only preserves exact pixel geometry (default); auto-fit applies legacy content-box alignment')

    s = sub.add_parser('background')
    s.add_argument('--in', dest='inp', required=True)
    s.add_argument('--out', required=True)

    s = sub.add_parser('check')
    s.add_argument('--mask', required=True)
    s.add_argument('--files', nargs='+', required=True)

    a = p.parse_args()
    {'shape': cmd_shape, 'polygon': cmd_polygon, 'svgpath': cmd_svgpath, 'normalize': cmd_normalize, 'cut': cmd_cut,
     'depth': cmd_depth, 'background': cmd_background, 'check': cmd_check}[a.cmd](a)


if __name__ == '__main__':
    sys.exit(main())
