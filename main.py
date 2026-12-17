#!/usr/bin/env python3
"""World's Worst Alarm Clock: Wake the Cat.

Pure-stdlib cartoon renderer. Draws at 2x and box-downscales for
anti-aliasing, then writes a 1024x1024 PNG with a hand-rolled encoder.
No text or numerals appear anywhere in the picture.
"""
import math
import os
import struct
import zlib

S = 2                      # supersample factor
W = 1024 * S
H = 1024 * S

# palette
INK = (74, 44, 38)
CREAM = (255, 243, 214)
WALL_TOP = (255, 205, 158)
WALL_BOT = (255, 236, 199)
FLOOR_TOP = (196, 132, 84)
FLOOR_BOT = (160, 100, 62)
CAT = (244, 141, 52)
CAT_DARK = (214, 102, 34)
CAT_LIGHT = (255, 190, 110)
BELLY = (255, 226, 178)
PINK = (244, 114, 140)
PINK_SOFT = (252, 183, 196)
RED = (216, 54, 52)
RED_DARK = (170, 36, 40)
GOLD = (250, 190, 60)
GOLD_DARK = (222, 152, 34)
TEAL = (46, 150, 150)
TEAL_DARK = (32, 116, 122)
BLUE = (110, 190, 240)
WHITE = (255, 255, 255)
GREY = (150, 130, 125)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.buf = bytearray(W * H * 3)

    def span(self, y, x0, x1, color):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W, x1)
        if x1 <= x0:
            return
        i = (y * W + x0) * 3
        self.buf[i:i + (x1 - x0) * 3] = bytes(color) * (x1 - x0)

    def rect(self, x, y, w, h, color):
        x0, x1 = int(x * S), int((x + w) * S)
        for yy in range(int(y * S), int((y + h) * S)):
            self.span(yy, x0, x1, color)

    def ellipse(self, cx, cy, rx, ry, color, angle=0.0):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        a = math.radians(angle)
        ca, sa = math.cos(a), math.sin(a)
        reach = math.sqrt(rx * rx + ry * ry)
        y0, y1 = int(cy - reach), int(cy + reach) + 1
        # (ca*dx+sa*dy)^2/rx^2 + (-sa*dx+ca*dy)^2/ry^2 <= 1
        A = (ca / rx) ** 2 + (sa / ry) ** 2
        for y in range(y0, y1):
            dy = y - cy
            B = 2.0 * dy * (ca * sa / rx ** 2 - sa * ca / ry ** 2)
            C = (sa * dy / rx) ** 2 + (ca * dy / ry) ** 2 - 1.0
            disc = B * B - 4.0 * A * C
            if disc < 0:
                continue
            root = math.sqrt(disc)
            x_lo = cx + (-B - root) / (2.0 * A)
            x_hi = cx + (-B + root) / (2.0 * A)
            self.span(y, int(x_lo), int(x_hi) + 1, color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def polygon(self, points, color):
        pts = [(x * S, y * S) for x, y in points]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(y, int(nodes[i]), int(nodes[i + 1]) + 1, color)

    def capsule(self, p1, p2, r, color):
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * r, dx / length * r
        self.polygon([(p1[0] + nx, p1[1] + ny), (p2[0] + nx, p2[1] + ny),
                      (p2[0] - nx, p2[1] - ny), (p1[0] - nx, p1[1] - ny)], color)
        self.circle(p1[0], p1[1], r, color)
        self.circle(p2[0], p2[1], r, color)

    def polyline(self, points, r, color):
        for i in range(len(points) - 1):
            self.capsule(points[i], points[i + 1], r, color)

    def arc(self, cx, cy, rx, ry, a0, a1, r, color):
        steps = max(10, int(abs(a1 - a0) / 3.0))
        pts = []
        for i in range(steps + 1):
            t = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + rx * math.cos(t), cy + ry * math.sin(t)))
        self.polyline(pts, r, color)

    def rounded_rect(self, x, y, w, h, r, color):
        self.rect(x + r, y, w - 2 * r, h, color)
        self.rect(x, y + r, w, h - 2 * r, color)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color)

    # outlined variants -------------------------------------------------
    def o_ellipse(self, cx, cy, rx, ry, color, angle=0.0, ow=6):
        self.ellipse(cx, cy, rx + ow, ry + ow, INK, angle)
        self.ellipse(cx, cy, rx, ry, color, angle)

    def o_circle(self, cx, cy, r, color, ow=6):
        self.o_ellipse(cx, cy, r, r, color, 0.0, ow)

    def o_polygon(self, points, color, ow=5):
        self.polygon(points, color)
        self.polyline(points + [points[0]], ow, INK)

    def o_capsule(self, p1, p2, r, color, ow=6):
        self.capsule(p1, p2, r + ow, INK)
        self.capsule(p1, p2, r, color)

    def o_rounded_rect(self, x, y, w, h, r, color, ow=6):
        self.rounded_rect(x - ow, y - ow, w + 2 * ow, h + 2 * ow, r + ow, INK)
        self.rounded_rect(x, y, w, h, r, color)


