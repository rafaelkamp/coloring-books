"""
Cenas em linha para os livros com história.

A partir das "notas de ilustração" do roteiro, o módulo desenha cenas
simples (castelo, floresta, coelhinho, dragão, fada...) em preto e branco,
para que o desenho acompanhe a história mesmo quando o livro é gerado
sem IA, totalmente offline.

O traço é feito com o mesmo motor de `procedural.py`, então o resultado
tem a mesma nitidez e o mesmo estilo de linha dos demais desenhos.

Convenção de posição: os elementos "de chão" são desenhados com a base
em `cy` (ou seja, apoiam no chão); os "flutuantes" são desenhados
centralizados em `cy`; os "de céu" ficam na parte alta da página.
"""

from __future__ import annotations

import io
import math
import random
import re
import unicodedata
from typing import Callable, Dict, List, Optional, Tuple

from PIL import Image

import procedural


# ---------------------------------------------------------------------------
# Utilidades de texto
# ---------------------------------------------------------------------------

def normalize(text: str) -> str:
    """Remove acentos e coloca em minúsculas, para buscar palavras-chave."""
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in text if not unicodedata.combining(ch)).lower()


def has(text: str, *words: str) -> bool:
    """Verifica palavras-chave respeitando o começo e o fim das palavras."""
    for word in words:
        if re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", text):
            return True
    return False


# ---------------------------------------------------------------------------
# Elementos da cena
# ---------------------------------------------------------------------------

def _ground(c: procedural.Canvas, rng: random.Random, y: float, width: float) -> None:
    c.line([(0, y), (width, y)], width=2.4)
    for _ in range(int(width / 110)):
        x = rng.uniform(width * 0.02, width * 0.98)
        c.line([(x, y), (x - rng.uniform(4, 12), y - rng.uniform(10, 26))], width=1.6)
        c.line([(x, y), (x + rng.uniform(4, 12), y - rng.uniform(8, 22))], width=1.6)


def _hills(c: procedural.Canvas, rng: random.Random, base_y: float, width: float) -> None:
    """Colinas suaves atrás da cena (metades de elipse apoiadas no chão)."""
    for _ in range(3):
        cx = rng.choice([rng.uniform(width * 0.06, width * 0.28), rng.uniform(width * 0.72, width * 0.94)])
        rx = rng.uniform(width * 0.12, width * 0.2)
        ry = rng.uniform(width * 0.04, width * 0.07)
        pts = []
        for step in range(25):
            angle = math.pi * step / 24
            pts.append((cx + rx * math.cos(angle), base_y - ry * math.sin(angle)))
        c.line(pts, width=1.8)


def _blob(c: procedural.Canvas, points: List[Tuple[float, float]], width: float = 2.4) -> None:
    """Contorno orgânico (curva suave) a partir de pontos de controle."""
    c.line(procedural._smooth_closed(points), width=width)


def _battlements(c: procedural.Canvas, cx: float, top: float, span: float, size: float) -> None:
    """Ameias no topo de uma parede ou torre."""
    n = max(3, int(round(span / (size * 2.6))))
    step = span / n
    for i in range(n):
        x = cx - span / 2 + step * (i + 0.5)
        c.rect(x - step * 0.26, top - size, x + step * 0.26, top, width=2.0)


def _sun(c: procedural.Canvas, cx: float, cy: float, r: float) -> None:
    c.circle(cx, cy, r, width=2.6)
    for i in range(12):
        a = i * math.pi / 6
        c.line(
            [(cx + math.cos(a) * r * 1.25, cy + math.sin(a) * r * 1.25),
             (cx + math.cos(a) * r * 1.6, cy + math.sin(a) * r * 1.6)],
            width=2.0,
        )


def _moon(c: procedural.Canvas, cx: float, cy: float, r: float) -> None:
    c.arc(cx, cy, r, 55, 305, width=3.0)
    c.arc(cx + r * 0.42, cy, r * 0.92, 235, 125, width=3.0)


def _cloud(c: procedural.Canvas, cx: float, cy: float, s: float) -> None:
    c.circle(cx - s * 0.45, cy, s * 0.32, width=2.2)
    c.circle(cx, cy - s * 0.12, s * 0.42, width=2.2)
    c.circle(cx + s * 0.48, cy, s * 0.3, width=2.2)
    c.line([(cx - s * 0.72, cy + s * 0.2), (cx + s * 0.74, cy + s * 0.2)], width=2.2)


def _star(c: procedural.Canvas, cx: float, cy: float, r: float, points: int = 5, width: float = 2.4) -> None:
    procedural._star(c, cx, cy, r, r * 0.42, points=points, rotation=-math.pi / 2, width=width)


def _castle(c: procedural.Canvas, cx: float, base_y: float, s: float) -> None:
    """Castelo de conto: muralha com ameias, duas torres e torre central."""
    keep_w = s * 1.22
    keep_h = s * 0.66
    top = base_y - keep_h

    # Muralha central
    c.rect(cx - keep_w / 2, top, cx + keep_w / 2, base_y, width=2.6)
    _battlements(c, cx, top, keep_w, s * 0.075)

    # Torre central
    tw = s * 0.34
    ttop = top - s * 0.44
    c.rect(cx - tw / 2, ttop, cx + tw / 2, top + s * 0.04, width=2.4)
    _battlements(c, cx, ttop, tw, s * 0.065)
    c.polygon(
        [(cx - tw * 0.8, ttop), (cx, ttop - s * 0.28), (cx + tw * 0.8, ttop)],
        width=2.4,
    )
    c.line([(cx, ttop - s * 0.28), (cx, ttop - s * 0.44)], width=1.8)
    c.polygon(
        [(cx, ttop - s * 0.44), (cx + s * 0.15, ttop - s * 0.39), (cx, ttop - s * 0.33)],
        width=1.6,
    )

    # Torres laterais
    tw2 = s * 0.30
    for sign in (-1, 1):
        tx = cx + sign * keep_w * 0.56
        ttop2 = base_y - s * 1.02
        c.rect(tx - tw2 / 2, ttop2, tx + tw2 / 2, base_y, width=2.4)
        _battlements(c, tx, ttop2, tw2, s * 0.065)
        c.polygon(
            [(tx - tw2 * 0.82, ttop2), (tx, ttop2 - s * 0.26), (tx + tw2 * 0.82, ttop2)],
            width=2.4,
        )
        c.line([(tx, ttop2 - s * 0.26), (tx, ttop2 - s * 0.42)], width=1.8)
        c.polygon(
            [(tx, ttop2 - s * 0.42), (tx + s * 0.14, ttop2 - s * 0.37), (tx, ttop2 - s * 0.31)],
            width=1.6,
        )
        c.rect(
            tx - s * 0.045,
            ttop2 + s * 0.18,
            tx + s * 0.045,
            ttop2 + s * 0.34,
            width=1.8,
            radius=s * 0.04,
        )

    # Portão em arco
    gw = s * 0.15
    gh = s * 0.30
    c.rect(cx - gw, base_y - gh, cx + gw, base_y, width=2.4)
    c.arc(cx, base_y - gh, gw, 180, 360, width=2.4)

    # Janelas da muralha
    for dx in (-keep_w * 0.31, keep_w * 0.31):
        c.rect(
            cx + dx - s * 0.05,
            top + s * 0.16,
            cx + dx + s * 0.05,
            top + s * 0.32,
            width=1.8,
            radius=s * 0.045,
        )


