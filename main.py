#!/usr/bin/env python3
"""Draw the Cutest Puppy entry.

Draws one front-facing puppy portrait entirely with code: a big round
head, long floppy ears beside the cheeks, glossy oversized eyes, a
tiny tongue, blush, a teal collar with a gold bell, and little paws
on a warm rug. Pure standard library, fully deterministic
1024x1024 PNG output. Shapes are rasterised scanline by scanline
with fractional edge coverage, so edges stay smooth at full size.
"""
import math
import os
import struct
import zlib
from pathlib import Path

W = 1024
H = 1024

buf = bytearray(W * H * 3)


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def mix(c1, c2, t):
    return (c1[0] + (c2[0] - c1[0]) * t,
            c1[1] + (c2[1] - c1[1]) * t,
            c1[2] + (c2[2] - c1[2]) * t)


def blend_px(x, y, color, alpha):
    if x < 0 or y < 0 or x >= W or y >= H or alpha <= 0.0:
        return
    i = (y * W + x) * 3
    if alpha >= 1.0:
        buf[i] = int(color[0])
        buf[i + 1] = int(color[1])
        buf[i + 2] = int(color[2])
    else:
        buf[i] = int(buf[i] + (color[0] - buf[i]) * alpha)
        buf[i + 1] = int(buf[i + 1] + (color[1] - buf[i + 1]) * alpha)
        buf[i + 2] = int(buf[i + 2] + (color[2] - buf[i + 2]) * alpha)


