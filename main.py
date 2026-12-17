#!/usr/bin/env python3
"""Sleepy owl barista pouring a hilariously crooked heart latte art.

Pure stdlib. Draws at 2x and downsamples for smooth edges.
Writes entry.png to $MAKEFUN_OUTPUT_DIR or /output.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2
CW, CH = W * SS, H * SS
buf = bytearray(CW * CH * 3)


def clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


def blend(x, y, color, alpha=1.0):
    if x < 0 or y < 0 or x >= CW or y >= CH:
        return
    i = (y * CW + x) * 3
    if alpha >= 1.0:
        buf[i], buf[i + 1], buf[i + 2] = color
    else:
        a = alpha
        buf[i] = clamp(buf[i] * (1 - a) + color[0] * a)
        buf[i + 1] = clamp(buf[i + 1] * (1 - a) + color[1] * a)
        buf[i + 2] = clamp(buf[i + 2] * (1 - a) + color[2] * a)


def S(v):
    return v * SS


_tables = {}


def fill_span(y, x0, x1, color, alpha=1.0):
    """Fill horizontal span [x0, x1] on row y (canvas coords), C-speed."""
    if y < 0 or y >= CH:
        return
    x0 = max(0, int(x0))
    x1 = min(CW - 1, int(x1))
    if x1 < x0:
        return
    base = y * CW * 3
    n = x1 - x0 + 1
    if alpha >= 1.0:
        buf[base + 3 * x0:base + 3 * (x1 + 1)] = bytes(color) * n
    elif alpha > 0.0:
        key = (color, round(alpha, 3))
        tables = _tables.get(key)
        if tables is None:
            tables = [bytes(clamp(i * (1 - alpha) + color[ch] * alpha)
                            for i in range(256)) for ch in range(3)]
            _tables[key] = tables
        for ch in range(3):
            start = base + 3 * x0 + ch
            stop = base + 3 * (x1 + 1)
            buf[start:stop:3] = bytes(buf[start:stop:3]).translate(tables[ch])


def rect(x0, y0, x1, y1, color, alpha=1.0):
    for y in range(int(S(y0)), int(S(y1))):
        fill_span(y, S(x0), S(x1) - 1, color, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
    cx, cy, rx, ry = S(cx), S(cy), S(rx), S(ry)
    if rot == 0.0:
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) > 1.0:
                continue
            dx = rx * math.sqrt(1.0 - t * t)
            fill_span(y, cx - dx, cx + dx, color, alpha)
        return
    cr, sr = math.cos(rot), math.sin(rot)
    ext = max(rx, ry) + 2
    for y in range(int(cy - ext), int(cy + ext) + 1):
        for x in range(int(cx - ext), int(cx + ext) + 1):
            dx, dy = x - cx, y - cy
            u = dx * cr + dy * sr
            v = -dx * sr + dy * cr
            if (u / rx) ** 2 + (v / ry) ** 2 <= 1.0:
                blend(x, y, color, alpha)


def polygon(points, color, alpha=1.0):
    pts = [(S(x), S(y)) for x, y in points]
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys)), int(max(ys))
    n = len(pts)
    for y in range(y0, y1 + 1):
        nodes = []
        for i in range(n):
            x1, yy1 = pts[i]
            x2, yy2 = pts[(i + 1) % n]
            if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                nodes.append(x1 + (y - yy1) / (yy2 - yy1) * (x2 - x1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            fill_span(y, nodes[i], nodes[i + 1], color, alpha)


def capsule(x1, y1, x2, y2, r, color, alpha=1.0):
    x1, y1, x2, y2, r = S(x1), S(y1), S(x2), S(y2), S(r)
    minx, maxx = int(min(x1, x2) - r - 1), int(max(x1, x2) + r + 1)
    miny, maxy = int(min(y1, y2) - r - 1), int(max(y1, y2) + r + 1)
    dx, dy = x2 - x1, y2 - y1
    length2 = dx * dx + dy * dy or 1
    for y in range(miny, maxy + 1):
        for x in range(minx, maxx + 1):
            t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / length2))
            px, py = x1 + t * dx, y1 + t * dy
            if (x - px) ** 2 + (y - py) ** 2 <= r * r:
                blend(x, y, color, alpha)


def polyline(points, r, color, alpha=1.0):
    for a, b in zip(points, points[1:]):
        capsule(a[0], a[1], b[0], b[1], r, color, alpha)


def arc(cx, cy, rx, ry, a0, a1, r, color, alpha=1.0, steps=60):
    pts = []
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        pts.append((cx + rx * math.cos(t), cy + ry * math.sin(t)))
    polyline(pts, r, color, alpha)


def heart_points(cx, cy, scale, skew=0.0, bend=0.0, squash=1.0, rot=0.0):
    """Parametric heart, deliberately deformed: skew, bent tip, tilt."""
    pts = []
    cr, sr = math.cos(rot), math.sin(rot)
    for i in range(140):
        t = 2 * math.pi * i / 140
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        # deform: right lobe shrinks and droops, left lobe balloons
        if x > 0:
            x *= 0.52
            y = y * 0.78 - 2.2
        else:
            x *= 1.22
        bend_amt = bend * max(0.0, (-y - 4) / 13.0) ** 2
        hx = (x + skew * (-y) * 0.12 + bend_amt) * scale
        hy = -y * scale
        # tilt in plane, then squash for the coffee-surface perspective
        pts.append((cx + hx * cr - hy * sr,
                    cy + (hx * sr + hy * cr) * squash))
    return pts


def draw():
    # ---- warm cafe background: vertical gradient ----
    top = (62, 38, 54)
    mid = (122, 66, 62)
    bot = (74, 42, 44)
    for y in range(CH):
        t = y / CH
        if t < 0.55:
            k = t / 0.55
            c = tuple(clamp(top[i] + (mid[i] - top[i]) * k) for i in range(3))
        else:
            k = (t - 0.55) / 0.45
            c = tuple(clamp(mid[i] + (bot[i] - mid[i]) * k) for i in range(3))
        row = bytes(c) * CW
        buf[y * CW * 3:(y + 1) * CW * 3] = row

    # soft warm glow behind owl: one broad, barely-there wash
    ellipse(430, 440, 460, 420, (255, 190, 110), 0.07)
    ellipse(430, 440, 320, 295, (255, 200, 125), 0.06)

    # arched window, upper left, night blue with moon + stars
    polygon([(70, 470), (70, 210), (120, 110), (220, 70), (320, 110), (360, 210), (360, 470)],
            (38, 44, 78))
    polygon([(92, 470), (92, 218), (136, 132), (220, 94), (304, 132), (338, 218), (338, 470)],
            (52, 62, 105))
    ellipse(268, 185, 42, 42, (250, 232, 170))
    ellipse(248, 172, 38, 38, (52, 62, 105))
    for sx, sy, sr in [(140, 170, 5), (185, 250, 4), (130, 330, 4), (300, 300, 5),
                       (225, 140, 3), (165, 410, 4), (305, 400, 3)]:
        ellipse(sx, sy, sr, sr, (255, 244, 200), 0.9)
    rect(206, 96, 220, 470, (38, 44, 78))
    rect(92, 292, 338, 306, (38, 44, 78))
    rect(56, 462, 374, 486, (96, 58, 44))

    # shelf with jars, upper right
    rect(690, 238, 985, 258, (96, 58, 44))
    for jx, jc, jh in [(716, (196, 120, 84), 74), (790, (120, 164, 150), 92),
                       (868, (214, 170, 96), 66), (932, (168, 104, 116), 84)]:
        rect(jx, 238 - jh, jx + 48, 238, jc)
        rect(jx - 3, 238 - jh - 12, jx + 51, 238 - jh, (70, 44, 40))
        ellipse(jx + 24, 238 - jh // 2, 13, 17, (255, 240, 210), 0.35)

    # hanging lamps
    for lx, ly in [(520, 96), (880, 70)]:
        capsule(lx, 0, lx, ly, 3, (40, 28, 34))
        polygon([(lx - 52, ly + 44), (lx + 52, ly + 44), (lx + 22, ly), (lx - 22, ly)],
                (214, 138, 72))
        ellipse(lx, ly + 52, 20, 13, (255, 226, 150))
        ellipse(lx, ly + 90, 90, 60, (255, 205, 120), 0.10)

    # bunting across the top
    bunt_cols = [(222, 128, 96), (240, 196, 110), (128, 178, 160), (206, 120, 140)]
    pts = []
    for i in range(41):
        x = 380 + i * (630 / 40)
        y = 36 + 46 * math.sin(math.pi * i / 40)
        pts.append((x, y))
    polyline(pts, 2.5, (50, 34, 40), 0.8)
    for i in range(9):
        x = 420 + i * 68
        y = 36 + 46 * math.sin(math.pi * (x - 380) / 630)
        polygon([(x, y), (x + 40, y + 4), (x + 18, y + 44)], bunt_cols[i % 4], 0.95)

    # counter
    rect(0, 800, 1024, 1024, (104, 62, 44))
    rect(0, 800, 1024, 824, (140, 88, 58))
    for i in range(6):
        rect(0, 856 + i * 30, 1024, 860 + i * 30, (88, 52, 38), 0.55)
    ellipse(512, 838, 470, 34, (60, 34, 30), 0.35)

    # ================= OWL =================
    # tail feathers peeking left
    polygon([(215, 700), (130, 800), (205, 815), (255, 740)], (104, 70, 52))
    polygon([(245, 730), (185, 835), (255, 830), (285, 760)], (88, 58, 44))

    # ear tufts
    polygon([(268, 300), (232, 168), (330, 238)], (120, 82, 58))
    polygon([(552, 300), (592, 168), (492, 238)], (120, 82, 58))
    polygon([(282, 282), (262, 205), (322, 248)], (150, 106, 72))
    polygon([(540, 282), (562, 205), (502, 248)], (150, 106, 72))

    # body: big round
    ellipse(412, 540, 225, 285, (146, 100, 68))
    ellipse(412, 540, 225, 285, (0, 0, 0), 0.0)
    # body shading: darker lower rim, lighter top-left
    ellipse(412, 585, 212, 240, (128, 86, 58), 0.55)
    ellipse(340, 400, 150, 165, (172, 122, 84), 0.55)
    # belly
    ellipse(412, 640, 142, 185, (243, 222, 188))
    ellipse(412, 665, 128, 160, (250, 233, 203))
    # belly feather scallops
    for row in range(4):
        for col in range(3):
            fx = 348 + col * 64 + (32 if row % 2 else 0)
            fy = 585 + row * 58
            if ((fx - 412) / 125) ** 2 + ((fy - 660) / 155) ** 2 < 0.85:
                arc(fx, fy, 26, 18, 0.15 * math.pi, 0.85 * math.pi, 4,
                    (214, 182, 140), 0.8, steps=24)

    # face disc
    ellipse(412, 385, 168, 148, (238, 210, 172))
    ellipse(412, 378, 152, 134, (247, 225, 190))

    # sleepy eyes: big amber, heavy lids covering top 60%
    for ex in (348, 476):
        ellipse(ex, 382, 52, 58, (255, 250, 238))          # eye white rim
        ellipse(ex, 388, 44, 50, (232, 158, 62))           # iris
        ellipse(ex, 396, 24, 30, (52, 34, 30))             # pupil, looking down
        ellipse(ex - 9, 384, 8, 10, (255, 255, 255), 0.95)  # glint
        # heavy eyelid
        polygon([(ex - 56, 382), (ex - 50, 330), (ex - 20, 316), (ex + 24, 316),
                 (ex + 52, 334), (ex + 56, 382), (ex + 30, 368), (ex, 374),
                 (ex - 32, 368)], (196, 148, 104))
        # lid crease line (closed-eye curve)
        arc(ex, 366, 48, 26, 0.08 * math.pi, 0.92 * math.pi, 5, (96, 62, 44), steps=40)
        # under-eye sleepy bag
        arc(ex, 428, 34, 16, 0.15 * math.pi, 0.85 * math.pi, 3.5,
            (206, 168, 126), 0.85, steps=30)
    # droopy brows
    polyline([(302, 318), (348, 306), (394, 320)], 7, (110, 76, 52))
    polyline([(432, 320), (478, 306), (524, 318)], 7, (110, 76, 52))

    # tiny beak, slightly open yawn-ish
    polygon([(388, 438), (436, 438), (412, 472)], (238, 140, 64))
    polygon([(396, 440), (428, 440), (412, 462)], (214, 112, 52))
    # blush
    ellipse(292, 448, 34, 20, (240, 150, 130), 0.55, rot=-0.25)
    ellipse(534, 448, 34, 20, (240, 150, 130), 0.55, rot=0.25)

    # head tilt nod marks: little sleep bubbles near tuft
    for bx, by, br, ba in [(618, 250, 13, 0.75), (652, 205, 19, 0.6), (698, 148, 27, 0.45)]:
        ellipse(bx, by, br, br, (210, 228, 245), ba)
        ellipse(bx - br // 3, by - br // 3, max(3, br // 3), max(3, br // 3),
                (255, 255, 255), ba)

    # apron over belly: bib + skirt + pocket + strap
    polygon([(330, 560), (494, 560), (530, 820), (294, 820)], (88, 150, 146))
    polygon([(330, 560), (494, 560), (506, 660), (318, 660)], (102, 168, 162))
    rect(318, 648, 506, 664, (66, 118, 114))
    capsule(352, 562, 376, 512, 11, (88, 150, 146))
    capsule(472, 562, 448, 512, 11, (88, 150, 146))
    # pocket with a spoon
    polygon([(362, 700), (462, 700), (452, 782), (372, 782)], (70, 128, 124))
    polyline([(362, 700), (462, 700), (452, 782), (372, 782), (362, 700)], 4, (240, 230, 200), 0.8)
    capsule(438, 706, 458, 656, 6, (196, 200, 206))
    ellipse(462, 646, 13, 17, (214, 218, 224), rot=0.4)
    # apron heart badge (small, straight — contrast with the crooked one)
    polygon(heart_points(412, 606, 1.15, skew=0, bend=0), (240, 140, 120))

    # left wing resting on counter, droopy
    ellipse(218, 640, 62, 150, (124, 84, 56), rot=0.35)
    ellipse(205, 700, 46, 105, (108, 72, 48), rot=0.35)
    for i in range(3):
        arc(196 + i * 14, 742 - i * 6, 20, 44, 0.1 * math.pi, 0.9 * math.pi, 4,
            (84, 56, 40), 0.7, steps=24)
    # feet on counter
    for fx in (340, 484):
        for toe in (-26, 0, 26):
            capsule(fx + toe, 828, fx + toe * 1.35, 856, 10, (238, 150, 72))

    # right wing reaching out holding the pitcher (drawn before pitcher)
    ellipse(610, 585, 130, 58, (132, 90, 60), rot=-0.42)
    ellipse(655, 552, 95, 44, (146, 100, 68), rot=-0.42)
    for i in range(3):
        arc(640 + i * 26, 540 - i * 12, 34, 16, math.pi * 0.9, math.pi * 1.75, 4,
            (102, 68, 46), 0.65, steps=24)

    # ================= MUG (foreground right) =================
    # saucer
    ellipse(742, 952, 252, 42, (66, 40, 38), 0.45)
    ellipse(742, 938, 238, 40, (236, 224, 204))
    ellipse(742, 934, 190, 30, (218, 202, 180))
    # handle (behind body edge)
    arc(928, 812, 72, 92, -0.55 * math.pi, 0.62 * math.pi, 30, (196, 84, 74))
    arc(928, 812, 72, 92, -0.55 * math.pi, 0.62 * math.pi, 15, (222, 110, 94))
    # mug body
    polygon([(540, 700), (944, 700), (918, 900), (880, 938), (604, 938), (566, 900)],
            (216, 96, 82))
    polygon([(540, 700), (660, 700), (640, 938), (604, 938), (566, 900)],
            (232, 124, 104), 0.85)
    polygon([(850, 700), (944, 700), (918, 900), (880, 938), (840, 938)],
            (188, 76, 66), 0.9)
    # mug stripe + dots
    rect(556, 856, 928, 878, (250, 232, 200), 0.9)
    for dx in range(600, 900, 56):
        ellipse(dx, 800, 11, 11, (250, 232, 200), 0.85)
    # rim + coffee surface (deep ellipse so the latte art reads big)
    ellipse(742, 700, 206, 76, (250, 240, 222))
    ellipse(742, 700, 190, 67, (92, 52, 34))
    ellipse(742, 698, 180, 61, (116, 68, 40))
    # crema swirls
    arc(648, 688, 96, 38, math.pi * 1.05, math.pi * 1.7, 7, (168, 112, 66), 0.8, steps=40)
    arc(838, 716, 84, 32, math.pi * 0.05, math.pi * 0.6, 7, (168, 112, 66), 0.8, steps=40)

    # THE crooked heart: huge left lobe, tiny droopy right lobe,
    # tip bent hard sideways, whole thing tilted — the comic payoff
    heart = heart_points(750, 702, 7.9, skew=0.7, bend=-6.5, squash=0.38, rot=-0.20)
    # soft shadow under heart
    polygon([(x + 6, y + 6) for x, y in heart], (70, 40, 26), 0.55)
    polygon(heart, (252, 240, 220))
    # inner echo, even more lopsided
    polygon(heart_points(742, 700, 5.1, skew=0.9, bend=-7.5, squash=0.38, rot=-0.27),
            (233, 199, 160))
    # stray milk blobs escaping the heart (comedy)
    ellipse(872, 672, 20, 10, (252, 240, 220), rot=0.3)
    ellipse(898, 688, 11, 6, (252, 240, 220), rot=0.3)
    ellipse(606, 730, 14, 7, (252, 240, 220), rot=-0.2)

    # ================= PITCHER + MILK STREAM =================
    # stream first (from the spout tip, above coffee)
    stream = [(844, 472), (838, 530), (846, 590), (834, 645), (838, 688)]
    polyline(stream, 8, (255, 250, 238), 0.95)
    polyline(stream, 4, (255, 255, 252))
    ellipse(838, 692, 24, 9, (255, 250, 238), 0.9)
    for dx, dy in [(-32, -16), (30, -22), (-20, -38), (22, -44)]:
        ellipse(838 + dx, 690 + dy, 5, 7, (255, 250, 238), 0.9)

    # pitcher body, tilted toward mug
    polygon([(688, 452), (812, 420), (838, 470), (812, 548), (770, 576),
             (706, 560), (682, 508)], (198, 204, 212))
    polygon([(688, 452), (740, 440), (736, 566), (706, 560), (682, 508)],
            (226, 232, 238), 0.9)
    polygon([(786, 428), (812, 420), (838, 470), (812, 548), (786, 562)],
            (164, 172, 182), 0.9)
    # spout lip pointing down-right at the stream
    polygon([(812, 420), (856, 452), (824, 486), (800, 452)], (210, 216, 224))
    polygon([(830, 448), (856, 452), (828, 478)], (240, 244, 248))
    # milk surface inside pitcher mouth
    ellipse(752, 438, 62, 17, (255, 250, 238), rot=-0.24)
    arc(752, 438, 62, 17, math.pi * 1.02, math.pi * 1.98, 4, (150, 158, 168), steps=40)
    # handle on left, wing tip gripping it
    arc(672, 500, 40, 52, math.pi * 0.45, math.pi * 1.62, 13, (170, 178, 188))
    ellipse(700, 540, 42, 30, (146, 100, 68), rot=-0.5)
    ellipse(716, 524, 30, 20, (160, 112, 76), rot=-0.5)
    for i in range(3):
        capsule(690 + i * 16, 552 - i * 4, 706 + i * 16, 532 - i * 4, 5, (110, 74, 50))

    # steam curls rising left of the stream (thin + translucent,
    # so they never compete with the solid milk stream)
    for sx, phase, alpha in [(592, 0.0, 0.38), (660, 1.4, 0.48)]:
        pts = []
        for i in range(31):
            t = i / 30
            pts.append((sx + 22 * math.sin(phase + t * 4.6), 660 - t * 155))
        polyline(pts, 7, (255, 246, 232), alpha * 0.4)
        polyline(pts, 3.2, (255, 250, 240), alpha)

    # scattered coffee beans on counter
    for bx, by, rot in [(120, 905, 0.5), (180, 945, -0.4), (420, 962, 0.9),
                        (960, 968, 0.3), (70, 960, 1.1)]:
        ellipse(bx, by, 22, 15, (96, 58, 38), rot=rot)
        capsule(bx - 14 * math.cos(rot), by - 14 * math.sin(rot),
                bx + 14 * math.cos(rot), by + 14 * math.sin(rot), 3, (64, 38, 26))

    # vignette
    for i in range(26):
        a = 0.028
        rect(0, 0, 1024, 4 + i * 2, (30, 18, 24), a)
        rect(0, 1020 - i * 2, 1024, 1024, (30, 18, 24), a)
        rect(0, 0, 4 + i * 2, 1024, (30, 18, 24), a)
        rect(1020 - i * 2, 0, 1024, 1024, (30, 18, 24), a)


def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        src_row0 = (2 * y) * CW * 3
        src_row1 = (2 * y + 1) * CW * 3
        dst = y * W * 3
        for x in range(W):
            s0 = src_row0 + 6 * x
            s1 = src_row1 + 6 * x
            d = dst + 3 * x
            out[d] = (buf[s0] + buf[s0 + 3] + buf[s1] + buf[s1 + 3]) >> 2
            out[d + 1] = (buf[s0 + 1] + buf[s0 + 4] + buf[s1 + 1] + buf[s1 + 4]) >> 2
            out[d + 2] = (buf[s0 + 2] + buf[s0 + 5] + buf[s1 + 2] + buf[s1 + 5]) >> 2
    return bytes(out)


def write_png(path, pixels):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        c += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return c

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def main():
    draw()
    pixels = downsample()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    write_png(path, pixels)
    os.chmod(path, 0o644)


if __name__ == "__main__":
    main()