def _tree(c: procedural.Canvas, cx: float, base_y: float, s: float, pine: bool = False) -> None:
    trunk_h = s * 0.40
    trunk_w = s * 0.085
    c.rect(cx - trunk_w, base_y - trunk_h, cx + trunk_w, base_y, width=2.4)
    c.line([(cx, base_y - trunk_h * 0.72), (cx - s * 0.17, base_y - trunk_h * 1.06)], width=1.8)
    c.line([(cx, base_y - trunk_h * 0.80), (cx + s * 0.17, base_y - trunk_h * 1.14)], width=1.8)
    if pine:
        for i in range(3):
            w = s * (0.52 - i * 0.13)
            y = base_y - trunk_h - i * s * 0.24
            c.polygon([(cx - w, y + s * 0.26), (cx, y - s * 0.16), (cx + w, y + s * 0.26)], width=2.4)
    else:
        # Copa recortada, em forma de nuvem
        cy = base_y - trunk_h - s * 0.20
        pts = []
        for i in range(12):
            a = -math.pi / 2 + i * 2 * math.pi / 12
            r = s * (0.34 if i % 2 == 0 else 0.26)
            pts.append((cx + math.cos(a) * r * 1.15, cy + math.sin(a) * r))
        _blob(c, pts, width=2.4)


def _mushroom(c: procedural.Canvas, cx: float, base_y: float, s: float) -> None:
    c.rect(cx - s * 0.09, base_y - s * 0.38, cx + s * 0.09, base_y, width=2.2)
    c.arc(cx, base_y - s * 0.38, s * 0.34, 180, 360, width=2.6)
    c.line([(cx - s * 0.34, base_y - s * 0.38), (cx + s * 0.34, base_y - s * 0.38)], width=2.6)
    for dx, dy in ((-0.14, -0.48), (0.1, -0.54), (0.0, -0.44)):
        c.dot(cx + dx * s, base_y + dy * s, s * 0.04)


def _flower(c: procedural.Canvas, cx: float, base_y: float, s: float) -> None:
    top = base_y - s * 0.5
    c.line([(cx, base_y), (cx, top)], width=2.0)
    c.ellipse(cx - s * 0.15, base_y - s * 0.3, s * 0.13, s * 0.06, width=1.6)
    for i in range(6):
        a = i * 2 * math.pi / 6
        px = cx + math.cos(a) * s * 0.14
        py = top + math.sin(a) * s * 0.14
        c.ellipse(px, py, s * 0.1, s * 0.07, width=1.8)
    c.circle(cx, top, s * 0.05, width=1.8)


def _bunny(c: procedural.Canvas, cx: float, base_y: float, s: float) -> None:
    body_w, body_h = s * 0.40, s * 0.36
    body_y = base_y - body_h / 2
    head_r = s * 0.19
    head_y = body_y - body_h * 0.66 - head_r * 0.55

    # Orelhas (ficam atrás da cabeça)
    for sign in (-1, 1):
        ear = [
            (cx + sign * head_r * 0.16, head_y - head_r * 0.62),
            (cx + sign * head_r * 0.66, head_y - head_r * 1.95),
            (cx + sign * head_r * 1.00, head_y - head_r * 1.50),
            (cx + sign * head_r * 0.76, head_y - head_r * 0.38),
        ]
        _blob(c, ear, width=2.4)

    # Corpo e barriga
    c.ellipse(cx, body_y, body_w, body_h, width=2.6)
    c.ellipse(cx, body_y + body_h * 0.14, body_w * 0.52, body_h * 0.52, width=1.8)

    # Cabeça
    c.circle(cx, head_y, head_r, width=2.6)
    c.dot(cx - head_r * 0.32, head_y - head_r * 0.06, s * 0.022)
    c.dot(cx + head_r * 0.32, head_y - head_r * 0.06, s * 0.022)
    c.dot(cx, head_y + head_r * 0.24, s * 0.016)
    c.arc(cx, head_y + head_r * 0.30, head_r * 0.28, 20, 160, width=1.6)

    # Patinhas e rabinho
    for sign in (-1, 1):
        c.ellipse(
            cx + sign * body_w * 0.46,
            base_y - s * 0.035,
            s * 0.095,
            s * 0.05,
            width=2.2,
        )
    c.circle(cx + body_w * 0.94, body_y - body_h * 0.12, s * 0.075, width=2.2)


