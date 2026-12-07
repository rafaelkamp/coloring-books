"""
Gerador local de páginas de colorir.

Desenha padrões e ilustrações decorativas em preto e branco, sem internet,
sem marca d'água e em resolução de impressão. Serve como modo instantâneo
e como reserva quando um provedor de IA falha.

Layout comum: moldura dupla, painel central branco, fundo decorativo e
motivo principal. Tudo desenhado com supersampling para traços suaves.
"""

from __future__ import annotations

import io
import math
import os
import random
from typing import Iterable, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

try:
    from fonts import font_candidates
except ImportError:  # quando importado como pacote
    from .fonts import font_candidates

Point = Tuple[float, float]


# ---------------------------------------------------------------------------
# Geometria
# ---------------------------------------------------------------------------

def _polar(cx: float, cy: float, r: float, angle: float) -> Point:
    return (cx + r * math.cos(angle), cy + r * math.sin(angle))


def _rotate(pt: Point, angle: float, origin: Point = (0, 0)) -> Point:
    x, y = pt[0] - origin[0], pt[1] - origin[1]
    return (
        origin[0] + x * math.cos(angle) - y * math.sin(angle),
        origin[1] + x * math.sin(angle) + y * math.cos(angle),
    )


def _bezier(points: Sequence[Point], steps: int = 24) -> List[Point]:
    pts = list(points)
    out: List[Point] = []
    for i in range(steps + 1):
        t = i / steps
        layer = pts[:]
        while len(layer) > 1:
            layer = [
                (
                    (1 - t) * layer[j][0] + t * layer[j + 1][0],
                    (1 - t) * layer[j][1] + t * layer[j + 1][1],
                )
                for j in range(len(layer) - 1)
            ]
        out.append(layer[0])
    return out