def fill_span(y, x0, x1, color, alpha=1.0):
    x0 = max(0, x0)
    x1 = min(W - 1, x1)
    if x1 < x0 or y < 0 or y >= H:
        return
    i = (y * W + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 1.0:
        buf[i:i + n * 3] = bytes((int(color[0]), int(color[1]), int(color[2]))) * n
    else:
        r, g, b = color
        for x in range(x0, x1 + 1):
            j = (y * W + x) * 3
            buf[j] = int(buf[j] + (r - buf[j]) * alpha)
            buf[j + 1] = int(buf[j + 1] + (g - buf[j + 1]) * alpha)
            buf[j + 2] = int(buf[j + 2] + (b - buf[j + 2]) * alpha)


def fill_ellipse(cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
    c = math.cos(rot)
    s = math.sin(rot)
    y_ext = math.sqrt((rx * s) ** 2 + (ry * c) ** 2)
    y0 = max(0, int(cy - y_ext - 1))
    y1 = min(H - 1, int(cy + y_ext + 1))
    a_coef = (c / rx) ** 2 + (s / ry) ** 2
    for y in range(y0, y1 + 1):
        dy = y + 0.5 - cy
        if rot == 0.0:
            t = dy / ry
            if t <= -1.0 or t >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - t * t)
            xl = cx - dx
            xr = cx + dx
        else:
            b_coef = 2.0 * dy * c * s * (1.0 / (rx * rx) - 1.0 / (ry * ry))
            c_coef = dy * dy * ((s / rx) ** 2 + (c / ry) ** 2) - 1.0
            disc = b_coef * b_coef - 4.0 * a_coef * c_coef
            if disc < 0.0:
                continue
            root = math.sqrt(disc)
            xl = cx + (-b_coef - root) / (2.0 * a_coef)
            xr = cx + (-b_coef + root) / (2.0 * a_coef)
        xs = int(math.floor(xl))
        xe = int(math.floor(xr))
        if alpha >= 1.0:
            fill_span(y, xs + 1, xe - 1, color)
            if xs == xe:
                blend_px(xs, y, color, clamp(xr - xl))
            else:
                blend_px(xs, y, color, clamp(xs + 1 - xl))
                blend_px(xe, y, color, clamp(xr - xe))
        else:
            for x in range(xs, xe + 1):
                cov = clamp(min(x + 1, xr) - max(x, xl))
                if cov > 0.0:
                    blend_px(x, y, color, alpha * cov)


def soft_ellipse(cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
    """Soft radial falloff, evaluated per pixel inside the row span."""
    y0 = max(0, int(cy - ry - 1))
    y1 = min(H - 1, int(cy + ry + 1))
    r, g, b = color
    inv_rx2 = 1.0 / (rx * rx)
    inv_ry2 = 1.0 / (ry * ry)
    for y in range(y0, y1 + 1):
        dy = y + 0.5 - cy
        t = dy / ry
        if t <= -1.0 or t >= 1.0:
            continue
        dx_max = rx * math.sqrt(1.0 - t * t)
        x0 = max(0, int(cx - dx_max))
        x1 = min(W - 1, int(cx + dx_max))
        dy2 = dy * dy * inv_ry2
        base = y * W * 3
        for x in range(x0, x1 + 1):
            dx = x + 0.5 - cx
            d2 = dx * dx * inv_rx2 + dy2
            if d2 >= 1.0:
                continue
            u = clamp((1.0 - d2) / 0.55)
            a = alpha * u * u * (3.0 - 2.0 * u)
            if a <= 0.003:
                continue
            i = base + x * 3
            buf[i] = int(buf[i] + (r - buf[i]) * a)
            buf[i + 1] = int(buf[i + 1] + (g - buf[i + 1]) * a)
            buf[i + 2] = int(buf[i + 2] + (b - buf[i + 2]) * a)


def stamp(cx, cy, r, color, alpha=1.0):
    fill_ellipse(cx, cy, r, r, color, alpha)


def stroke_path(points, r, color, alpha=1.0):
    for i in range(len(points) - 1):
        ax, ay = points[i]
        bx, by = points[i + 1]
        steps = max(2, int(math.hypot(bx - ax, by - ay) / 2.0))
        for k in range(steps + 1):
            t = k / steps
            stamp(ax + (bx - ax) * t, ay + (by - ay) * t, r, color, alpha)


def arc_points(cx, cy, rx, ry, a0, a1, n=40):
    pts = []
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    return pts


def fill_polygon(points, color, alpha=1.0):
    ys = [p[1] for p in points]
    y0 = max(0, int(min(ys)))
    y1 = min(H - 1, int(max(ys)))
    n = len(points)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        nodes = []
        for i in range(n):
            ax, ay = points[i]
            bx, by = points[(i + 1) % n]
            if (ay <= yc < by) or (by <= yc < ay):
                t = (yc - ay) / (by - ay)
                nodes.append(ax + t * (bx - ax))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            fill_span(y, int(math.ceil(nodes[i])), int(math.floor(nodes[i + 1])),
                      color, alpha)


def heart(cx, cy, size, color, alpha=1.0):
    pts = []
    for i in range(48):
        t = 2.0 * math.pi * i / 48
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((cx + x * size / 16.0, cy - y * size / 16.0))
    fill_polygon(pts, color, alpha)


def sparkle(cx, cy, r, color, alpha=1.0):
    pts = []
    for i in range(8):
        ang = math.pi * i / 4.0
        rad = r if i % 2 == 0 else r * 0.32
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    fill_polygon(pts, color, alpha)


def background():
    top = (255, 243, 214)
    bottom = (255, 222, 190)
    for y in range(H):
        col = mix(top, bottom, y / (H - 1))
        row = y * W * 3
        buf[row:row + W * 3] = bytes((int(col[0]), int(col[1]), int(col[2]))) * W
    soft_ellipse(512, 470, 430, 400, (255, 252, 240), 0.9)
    for (x, y, r) in [(120, 140, 16), (900, 120, 20), (90, 420, 13),
                      (940, 460, 15), (160, 760, 18), (880, 780, 14),
                      (250, 90, 11), (770, 80, 12)]:
        fill_ellipse(x, y, r, r, (255, 205, 160), 0.5)
    fill_ellipse(512, 902, 330, 78, (250, 199, 155))
    fill_ellipse(512, 896, 300, 66, (255, 219, 180))
    soft_ellipse(512, 890, 250, 52, (214, 160, 110), 0.4)


def puppy():
    cream = (255, 250, 238)
    outline = (201, 155, 109)
    brown = (176, 122, 74)
    brown_dark = (150, 100, 58)
    inner_ear = (240, 196, 160)
    dark = (59, 42, 34)
    pink = (255, 158, 187)

    # tail behind body (right side, curled up)
    fill_ellipse(742, 800, 105, 48, outline, 1.0, rot=-0.55)
    fill_ellipse(742, 800, 96, 40, cream, 1.0, rot=-0.55)
    fill_ellipse(790, 762, 34, 24, brown, 1.0, rot=-0.55)

    # body
    fill_ellipse(512, 768, 218, 178, outline)
    fill_ellipse(512, 768, 208, 168, cream)
    fill_ellipse(512, 800, 128, 112, (255, 253, 247))

    # head
    fill_ellipse(512, 462, 308, 278, outline)
    fill_ellipse(512, 462, 298, 268, cream)

    # forehead patch over the left eye (ears overlap its outer edge)
    fill_ellipse(398, 302, 90, 60, (186, 130, 82), 1.0, rot=-0.3)

    # floppy ears hanging beside the cheeks
    fill_ellipse(278, 505, 94, 208, outline, 1.0, rot=0.18)
    fill_ellipse(278, 505, 84, 198, brown, 1.0, rot=0.18)
    fill_ellipse(288, 540, 46, 140, inner_ear, 1.0, rot=0.18)
    fill_ellipse(746, 505, 94, 208, outline, 1.0, rot=-0.18)
    fill_ellipse(746, 505, 84, 198, brown, 1.0, rot=-0.18)
    fill_ellipse(736, 540, 46, 140, inner_ear, 1.0, rot=-0.18)

    # head tuft: three small curls along the top outline
    for (x, y, r) in [(468, 202, 24), (512, 188, 28), (556, 202, 24)]:
        fill_ellipse(x, y, r, r * 0.72, cream)
        stroke_path(arc_points(x, y + 8, r, r * 0.72,
                               math.pi * 1.05, math.pi * 1.95, 24),
                    3.0, outline, 0.8)

    # muzzle
    fill_ellipse(512, 588, 156, 110, (255, 253, 248))

    # blush
    soft_ellipse(348, 572, 54, 32, pink, 0.7)
    soft_ellipse(676, 572, 54, 32, pink, 0.7)

    # eyes: big and glossy
    for ex in (392, 632):
        fill_ellipse(ex, 462, 50, 64, dark)
        fill_ellipse(ex - 16, 438, 17, 17, (255, 255, 255))
        fill_ellipse(ex + 14, 486, 8, 8, (255, 255, 255), 0.9)
        stroke_path(arc_points(ex, 458, 52, 66,
                               math.pi * 1.08, math.pi * 1.92, 32),
                    5.0, dark)
    # eyebrows
    stroke_path(arc_points(392, 386, 46, 24, math.pi * 1.12, math.pi * 1.88, 28),
                5.0, brown_dark, 0.85)
    stroke_path(arc_points(632, 386, 46, 24, math.pi * 1.12, math.pi * 1.88, 28),
                5.0, brown_dark, 0.85)

    # nose
    fill_ellipse(512, 548, 54, 38, (74, 52, 40))
    fill_ellipse(494, 534, 16, 9, (255, 255, 255), 0.75, rot=-0.4)

    # mouth: two small arcs + tongue
    stroke_path(arc_points(480, 592, 34, 24, math.pi * 0.08, math.pi * 0.92, 28),
                4.5, dark)
    stroke_path(arc_points(544, 592, 34, 24, math.pi * 0.08, math.pi * 0.92, 28),
                4.5, dark)
    fill_ellipse(512, 634, 36, 28, pink)
    stroke_path([(512, 618), (512, 646)], 3.0, (232, 116, 150))

    # freckles
    for (x, y) in [(440, 580), (462, 592), (584, 580), (562, 592)]:
        fill_ellipse(x, y, 4, 4, (214, 170, 130))

    # collar: a curved teal band under the chin, gold bell at centre
    stroke_path(arc_points(512, 688, 178, 58, math.pi * 0.14, math.pi * 0.86, 48),
                17.0, (62, 198, 184))
    fill_ellipse(512, 754, 32, 32, (250, 196, 84))
    fill_ellipse(500, 742, 10, 10, (255, 255, 255), 0.85)
    stroke_path([(492, 764), (532, 764)], 4.0, (196, 140, 40))
    fill_ellipse(512, 772, 6, 6, (196, 140, 40))

    # front paws
    for px in (402, 622):
        fill_ellipse(px, 898, 84, 48, outline)
        fill_ellipse(px, 898, 76, 41, cream)
        for tx in (-28, 0, 28):
            stroke_path([(px + tx, 880), (px + tx, 898)], 3.5, outline, 0.9)


def decorations():
    heart(168, 238, 34, (255, 138, 170), 0.9)
    heart(862, 300, 28, (255, 138, 170), 0.85)
    heart(818, 168, 20, (255, 170, 195), 0.8)
    sparkle(238, 150, 22, (250, 196, 84), 0.95)
    sparkle(900, 560, 18, (250, 196, 84), 0.9)
    sparkle(128, 590, 16, (250, 196, 84), 0.85)


def write_png(path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw.extend(buf[y * stride:(y + 1) * stride])

    def chunk(kind, data):
        c = struct.pack(">I", len(data)) + kind + data
        c += struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        return c

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    Path(path).write_bytes(png)


def main():
    background()
    puppy()
    decorations()
    out_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    out_dir.mkdir(parents=True, exist_ok=True)
    write_png(out_dir / "entry.png")


if __name__ == "__main__":
    main()