def _dragon(c: procedural.Canvas, cx: float, base_y: float, s: float) -> None:
    """Dragão simpático: corpo redondo, asas de morcego, chifres e rabinho."""
    body_w, body_h = s * 0.50, s * 0.34
    body_y = base_y - s * 0.55
    head_r = s * 0.23
    head_x = cx + body_w * 0.82
    head_y = body_y - body_h * 0.62

    # ---- asas (ficam atrás do corpo)
    for sign in (-1, 1):
        wx = cx + sign * body_w * 0.30
        wy = body_y - body_h * 0.55
        wing = [
            (wx, wy),
            (wx + sign * body_w * 0.38, wy - body_h * 1.20),
            (wx + sign * body_w * 1.05, wy - body_h * 1.00),
            (wx + sign * body_w * 0.80, wy - body_h * 0.45),
            (wx + sign * body_w * 1.15, wy - body_h * 0.05),
            (wx + sign * body_w * 0.55, wy + body_h * 0.28),
        ]
        c.line(wing + [wing[0]], width=2.2)
        c.line([wing[0], wing[3]], width=1.6)

    # ---- cauda
    tail = [
        (cx - body_w * 0.80, body_y + body_h * 0.25),
        (cx - body_w * 1.30, body_y + body_h * 0.45),
        (cx - body_w * 1.55, body_y + body_h * 0.05),
        (cx - body_w * 1.35, body_y - body_h * 0.40),
    ]
    c.line(tail, width=2.6)
    tx, ty = tail[-1]
    c.polygon(
        [(tx - s * 0.055, ty + s * 0.02), (tx, ty - s * 0.11), (tx + s * 0.055, ty + s * 0.02)],
        width=2.0,
    )

    # ---- pernas (desenhadas antes do corpo, para ele cobrir o topo delas)
    for dx in (-body_w * 0.42, body_w * 0.20):
        lx = cx + dx
        c.rect(
            lx - s * 0.07,
            body_y + body_h * 0.80,
            lx + s * 0.07,
            base_y - s * 0.025,
            width=2.2,
            radius=s * 0.03,
        )
        c.line(
            [(lx - s * 0.07, base_y - s * 0.025), (lx + s * 0.10, base_y - s * 0.025)],
            width=2.2,
        )

    # ---- corpo
    c.ellipse(cx, body_y, body_w, body_h, width=2.8)

    # ---- barriga listrada
    for i in range(3):
        yy = body_y + body_h * (0.10 + i * 0.24)
        c.line([(cx - body_w * 0.20, yy), (cx + body_w * 0.16, yy)], width=1.8)

    # ---- espinhos nas costas
    for i in range(3):
        sx = cx - body_w * 0.34 + i * body_w * 0.28
        c.polygon(
            [(sx - s * 0.035, body_y - body_h * 0.94),
             (sx, body_y - body_h * 1.30),
             (sx + s * 0.035, body_y - body_h * 0.94)],
            width=1.8,
        )

    # ---- cabeça com focinho
    head_pts = [
        (head_x - head_r * 0.10, head_y - head_r * 1.00),
        (head_x + head_r * 0.70, head_y - head_r * 0.72),
        (head_x + head_r * 1.12, head_y - head_r * 0.22),
        (head_x + head_r * 1.22, head_y + head_r * 0.18),
        (head_x + head_r * 0.92, head_y + head_r * 0.48),
        (head_x + head_r * 0.30, head_y + head_r * 0.78),
        (head_x - head_r * 0.52, head_y + head_r * 0.68),
        (head_x - head_r * 0.98, head_y + head_r * 0.04),
        (head_x - head_r * 0.90, head_y - head_r * 0.58),
    ]
    _blob(c, head_pts, width=2.8)

    # ---- olho, narina e sorriso
    c.dot(head_x + head_r * 0.30, head_y - head_r * 0.26, s * 0.022)
    c.dot(head_x + head_r * 0.98, head_y - head_r * 0.02, s * 0.013)
    c.arc(head_x + head_r * 0.80, head_y + head_r * 0.16, head_r * 0.26, 10, 120, width=1.6)

    # ---- chifres
    for sign in (-1, 1):
        c.polygon(
            [(head_x + sign * head_r * 0.16, head_y - head_r * 0.88),
             (head_x + sign * head_r * 0.26, head_y - head_r * 1.48),
             (head_x + sign * head_r * 0.56, head_y - head_r * 0.72)],
            width=1.8,
        )


def _fairy(c: procedural.Canvas, cx: float, cy: float, s: float) -> None:
    """Fada com asas, vestido e varinha de estrelas."""
    head_r = s * 0.12
    head_y = cy - s * 0.46

    # Asas (atrás do corpo)
    for sign in (-1, 1):
        wing = [
            (cx + sign * s * 0.06, head_y + head_r * 0.8),
            (cx + sign * s * 0.34, head_y - head_r * 0.6),
            (cx + sign * s * 0.46, head_y + head_r * 1.4),
            (cx + sign * s * 0.14, head_y + head_r * 1.9),
        ]
        _blob(c, wing, width=2.2)

    # Vestido
    c.polygon(
        [(cx - s * 0.09, head_y + head_r * 0.9),
         (cx + s * 0.09, head_y + head_r * 0.9),
         (cx + s * 0.23, cy + s * 0.34),
         (cx - s * 0.23, cy + s * 0.34)],
        width=2.4,
    )

    # Cabeça e cabelo
    c.circle(cx, head_y, head_r, width=2.4)
    c.arc(cx, head_y, head_r * 1.04, 180, 360, width=2.2)
    c.dot(cx - head_r * 0.32, head_y - head_r * 0.05, s * 0.014)
    c.dot(cx + head_r * 0.32, head_y - head_r * 0.05, s * 0.014)
    c.arc(cx, head_y + head_r * 0.14, head_r * 0.36, 25, 155, width=1.6)

    # Braço e varinha
    c.line(
        [(cx + s * 0.08, head_y + head_r * 1.15), (cx + s * 0.26, cy + s * 0.02)],
        width=1.8,
    )
    c.line([(cx + s * 0.26, cy + s * 0.02), (cx + s * 0.44, cy - s * 0.36)], width=1.8)
    _star(c, cx + s * 0.48, cy - s * 0.46, s * 0.10, width=1.8)

    # Estrelinhas ao redor
    for dx, dy in ((-0.38, 0.42), (0.34, 0.50), (0.02, 0.58)):
        _star(c, cx + dx * s, cy + dy * s, s * 0.045, points=4, width=1.4)


def _princess(c: procedural.Canvas, cx: float, base_y: float, s: float) -> None:
    """Princesa: cabelo longo, coroa, corpete e saia com barra ondulada."""
    head_r = s * 0.135
    head_y = base_y - s * 0.80
    shoulder_y = head_y + head_r * 1.15
    waist_y = base_y - s * 0.44

    # Cabelo (atrás da cabeça)
    hair = [
        (cx - head_r * 1.12, head_y - head_r * 0.50),
        (cx, head_y - head_r * 1.24),
        (cx + head_r * 1.12, head_y - head_r * 0.50),
        (cx + head_r * 1.26, head_y + head_r * 1.25),
        (cx + head_r * 0.92, shoulder_y + s * 0.06),
        (cx - head_r * 0.92, shoulder_y + s * 0.06),
        (cx - head_r * 1.26, head_y + head_r * 1.25),
    ]
    _blob(c, hair, width=2.4)

    # Rosto
    c.circle(cx, head_y, head_r, width=2.4)
    c.dot(cx - head_r * 0.32, head_y - head_r * 0.04, s * 0.016)
    c.dot(cx + head_r * 0.32, head_y - head_r * 0.04, s * 0.016)
    c.arc(cx, head_y + head_r * 0.16, head_r * 0.40, 25, 155, width=1.8)

    # Coroa
    c.polygon(
        [(cx - head_r * 0.88, head_y - head_r * 0.86),
         (cx - head_r * 0.44, head_y - head_r * 1.56),
         (cx, head_y - head_r * 0.86),
         (cx + head_r * 0.44, head_y - head_r * 1.56),
         (cx + head_r * 0.88, head_y - head_r * 0.86)],
        width=2.2,
    )

    # Corpete
    c.polygon(
        [(cx - head_r * 0.60, shoulder_y),
         (cx + head_r * 0.60, shoulder_y),
         (cx + head_r * 0.82, waist_y),
         (cx - head_r * 0.82, waist_y)],
        width=2.4,
    )

    # Saia com barra ondulada
    hem_w = s * 0.24
    hem = []
    steps = 8
    for i in range(steps + 1):
        t = i / steps
        x = cx + hem_w - 2 * hem_w * t
        y = base_y - (s * 0.028 if i % 2 else 0.0)
        hem.append((x, y))
    c.polygon(
        [(cx - head_r * 0.82, waist_y), (cx + head_r * 0.82, waist_y)] + hem,
        width=2.4,
    )

    # Braços e mãos
    for sign in (-1, 1):
        elbow_x = cx + sign * s * 0.19
        hand_x = cx + sign * s * 0.23
        c.line(
            [(cx + sign * head_r * 0.66, shoulder_y + head_r * 0.10),
             (elbow_x, waist_y - s * 0.02)],
            width=2.0,
        )
        c.line([(elbow_x, waist_y - s * 0.02), (hand_x, waist_y + s * 0.10)], width=2.0)
        c.dot(hand_x, waist_y + s * 0.12, s * 0.020)