def _smooth_closed(points: Sequence[Point], samples: int = 14) -> List[Point]:
    if len(points) < 3:
        return list(points)
    out: List[Point] = []
    n = len(points)
    for i in range(n):
        p0 = points[(i - 1) % n]
        p1 = points[i]
        p2 = points[(i + 1) % n]
        p3 = points[(i + 2) % n]
        for s in range(samples):
            t = s / samples
            t2, t3 = t * t, t * t * t
            x = 0.5 * (2 * p1[0] + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * (2 * p1[1] + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    return out


def _petal(cx: float, cy: float, angle: float, length: float, width: float, sharp: float = 0.75) -> List[Point]:
    left, right = [], []
    n = 24
    for i in range(n + 1):
        t = i / n
        x = t * length
        hw = width * (math.sin(math.pi * t) ** sharp) * (1 - 0.12 * t)
        left.append((x, -hw))
        right.append((x, hw))
    pts = left + list(reversed(right))
    return [_rotate((cx + p[0], cy + p[1]), angle, (cx, cy)) for p in pts]


def _leaf(cx: float, cy: float, angle: float, length: float, width: float) -> List[Point]:
    left = _bezier([(0, 0), (length * 0.3, -width), (length * 0.8, -width * 0.6), (length, 0)], 16)
    right = _bezier([(length, 0), (length * 0.8, width * 0.6), (length * 0.3, width), (0, 0)], 16)
    pts = left + right
    return [_rotate((cx + p[0], cy + p[1]), angle, (cx, cy)) for p in pts]


# ---------------------------------------------------------------------------
# Canvas
# ---------------------------------------------------------------------------

class Canvas:
    def __init__(self, width: int, height: int, scale: int = 2, line_scale: float = 1.0):
        self.scale = scale
        self.line_scale = line_scale
        self.w, self.h = width, height
        self.img = Image.new("L", (width * scale, height * scale), 255)
        self.d = ImageDraw.Draw(self.img)

    def _stroke(self, width: float) -> float:
        return max(0.6, width * self.line_scale)

    def line(self, pts: Iterable[Point], width: float = 3.0, fill: int = 0) -> None:
        s = self.scale
        scaled = [(p[0] * s, p[1] * s) for p in pts]
        if len(scaled) >= 2:
            self.d.line(scaled, fill=fill, width=max(1, int(round(self._stroke(width) * s))), joint="curve")

    def polygon(self, pts: Iterable[Point], outline: int = 0, width: float = 3.0, fill: Optional[int] = None) -> None:
        s = self.scale
        scaled = [(p[0] * s, p[1] * s) for p in pts]
        if fill is None:
            if width > 0:
                self.d.line(scaled + [scaled[0]], fill=outline, width=max(1, int(round(self._stroke(width) * s))), joint="curve")
        else:
            self.d.polygon(scaled, fill=fill, outline=outline)
            if width > 0:
                self.d.line(scaled + [scaled[0]], fill=outline, width=max(1, int(round(self._stroke(width) * s))), joint="curve")

    def rect(self, x0: float, y0: float, x1: float, y1: float, width: float = 3.0, fill: Optional[int] = None, radius: float = 0) -> None:
        s = self.scale
        box = [x0 * s, y0 * s, x1 * s, y1 * s]
        if width > 0:
            stroke = max(1, int(round(self._stroke(width) * s)))
        else:
            stroke = 0
        if radius:
            self.d.rounded_rectangle(box, radius=radius * s, outline=0, width=stroke, fill=fill)
        else:
            self.d.rectangle(box, outline=0, width=stroke, fill=fill)

    def ellipse(self, cx: float, cy: float, rx: float, ry: float, width: float = 3.0, fill: Optional[int] = None) -> None:
        s = self.scale
        box = [(cx - rx) * s, (cy - ry) * s, (cx + rx) * s, (cy + ry) * s]
        if width > 0:
            stroke = max(1, int(round(self._stroke(width) * s)))
        else:
            stroke = 0
        self.d.ellipse(box, outline=0, width=stroke, fill=fill)

    def circle(self, cx: float, cy: float, r: float, width: float = 3.0, fill: Optional[int] = None) -> None:
        self.ellipse(cx, cy, r, r, width=width, fill=fill)

    def dot(self, cx: float, cy: float, r: float) -> None:
        self.circle(cx, cy, r, width=0, fill=0)

    def arc(self, cx: float, cy: float, r: float, start: float, end: float, width: float = 3.0) -> None:
        s = self.scale
        box = [(cx - r) * s, (cy - r) * s, (cx + r) * s, (cy + r) * s]
        self.d.arc(box, start, end, fill=0, width=max(1, int(round(self._stroke(width) * s))))

    def text(self, xy: Point, text: str, font: ImageFont.FreeTypeFont, anchor: str = "mm", stroke: float = 5.0) -> None:
        s = self.scale
        f = font.font_variant(size=int(font.size * s))
        self.d.text((xy[0] * s, xy[1] * s), text, font=f, fill=255, stroke_width=max(1, int(round(self._stroke(stroke) * s))), stroke_fill=0, anchor=anchor)

    def finish(self) -> Image.Image:
        img = self.img.resize((self.w, self.h), Image.LANCZOS)
        return img.point(lambda v: 255 if v > 245 else (0 if v < 10 else v))


def _font(size: int, bold: bool = True, script: bool = False) -> ImageFont.FreeTypeFont:
    for path in font_candidates(serif=True, bold=bold, script=script):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

def _frame(c: Canvas) -> None:
    m = max(46, int(min(c.w, c.h) * 0.026))
    c.rect(m, m, c.w - m, c.h - m, width=4.0)
    c.rect(m + 13, m + 13, c.w - m - 13, c.h - m - 13, width=1.8)
    # Cantos: losango + pontos
    for (x, y, sx, sy) in [(m, m, 1, 1), (c.w - m, m, -1, 1), (m, c.h - m, 1, -1), (c.w - m, c.h - m, -1, -1)]:
        d = 20
        c.polygon([(x, y - d), (x + d, y), (x, y + d), (x - d, y)], width=2.0)
        c.dot(x + sx * 38, y, 3.5)
        c.dot(x, y + sy * 38, 3.5)


def _panel(c: Canvas, cx: float, cy: float, pw: float, ph: float, radius: float = 40, double: bool = True) -> None:
    c.rect(cx - pw / 2, cy - ph / 2, cx + pw / 2, cy + ph / 2, width=3.0, fill=255, radius=radius)
    if double:
        g = 12
        c.rect(cx - pw / 2 + g, cy - ph / 2 + g, cx + pw / 2 - g, cy + ph / 2 - g, width=1.4, radius=max(4, radius - g))


def _panel_circle(c: Canvas, cx: float, cy: float, r: float) -> None:
    c.circle(cx, cy, r, width=3.5, fill=255)
    c.circle(cx, cy, r - 14, width=1.4)


def _bg(c: Canvas, rng: random.Random, kind: str = "dots") -> None:
    m = max(80, int(min(c.w, c.h) * 0.05))
    x0, y0, x1, y1 = m, m, c.w - m, c.h - m
    if kind == "dots":
        for _ in range(90):
            c.dot(rng.uniform(x0, x1), rng.uniform(y0, y1), rng.uniform(1.5, 4.0))
    elif kind == "sparkle":
        for _ in range(40):
            _sparkle(c, rng.uniform(x0, x1), rng.uniform(y0, y1), rng.uniform(4, 11), 1.2)
    elif kind == "leaves":
        for _ in range(30):
            x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
            _leaf_shape(c, x, y, rng.uniform(0, 2 * math.pi), rng.uniform(22, 44), rng.uniform(7, 13), width_line=1.4)
    elif kind == "waves":
        for k in range(9):
            y = y0 + (y1 - y0) * (k + 0.5) / 9
            pts = []
            for i in range(70):
                x = x0 + i * (x1 - x0) / 69
                pts.append((x, y + math.sin(i * 0.3 + k) * 6))
            c.line(pts, width=1.0)


def _sparkle(c: Canvas, cx: float, cy: float, r: float, width: float = 2.0) -> None:
    c.line([(cx - r, cy), (cx + r, cy)], width=width)
    c.line([(cx, cy - r), (cx, cy + r)], width=width)
    c.line([(cx - r * 0.5, cy - r * 0.5), (cx + r * 0.5, cy + r * 0.5)], width=width * 0.8)
    c.line([(cx - r * 0.5, cy + r * 0.5), (cx + r * 0.5, cy - r * 0.5)], width=width * 0.8)


def _star(c: Canvas, cx: float, cy: float, r_out: float, r_in: float, points: int = 8, rotation: float = 0, width: float = 3.0, fill: Optional[int] = None) -> None:
    pts = []
    for i in range(points * 2):
        r = r_out if i % 2 == 0 else r_in
        a = rotation + i * math.pi / points
        pts.append(_polar(cx, cy, r, a))
    c.polygon(pts, width=width, fill=fill)


def _flower(c: Canvas, cx: float, cy: float, r: float, petals: int, rng: random.Random, angle: float = 0, width: float = 2.4) -> None:
    for i in range(petals):
        a = angle + i * 2 * math.pi / petals
        c.polygon(_petal(cx, cy, a, r * 1.3, r * 0.42, sharp=0.9), width=width)
    c.circle(cx, cy, r * 0.26, width=width)
    for i in range(6):
        a = i * math.pi / 3 + angle
        c.dot(cx + r * 0.17 * math.cos(a), cy + r * 0.17 * math.sin(a), r * 0.035 + 1.2)


def _leaf_shape(c: Canvas, x: float, y: float, angle: float, length: float, width: float, width_line: float = 2.4) -> None:
    c.polygon(_leaf(x, y, angle, length, width), width=width_line)
    tip = _rotate((x + length, y), angle, (x, y))
    c.line([(x, y), tip], width=max(1.0, width_line * 0.65))
    for t in (0.32, 0.55, 0.78):
        base = _rotate((x + length * t, y), angle, (x, y))
        for s in (-1, 1):
            end_local = (x + length * (t + 0.1), y + s * width * 0.55 * math.sin(math.pi * t))
            c.line([base, _rotate(end_local, angle, (x, y))], width=max(0.8, width_line * 0.5))


def _swirl(c: Canvas, cx: float, cy: float, r: float, turns: float = 2.2, width: float = 2.2, start: float = 0) -> None:
    pts = []
    for i in range(90):
        t = i / 89
        a = start + t * turns * 2 * math.pi
        pts.append(_polar(cx, cy, r * (0.1 + 0.9 * t), a))
    c.line(pts, width=width)


def _scallop(c: Canvas, cx: float, cy: float, r: float, bumps: int, depth: float, width: float = 2.6) -> None:
    pts = []
    steps = bumps * 10
    for i in range(steps):
        a = i * 2 * math.pi / steps
        pts.append(_polar(cx, cy, r + depth * abs(math.sin(bumps * a / 2)), a))
    c.polygon(pts, width=width)


# ---------------------------------------------------------------------------
# Motivos
# ---------------------------------------------------------------------------

def _mandala(c: Canvas, rng: random.Random) -> None:
    cx, cy = c.w / 2, c.h / 2
    R = min(c.w, c.h) * 0.415
    _panel_circle(c, cx, cy, R + 30)
    folds = rng.choice([8, 10, 12, 16])
    # Centro
    c.circle(cx, cy, R * 0.055, width=2.5)
    for i in range(folds):
        a = i * 2 * math.pi / folds
        c.line([_polar(cx, cy, R * 0.06, a), _polar(cx, cy, R * 0.1, a)], width=2.0)
        c.dot(*_polar(cx, cy, R * 0.115, a), R * 0.012)
    # Anéis
    specs = [
        (0.15, "petal", 3.2, 2.6),
        (0.25, "scallop", 2.6, 2.4),
        (0.35, "dots", 2.0, 1.8),
        (0.45, "petal", 3.0, 2.8),
        (0.56, "arch", 2.8, 2.2),
        (0.67, "petal", 3.4, 3.0),
        (0.78, "scallop", 3.0, 2.6),
        (0.89, "lace", 2.6, 2.2),
    ]
    for (t, style, w1, w2) in specs:
        r = R * t
        if style == "petal":
            n = folds
            for i in range(n):
                a = i * 2 * math.pi / n + (0.1 if t > 0.5 else 0)
                base = _polar(cx, cy, r, a)
                c.polygon(_petal(base[0], base[1], a, R * 0.11, R * 0.04, sharp=0.8), width=w1)
            c.circle(cx, cy, r, width=w2)
        elif style == "scallop":
            _scallop(c, cx, cy, r, folds * 2, R * 0.028, width=w1)
            c.circle(cx, cy, r, width=w2)
        elif style == "dots":
            for i in range(folds * 3):
                a = i * 2 * math.pi / (folds * 3)
                p = _polar(cx, cy, r, a)
                c.circle(p[0], p[1], R * 0.014, width=w1)
            c.circle(cx, cy, r, width=w2)
        elif style == "arch":
            for i in range(folds):
                a = i * 2 * math.pi / folds
                p = _polar(cx, cy, r, a)
                c.arc(p[0], p[1], R * 0.04, 0, 180, width=w1)
            c.circle(cx, cy, r, width=w2)
        else:  # lace
            for i in range(folds * 4):
                a = i * 2 * math.pi / (folds * 4)
                p1 = _polar(cx, cy, r - R * 0.025, a)
                p2 = _polar(cx, cy, r + R * 0.025, a)
                c.line([p1, p2], width=w1)
            c.circle(cx, cy, r, width=w2)
    # Raios
    for i in range(folds * 2):
        a = i * math.pi / folds
        for k in range(2):
            p = _polar(cx, cy, R * (0.5 + k * 0.22), a)
            c.dot(p[0], p[1], R * 0.01)


def _geometric(c: Canvas, rng: random.Random) -> None:
    cx, cy = c.w / 2, c.h / 2
    R = min(c.w, c.h) * 0.4
    margin = 90
    # Fundo de losangos (o painel central apaga o miolo depois)
    step = R * 0.2
    for i in range(-14, 15):
        for j in range(-18, 19):
            x, y = cx + i * step, cy + j * step
            if not (margin < x < c.w - margin and margin < y < c.h - margin):
                continue
            c.polygon([(x, y - step * 0.5), (x + step * 0.5, y), (x, y + step * 0.5), (x - step * 0.5, y)], width=1.2)
    _panel_circle(c, cx, cy, R + 30)
    # Rosácea central em camadas
    _star(c, cx, cy, R * 0.92, R * 0.62, 16, rotation=math.pi / 16, width=3.2)
    c.circle(cx, cy, R * 0.60, width=0, fill=255)
    _star(c, cx, cy, R * 0.70, R * 0.45, 12, rotation=0, width=2.8)
    c.circle(cx, cy, R * 0.43, width=0, fill=255)
    _star(c, cx, cy, R * 0.50, R * 0.30, 8, rotation=math.pi / 8, width=2.6)
    c.circle(cx, cy, R * 0.28, width=0, fill=255)
    _star(c, cx, cy, R * 0.32, R * 0.18, 6, rotation=0, width=2.4)
    # Pétalas entre as pontas externas
    for i in range(16):
        a = i * 2 * math.pi / 16
        base = _polar(cx, cy, R * 0.62, a)
        c.polygon(_petal(base[0], base[1], a, R * 0.2, R * 0.05, sharp=0.9), width=1.8)
    c.circle(cx, cy, R * 0.1, width=2.5)
    c.circle(cx, cy, R * 0.04, width=2.0)
    # Aros
    for rr, w in [(R * 0.92, 2.0), (R, 3.4)]:
        c.circle(cx, cy, rr, width=w)
    for i in range(32):
        a = i * math.pi / 16
        p = _polar(cx, cy, R, a)
        c.circle(p[0], p[1], R * 0.018, width=1.4)
    # Cantos geométricos
    for (x, y) in [(160, 160), (c.w - 160, 160), (160, c.h - 160), (c.w - 160, c.h - 160)]:
        _star(c, x, y, 42, 18, 8, rotation=math.pi / 8, width=1.6)


def _paisley(c: Canvas, rng: random.Random) -> None:
    w, h = c.w, c.h
    _panel(c, w / 2, h / 2, w * 0.78, h * 0.82, radius=60)
    cx, cy = w / 2, h / 2
    scale = min(w, h)
    # Gotas grandes
    drops = [
        (cx - scale * 0.12, cy - scale * 0.05, scale * 0.26, -0.4),
        (cx + scale * 0.22, cy + scale * 0.2, scale * 0.18, 0.6),
        (cx - scale * 0.24, cy + scale * 0.24, scale * 0.15, -1.0),
        (cx + scale * 0.24, cy - scale * 0.22, scale * 0.14, 2.2),
        (cx - scale * 0.28, cy - scale * 0.28, scale * 0.11, 0.9),
        (cx + scale * 0.05, cy + scale * 0.32, scale * 0.1, -0.2),
    ]
    for (x, y, r, rot) in drops:
        pts = []
        for i in range(80):
            a = i / 80 * 2 * math.pi
            pts.append(_polar(x, y, r * (0.5 + 0.5 * math.cos(a)), a))
        c.polygon([_rotate(p, rot, (x, y)) for p in pts], width=3.0)
        _swirl(c, x, y, r * 0.7, turns=2.4, width=2.0, start=rot)
        _swirl(c, x, y, r * 0.45, turns=1.8, width=1.6, start=rot + math.pi)
        c.circle(x, y, r * 0.13, width=2.0)
        for i in range(9):
            a = rot + i * math.pi / 4.5
            p = _polar(x, y, r * 1.02, a)
            c.dot(p[0], p[1], 3.0)
        # Preenchimento com folhas
        for i in range(4):
            a = rot + i * math.pi / 2
            _leaf_shape(c, *_polar(x, y, r * 0.5, a), a, r * 0.5, r * 0.14, width_line=1.6)



def _floral(c: Canvas, rng: random.Random) -> None:
    w, h = c.w, c.h
    panel_w, panel_h = w * 0.78, h * 0.82
    _panel(c, w / 2, h / 2, panel_w, panel_h, radius=60)
    cx, cy = w / 2, h / 2
    px0, py0 = cx - panel_w / 2, cy - panel_h / 2
    px1, py1 = cx + panel_w / 2, cy + panel_h / 2
    base = panel_w * 0.115

    # Buquê central
    _flower(c, cx, cy, base * 1.2, 8, rng, angle=0.2, width=3.0)
    for i in range(8):
        a = i * 2 * math.pi / 8 + 0.28
        x, y = _polar(cx, cy, panel_w * 0.32, a)
        _flower(c, x, y, base * 0.74, rng.choice([5, 6, 8]), rng, angle=a, width=2.2)
        c.line([_polar(cx, cy, base * 1.3, a), _polar(cx, cy, panel_w * 0.32 - base * 0.7, a)], width=2.0)
        la = a + math.pi / 8
        lx, ly = _polar(cx, cy, panel_w * 0.30, la)
        _leaf_shape(c, lx, ly, la, base * 0.85, base * 0.27, width_line=1.7)

    # Flores pequenas na borda do buquê
    for i in range(12):
        a = i * 2 * math.pi / 12 + 0.12
        d = panel_w * rng.uniform(0.4, 0.43)
        x, y = _polar(cx, cy, d, a)
        _flower(c, x, y, base * 0.38, rng.choice([5, 6]), rng, angle=a, width=1.7)
        if i % 2 == 0:
            _leaf_shape(c, x, y, a + 0.9, base * 0.6, base * 0.2, width_line=1.4)

    # Hastes com flores no alto e embaixo, preenchendo o formato vertical
    for direction in (-1, 1):
        tip_y = cy + direction * panel_h * 0.335
        stem = []
        for i in range(30):
            t = i / 29
            yy = cy + direction * t * panel_h * 0.335
            xx = cx + math.sin(t * math.pi * 1.7) * panel_w * 0.06
            stem.append((xx, yy))
        c.line(stem, width=2.2)
        for k, (dx, dy) in enumerate([(-0.24, 0.26), (0.0, 0.33), (0.24, 0.26)]):
            x = cx + dx * panel_w
            y = cy + direction * dy * panel_h
            _flower(c, x, y, base * 0.48, rng.choice([5, 6]), rng, angle=direction * 0.4 + k, width=1.8)
            _leaf_shape(c, x, y, (0.6 if dx >= 0 else 2.4) * (1 if direction > 0 else -1), base * 0.6, base * 0.2, width_line=1.4)
        # Pequenas folhas ao longo da haste
        for t in (0.35, 0.55, 0.75):
            y = cy + direction * t * panel_h * 0.335
            _leaf_shape(c, cx, y, (0.2 if direction > 0 else -0.2) + (0 if t % 0.2 else math.pi), base * 0.5, base * 0.17, width_line=1.3)

    # Trepadeiras discretas nas laterais
    for edge_x, inward in ((px0 + 64, 1), (px1 - 64, -1)):
        pts = []
        top, bottom = py0 + panel_h * 0.2, py1 - panel_h * 0.2
        for i in range(48):
            t = i / 47
            pts.append((edge_x + inward * math.sin(t * math.pi * 4) * 14, top + (bottom - top) * t))
        c.line(pts, width=1.8)
        for k in range(6):
            t = 0.1 + k * 0.16
            y = top + (bottom - top) * t
            x = edge_x + inward * math.sin(t * math.pi * 4) * 14
            ang = (0.45 if inward > 0 else math.pi - 0.45) + rng.uniform(-0.3, 0.3)
            _leaf_shape(c, x, y, ang, base * 0.55, base * 0.18, width_line=1.3)

    # Cantos internos do painel
    for (x, y, ang) in [
        (px0 + 150, py0 + 160, 0.4),
        (px1 - 150, py0 + 160, 2.7),
        (px0 + 150, py1 - 160, -0.5),
        (px1 - 150, py1 - 160, 3.6),
    ]:
        _flower(c, x, y, base * 0.42, 6, rng, angle=ang, width=1.9)
        _leaf_shape(c, x, y, ang + 1.1, base * 0.58, base * 0.19, width_line=1.5)

    # Pontinhos decorativos
    for _ in range(70):
        x = rng.uniform(px0 + 55, px1 - 55)
        y = rng.uniform(py0 + 55, py1 - 55)
        if (x - cx) ** 2 + (y - cy) ** 2 < (panel_w * 0.44) ** 2:
            continue
        c.dot(x, y, rng.uniform(1.2, 2.4))



def _nature(c: Canvas, rng: random.Random) -> None:
    w, h = c.w, c.h
    _panel(c, w / 2, h / 2, w * 0.78, h * 0.82, radius=60)
    cx = w / 2
    base_y = h * 0.76
    top_y = h * 0.25
    trunk_w = w * 0.045
    trunk = [(cx - trunk_w, base_y), (cx - trunk_w * 0.5, top_y + h * 0.18), (cx - trunk_w * 0.15, top_y), (cx + trunk_w * 0.15, top_y), (cx + trunk_w * 0.5, top_y + h * 0.18), (cx + trunk_w, base_y)]
    c.polygon(trunk, width=3.2)
    # Textura do tronco
    for i in range(8):
        t = i / 8
        y = base_y - t * (base_y - top_y) * 0.8
        c.arc(cx - trunk_w * 0.4 + t * trunk_w * 0.8, y, trunk_w * 0.3, 200, 340, width=1.4)
    # Galhos e folhas
    for i in range(10):
        t = i / 10
        y = base_y - h * 0.1 - t * h * 0.38
        side = -1 if i % 2 == 0 else 1
        x1 = cx + side * w * (0.1 + rng.random() * 0.13)
        y1 = y - h * (0.03 + rng.random() * 0.08)
        c.line([(cx + side * trunk_w * 0.3, y), (x1, y1)], width=2.4)
        for k in range(4):
            px = cx + side * trunk_w * 0.3 + (x1 - (cx + side * trunk_w * 0.3)) * (0.3 + k * 0.18)
            py = y + (y1 - y) * (0.3 + k * 0.18)
            _leaf_shape(c, px, py, math.atan2(y1 - y, x1 - (cx + side * trunk_w * 0.3)) + (k - 1.5) * 0.5, w * 0.055, w * 0.02, width_line=1.6)
    # Copa: cachos de folhas
    for i in range(36):
        a = rng.uniform(0, 2 * math.pi)
        d = rng.uniform(0, w * 0.28)
        x = cx + d * math.cos(a)
        y = h * 0.3 + d * 0.75 * math.sin(a)
        if not (h * 0.16 < y < h * 0.5):
            continue
        r = rng.uniform(w * 0.018, w * 0.04)
        c.circle(x, y, r, width=1.8)
        c.arc(x, y, r * 0.55, 20, 160, width=1.2)
    # Cogumelos e flores na base
    for i in range(5):
        x = cx - w * 0.22 + i * w * 0.11
        y = base_y + 20
        c.ellipse(x, y - 18, 28, 18, width=2.0)
        c.rect(x - 7, y - 18, x + 7, y + 20, width=2.0)
        for k in range(3):
            c.dot(x - 12 + k * 12, y - 22, 3)
    for i in range(6):
        _flower(c, cx - w * 0.3 + i * w * 0.12, base_y + 55, 18, 5, rng, angle=rng.uniform(0, 2), width=1.6)
    # Raízes
    for side in (-1, 1):
        for k in range(3):
            c.line([(cx + side * trunk_w * 0.5, base_y - k * 10), (cx + side * (trunk_w * 2 + k * w * 0.035), base_y + 30 + k * 10)], width=2.0)



def _ocean(c: Canvas, rng: random.Random) -> None:
    w, h = c.w, c.h
    _panel(c, w / 2, h / 2, w * 0.8, h * 0.84, radius=60)
    cx, cy = w / 2, h * 0.46
    r = min(w, h) * 0.2
    # Peixe
    body = _bezier([(cx - r * 1.7, cy), (cx - r * 0.9, cy - r * 0.95), (cx + r * 0.9, cy - r * 0.95), (cx + r * 1.5, cy)], 20)
    body += _bezier([(cx + r * 1.5, cy), (cx + r * 0.9, cy + r * 0.95), (cx - r * 0.9, cy + r * 0.95), (cx - r * 1.7, cy)], 20)
    c.polygon(body, width=3.2)
    # Cauda
    c.polygon([(cx - r * 1.6, cy), (cx - r * 2.2, cy - r * 0.7), (cx - r * 2.0, cy), (cx - r * 2.2, cy + r * 0.7)], width=2.8)
    # Nadadeiras
    c.polygon([(cx - r * 0.2, cy - r * 0.9), (cx + r * 0.2, cy - r * 1.5), (cx + r * 0.6, cy - r * 0.85)], width=2.4)
    c.polygon([(cx - r * 0.2, cy + r * 0.9), (cx + r * 0.2, cy + r * 1.5), (cx + r * 0.6, cy + r * 0.85)], width=2.4)
    # Olho
    c.circle(cx + r * 0.95, cy - r * 0.18, r * 0.13, width=2.4)
    c.circle(cx + r * 0.95, cy - r * 0.18, r * 0.055, width=0, fill=0)
    # Escamas
    for row in range(4):
        for col in range(7):
            x = cx - r * 0.9 + col * r * 0.3
            y = cy - r * 0.55 + row * r * 0.33 + (col % 2) * r * 0.1
            c.arc(x, y, r * 0.14, 200, 340, width=1.6)
    # Bolhas
    for i in range(16):
        x = rng.uniform(cx - w * 0.3, cx + w * 0.3)
        y = rng.uniform(h * 0.2, cy - r * 1.2)
        c.circle(x, y, rng.uniform(5, 18), width=1.5)
    # Corais
    for side in (-1, 1):
        bx = cx + side * w * 0.28
        by = h * 0.7
        for k in range(5):
            pts = []
            for i in range(18):
                t = i / 17
                pts.append((bx + side * math.sin(t * 5 + k) * 24, by - t * h * 0.18 - k * 8))
            c.line(pts, width=2.4)
            c.circle(bx + side * math.sin(5 + k) * 24, by - h * 0.18 - k * 8, 8, width=1.6)
    # Ondas
    for k in range(4):
        pts = []
        for i in range(90):
            x = w * 0.14 + i * (w * 0.72) / 89
            y = h * 0.74 + k * 26 + math.sin(i * 0.22 + k) * 10
            pts.append((x, y))
        c.line(pts, width=2.0)



def _animal(c: Canvas, rng: random.Random) -> None:
    w, h = c.w, c.h
    _panel(c, w / 2, h / 2, w * 0.76, h * 0.8, radius=60)
    cx, cy = w / 2, h * 0.46
    r = min(w, h) * 0.23
    if rng.random() < 0.5:
        # Gato
        head = [(cx - r * 0.9, cy - r * 0.4), (cx - r * 0.95, cy - r * 1.0), (cx - r * 0.45, cy - r * 0.7), (cx, cy - r * 0.85), (cx + r * 0.45, cy - r * 0.7), (cx + r * 0.95, cy - r * 1.0), (cx + r * 0.9, cy - r * 0.4), (cx + r * 0.75, cy + r * 0.5), (cx, cy + r * 0.9), (cx - r * 0.75, cy + r * 0.5)]
        c.polygon(_smooth_closed(head), width=3.2)
        # Orelhas internas
        for side in (-1, 1):
            c.line([(cx + side * r * 0.55, cy - r * 0.8), (cx + side * r * 0.72, cy - r * 0.55)], width=1.6)
        # Olhos
        for side in (-1, 1):
            ex = cx + side * r * 0.38
            c.ellipse(ex, cy - r * 0.15, r * 0.2, r * 0.26, width=2.6)
            c.circle(ex, cy - r * 0.15, r * 0.07, width=0, fill=0)
            for k in range(4):
                a = k * math.pi / 4
                c.line([_polar(ex, cy - r * 0.15, r * 0.23, a), _polar(ex, cy - r * 0.15, r * 0.3, a)], width=1.2)
        # Focinho
        c.polygon([(cx - r * 0.08, cy + r * 0.12), (cx + r * 0.08, cy + r * 0.12), (cx, cy + r * 0.22)], width=2.0)
        c.line([(cx, cy + r * 0.22), (cx, cy + r * 0.38)], width=2.0)
        c.arc(cx - r * 0.13, cy + r * 0.36, r * 0.13, 0, 160, width=1.6)
        c.arc(cx + r * 0.13, cy + r * 0.36, r * 0.13, 20, 180, width=1.6)
        # Bigodes
        for side in (-1, 1):
            for k in range(3):
                c.line([(cx + side * r * 0.28, cy + r * (0.08 + k * 0.07)), (cx + side * r * (0.8 + k * 0.05), cy + r * (0.0 + k * 0.12))], width=1.5)
        # Testa e bochechas com padrões
        for i in range(3):
            c.line([(cx + (i - 1) * r * 0.18, cy - r * 0.65), (cx + (i - 1) * r * 0.1, cy - r * 0.45)], width=1.8)
        for side in (-1, 1):
            for k in range(3):
                c.arc(cx + side * r * 0.5, cy + r * (0.05 + k * 0.15), r * 0.12, 200 if side < 0 else -20, 340 if side < 0 else 160, width=1.4)
        # Corpo
        body = [(cx - r * 0.8, cy + r * 0.85), (cx - r * 1.0, cy + r * 1.95), (cx + r * 1.0, cy + r * 1.95), (cx + r * 0.8, cy + r * 0.85)]
        c.polygon(_smooth_closed(body), width=2.8)
        for i in range(5):
            c.arc(cx - r * 0.6 + i * r * 0.3, cy + r * 1.45, r * 0.22, 200, 340, width=1.6)
        for side in (-1, 1):
            c.ellipse(cx + side * r * 0.45, cy + r * 1.92, r * 0.22, r * 0.12, width=2.0)
    else:
        # Coruja
        c.ellipse(cx, cy, r * 0.95, r * 1.25, width=3.2)
        c.polygon([(cx - r * 0.8, cy - r * 0.9), (cx - r * 0.95, cy - r * 1.5), (cx - r * 0.35, cy - r * 1.1)], width=2.6)
        c.polygon([(cx + r * 0.8, cy - r * 0.9), (cx + r * 0.95, cy - r * 1.5), (cx + r * 0.35, cy - r * 1.1)], width=2.6)
        for side in (-1, 1):
            ex = cx + side * r * 0.38
            c.circle(ex, cy - r * 0.3, r * 0.34, width=3.0)
            c.circle(ex, cy - r * 0.3, r * 0.14, width=2.2)
            c.circle(ex, cy - r * 0.3, r * 0.05, width=0, fill=0)
            for k in range(10):
                a = k * math.pi / 5
                c.line([_polar(ex, cy - r * 0.3, r * 0.2, a), _polar(ex, cy - r * 0.3, r * 0.3, a)], width=1.2)
        c.polygon([(cx, cy), (cx - r * 0.1, cy + r * 0.12), (cx + r * 0.1, cy + r * 0.12)], width=2.0)
        for side in (-1, 1):
            wing = [(cx + side * r * 0.7, cy - r * 0.4), (cx + side * r * 1.15, cy + r * 0.4), (cx + side * r * 0.8, cy + r * 1.1), (cx + side * r * 0.55, cy + r * 0.3)]
            c.polygon(_smooth_closed(wing), width=2.4)
            for k in range(5):
                c.arc(cx + side * r * 0.78, cy + r * (0.0 + k * 0.2), r * 0.3, 200 if side < 0 else -20, 340 if side < 0 else 160, width=1.4)
        for row in range(4):
            for col in range(5):
                x = cx - r * 0.5 + col * r * 0.25
                y = cy + r * 0.45 + row * r * 0.22
                c.arc(x, y, r * 0.12, 200, 340, width=1.3)
    # Lua e estrelas
    c.circle(w * 0.8, h * 0.2, min(w, h) * 0.07, width=2.4)
    for i in range(10):
        x = rng.uniform(w * 0.15, w * 0.85)
        y = rng.uniform(h * 0.15, h * 0.3)
        _sparkle(c, x, y, rng.uniform(5, 12), 1.4)



def _fantasy(c: Canvas, rng: random.Random) -> None:
    w, h = c.w, c.h
    _panel(c, w / 2, h / 2, w * 0.8, h * 0.84, radius=60)
    cx = w / 2
    base = h * 0.76
    r = min(w, h) * 0.18
    towers = [
        (cx - r * 1.9, base, r * 0.45, r * 1.7),
        (cx - r * 0.8, base, r * 0.55, r * 2.2),
        (cx + r * 0.8, base, r * 0.55, r * 2.2),
        (cx + r * 1.9, base, r * 0.45, r * 1.7),
    ]
    for (x, y, tw, th) in towers:
        c.rect(x - tw, y - th, x + tw, y, width=2.8)
        c.polygon([(x - tw * 1.3, y - th), (x, y - th - tw * 1.5), (x + tw * 1.3, y - th)], width=2.8)
        for k in range(2):
            wy = y - th * (0.35 + k * 0.3)
            c.arc(x, wy, tw * 0.32, 0, 180, width=1.8)
            c.line([(x - tw * 0.32, wy), (x - tw * 0.32, wy + tw * 0.4)], width=1.8)
            c.line([(x + tw * 0.32, wy), (x + tw * 0.32, wy + tw * 0.4)], width=1.8)
        c.line([(x, y - th - tw * 1.5), (x, y - th - tw * 2.1)], width=1.8)
        c.polygon([(x, y - th - tw * 2.1), (x + tw * 0.55, y - th - tw * 1.9), (x, y - th - tw * 1.7)], width=1.8)
    # Muralha
    c.rect(cx - r * 2.5, base - r * 0.75, cx + r * 2.5, base, width=2.8)
    for i in range(13):
        x = cx - r * 2.4 + i * r * 0.4
        c.rect(x, base - r * 0.95, x + r * 0.22, base - r * 0.75, width=1.6)
    # Portão
    c.arc(cx, base, r * 0.5, 180, 360, width=3)
    c.line([(cx - r * 0.5, base), (cx - r * 0.5, base + r * 0.35)], width=2.8)
    c.line([(cx + r * 0.5, base), (cx + r * 0.5, base + r * 0.35)], width=2.8)
    # Janelas da muralha
    for i in range(5):
        c.arc(cx - r * 1.8 + i * r * 0.9, base - r * 0.35, r * 0.12, 0, 180, width=1.4)
    # Lua, estrelas, nuvens
    c.circle(w * 0.82, h * 0.18, min(w, h) * 0.075, width=2.4)
    for i in range(18):
        x = rng.uniform(w * 0.12, w * 0.88)
        y = rng.uniform(h * 0.12, h * 0.32)
        _sparkle(c, x, y, rng.uniform(5, 12), 1.3)
    for k in range(3):
        y = h * (0.2 + k * 0.05)
        pts = []
        for i in range(60):
            x = w * 0.12 + i * (w * 0.76) / 59
            pts.append((x, y + math.sin(i * 0.2 + k) * 8))
        c.line(pts, width=1.8)
    # Chão
    for k in range(3):
        pts = []
        for i in range(80):
            x = w * 0.12 + i * (w * 0.76) / 79
            y = h * 0.82 + k * 22 + math.sin(i * 0.18 + k) * 6
            pts.append((x, y))
        c.line(pts, width=1.8)



def _space(c: Canvas, rng: random.Random) -> None:
    w, h = c.w, c.h
    _panel(c, w / 2, h / 2, w * 0.8, h * 0.84, radius=60)
    # Planeta à esquerda
    px, py = w * 0.33, h * 0.48
    pr = min(w, h) * 0.17
    c.circle(px, py, pr, width=3.2)
    for i in range(5):
        c.arc(px, py, pr * (0.35 + i * 0.12), 0, 360, width=1.4)
    for i in range(9):
        a = rng.uniform(0, 2 * math.pi)
        d = rng.uniform(0, pr * 0.8)
        p = _polar(px, py, d, a)
        c.circle(p[0], p[1], rng.uniform(pr * 0.05, pr * 0.12), width=1.6)
    for k in range(3):
        c.ellipse(px, py, pr * (1.55 + k * 0.15), pr * 0.38, width=2.0)
    # Foguete à direita
    rx, ry = w * 0.68, h * 0.46
    rw, rh = pr * 0.4, pr * 0.85
    c.polygon([(rx - rw, ry + rh), (rx - rw, ry - rh * 0.2), (rx, ry - rh * 1.1), (rx + rw, ry - rh * 0.2), (rx + rw, ry + rh)], width=2.8)
    c.circle(rx, ry - rh * 0.1, rw * 0.42, width=2.2)
    c.polygon([(rx - rw, ry + rh * 0.4), (rx - rw * 1.8, ry + rh * 1.1), (rx - rw, ry + rh)], width=2.2)
    c.polygon([(rx + rw, ry + rh * 0.4), (rx + rw * 1.8, ry + rh * 1.1), (rx + rw, ry + rh)], width=2.2)
    for i in range(3):
        c.line([(rx - rw * 0.4 + i * rw * 0.4, ry + rh), (rx - rw * 0.25 + i * rw * 0.4, ry + rh * 1.4)], width=1.8)
    c.line([(rx, ry - rh * 1.1), (rx, ry - rh * 1.5)], width=1.6)
    # Órbitas e estrelas
    c.ellipse(w / 2, h / 2, w * 0.34, h * 0.18, width=1.4)
    for i in range(45):
        x = rng.uniform(w * 0.12, w * 0.88)
        y = rng.uniform(h * 0.14, h * 0.8)
        if (x - px) ** 2 + (y - py) ** 2 < (pr * 1.7) ** 2:
            continue
        if abs(x - rx) < rw * 2 and abs(y - ry) < rh * 1.6:
            continue
        _sparkle(c, x, y, rng.uniform(4, 12), 1.3)
    c.circle(w * 0.2, h * 0.78, pr * 0.16, width=1.8)



def _christmas(c: Canvas, rng: random.Random) -> None:
    w, h = c.w, c.h
    _panel(c, w / 2, h / 2, w * 0.78, h * 0.84, radius=60)
    cx = w / 2
    top = h * 0.24
    base = h * 0.74
    half = min(w, h) * 0.27
    tiers = 4
    for i in range(tiers):
        t0 = top + (base - top) * i / tiers * 0.82
        t1 = top + (base - top) * (i + 1) / tiers
        hw = half * (0.35 + 0.65 * (i + 1) / tiers)
        # Galhos em scallops
        pts = [(cx, t0)]
        steps = 9
        for k in range(steps + 1):
            x = cx + hw * k / steps
            pts.append((x, t1 - (hw - abs(x - cx)) * 0.06))
        pts.append((cx + hw, t1))
        for k in range(steps + 1):
            x = cx + hw - 2 * hw * k / steps
            pts.append((x, t1 - (hw - abs(x - cx)) * 0.06))
        c.polygon(pts, width=2.8)
    c.rect(cx - half * 0.09, base, cx + half * 0.09, base + h * 0.05, width=2.6)
    _star(c, cx, top - 18, half * 0.2, half * 0.09, 5, rotation=-math.pi / 2, width=2.4)
    # Ornamentos
    for i in range(34):
        y = top + (base - top) * 0.12 + rng.random() * (base - top) * 0.8
        max_x = half * (0.2 + 0.75 * (y - top) / (base - top))
        x = cx + rng.uniform(-max_x, max_x)
        r = rng.uniform(5, 12)
        c.circle(x, y, r, width=1.8)
        c.circle(x, y, r * 0.35, width=1.0)
        if rng.random() < 0.5:
            c.line([(x, y - r), (x, y - r * 1.7)], width=1.0)
    # Presentes
    for (x, y, s) in [(cx - half * 1.0, base + h * 0.04, half * 0.3), (cx + half * 0.75, base + h * 0.05, half * 0.24)]:
        c.rect(x, y - s, x + s, y, width=2.4)
        c.line([(x + s / 2, y - s), (x + s / 2, y)], width=1.8)
        c.line([(x, y - s / 2), (x + s, y - s / 2)], width=1.8)
        c.polygon([(x + s / 2, y - s), (x + s * 0.2, y - s * 1.25), (x + s * 0.45, y - s * 1.12)], width=1.6)
        c.polygon([(x + s / 2, y - s), (x + s * 0.8, y - s * 1.25), (x + s * 0.55, y - s * 1.12)], width=1.6)
    # Flocos
    for i in range(14):
        x = rng.uniform(w * 0.13, w * 0.87)
        y = rng.uniform(h * 0.13, h * 0.32)
        if abs(x - cx) < half * 1.1 and y > top - 40:
            continue
        _snowflake(c, x, y, rng.uniform(10, 22))



def _snowflake(c: Canvas, cx: float, cy: float, r: float) -> None:
    for i in range(6):
        a = i * math.pi / 3
        p = _polar(cx, cy, r, a)
        c.line([(cx, cy), p], width=1.6)
        for t in (0.5, 0.75):
            base = _polar(cx, cy, r * t, a)
            for side in (-1, 1):
                branch = _rotate((base[0] + r * 0.24, base[1]), a + side * 0.7, base)
                c.line([base, branch], width=1.2)


def _halloween(c: Canvas, rng: random.Random) -> None:
    w, h = c.w, c.h
    _panel(c, w / 2, h / 2, w * 0.78, h * 0.84, radius=60)
    cx, cy = w / 2, h * 0.52
    r = min(w, h) * 0.19
    # Abóbora
    c.ellipse(cx, cy, r * 1.5, r, width=3.2)
    c.ellipse(cx - r * 0.6, cy, r * 0.55, r * 0.95, width=2.2)
    c.ellipse(cx + r * 0.6, cy, r * 0.55, r * 0.95, width=2.2)
    c.ellipse(cx, cy, r * 0.25, r * 0.95, width=1.8)
    c.line([(cx, cy - r), (cx, cy - r * 1.35)], width=3.4)
    c.line([(cx, cy - r * 1.35), (cx + r * 0.2, cy - r * 1.5)], width=2.6)
    # Rosto
    c.polygon([(cx - r * 0.8, cy - r * 0.3), (cx - r * 0.4, cy - r * 0.15), (cx - r * 0.75, cy + r * 0.05)], width=2.2)
    c.polygon([(cx + r * 0.8, cy - r * 0.3), (cx + r * 0.4, cy - r * 0.15), (cx + r * 0.75, cy + r * 0.05)], width=2.2)
    c.polygon([(cx - r * 0.4, cy + r * 0.35), (cx + r * 0.4, cy + r * 0.35), (cx, cy + r * 0.6)], width=2.2)
    c.line([(cx - r * 0.35, cy + r * 0.35), (cx - r * 0.2, cy + r * 0.15), (cx, cy + r * 0.35), (cx + r * 0.2, cy + r * 0.15), (cx + r * 0.35, cy + r * 0.35)], width=2.0)
    # Morcegos
    for i in range(5):
        x = rng.uniform(w * 0.15, w * 0.85)
        y = rng.uniform(h * 0.15, h * 0.3)
        if abs(x - cx) < r * 2:
            continue
        _bat(c, x, y, rng.uniform(16, 30))
    # Lua
    c.circle(w * 0.82, h * 0.18, min(w, h) * 0.07, width=2.4)
    # Cerca
    for i in range(14):
        x = w * 0.13 + i * (w * 0.74) / 13
        c.line([(x, h * 0.8), (x, h * 0.72)], width=2.0)
        c.polygon([(x, h * 0.72), (x + 7, h * 0.745), (x, h * 0.77)], width=1.4)
    c.line([(w * 0.13, h * 0.76), (w * 0.87, h * 0.76)], width=2.0)
    # Estrelas
    for i in range(10):
        _sparkle(c, rng.uniform(w * 0.12, w * 0.88), rng.uniform(h * 0.12, h * 0.3), rng.uniform(4, 9), 1.2)


def _bat(c: Canvas, cx: float, cy: float, r: float) -> None:
    c.polygon([(cx, cy), (cx - r * 0.4, cy - r * 0.5), (cx - r, cy - r * 0.2), (cx - r * 0.8, cy + r * 0.4), (cx - r * 0.35, cy + r * 0.1), (cx, cy + r * 0.35)], width=1.6)
    c.polygon([(cx, cy), (cx + r * 0.4, cy - r * 0.5), (cx + r, cy - r * 0.2), (cx + r * 0.8, cy + r * 0.4), (cx + r * 0.35, cy + r * 0.1), (cx, cy + r * 0.35)], width=1.6)
    c.ellipse(cx, cy, r * 0.18, r * 0.3, width=1.6)


def _celtic(c: Canvas, rng: random.Random) -> None:
    w, h = c.w, c.h
    cx, cy = w / 2, h / 2
    R = min(w, h) * 0.4
    _panel_circle(c, cx, cy, R + 30)
    # Moldura de nós (faixas entrelaçadas)
    for ring in range(3):
        r = R * (0.55 + ring * 0.16)
        bands = 12 + ring * 2
        for i in range(bands):
            a0 = i * 2 * math.pi / bands
            a1 = a0 + 2 * math.pi / bands * 0.82
            pts = []
            for k in range(20):
                t = k / 19
                a = a0 + (a1 - a0) * t
                pts.append(_polar(cx, cy, r + R * 0.05 * math.sin(t * math.pi * 2), a))
            c.line(pts, width=6.0)
            # Falha central para simular trançado
            mid = _polar(cx, cy, r, (a0 + a1) / 2)
            c.circle(mid[0], mid[1], 7, width=0, fill=255)
            c.line([_polar(mid[0], mid[1], 0, 0), _polar(mid[0], mid[1], 0, 0)], width=0)
    # Triquetra central
    for k in range(3):
        a = k * 2 * math.pi / 3 - math.pi / 2
        pts = []
        for i in range(60):
            t = i / 59
            rr = R * 0.22 * (1 + 0.55 * math.sin(math.pi * t))
            pts.append(_polar(cx, cy, rr, a + t * 2.2))
        c.line(pts, width=4.0)
    c.circle(cx, cy, R * 0.09, width=2.6)
    c.circle(cx, cy, R * 0.035, width=1.8)
    # Nós nos cantos
    for (x, y) in [(w * 0.16, h * 0.16), (w * 0.84, h * 0.16), (w * 0.16, h * 0.84), (w * 0.84, h * 0.84)]:
        for k in range(3):
            c.circle(x, y, R * (0.05 + k * 0.035), width=1.8)



def _japanese(c: Canvas, rng: random.Random) -> None:
    w, h = c.w, c.h
    _panel(c, w / 2, h / 2, w * 0.8, h * 0.84, radius=60)
    cx, cy = w / 2, h * 0.48
    r = min(w, h) * 0.16
    # Koi
    body = _bezier([(cx - r * 1.8, cy + r * 0.2), (cx - r * 0.8, cy - r * 0.9), (cx + r * 0.9, cy - r * 0.8), (cx + r * 1.6, cy)], 20)
    body += _bezier([(cx + r * 1.6, cy), (cx + r * 0.9, cy + r * 0.8), (cx - r * 0.8, cy + r * 0.9), (cx - r * 1.8, cy + r * 0.2)], 20)
    c.polygon(body, width=3.0)
    c.polygon([(cx - r * 1.7, cy + r * 0.2), (cx - r * 2.3, cy - r * 0.5), (cx - r * 2.2, cy + r * 0.6)], width=2.4)
    c.polygon([(cx - r * 0.2, cy - r * 0.8), (cx + r * 0.2, cy - r * 1.4), (cx + r * 0.6, cy - r * 0.75)], width=2.2)
    c.polygon([(cx - r * 0.2, cy + r * 0.8), (cx + r * 0.2, cy + r * 1.4), (cx + r * 0.6, cy + r * 0.75)], width=2.2)
    c.circle(cx + r * 1.05, cy - r * 0.15, r * 0.11, width=2.2)
    c.circle(cx + r * 1.05, cy - r * 0.15, r * 0.045, width=0, fill=0)
    for row in range(3):
        for col in range(6):
            x = cx - r * 0.8 + col * r * 0.3
            y = cy - r * 0.45 + row * r * 0.33 + (col % 2) * r * 0.1
            c.arc(x, y, r * 0.14, 200, 340, width=1.5)
    # Ondas seigaiha
    for k in range(3):
        y = h * 0.78 + k * 38
        for i in range(11):
            x = w * 0.12 + i * (w * 0.76) / 10
            c.arc(x, y, 55, 180, 360, width=1.8)
            c.arc(x, y + 10, 44, 180, 360, width=1.4)
    # Cerejeira
    for side in (0.18, 0.82):
        x = w * side
        pts = []
        for i in range(18):
            t = i / 17
            pts.append((x + math.sin(t * 5) * 34, h * 0.7 - t * h * 0.36))
        c.line(pts, width=3.4)
        for k in range(8):
            px = x + rng.uniform(-90, 90)
            py = h * (0.3 + rng.random() * 0.18)
            _flower(c, px, py, rng.uniform(16, 28), 5, rng, angle=rng.uniform(0, 2), width=1.8)
    # Torii no topo
    tx, ty = cx, h * 0.2
    c.line([(tx - 110, ty + 70), (tx - 95, ty)], width=3.4)
    c.line([(tx + 110, ty + 70), (tx + 95, ty)], width=3.4)
    c.line([(tx - 140, ty + 8), (tx + 140, ty + 8)], width=4.2)
    c.line([(tx - 120, ty + 36), (tx + 120, ty + 36)], width=3.4)
    c.line([(tx - 160, ty), (tx + 160, ty)], width=4.2)



def _food(c: Canvas, rng: random.Random) -> None:
    w, h = c.w, c.h
    _panel(c, w / 2, h / 2, w * 0.76, h * 0.8, radius=60)
    cx, cy = w / 2, h * 0.5
    r = min(w, h) * 0.2
    kind = rng.choice(["cupcake", "icecream", "donut"])
    if kind == "cupcake":
        c.polygon([(cx - r * 0.9, cy), (cx - r * 0.65, cy + r * 1.3), (cx + r * 0.65, cy + r * 1.3), (cx + r * 0.9, cy)], width=2.8)
        for i in range(7):
            x = cx - r * 0.75 + i * r * 0.25
            c.line([(x, cy), (cx + (x - cx) * 0.75, cy + r * 1.3)], width=1.6)
        pts = [(cx + math.cos(math.pi + i / 59 * math.pi) * r * 0.95, cy + math.sin(math.pi + i / 59 * math.pi) * r * 0.55) for i in range(60)]
        pts += [(cx + r * 0.95, cy), (cx - r * 0.95, cy)]
        c.polygon(pts, width=2.8)
        for i in range(3):
            c.arc(cx, cy - r * 0.2 - i * r * 0.12, r * (0.7 - i * 0.16), 180, 360, width=1.8)
        c.circle(cx, cy - r * 0.55, r * 0.12, width=2.0)
        c.line([(cx, cy - r * 0.67), (cx + 10, cy - r * 0.9)], width=1.8)
    elif kind == "icecream":
        c.polygon([(cx - r * 0.7, cy), (cx, cy + r * 1.6), (cx + r * 0.7, cy)], width=2.8)
        for i in range(4):
            c.line([(cx - r * 0.7 + i * r * 0.28, cy), (cx + i * r * 0.1, cy + r * 1.3)], width=1.4)
            c.line([(cx + r * 0.7 - i * r * 0.28, cy), (cx - i * r * 0.1, cy + r * 1.3)], width=1.4)
        c.circle(cx, cy - r * 0.25, r * 0.7, width=2.8)
        c.circle(cx - r * 0.45, cy - r * 0.7, r * 0.45, width=2.2)
        c.circle(cx + r * 0.45, cy - r * 0.7, r * 0.45, width=2.2)
        for i in range(12):
            a = rng.uniform(0, 2 * math.pi)
            d = rng.uniform(0, r * 0.5)
            p = _polar(cx, cy - r * 0.25, d, a)
            c.dot(p[0], p[1], 3)
    else:
        c.circle(cx, cy, r * 1.2, width=3.0)
        c.circle(cx, cy, r * 0.42, width=2.8)
        pts = []
        for i in range(80):
            a = i * 2 * math.pi / 80
            pts.append(_polar(cx, cy, r * (0.85 + 0.12 * math.sin(7 * a)), a))
        c.polygon(pts, width=2.4)
        for i in range(30):
            a = rng.uniform(0, 2 * math.pi)
            d = rng.uniform(r * 0.5, r * 1.05)
            p = _polar(cx, cy, d, a)
            c.line([(p[0] - 7, p[1]), (p[0] + 7, p[1])], width=1.8)
    for i in range(10):
        x = rng.uniform(w * 0.14, w * 0.86)
        y = rng.uniform(h * 0.14, h * 0.84)
        if abs(x - cx) < r * 1.8 and abs(y - cy) < r * 1.8:
            continue
        _sparkle(c, x, y, rng.uniform(4, 10), 1.2)



def _architecture(c: Canvas, rng: random.Random) -> None:
    w, h = c.w, c.h
    _panel(c, w / 2, h / 2, w * 0.8, h * 0.84, radius=60)
    cx = w / 2
    base = h * 0.78
    buildings = [
        (cx - 380, 240, 170, 480),
        (cx - 180, 320, 150, 400),
        (cx + 30, 200, 200, 520),
        (cx + 260, 280, 160, 440),
    ]
    for (x, top, bw, bh) in buildings:
        c.rect(x, top, x + bw, base, width=2.8)
        c.polygon([(x - 12, top), (x + bw / 2, top - 65), (x + bw + 12, top)], width=2.6)
        cols = max(2, int(bw / 55))
        rows = max(3, int(bh / 80))
        for rr in range(rows):
            for k in range(cols):
                wx = x + 22 + k * (bw - 44) / max(1, cols - 1)
                wy = top + 40 + rr * (bh - 70) / max(1, rows - 1)
                c.rect(wx - 11, wy - 16, wx + 11, wy + 16, width=1.6)
                c.arc(wx, wy - 16, 11, 180, 360, width=1.6)
        c.line([(x + bw / 2, top - 65), (x + bw / 2, top - 100)], width=1.8)
    # Torre central
    c.rect(cx - 60, base - 640, cx + 60, base, width=2.8)
    c.polygon([(cx - 80, base - 640), (cx, base - 780), (cx + 80, base - 640)], width=2.8)
    c.circle(cx, base - 570, 26, width=2.2)
    c.line([(cx, base - 780), (cx, base - 840)], width=1.8)
    # Chão, árvores, nuvens
    c.line([(w * 0.12, base), (w * 0.88, base)], width=2.8)
    for side in (-1, 1):
        x = cx + side * 480
        c.line([(x, base), (x, base - 110)], width=3.4)
        c.circle(x, base - 150, 70, width=2.4)
        c.circle(x - 38, base - 115, 48, width=2.0)
        c.circle(x + 38, base - 115, 48, width=2.0)
    for i in range(3):
        x = w * 0.18 + i * w * 0.28
        y = h * 0.18 + (i % 2) * 30
        for k in range(3):
            c.circle(x + k * 40, y, 30, width=1.6)



def _words(c: Canvas, rng: random.Random) -> None:
    w, h = c.w, c.h
    _panel(c, w / 2, h / 2, w * 0.78, h * 0.82, radius=60)
    words = ["RESPIRE", "PAZ", "AMOR", "SONHE", "CRIE", "GRATIDÃO", "CALMA", "LUZ"]
    word = rng.choice(words)
    font = _fit_font(c, word, w * 0.62, int(w * 0.13))
    c.text((w / 2, h * 0.46), word, font, anchor="mm", stroke=5)
    # Ornamentos em volta
    r = min(w, h) * 0.28
    for i in range(10):
        a = i * 2 * math.pi / 10
        x, y = _polar(w / 2, h * 0.46, r * 1.15, a)
        _flower(c, x, y, 30, 5, rng, angle=a, width=1.8)
    # Moldura interna pontilhada
    for i in range(80):
        x = rng.uniform(w * 0.14, w * 0.86)
        y = rng.uniform(h * 0.24, h * 0.7)
        if abs(x - w / 2) < w * 0.3 and abs(y - h * 0.46) < h * 0.1:
            continue
        c.dot(x, y, rng.uniform(1.5, 3.5))
    # Cantos
    for (x, y, ang) in [(w * 0.16, h * 0.16, 0.4), (w * 0.84, h * 0.16, 2.7), (w * 0.16, h * 0.84, -0.5), (w * 0.84, h * 0.84, 3.6)]:
        _flower(c, x, y, 38, 6, rng, angle=ang, width=2.0)
        _leaf_shape(c, x, y, ang + 1.1, 55, 18, width_line=1.6)



def _zen(c: Canvas, rng: random.Random) -> None:
    w, h = c.w, c.h
    _panel(c, w / 2, h / 2, w * 0.78, h * 0.84, radius=60)
    cx, cy = w / 2, h * 0.48
    R = min(w, h) * 0.3
    # Enso
    pts = []
    for i in range(160):
        t = i / 159
        a = -math.pi * 0.7 + t * math.pi * 1.75
        pts.append(_polar(cx, cy, R * (1 + 0.05 * math.sin(t * 9)), a))
    c.line(pts, width=9)
    # Lótus
    for layer in range(3):
        n = 8 + layer * 4
        rr = R * (0.6 - layer * 0.14)
        for i in range(n):
            a = i * 2 * math.pi / n + layer * 0.2
            c.polygon(_petal(cx, cy + R * 0.25, a, rr * 0.85, rr * 0.22, sharp=0.9), width=2.0)
    c.circle(cx, cy + R * 0.25, R * 0.11, width=2.2)
    # Pedras
    for (x, y, rw, rh) in [(cx + R * 0.8, cy + R * 0.7, 62, 34), (cx + R * 0.8, cy + R * 0.55, 48, 26), (cx + R * 0.8, cy + R * 0.43, 34, 20)]:
        c.ellipse(x, y, rw, rh, width=2.0)
        c.arc(x, y, rw * 0.7, 200, 340, width=1.2)
    # Bambu
    for side in (0.14, 0.86):
        x = w * side
        for k in range(4):
            y0 = h * 0.78 - k * h * 0.14
            c.line([(x + k * 6, y0), (x + k * 6, y0 - h * 0.12)], width=2.8)
            c.line([(x + k * 6 - 16, y0 - h * 0.12), (x + k * 6 + 16, y0 - h * 0.12)], width=1.8)
            _leaf_shape(c, x + k * 6, y0 - h * 0.12, rng.uniform(-1, 1), 50, 12, width_line=1.4)
    # Areia
    for k in range(5):
        pts = []
        for i in range(80):
            x = w * 0.14 + i * (w * 0.72) / 79
            y = h * 0.82 + k * 12 + math.sin(i * 0.2 + k) * 5
            pts.append((x, y))
        c.line(pts, width=1.2)



# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------

MOTIFS = {
    "mandala": _mandala,
    "geometric": _geometric,
    "paisley": _paisley,
    "floral": _floral,
    "nature": _nature,
    "ocean": _ocean,
    "animal": _animal,
    "fantasy": _fantasy,
    "space": _space,
    "christmas": _christmas,
    "halloween": _halloween,
    "celtic": _celtic,
    "japanese": _japanese,
    "food": _food,
    "architecture": _architecture,
    "words": _words,
    "zen": _zen,
}

BG_KIND = {
    "paisley": "dots",
    "floral": "leaves",
    "nature": "leaves",
    "ocean": "dots",
    "animal": "leaves",
    "fantasy": "sparkle",
    "space": "sparkle",
    "christmas": "dots",
    "celtic": "dots",
    "japanese": "waves",
    "food": "dots",
    "architecture": "dots",
    "words": "dots",
    "zen": "dots",
}


def _fit_font(c: Canvas, text: str, max_width: float, start_size: int) -> ImageFont.FreeTypeFont:
    size = start_size
    while size > 20:
        font = _font(size, bold=True)
        try:
            box = c.d.textbbox((0, 0), text, font=font.font_variant(size=int(size * c.scale)))
            width = (box[2] - box[0]) / c.scale
        except Exception:
            width = len(text) * size * 0.65
        if width <= max_width:
            return font
        size -= 4
    return _font(20, bold=True)


def generate_page(
    motif: str,
    width: int,
    height: int,
    seed: int,
    theme_name: str = "",
    line_style: str = "enhanced",
) -> Tuple[bytes, dict]:
    rng = random.Random(seed)
    line_scale = {"standard": 1.32, "enhanced": 1.0, "detailed": 0.78}.get(line_style, 1.0)
    c = Canvas(width, height, scale=2, line_scale=line_scale)
    _bg(c, rng, BG_KIND.get(motif, "dots"))
    fn = MOTIFS.get(motif, _mandala)
    fn(c, rng)
    _frame(c)
    img = c.finish()
    out = io.BytesIO()
    img.save(out, format="PNG", dpi=(300, 300), optimize=True)
    # Fração de tinta (preto) para validação
    hist = img.histogram()
    total = width * height
    black = sum(hist[:128])
    return out.getvalue(), {
        "black_ratio": round(black / total, 4),
        "method": f"local:{motif}",
        "width": width,
        "height": height,
        "theme": theme_name,
        "valid": True,
    }