def sweat_drop(cv, x, y, r):
    cv.polygon([(x, y - r * 1.7), (x - r * 0.85, y + r * 0.35),
                (x + r * 0.85, y + r * 0.35)], BLUE)
    cv.ellipse(x, y + r * 0.35, r * 0.85, r * 0.75, BLUE)
    cv.ellipse(x - r * 0.3, y + r * 0.15, r * 0.22, r * 0.38, WHITE)


def draw():
    cv = Canvas()

    # ---- room ---------------------------------------------------------
    for y in range(0, 768, 4):
        cv.rect(0, y, 1024, 4, lerp(WALL_TOP, WALL_BOT, y / 768.0))
    for y in range(768, 1024, 4):
        cv.rect(0, y, 1024, 4, lerp(FLOOR_TOP, FLOOR_BOT, (y - 768) / 256.0))
    for x in range(60, 1024, 150):                      # floor plank seams
        cv.capsule((x, 772), (x - 40, 1024), 3, (146, 90, 56))
    cv.rect(0, 756, 1024, 14, (214, 150, 104))          # skirting board

    # bedroom window: deep night outside, crescent moon, sleepy stars
    cv.o_rounded_rect(58, 34, 296, 238, 26, (43, 62, 110))
    cv.ellipse(206, 153, 128, 104, (58, 82, 138))       # night glow, in-frame
    cv.circle(272, 104, 42, (255, 232, 160))            # moon disc
    cv.circle(292, 92, 38, (50, 72, 126))               # bite -> crescent
    for sx, sy, sr in ((112, 84, 13), (178, 140, 10), (104, 196, 11),
                       (214, 216, 9), (316, 196, 10), (152, 246, 8)):
        cv.polygon([(sx, sy - sr), (sx + sr // 3, sy - sr // 3),
                    (sx + sr, sy), (sx + sr // 3, sy + sr // 3),
                    (sx, sy + sr), (sx - sr // 3, sy + sr // 3),
                    (sx - sr, sy), (sx - sr // 3, sy - sr // 3)],
                   (255, 240, 190))
    cv.rect(198, 34, 12, 238, (240, 214, 178))          # window cross bars
    cv.rect(58, 146, 296, 12, (240, 214, 178))
    cv.o_polygon([(58, 34), (118, 34), (96, 272), (58, 272)], PINK, 4)
    cv.o_polygon([(354, 34), (296, 34), (318, 272), (354, 272)], PINK, 4)
    for fy in (80, 140, 200):                           # curtain folds
        cv.capsule((84, fy), (78, fy + 34), 4, (214, 84, 112))
        cv.capsule((330, fy), (336, fy + 34), 4, (214, 84, 112))

    # rug + soft shadows
    cv.o_ellipse(610, 938, 430, 82, TEAL_DARK, 0, 5)
    cv.ellipse(610, 938, 372, 62, TEAL)
    cv.ellipse(610, 938, 290, 44, (84, 176, 172))
    cv.ellipse(258, 838, 190, 30, (150, 92, 58))
    cv.ellipse(690, 902, 330, 34, (26, 104, 110))

    # ---- bed ----------------------------------------------------------
    cv.o_rounded_rect(372, 688, 612, 196, 46, CREAM)
    cv.o_rounded_rect(372, 748, 612, 136, 40, TEAL)
    cv.ellipse(680, 800, 300, 66, (62, 166, 166))       # blanket sheen
    for bx in range(450, 960, 86):                      # blanket dots
        cv.circle(bx, 828, 11, (140, 214, 208))
        cv.circle(bx + 42, 866, 11, (140, 214, 208))
    # big squishy pillow the head is sunk into, scalloped frill peeking out
    for px, py in ((592, 470), (640, 402), (730, 362), (842, 356),
                   (946, 392), (1002, 466), (990, 552)):
        cv.o_circle(px, py, 44, (255, 244, 224), 5)
    cv.o_ellipse(806, 512, 252, 138, (255, 250, 238), -5)
    cv.ellipse(806, 496, 218, 112, WHITE, -5)
    cv.arc(806, 512, 226, 118, 118, 196, 5, (238, 220, 196))  # pillow crease
    cv.arc(806, 512, 226, 118, -16, 62, 5, (238, 220, 196))

    # ---- cat tail (behind body, curling round the front) --------------
    tail = [(948, 700), (986, 782), (940, 852), (838, 876), (742, 862)]
    cv.polyline(tail, 40, INK)
    cv.polyline(tail, 33, CAT)
    for tx, ty in ((972, 812), (896, 864), (792, 868)):
        cv.capsule((tx - 8, ty - 26), (tx + 10, ty + 24), 11, CAT_DARK)

    # ---- cat body -----------------------------------------------------
    cv.o_ellipse(688, 648, 322, 198, CAT, -7)
    cv.ellipse(664, 706, 214, 118, BELLY, -7)
    for sx, sy, ang in ((470, 560, 55), (540, 512, 40), (640, 492, 18),
                        (900, 560, -40), (946, 640, -60)):   # back stripes
        dx = 34 * math.cos(math.radians(ang))
        dy = 34 * math.sin(math.radians(ang))
        cv.capsule((sx - dx, sy - dy), (sx + dx, sy + dy), 13, CAT_DARK)

    # draped front leg, hanging off the bed, utterly limp
    cv.o_capsule((566, 688), (472, 812), 47, CAT)
    cv.o_ellipse(466, 838, 60, 44, CAT_LIGHT, -14)
    for tx in (436, 466, 496):
        cv.capsule((tx, 812), (tx - 4, 842), 4, INK)

    # hind foot with toe beans, kicked out in bliss
    cv.o_ellipse(922, 786, 98, 60, CAT, -18)
    cv.ellipse(934, 792, 40, 28, PINK, -18)
    for tx, ty in ((876, 748), (916, 734), (954, 742)):
        cv.ellipse(tx, ty, 15, 19, PINK, -18)

    # ---- cat head -----------------------------------------------------
    # left ear flopped right over in defeat; right ear still up, but plugged
    cv.o_polygon([(682, 352), (596, 252), (652, 238), (776, 282)], CAT)
    cv.polygon([(676, 326), (630, 266), (660, 262), (738, 292)], PINK_SOFT)
    cv.o_polygon([(852, 282), (962, 196), (968, 356)], CAT)     # right ear
    cv.polygon([(872, 292), (934, 238), (938, 330)], PINK_SOFT)
    cv.o_circle(806, 428, 164, CAT)
    cv.ellipse(806, 486, 104, 78, CAT_LIGHT)                    # muzzle area
    for sx in (756, 806, 856):                                  # forehead stripes
        cv.capsule((sx, 282), (sx + (sx - 806) // 6, 330), 11, CAT_DARK)
    # droopy shut eyes sagging downwards, lashes fluttering not one bit
    cv.arc(736, 416, 42, 30, 14, 166, 8, INK)
    cv.arc(876, 416, 42, 30, 14, 166, 8, INK)
    for ex, flip in ((736, -1), (876, 1)):
        for lx, ly, tilt in ((-38, 24, -14), (-14, 34, -6),
                             (14, 34, 6), (38, 24, 14)):
            cv.capsule((ex + lx, 416 + ly),
                       (ex + lx + tilt + flip * 4, 416 + ly + 20), 5, INK)
    cv.ellipse(684, 492, 34, 20, PINK_SOFT)                     # blush
    cv.ellipse(928, 492, 34, 20, PINK_SOFT)
    cv.o_polygon([(782, 462), (830, 462), (806, 490)], PINK, 4)  # nose
    cv.arc(782, 496, 24, 18, 8, 168, 6, INK)                    # mouth
    cv.arc(830, 496, 24, 18, 12, 172, 6, INK)
    cv.o_ellipse(806, 540, 27, 36, PINK)                        # tongue lolling out
    cv.capsule((806, 516), (806, 562), 4, (214, 84, 112))
    for side in (-1, 1):                                        # whiskers
        for i, dy in enumerate((-16, 4, 24)):
            x0 = 806 + side * 92
            cv.capsule((x0, 478 + dy // 2),
                       (x0 + side * 104, 466 + dy), 4, (120, 80, 64))

    # foam earplugs jammed in both ears: the whole mystery explained
    for px, py, tilt in ((676, 306, -20), (920, 300, 20)):
        cv.o_capsule((px, py), (px + tilt, py - 24), 17, TEAL, 5)
        cv.capsule((px + tilt - 6, py - 30), (px + tilt + 7, py - 14),
                   5, (140, 224, 218))
        cv.o_circle(px - tilt // 3, py + 8, 12, TEAL_DARK, 4)
    # a glossy drool strand escaping the far mouth corner, pooling below
    cv.polyline([(852, 514), (866, 558), (858, 602), (864, 638)], 8, BLUE)
    cv.polyline([(852, 514), (866, 558), (858, 602)], 3, WHITE)
    cv.ellipse(864, 654, 17, 23, BLUE)
    cv.ellipse(858, 646, 6, 9, WHITE)
    cv.ellipse(866, 690, 52, 15, (168, 216, 250))

    # ---- alarm clock --------------------------------------------------
    # bent, trembling legs
    cv.o_capsule((196, 682), (158, 786), 17, RED_DARK)
    cv.o_capsule((322, 682), (366, 786), 17, RED_DARK)
    cv.o_ellipse(150, 800, 44, 20, RED)
    cv.o_ellipse(376, 800, 44, 20, RED)
    # drooping left arm clutching a cymbal it can barely lift
    cv.o_capsule((118, 606), (62, 706), 16, RED_DARK)
    cv.o_circle(58, 716, 20, CREAM)
    cv.o_ellipse(58, 748, 58, 20, GOLD, 14)
    cv.ellipse(58, 742, 34, 11, GOLD_DARK, 14)
    # bell stems, one bell perky, one sagging in defeat
    cv.o_capsule((196, 452), (150, 404), 13, GREY)
    cv.o_capsule((330, 452), (388, 438), 13, GREY)
    # body
    cv.o_circle(260, 556, 152, RED)
    cv.o_circle(260, 556, 126, CREAM, 5)
    cv.o_ellipse(140, 388, 74, 48, GOLD, -34)                   # left bell
    cv.ellipse(128, 376, 44, 24, (255, 220, 130), -34)
    cv.o_ellipse(402, 446, 74, 48, GOLD, 48)                    # sagging bell
    cv.ellipse(414, 432, 44, 24, (255, 220, 130), 48)
    cv.o_capsule((260, 408), (260, 362), 10, GREY)              # hammer
    cv.o_circle(260, 352, 20, RED_DARK)
    # ringing motion arcs
    for rr in (104, 140):
        cv.arc(140, 388, rr, rr * 0.82, 150, 262, 7, RED)
        cv.arc(402, 446, rr, rr * 0.82, -38, 66, 7, RED)
    # panicked face, eyes fixed on the cat
    cv.o_ellipse(208, 514, 31, 40, WHITE, 0, 5)
    cv.o_ellipse(314, 514, 31, 40, WHITE, 0, 5)
    cv.circle(222, 520, 12, INK)
    cv.circle(328, 520, 12, INK)
    cv.circle(226, 515, 4, WHITE)
    cv.circle(332, 515, 4, WHITE)
    cv.capsule((176, 458), (232, 440), 8, INK)                  # worried brows
    cv.capsule((346, 458), (292, 440), 8, INK)
    cv.ellipse(158, 584, 26, 16, PINK_SOFT)
    cv.ellipse(364, 584, 26, 16, PINK_SOFT)
    cv.o_ellipse(261, 616, 40, 50, (122, 30, 36))               # screaming mouth
    cv.ellipse(261, 644, 26, 20, PINK)
    sweat_drop(cv, 96, 452, 20)
    sweat_drop(cv, 430, 340, 17)
    sweat_drop(cv, 368, 268, 14)
    sweat_drop(cv, 128, 300, 15)

    # right arm + megaphone aimed point-blank at the cat
    cv.o_capsule((398, 596), (486, 552), 16, RED_DARK)
    cv.o_polygon([(486, 522), (572, 452), (572, 622), (486, 584)], RED)
    cv.polygon([(486, 522), (516, 496), (516, 606), (486, 584)], CREAM)
    cv.o_ellipse(572, 537, 30, 86, RED_DARK)
    cv.ellipse(572, 537, 17, 64, (90, 24, 30))
    cv.o_circle(488, 552, 21, CREAM)                            # gripping hand
    for rr in (52, 92):                                         # shout arcs
        cv.arc(596, 537, rr, rr * 1.12, -52, 52, 8, RED)

    # one huge sleep bubble swelling from the nose, utterly unbothered
    # by the point-blank shouting; smaller ones drift up and away
    for bx, by, br in ((724, 486, 40), (652, 404, 25), (604, 336, 17)):
        cv.circle(bx, by, br + 4, (140, 196, 238))
        cv.circle(bx, by, br, (206, 236, 252))
        cv.ellipse(bx - br // 3, by - br // 3, max(5, br // 3),
                   max(4, br // 4), WHITE)

    # ---- evidence of earlier attempts ---------------------------------
    # tipped-over spray bottle, puddle spreading
    cv.ellipse(150, 934, 118, 24, BLUE)
    cv.ellipse(196, 928, 62, 15, (168, 216, 250))
    cv.o_rounded_rect(66, 856, 118, 62, 24, TEAL)
    cv.o_polygon([(176, 862), (232, 838), (240, 862), (186, 884)], TEAL_DARK)
    cv.o_capsule((196, 884), (238, 916), 11, TEAL_DARK)
    for dx, dy in ((268, 856), (292, 884), (262, 912)):
        cv.circle(dx, dy, 7, BLUE)
    # discarded tickle feather: tapered vane, barbs fanning off a bare quill
    cv.o_polygon([(392, 958), (404, 922), (452, 896), (516, 884),
                  (548, 892), (512, 920), (452, 944), (408, 962)],
                 (255, 248, 240), 4)
    for i in range(7):                       # barbs, angled toward the tip
        t = i / 6.0
        qx, qy = 402 + 128 * t, 954 - 62 * t
        reach = 30 - 14 * abs(t - 0.45)
        cv.capsule((qx, qy), (qx + 26, qy - reach), 4, PINK_SOFT)
        cv.capsule((qx, qy), (qx + 24, qy + reach * 0.55), 4, PINK_SOFT)
    cv.capsule((356, 978), (544, 890), 6, PINK)          # quill shaft
    cv.capsule((356, 978), (338, 990), 4, PINK)          # bare quill end

    return cv


def downscale(cv):
    out = bytearray(1024 * 1024 * 3)
    src = cv.buf
    row = W * 3
    for y in range(1024):
        top = (2 * y) * row
        bot = top + row
        dst = y * 1024 * 3
        for x in range(1024):
            i = top + x * 6
            j = bot + x * 6
            o = dst + x * 3
            out[o] = (src[i] + src[i + 3] + src[j] + src[j + 3]) >> 2
            out[o + 1] = (src[i + 1] + src[i + 4] + src[j + 1] + src[j + 4]) >> 2
            out[o + 2] = (src[i + 2] + src[i + 5] + src[j + 2] + src[j + 5]) >> 2
    return out


def chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def write_png(pixels, path):
    raw = bytearray()
    stride = 1024 * 3
    for y in range(1024):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    write_png(downscale(draw()), os.path.join(out_dir, "entry.png"))


if __name__ == "__main__":
    main()