def _girl(c: procedural.Canvas, cx: float, base_y: float, s: float) -> None:
    """Menina: cabelo com maria-chiquinha, vestido e sapatos."""
    head_r = s * 0.13
    head_y = base_y - s * 0.76
    shoulder_y = head_y + head_r * 1.20
    waist_y = base_y - s * 0.40
    hem_y = base_y - s * 0.16

    # Cabelo com maria-chiquinha
    c.ellipse(cx, head_y + head_r * 0.26, head_r * 1.18, head_r * 1.34, width=2.4)
    for sign in (-1, 1):
        c.circle(cx + sign * head_r * 1.02, head_y + head_r * 0.92, head_r * 0.42, width=2.2)
        c.line(
            [(cx + sign * head_r * 1.30, head_y + head_r * 1.05),
             (cx + sign * head_r * 1.42, head_y + head_r * 1.90)],
            width=2.0,
        )
        c.circle(cx + sign * head_r * 1.42, head_y + head_r * 1.95, head_r * 0.30, width=2.0)

    # Rosto
    c.circle(cx, head_y, head_r, width=2.4)
    c.dot(cx - head_r * 0.30, head_y - head_r * 0.02, s * 0.015)
    c.dot(cx + head_r * 0.30, head_y - head_r * 0.02, s * 0.015)
    c.arc(cx, head_y + head_r * 0.16, head_r * 0.38, 25, 155, width=1.8)

    # Corpete
    c.polygon(
        [(cx - head_r * 0.58, shoulder_y),
         (cx + head_r * 0.58, shoulder_y),
         (cx + head_r * 0.82, waist_y),
         (cx - head_r * 0.82, waist_y)],
        width=2.4,
    )

    # Saia
    hem_w = s * 0.20
    c.polygon(
        [(cx - head_r * 0.82, waist_y),
         (cx + head_r * 0.82, waist_y),
         (cx + hem_w, hem_y),
         (cx - hem_w, hem_y)],
        width=2.4,
    )

    # Pernas e sapatos
    for sign in (-1, 1):
        lx = cx + sign * s * 0.09
        c.line([(lx, hem_y), (lx, base_y - s * 0.03)], width=2.2)
        c.ellipse(lx, base_y - s * 0.025, s * 0.075, s * 0.04, width=2.2)

    # Braços e mãos
    for sign in (-1, 1):
        elbow_x = cx + sign * s * 0.18
        hand_x = cx + sign * s * 0.22
        c.line(
            [(cx + sign * head_r * 0.60, shoulder_y + head_r * 0.08),
             (elbow_x, waist_y - s * 0.02)],
            width=2.0,
        )
        c.line([(elbow_x, waist_y - s * 0.02), (hand_x, waist_y + s * 0.09)], width=2.0)
        c.dot(hand_x, waist_y + s * 0.11, s * 0.020)


def _boy(c: procedural.Canvas, cx: float, base_y: float, s: float) -> None:
    head_r = s * 0.13
    head_y = base_y - s * 0.76
    waist_y = base_y - s * 0.38
    shoulder_y = head_y + head_r * 1.20
    c.circle(cx, head_y, head_r, width=2.4)
    # cabelo curto
    c.arc(cx, head_y - head_r * 0.10, head_r * 1.02, 185, 355, width=2.2)
    c.dot(cx - head_r * 0.30, head_y - head_r * 0.02, s * 0.015)
    c.dot(cx + head_r * 0.30, head_y - head_r * 0.02, s * 0.015)
    c.arc(cx, head_y + head_r * 0.16, head_r * 0.38, 25, 155, width=1.8)
    # camisa
    c.polygon(
        [(cx - head_r * 0.66, shoulder_y),
         (cx + head_r * 0.66, shoulder_y),
         (cx + head_r * 0.80, waist_y),
         (cx - head_r * 0.80, waist_y)],
        width=2.4,
    )
    # calça
    c.rect(
        cx - head_r * 0.78,
        waist_y,
        cx + head_r * 0.78,
        base_y - s * 0.20,
        width=2.4,
        radius=head_r * 0.2,
    )
    # pernas e sapatos
    for sign in (-1, 1):
        lx = cx + sign * head_r * 0.42
        c.line([(lx, base_y - s * 0.21), (lx, base_y - s * 0.03)], width=2.2)
        c.ellipse(lx, base_y - s * 0.025, s * 0.075, s * 0.04, width=2.2)
    # braços e mãos
    for sign in (-1, 1):
        elbow_x = cx + sign * s * 0.18
        hand_x = cx + sign * s * 0.22
        c.line(
            [(cx + sign * head_r * 0.66, shoulder_y + head_r * 0.08),
             (elbow_x, waist_y - s * 0.04)],
            width=2.0,
        )
        c.line([(elbow_x, waist_y - s * 0.04), (hand_x, waist_y + s * 0.07)], width=2.0)
        c.dot(hand_x, waist_y + s * 0.09, s * 0.020)


def _whale(c: procedural.Canvas, cx: float, cy: float, s: float) -> None:
    body_w, body_h = s * 0.52, s * 0.27
    c.ellipse(cx, cy, body_w, body_h, width=2.8)
    # cauda
    c.polygon(
        [(cx - body_w * 0.9, cy),
         (cx - body_w * 1.55, cy - body_h * 0.9),
         (cx - body_w * 1.35, cy),
         (cx - body_w * 1.55, cy + body_h * 0.9)],
        width=2.4,
    )
    # barriga
    c.arc(cx + body_w * 0.05, cy + body_h * 0.35, body_w * 0.72, 200, 340, width=2.0)
    # olho e boca
    c.dot(cx + body_w * 0.55, cy - body_h * 0.25, s * 0.024)
    c.arc(cx + body_w * 0.72, cy + body_h * 0.05, body_w * 0.16, 300, 60, width=1.8)
    # jato de água
    c.line([(cx + body_w * 0.2, cy - body_h * 0.85), (cx + body_w * 0.32, cy - body_h * 1.7)], width=2.0)
    c.dot(cx + body_w * 0.34, cy - body_h * 1.85, s * 0.035)
    c.dot(cx + body_w * 0.55, cy - body_h * 1.55, s * 0.025)


def _octopus(c: procedural.Canvas, cx: float, base_y: float, s: float) -> None:
    head_r = s * 0.28
    head_y = base_y - s * 0.5
    c.ellipse(cx, head_y, head_r, head_r * 0.95, width=2.6)
    c.dot(cx - head_r * 0.34, head_y - head_r * 0.08, s * 0.028)
    c.dot(cx + head_r * 0.34, head_y - head_r * 0.08, s * 0.028)
    c.arc(cx, head_y + head_r * 0.18, head_r * 0.28, 20, 160, width=1.8)
    for i in range(5):
        dx = (-0.62 + i * 0.31) * head_r
        c.line(
            [(cx + dx, base_y - s * 0.16),
             (cx + dx * 1.35, base_y - s * 0.04),
             (cx + dx * 1.55, base_y + s * 0.07)],
            width=2.2,
        )


def _house(c: procedural.Canvas, cx: float, base_y: float, s: float) -> None:
    w, h = s * 0.92, s * 0.58
    top = base_y - h
    c.rect(cx - w / 2, top, cx + w / 2, base_y, width=2.6)
    c.polygon(
        [(cx - w * 0.62, top), (cx, top - s * 0.4), (cx + w * 0.62, top)],
        width=2.6,
    )
    c.rect(cx + w * 0.16, top - s * 0.36, cx + w * 0.3, top - s * 0.2, width=2.2)
    c.rect(cx - s * 0.12, base_y - s * 0.3, cx + s * 0.12, base_y, width=2.2, radius=s * 0.1)
    c.rect(cx + w * 0.16, top + h * 0.16, cx + w * 0.38, top + h * 0.42, width=2.0)


def _bell(c: procedural.Canvas, cx: float, cy: float, s: float) -> None:
    r = s * 0.3
    pts = []
    for step in range(25):
        angle = math.pi * step / 24
        pts.append((cx + r * math.cos(angle), cy - r * math.sin(angle)))
    c.line(pts, width=2.6)
    c.line([(cx - r, cy), (cx + r, cy)], width=2.6)
    c.circle(cx, cy + r * 0.3, s * 0.05, width=2.2)
    c.line([(cx, cy - r), (cx, cy - r - s * 0.13)], width=2.2)


def _sunflower(c: procedural.Canvas, cx: float, base_y: float, s: float) -> None:
    top = base_y - s * 0.72
    c.line([(cx, base_y), (cx, top)], width=2.4)
    c.ellipse(cx - s * 0.13, base_y - s * 0.3, s * 0.13, s * 0.06, width=1.8)
    c.ellipse(cx + s * 0.13, base_y - s * 0.46, s * 0.13, s * 0.06, width=1.8)
    for i in range(12):
        angle = i * math.pi / 6
        c.ellipse(
            cx + math.cos(angle) * s * 0.13,
            top + math.sin(angle) * s * 0.13,
            s * 0.1,
            s * 0.06,
            width=1.8,
        )
    c.circle(cx, top, s * 0.08, width=2.2)


def _owl(c: procedural.Canvas, cx: float, base_y: float, s: float) -> None:
    body = s * 0.3
    c.ellipse(cx, base_y - body * 0.8, body * 0.85, body, width=2.6)
    c.ellipse(cx - body * 0.78, base_y - body * 0.7, body * 0.3, body * 0.58, width=2.2)
    c.ellipse(cx + body * 0.78, base_y - body * 0.7, body * 0.3, body * 0.58, width=2.2)
    c.circle(cx - body * 0.3, base_y - body * 1.05, body * 0.27, width=2.2)
    c.circle(cx + body * 0.3, base_y - body * 1.05, body * 0.27, width=2.2)
    c.dot(cx - body * 0.3, base_y - body * 1.05, body * 0.1)
    c.dot(cx + body * 0.3, base_y - body * 1.05, body * 0.1)
    c.polygon(
        [(cx, base_y - body * 0.88),
         (cx - body * 0.11, base_y - body * 0.62),
         (cx + body * 0.11, base_y - body * 0.62)],
        width=2.0,
    )
    c.line([(cx - body * 0.3, base_y), (cx - body * 0.3, base_y - body * 0.1)], width=2.0)
    c.line([(cx + body * 0.3, base_y), (cx + body * 0.3, base_y - body * 0.1)], width=2.0)


def _heart(c: procedural.Canvas, cx: float, cy: float, s: float) -> None:
    r = s * 0.2
    c.circle(cx - r * 0.62, cy - r * 0.3, r * 0.72, width=2.6)
    c.circle(cx + r * 0.62, cy - r * 0.3, r * 0.72, width=2.6)
    c.polygon(
        [(cx - r * 1.32, cy - r * 0.05), (cx + r * 1.32, cy - r * 0.05), (cx, cy + r * 1.25)],
        width=2.6,
    )


def _boat(c: procedural.Canvas, cx: float, cy: float, s: float) -> None:
    c.polygon(
        [(cx - s * 0.62, cy), (cx + s * 0.62, cy), (cx + s * 0.4, cy + s * 0.26), (cx - s * 0.4, cy + s * 0.26)],
        width=2.6,
    )
    c.line([(cx, cy), (cx, cy - s * 0.8)], width=2.2)
    c.polygon([(cx + s * 0.05, cy - s * 0.76), (cx + s * 0.05, cy - s * 0.08), (cx + s * 0.48, cy - s * 0.42)], width=2.2)
    c.polygon([(cx - s * 0.05, cy - s * 0.72), (cx - s * 0.05, cy - s * 0.12), (cx - s * 0.38, cy - s * 0.4)], width=2.2)


def _mountain(c: procedural.Canvas, cx: float, base_y: float, s: float) -> None:
    c.polygon([(cx - s * 0.72, base_y), (cx, base_y - s * 0.85), (cx + s * 0.72, base_y)], width=2.6)
    c.polygon(
        [(cx - s * 0.24, base_y - s * 0.46), (cx, base_y - s * 0.85), (cx + s * 0.24, base_y - s * 0.46), (cx, base_y - s * 0.6)],
        width=2.2,
    )


def _waves(c: procedural.Canvas, rng: random.Random, y: float, width: float) -> None:
    for row in range(3):
        yy = y + row * width * 0.055
        pts = []
        for i in range(0, 61):
            x = width * i / 60
            pts.append((x, yy + math.sin(i * 0.55 + row) * width * 0.013))
        c.line(pts, width=2.0)


def _bridge(c: procedural.Canvas, cx: float, base_y: float, s: float) -> None:
    c.arc(cx, base_y + s * 0.3, s * 0.7, 200, 340, width=2.6)
    c.line([(cx - s * 0.7, base_y + s * 0.3), (cx + s * 0.7, base_y + s * 0.3)], width=2.4)
    for dx in (-0.5, -0.25, 0, 0.25, 0.5):
        x = cx + dx * s * 1.4
        c.line([(x, base_y + s * 0.3), (x, base_y)], width=1.8)


def _distant_bird(c: procedural.Canvas, cx: float, cy: float, s: float) -> None:
    """Passarinho distante, desenhado só com o voar."""
    c.arc(cx - s * 0.22, cy, s * 0.26, 200, 340, width=1.8)
    c.arc(cx + s * 0.22, cy, s * 0.26, 200, 340, width=1.8)


def _bird(c: procedural.Canvas, cx: float, cy: float, s: float) -> None:
    c.ellipse(cx, cy, s * 0.24, s * 0.17, width=2.4)
    c.circle(cx - s * 0.22, cy - s * 0.1, s * 0.11, width=2.4)
    c.polygon(
        [(cx - s * 0.32, cy - s * 0.12), (cx - s * 0.5, cy - s * 0.06), (cx - s * 0.32, cy)],
        width=1.8,
    )
    c.arc(cx + s * 0.04, cy - s * 0.07, s * 0.19, 200, 340, width=2.0)
    c.line([(cx + s * 0.04, cy + s * 0.15), (cx + s * 0.12, cy + s * 0.28)], width=1.8)
    c.line([(cx - s * 0.07, cy + s * 0.15), (cx - s * 0.14, cy + s * 0.28)], width=1.8)


def _bear(c: procedural.Canvas, cx: float, base_y: float, s: float) -> None:
    body_h = s * 0.3
    body_y = base_y - body_h
    c.ellipse(cx, body_y, s * 0.38, body_h, width=2.6)
    head_r = s * 0.22
    head_y = body_y - body_h * 0.85 - head_r * 0.55
    c.circle(cx, head_y, head_r, width=2.6)
    c.circle(cx - head_r * 0.8, head_y - head_r * 0.7, head_r * 0.28, width=2.2)
    c.circle(cx + head_r * 0.8, head_y - head_r * 0.7, head_r * 0.28, width=2.2)
    c.ellipse(cx, head_y + head_r * 0.3, head_r * 0.4, head_r * 0.28, width=2.0)
    c.dot(cx - head_r * 0.3, head_y - head_r * 0.05, s * 0.026)
    c.dot(cx + head_r * 0.3, head_y - head_r * 0.05, s * 0.026)


def _fox(c: procedural.Canvas, cx: float, base_y: float, s: float) -> None:
    body_y = base_y - s * 0.28
    c.ellipse(cx, body_y, s * 0.36, s * 0.24, width=2.6)
    head_r = s * 0.2
    head_x = cx - s * 0.34
    head_y = body_y - s * 0.2
    c.circle(head_x, head_y, head_r, width=2.6)
    c.polygon(
        [(head_x - head_r * 0.8, head_y - head_r * 0.6),
         (head_x - head_r * 0.3, head_y - head_r * 1.4),
         (head_x + head_r * 0.1, head_y - head_r * 0.7)],
        width=2.2,
    )
    c.polygon(
        [(head_x + head_r * 0.2, head_y - head_r * 0.7),
         (head_x + head_r * 0.7, head_y - head_r * 1.35),
         (head_x + head_r * 0.85, head_y - head_r * 0.45)],
        width=2.2,
    )
    c.line(
        [(cx + s * 0.32, body_y),
         (cx + s * 0.6, body_y - s * 0.1),
         (cx + s * 0.68, body_y - s * 0.4)],
        width=2.4,
    )


def _cat(c: procedural.Canvas, cx: float, base_y: float, s: float) -> None:
    body_y = base_y - s * 0.22
    c.ellipse(cx, body_y, s * 0.32, s * 0.22, width=2.6)
    head_r = s * 0.18
    head_x = cx - s * 0.3
    head_y = body_y - s * 0.2
    c.circle(head_x, head_y, head_r, width=2.6)
    c.polygon(
        [(head_x - head_r * 0.85, head_y - head_r * 0.45),
         (head_x - head_r * 0.55, head_y - head_r * 1.2),
         (head_x - head_r * 0.1, head_y - head_r * 0.65)],
        width=2.2,
    )
    c.polygon(
        [(head_x + head_r * 0.1, head_y - head_r * 0.65),
         (head_x + head_r * 0.55, head_y - head_r * 1.2),
         (head_x + head_r * 0.85, head_y - head_r * 0.45)],
        width=2.2,
    )
    c.line(
        [(cx + s * 0.28, body_y),
         (cx + s * 0.56, body_y - s * 0.2),
         (cx + s * 0.52, body_y - s * 0.52)],
        width=2.4,
    )


def _key(c: procedural.Canvas, cx: float, cy: float, s: float) -> None:
    c.circle(cx - s * 0.35, cy, s * 0.2, width=2.6)
    c.line([(cx - s * 0.15, cy), (cx + s * 0.5, cy)], width=2.6)
    c.line([(cx + s * 0.32, cy), (cx + s * 0.32, cy + s * 0.18)], width=2.4)
    c.line([(cx + s * 0.48, cy), (cx + s * 0.48, cy + s * 0.14)], width=2.4)


def _lantern(c: procedural.Canvas, cx: float, cy: float, s: float) -> None:
    c.line([(cx, cy - s * 0.58), (cx, cy - s * 0.36)], width=2.2)
    c.arc(cx, cy - s * 0.36, s * 0.15, 180, 360, width=2.2)
    c.rect(cx - s * 0.24, cy - s * 0.3, cx + s * 0.24, cy + s * 0.28, width=2.4, radius=s * 0.06)
    c.circle(cx, cy, s * 0.11, width=2.0)
    for a in (0.6, 1.6, 2.6, 3.6, 4.6, 5.6):
        c.line(
            [(cx + math.cos(a) * s * 0.35, cy + math.sin(a) * s * 0.35),
             (cx + math.cos(a) * s * 0.46, cy + math.sin(a) * s * 0.46)],
            width=1.8,
        )


def _crown(c: procedural.Canvas, cx: float, cy: float, s: float) -> None:
    c.polygon(
        [(cx - s * 0.4, cy + s * 0.18),
         (cx - s * 0.34, cy - s * 0.3),
         (cx - s * 0.14, cy - s * 0.04),
         (cx, cy - s * 0.4),
         (cx + s * 0.14, cy - s * 0.04),
         (cx + s * 0.34, cy - s * 0.3),
         (cx + s * 0.4, cy + s * 0.18)],
        width=2.6,
    )
    c.line([(cx - s * 0.4, cy + s * 0.18), (cx + s * 0.4, cy + s * 0.18)], width=2.6)


def _book(c: procedural.Canvas, cx: float, cy: float, s: float) -> None:
    c.polygon(
        [(cx, cy - s * 0.28), (cx - s * 0.44, cy - s * 0.38), (cx - s * 0.44, cy + s * 0.26), (cx, cy + s * 0.18)],
        width=2.4,
    )
    c.polygon(
        [(cx, cy - s * 0.28), (cx + s * 0.44, cy - s * 0.38), (cx + s * 0.44, cy + s * 0.26), (cx, cy + s * 0.18)],
        width=2.4,
    )
    c.line([(cx, cy - s * 0.28), (cx, cy + s * 0.18)], width=2.2)


def _butterfly(c: procedural.Canvas, cx: float, cy: float, s: float) -> None:
    c.ellipse(cx - s * 0.2, cy - s * 0.07, s * 0.21, s * 0.16, width=2.2)
    c.ellipse(cx + s * 0.2, cy - s * 0.07, s * 0.21, s * 0.16, width=2.2)
    c.ellipse(cx - s * 0.16, cy + s * 0.14, s * 0.14, s * 0.1, width=2.0)
    c.ellipse(cx + s * 0.16, cy + s * 0.14, s * 0.14, s * 0.1, width=2.0)
    c.line([(cx, cy - s * 0.07), (cx, cy + s * 0.22)], width=2.2)
    c.line([(cx, cy - s * 0.07), (cx - s * 0.11, cy - s * 0.26)], width=1.8)
    c.line([(cx, cy - s * 0.07), (cx + s * 0.11, cy - s * 0.26)], width=1.8)


# ---------------------------------------------------------------------------
# Montagem da cena
# ---------------------------------------------------------------------------

# Cada entrada: (palavras-chave, função de desenho, posição, prioridade)
# "ground" apoia no chão, "float" fica no ar, "sky" fica no alto da página.
# A prioridade define o que é o protagonista da cena: quanto maior, mais
# importante. Nomes próprios de personagens têm prioridade baixa, porque
# podem designar o bicho (Pipo, no conto do coelhinho, é o coelho).
SCENE_ELEMENTS: List[Tuple[Tuple[str, ...], Callable, str, int]] = [
    (("castelo", "palacio", "torre", "reino", "fortaleza"), _castle, "ground", 3),
    (("dragao", "draconete", "guardiao"), _dragon, "ground", 3),
    (("baleia", "jubarte"), _whale, "float", 3),
    (("polvo", "lula"), _octopus, "ground", 3),
    (("coelho", "coelhinho", "lapin"), _bunny, "ground", 3),
    (("pipo", "pipinho"), _bunny, "ground", 2),
    (("fada", "fadas", "duende", "elfa"), _fairy, "float", 3),
    (("flora",), _fairy, "float", 2),
    (("princesa", "prince", "rainha"), _princess, "ground", 3),
    (("menina", "garota", "jovem", "donzela"), _girl, "ground", 3),
    (("menino", "garoto"), _boy, "ground", 3),
    (("lila", "lia", "bel", "marina"), _girl, "ground", 1),
    (("tome",), _boy, "ground", 1),
    (("casa", "casinha", "quintal"), _house, "ground", 3),
    (("sino",), _bell, "float", 2),
    (("girassol", "girassóis", "girassois"), _sunflower, "ground", 2),
    (("coruja", "sabia", "sabiá"), _owl, "ground", 2),
    (("montanha", "montanhas", "morro", "colina"), _mountain, "ground", 2),
    (("floresta", "arvore", "arvores", "bosque", "mata"), _tree, "ground", 2),
    (("estrela", "estrelas"), _star, "sky", 2),
    (("barco", "navio", "canoa", "vela"), _boat, "float", 2),
    (("passaro", "passaros", "pardal", "passarinho", "piu"), _bird, "float", 2),
    (("urso", "ursinho", "panda"), _bear, "ground", 2),
    (("raposa", "raposinha"), _fox, "ground", 2),
    (("gato", "gatinho", "felino"), _cat, "ground", 2),
    (("cogumelo", "cogumelos"), _mushroom, "ground", 1),
    (("flor", "flores", "jardim", "roseira"), _flower, "ground", 1),
    (("coracao", "amor", "carinho"), _heart, "float", 1),
    (("chave", "chaves", "cordao"), _key, "float", 1),
    (("lanterna", "lampada"), _lantern, "float", 1),
    (("coroa",), _crown, "float", 1),
    (("livro", "conto"), _book, "float", 1),
    (("borboleta", "borboletas"), _butterfly, "float", 1),
    (("ponte", "passarela"), _bridge, "ground", 1),
]

# Personagens: só um por cena, para não repetir a mesma pessoa.
PERSON_ELEMENTS = (_princess, _girl, _boy)
# Bichos e pessoas que podem contracenar com o protagonista.
CHARACTER_ELEMENTS = PERSON_ELEMENTS + (_bunny, _fairy, _bear, _fox, _cat, _owl)


def _pick_elements(note: str) -> List[Tuple[Callable, str, int, int]]:
    """Elementos citados na nota, do mais importante para o menos.

    Cada item é (função, posição, prioridade, posição do primeiro match).
    """
    text = normalize(note)
    found: List[List] = []
    for words, fn, position, weight in SCENE_ELEMENTS:
        best = None
        for word in words:
            match = re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", text)
            if match and (best is None or match.start() < best):
                best = match.start()
        if best is not None:
            found.append([fn, position, weight, best])

    # Só uma pessoa por cena: fica com a de maior prioridade e posição mais cedo.
    people = [item for item in found if item[0] in PERSON_ELEMENTS]
    if len(people) > 1:
        people.sort(key=lambda item: (-item[2], item[3]))
        keep = people[0]
        found = [item for item in found if item[0] not in PERSON_ELEMENTS or item is keep]

    found.sort(key=lambda item: (-item[2], item[3]))

    # O mesmo desenho não aparece duas vezes na cena.
    seen = set()
    picked: List[Tuple[Callable, str, int, int]] = []
    for item in found:
        if item[0] in seen:
            continue
        seen.add(item[0])
        picked.append((item[0], item[1], item[2], item[3]))
    return picked


def render_scene(
    note: str,
    width: int,
    height: int,
    seed: int = 0,
    line_style: str = "enhanced",
) -> bytes:
    """Desenha uma cena simples combinando com a nota de ilustração."""
    rng = random.Random(seed or 1)
    line_scale = {"standard": 1.32, "enhanced": 1.0, "detailed": 0.78}.get(line_style, 1.0)
    c = procedural.Canvas(width, height, scale=2, line_scale=line_scale)

    text = normalize(note)
    unit = min(width, height) * 0.40
    cx = width / 2
    ground_y = height * 0.82
    night = has(text, "noite", "escuro", "estrela", "lua", "sonho") and not has(text, "sol")
    elements = _pick_elements(note)
    explicit_star = any(item[0] is _star for item in elements)

    # Céu (a lua e as estrelinhas saem de cena quando uma estrela grande já
    # é o destaque, para não ficar um amontoado de traços no canto).
    if night and not explicit_star:
        _moon(c, width * 0.14, height * 0.14, unit * 0.26)
        for _ in range(9):
            _star(
                c,
                rng.uniform(width * 0.05, width * 0.95),
                rng.uniform(height * 0.05, height * 0.26),
                unit * rng.uniform(0.035, 0.07),
                points=4,
                width=1.6,
            )
    elif has(text, "sol", "manha", "dia", "claro"):
        _sun(c, width * 0.8, height * 0.14, unit * 0.22)

    if has(text, "nuvem", "nuvens"):
        _cloud(c, width * 0.24, height * 0.13, unit * 0.55)

    # Colinas ao fundo
    if has(text, "montanha", "montanhas", "colina", "morro", "reino", "castelo", "floresta"):
        _hills(c, rng, ground_y, width)

    # Chão
    _ground(c, rng, ground_y, width)

    if has(text, "onda", "ondas", "praia", "oceano", "mar", "agua"):
        _waves(c, rng, ground_y - unit * 0.14, width)

    # O elemento mais importante é o protagonista da cena; os outros vão para
    # os lados, para a página não ficar vazia nem apertada.
    main_fn = elements[0][0] if elements else None
    main_anchor = elements[0][1] if elements else "ground"
    support = elements[1:3]

    # A primeira personagem citada na nota não pode ficar de fora da cena.
    # Troca o último apoio por ela, sem tirar o protagonista do lugar.
    if elements and main_fn not in PERSON_ELEMENTS:
        characters = [item for item in elements[1:] if item[0] in CHARACTER_ELEMENTS]
        if characters:
            first = min(characters, key=lambda item: item[3])
            if not any(item[0] is first[0] for item in support):
                support = (support[:-1] + [first]) if support else [first]

    def draw(fn: Callable, x: float, y: float, size: float) -> None:
        fn(c, x, y, size)

    # Quanto cada desenho ocupa da página quando é o protagonista.
    MAIN_SCALE = {
        _castle: 1.25, _dragon: 0.95, _mountain: 1.2, _whale: 1.15,
        _tree: 1.25, _house: 1.15, _princess: 1.15, _girl: 1.1, _boy: 1.1,
        _bunny: 0.82, _fairy: 1.15, _bear: 1.1, _fox: 1.1, _cat: 1.1,
        _octopus: 1.1, _owl: 1.0, _boat: 1.0, _bridge: 1.0,
        _flower: 0.9, _sunflower: 0.9, _mushroom: 0.9, _bird: 0.9,
        _butterfly: 0.8, _star: 0.45, _heart: 0.7, _key: 0.7,
        _lantern: 0.7, _crown: 0.7, _book: 0.7, _bell: 0.7,
    }
    # Desenhos largos pedem companhia menor nos lados. Quando o coelho é o
    # protagonista, a criança ao lado cresce um pouco para os dois ficarem
    # na mesma escala da história (um coelho não vira gigante).
    wide_main = (_castle, _dragon, _mountain, _tree, _whale)
    if main_fn is _bunny:
        side_scale = 0.60
    elif main_fn in wide_main:
        side_scale = 0.38
    else:
        side_scale = 0.5

    # Os elementos de apoio são desenhados primeiro, para o protagonista
    # ficar por cima e nunca "sumir" atrás de um desenho lateral.
    side_x = [width * 0.18, width * 0.82]
    for i, (fn, anchor, _, _) in enumerate(support):
        x = side_x[i] if i < len(side_x) else side_x[-1]
        size = unit * side_scale
        # O castelo é largo: como apoio, precisa caber inteiro na página.
        if fn is _castle:
            size = min(size, unit * 0.42)
        if anchor == "float":
            draw(fn, x, height * 0.30, size * 0.95)
        elif anchor == "sky":
            draw(fn, x, height * 0.22, size * 0.6)
        else:
            draw(fn, x, ground_y, size)

    if main_fn is not None:
        main_size = unit * MAIN_SCALE.get(main_fn, 0.8)
        if main_anchor == "ground":
            draw(main_fn, cx, ground_y, main_size)
        elif main_anchor == "float":
            draw(main_fn, cx, height * 0.42, main_size * 0.9)
        else:
            draw(main_fn, cx, height * 0.22, main_size * 0.7)

    # Quando o elemento principal está no céu, o chão precisa de companhia.
    if main_anchor == "sky":
        _tree(c, width * 0.12, ground_y, unit * 0.7)
        _tree(c, width * 0.88, ground_y, unit * 0.62)
        _flower(c, width * 0.46, ground_y, unit * 0.4)

    # Detalhes no chão: só entram os que já não aparecem como protagonista
    # ou apoio (uma flor citada de passagem decora a cena em vez de sumir).
    drawn = [main_fn] + [fn for fn, _, _, _ in support]
    if not any(fn is _sunflower for fn in drawn) and has(text, "girassol", "girassóis", "girassois"):
        _sunflower(c, width * 0.10, ground_y, unit * 0.5)
        _sunflower(c, width * 0.90, ground_y, unit * 0.45)
    elif not any(fn is _flower for fn in drawn) and has(text, "flor", "flores", "jardim", "campo", "prado"):
        _flower(c, width * 0.10, ground_y, unit * 0.42)
        _flower(c, width * 0.90, ground_y, unit * 0.38)
    elif not any(fn is _mushroom for fn in drawn) and has(text, "cogumelo", "cogumelos"):
        _mushroom(c, width * 0.10, ground_y, unit * 0.42)
        _mushroom(c, width * 0.90, ground_y, unit * 0.38)

    # Um pouquinho de vida no céu: passarinhos distantes.
    if not any(fn is _bird for fn, _, _, _ in elements):
        for bx, by in ((width * 0.24, height * 0.16), (width * 0.33, height * 0.11)):
            _distant_bird(c, bx, by, unit * 0.16)

    procedural._frame(c)
    img = c.finish()
    out = io.BytesIO()
    img.save(out, format="PNG", dpi=(300, 300), optimize=True)
    return out.getvalue()
