"""
Gerador de capas do Ateliê de Colorir.

Cria capas de alta resolução sem depender de texto gerado por IA:

* fundo em degradê com padrões decorativos desenhados localmente;
* tipografia nítida (título, subtítulo, autor) sobreposta com PIL;
* capa frontal em 300 DPI;
* opcionalmente, capa "para capa" completa (contracapa + lombada + capa)
  pronta para publicar na Amazon KDP.

Se o worker conseguir uma arte de fundo por IA, ela é usada como base e
escurecida nas áreas de texto para manter a legibilidade.
"""

from __future__ import annotations

import io
import math
import os
import random
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

try:
    from fonts import font_candidates
except ImportError:  # quando importado como pacote
    from .fonts import font_candidates

TRIM_SIZES = {
    "8.5x11": (8.5, 11.0),
    "8x10": (8.0, 10.0),
    "6x9": (6.0, 9.0),
    "8.25x8.25": (8.25, 8.25),
}

DPI = 300
BLEED_IN = 0.125
SAFE_IN = 0.25

# Paletas por tema: (fundo escuro, fundo médio, destaque, texto)
PALETTES: Dict[str, Tuple[str, str, str, str]] = {
    "mandala": ("#241238", "#5B2C83", "#E3B45C", "#FBF3E4"),
    "geometric": ("#101F3C", "#1F5F6B", "#E7BC63", "#F6EFE2"),
    "floral": ("#2C4438", "#7A4E58", "#E8B4A2", "#FCF4E8"),
    "nature": ("#152E23", "#4E6B3C", "#D2A55B", "#F5EFDF"),
    "ocean": ("#08243F", "#146B7E", "#E7C98E", "#EDF6F7"),
    "animal": ("#38201E", "#9A4E33", "#E8C08A", "#FBF0DE"),
    "fantasy": ("#1C1438", "#5B3E9E", "#EBCB6A", "#F8F1E2"),
    "space": ("#070B22", "#27347F", "#66D3E1", "#EEF3FF"),
    "christmas": ("#0E2D20", "#8E2830", "#DDBB6A", "#F8F2E4"),
    "halloween": ("#1B1722", "#A34F27", "#B98AC9", "#F7EBDD"),
    "celtic": ("#152B20", "#6E5230", "#C9A96A", "#F4EDDC"),
    "japanese": ("#171F2A", "#8F3236", "#E9B7B9", "#FAF3EC"),
    "food": ("#382015", "#A6445C", "#EFC98D", "#FDF4E7"),
    "architecture": ("#20262F", "#4C6274", "#D9C39C", "#F4F1E9"),
    "words": ("#2E1A38", "#B05563", "#E8BE6C", "#FCF3E6"),
    "zen": ("#22221E", "#5C6B4C", "#D6C5A5", "#F7F2E6"),
    "paisley": ("#351722", "#256460", "#DCAD55", "#FBF2E2"),
}

DEFAULT_PALETTE = ("#1F2433", "#4B5B78", "#E2B96C", "#F8F2E5")


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def _rgb(hex_color: str) -> Tuple[int, int, int]:
    value = hex_color.lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _mix(a: Tuple[int, int, int], b: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        round(a[0] + (b[0] - a[0]) * t),
        round(a[1] + (b[1] - a[1]) * t),
        round(a[2] + (b[2] - a[2]) * t),
    )


def _font_path(*, bold: bool = False, serif: bool = True, italic: bool = False) -> Optional[str]:
    for path in font_candidates(bold=bold, serif=serif, italic=italic):
        if os.path.exists(path):
            return path
    return None


def _font(size: int, *, bold: bool = False, serif: bool = True, italic: bool = False) -> ImageFont.FreeTypeFont:
    path = _font_path(bold=bold, serif=serif, italic=italic)
    if path:
        try:
            return ImageFont.truetype(path, max(8, int(size)))
        except Exception:
            pass
    return ImageFont.load_default()


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: float) -> List[str]:
    words = text.split()
    if not words:
        return [""]
    lines: List[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font) <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _fit_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_width: float,
    max_lines: int,
    start: int,
    *,
    bold: bool = True,
    serif: bool = True,
    italic: bool = False,
    min_size: int = 20,
) -> Tuple[ImageFont.FreeTypeFont, List[str]]:
    size = start
    while size > min_size:
        font = _font(size, bold=bold, serif=serif, italic=italic)
        lines = _wrap(draw, text, font, max_width)
        widest = max((draw.textlength(line, font=font) for line in lines), default=0)
        if len(lines) <= max_lines and widest <= max_width:
            return font, lines
        size -= max(2, size // 24)
    font = _font(min_size, bold=bold, serif=serif, italic=italic)
    return font, _wrap(draw, text, font, max_width)


def _fit_single(draw: ImageDraw.ImageDraw, text: str, max_width: float, start: int, **kwargs) -> ImageFont.FreeTypeFont:
    size = start
    while size > 14:
        font = _font(size, **kwargs)
        if draw.textlength(text, font=font) <= max_width:
            return font
        size -= 2
    return _font(14, **kwargs)


# ---------------------------------------------------------------------------
# Fundo
# ---------------------------------------------------------------------------

def _gradient(size: Tuple[int, int], colors: Sequence[Tuple[int, int, int]], stops: Sequence[float]) -> Image.Image:
    """Degradê vertical suave entre várias cores."""
    w, h = size
    column = Image.new("RGB", (1, h))
    pixels = column.load()
    for y in range(h):
        t = y / max(1, h - 1)
        for i in range(len(stops) - 1):
            if stops[i] <= t <= stops[i + 1]:
                span = max(1e-6, stops[i + 1] - stops[i])
                local = (t - stops[i]) / span
                pixels[0, y] = _mix(colors[i], colors[i + 1], local)
                break
        else:
            pixels[0, y] = colors[-1]
    return column.resize((w, h), Image.BILINEAR)


def _fit_cover(image: Image.Image, size: Tuple[int, int]) -> Image.Image:
    return ImageOps.fit(image.convert("RGB"), size, method=Image.LANCZOS, centering=(0.5, 0.42))


def _add_glow(img: Image.Image, cx: float, cy: float, radius: float, color: Tuple[int, int, int], strength: int) -> None:
    w, h = img.size
    layer = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(layer)
    steps = 14
    for i in range(steps, 0, -1):
        t = i / steps
        alpha = int(strength * (1 - t) ** 1.6)
        r = radius * t
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=alpha)
    layer = layer.filter(ImageFilter.GaussianBlur(radius * 0.12))
    tint = Image.new("RGB", (w, h), color)
    img.paste(tint, (0, 0), layer)


def _decor_pattern(draw: ImageDraw.ImageDraw, size: Tuple[int, int], theme: str, accent: Tuple[int, int, int], alpha: int, seed: int) -> None:
    """Padrões discretos no fundo, desenhados em RGBA."""
    w, h = size
    rng = random.Random(seed)
    ink = accent + (alpha,)
    thin = accent + (max(8, int(alpha * 0.7)),)
    margin = int(min(w, h) * 0.06)

    if theme in ("mandala", "geometric", "celtic", "zen", "paisley"):
        # Rosáceas grandes nos cantos, parcialmente fora da área visível
        for (cx, cy, r) in [
            (w * 0.08, h * 0.09, min(w, h) * 0.22),
            (w * 0.93, h * 0.9, min(w, h) * 0.26),
        ]:
            for ring in range(4):
                rr = r * (0.45 + ring * 0.17)
                draw.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=thin, width=max(1, int(min(w, h) * 0.0016)))
            petals = 24
            for i in range(petals):
                a = i * 2 * math.pi / petals
                x1, y1 = cx + r * 0.5 * math.cos(a), cy + r * 0.5 * math.sin(a)
                x2, y2 = cx + r * 1.05 * math.cos(a), cy + r * 1.05 * math.sin(a)
                draw.line((x1, y1, x2, y2), fill=thin, width=max(1, int(min(w, h) * 0.0012)))
    elif theme in ("floral", "nature", "food"):
        # Folhagens e flores simplificadas
        for _ in range(70):
            x, y = rng.uniform(margin, w - margin), rng.uniform(margin, h - margin)
            s = rng.uniform(min(w, h) * 0.015, min(w, h) * 0.045)
            a = rng.uniform(0, 2 * math.pi)
            for k in range(5):
                aa = a + k * 2 * math.pi / 5
                draw.ellipse(
                    (x + s * math.cos(aa) - s * 0.55, y + s * math.sin(aa) - s * 0.4,
                     x + s * math.cos(aa) + s * 0.55, y + s * math.sin(aa) + s * 0.4),
                    outline=thin,
                    width=max(1, int(s * 0.09)),
                )
            draw.ellipse((x - s * 0.2, y - s * 0.2, x + s * 0.2, y + s * 0.2), fill=thin)
    elif theme in ("space", "fantasy", "christmas", "halloween"):
        # Estrelas de quatro pontas e pontos
        for _ in range(90):
            x, y = rng.uniform(margin, w - margin), rng.uniform(0, h)
            s = rng.uniform(min(w, h) * 0.006, min(w, h) * 0.024)
            draw.line((x - s, y, x + s, y), fill=thin, width=max(1, int(s * 0.18)))
            draw.line((x, y - s, x, y + s), fill=thin, width=max(1, int(s * 0.18)))
        for _ in range(120):
            x, y = rng.uniform(margin, w - margin), rng.uniform(margin, h - margin)
            r = rng.uniform(min(w, h) * 0.0015, min(w, h) * 0.005)
            draw.ellipse((x - r, y - r, x + r, y + r), fill=thin)
    elif theme == "ocean":
        for k in range(14):
            y = h * (0.08 + k * 0.07)
            pts = []
            for i in range(80):
                x = margin + i * (w - 2 * margin) / 79
                pts.append((x, y + math.sin(i * 0.22 + k) * min(w, h) * 0.012))
            draw.line(pts, fill=thin, width=max(1, int(min(w, h) * 0.0014)))
        for _ in range(60):
            x, y = rng.uniform(margin, w - margin), rng.uniform(margin, h - margin)
            r = rng.uniform(min(w, h) * 0.003, min(w, h) * 0.012)
            draw.ellipse((x - r, y - r, x + r, y + r), outline=thin, width=1)
    elif theme in ("japanese",):
        for k in range(10):
            y = h * (0.1 + k * 0.09)
            for i in range(9):
                x = w * 0.1 + i * (w * 0.8) / 8
                r = min(w, h) * 0.045
                draw.arc((x - r, y - r, x + r, y + r), 180, 360, fill=thin, width=max(1, int(min(w, h) * 0.0016)))
    else:
        for _ in range(110):
            x, y = rng.uniform(margin, w - margin), rng.uniform(margin, h - margin)
            r = rng.uniform(min(w, h) * 0.002, min(w, h) * 0.007)
            draw.ellipse((x - r, y - r, x + r, y + r), fill=thin)


def _ornament(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color: Tuple[int, ...], width: int = 4) -> None:
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=color, width=width)
    draw.ellipse((cx - r * 0.38, cy - r * 0.38, cx + r * 0.38, cy + r * 0.38), outline=color, width=max(1, width - 1))
    for i in range(12):
        a = i * math.pi / 6
        x1, y1 = cx + r * 1.12 * math.cos(a), cy + r * 1.12 * math.sin(a)
        x2, y2 = cx + r * 1.3 * math.cos(a), cy + r * 1.3 * math.sin(a)
        draw.line((x1, y1, x2, y2), fill=color, width=max(1, width - 2))
    for i in range(12):
        a = i * math.pi / 6 + math.pi / 12
        x, y = cx + r * 1.21 * math.cos(a), cy + r * 1.21 * math.sin(a)
        draw.ellipse((x - width, y - width, x + width, y + width), fill=color)


def _background(
    size: Tuple[int, int],
    theme: str,
    palette: Tuple[str, str, str, str],
    seed: int,
    ai_background: Optional[bytes] = None,
    darken: bool = True,
) -> Image.Image:
    w, h = size
    dark, mid, accent_hex, _ = palette
    accent = _rgb(accent_hex)
    c1, c2, c3 = _rgb(dark), _rgb(mid), _mix(_rgb(dark), (0, 0, 0), 0.35)

    if ai_background:
        try:
            base = Image.open(io.BytesIO(ai_background))
            img = _fit_cover(base, size).convert("RGBA")
            # Escurece topo/base para o texto ficar legível
            overlay = Image.new("RGBA", size, (0, 0, 0, 0))
            od = ImageDraw.Draw(overlay)
            for y in range(h):
                t = y / max(1, h - 1)
                if t < 0.55:
                    a = int(150 * (1 - t / 0.55) ** 0.75)
                else:
                    a = int(105 * ((t - 0.55) / 0.45) ** 1.2)
                od.line((0, y, w, y), fill=(8, 6, 14, a))
            img = Image.alpha_composite(img, overlay)
        except Exception:
            ai_background = None
    else:
        img = None

    if ai_background is None:
        img = _gradient(size, [c1, c2, c3], [0.0, 0.52, 1.0]).convert("RGBA")
        _add_glow(img, w * 0.5, h * 0.34, min(w, h) * 0.55, accent, 46)
        _add_glow(img, w * 0.82, h * 0.78, min(w, h) * 0.42, _rgb(mid), 60)

    pattern = Image.new("RGBA", size, (0, 0, 0, 0))
    pd = ImageDraw.Draw(pattern)
    _decor_pattern(pd, size, theme, accent, 42 if ai_background is None else 26, seed)
    img = Image.alpha_composite(img, pattern)

    # Vinheta
    vignette = Image.new("L", size, 0)
    vd = ImageDraw.Draw(vignette)
    steps = 18
    for i in range(steps):
        t = i / steps
        inset = int(min(w, h) * 0.02 * i)
        alpha = int(46 * t)
        vd.rectangle((inset, inset, w - inset, h - inset), outline=alpha, width=int(min(w, h) * 0.02) + 4)
    vignette = vignette.filter(ImageFilter.GaussianBlur(min(w, h) * 0.03))
    img = Image.composite(Image.new("RGBA", size, (0, 0, 0, 255)), img, vignette)

    if darken:
        overlay = Image.new("RGBA", size, (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        for y in range(h):
            t = y / max(1, h - 1)
            a = int(52 * max(0, 1 - abs(t - 0.5) * 1.2))
            od.line((0, y, w, y), fill=(0, 0, 0, a))
        img = Image.alpha_composite(img, overlay)

    return img.convert("RGB")


def _frame(img: Image.Image, palette: Tuple[str, str, str, str], inset_ratio: float = 0.035) -> None:
    w, h = img.size
    d = ImageDraw.Draw(img, "RGBA")
    accent = _rgb(palette[2])
    cream = _rgb(palette[3])
    inset = int(min(w, h) * inset_ratio)
    d.rectangle((inset, inset, w - inset, h - inset), outline=accent + (220,), width=max(2, int(min(w, h) * 0.0022)))
    gap = int(min(w, h) * 0.008)
    d.rectangle((inset + gap, inset + gap, w - inset - gap, h - inset - gap), outline=cream + (110,), width=max(1, int(min(w, h) * 0.0009)))
    # Cantos
    arm = int(min(w, h) * 0.032)
    for (x, y, sx, sy) in [
        (inset, inset, 1, 1),
        (w - inset, inset, -1, 1),
        (inset, h - inset, 1, -1),
        (w - inset, h - inset, -1, -1),
    ]:
        d.line((x + sx * gap, y, x + sx * (gap + arm), y), fill=accent + (230,), width=max(2, int(min(w, h) * 0.002)))
        d.line((x, y + sy * gap, x, y + sy * (gap + arm)), fill=accent + (230,), width=max(2, int(min(w, h) * 0.002)))


# ---------------------------------------------------------------------------
# Blocos de texto
# ---------------------------------------------------------------------------

def _draw_lines(
    draw: ImageDraw.ImageDraw,
    lines: Sequence[str],
    font: ImageFont.FreeTypeFont,
    cx: float,
    top: float,
    fill: Tuple[int, int, int, int],
    line_gap: float = 1.16,
    shadow: Optional[Tuple[int, int, int, int]] = None,
) -> float:
    """Desenha linhas centralizadas e devolve o Y final."""
    ascent, descent = font.getmetrics()
    line_h = (ascent + descent) * line_gap
    y = top
    for line in lines:
        if shadow:
            for dx, dy in ((3, 5), (5, 7)):
                draw.text((cx + dx, y + dy), line, font=font, fill=shadow, anchor="ma")
        draw.text((cx, y), line, font=font, fill=fill, anchor="ma")
        y += line_h
    return y


def _overline(draw: ImageDraw.ImageDraw, text: str, cx: float, y: float, width: float, color: Tuple[int, ...], size: int) -> None:
    font = _font(size, bold=True, serif=False)
    draw.text((cx, y), text.upper(), font=font, fill=color, anchor="ma")
    tw = draw.textlength(text.upper(), font=font)
    line_y = y + size * 1.6
    draw.line((cx - tw / 2 - width, line_y, cx - tw / 2 - width * 0.25, line_y), fill=color, width=max(1, size // 12))
    draw.line((cx + tw / 2 + width * 0.25, line_y, cx + tw / 2 + width, line_y), fill=color, width=max(1, size // 12))
    r = max(2, size // 10)
    for x in (cx - tw / 2 - width * 1.18, cx + tw / 2 + width * 1.18):
        draw.ellipse((x - r, line_y - r, x + r, line_y + r), fill=color)


def _medallion(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color: Tuple[int, ...]) -> None:
    """Ornamento circular vazado para preencher o miolo da capa."""
    width = max(1, int(r * 0.035))
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=color, width=width)
    draw.ellipse((cx - r * 0.8, cy - r * 0.8, cx + r * 0.8, cy + r * 0.8), outline=color, width=max(1, width - 1))
    petals = 16
    for i in range(petals):
        a = i * 2 * math.pi / petals
        x1, y1 = cx + r * 0.18 * math.cos(a), cy + r * 0.18 * math.sin(a)
        x2, y2 = cx + r * 0.66 * math.cos(a), cy + r * 0.66 * math.sin(a)
        draw.line((x1, y1, x2, y2), fill=color, width=max(1, width - 1))
        px, py = cx + r * 0.73 * math.cos(a + math.pi / petals), cy + r * 0.73 * math.sin(a + math.pi / petals)
        pr = r * 0.055
        draw.ellipse((px - pr, py - pr, px + pr, py + pr), outline=color, width=max(1, width - 1))
    inner = r * 0.1
    draw.polygon(
        [(cx, cy - inner), (cx + inner, cy), (cx, cy + inner), (cx - inner, cy)],
        outline=color,
        width=max(1, width - 1),
    )


def _draw_front_content(
    img: Image.Image,
    box: Tuple[int, int, int, int],
    title: str,
    subtitle: str,
    author: str,
    theme: str,
    palette: Tuple[str, str, str, str],
    page_count: int,
    theme_label: str = "",
    show_author: bool = True,
    kicker: str = "Livro de colorir",
) -> None:
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    d = ImageDraw.Draw(img, "RGBA")
    cream = _rgb(palette[3])
    accent = _rgb(palette[2])
    soft = _rgb(palette[3])
    cx = x0 + w / 2

    # Ornamento superior
    orn_r = w * 0.036
    _ornament(d, cx, y0 + h * 0.133, orn_r, accent + (235,), width=max(2, int(w * 0.0022)))

    _overline(d, kicker or "Livro de colorir", cx, y0 + h * 0.185, w * 0.07, accent + (240,), int(w * 0.026))

    # Título
    max_title_w = w * 0.78
    font, lines = _fit_font(
        d,
        title,
        max_title_w,
        4,
        int(w * 0.115),
        bold=True,
        serif=True,
        min_size=int(w * 0.05),
    )
    title_top = y0 + h * 0.235
    if len(lines) == 1:
        title_top = y0 + h * 0.27
    end_y = _draw_lines(d, lines, font, cx, title_top, cream, line_gap=1.12, shadow=(0, 0, 0, 110))

    # Divisor
    div_y = end_y + h * 0.024
    div_w = w * 0.19
    d.line((cx - div_w, div_y, cx - w * 0.02, div_y), fill=accent + (230,), width=max(2, int(w * 0.002)))
    d.line((cx + w * 0.02, div_y, cx + div_w, div_y), fill=accent + (230,), width=max(2, int(w * 0.002)))
    dr = max(3, int(w * 0.006))
    d.polygon([(cx, div_y - dr), (cx + dr, div_y), (cx, div_y + dr), (cx - dr, div_y)], outline=accent + (255,), width=max(1, int(w * 0.0016)))

    # Subtítulo
    sub_size = int(w * 0.037)
    sub_font, sub_lines = _fit_font(
        d,
        subtitle,
        w * 0.72,
        2,
        sub_size,
        bold=False,
        serif=False,
        min_size=int(w * 0.02),
    )
    sub_top = div_y + h * 0.022
    end_sub = _draw_lines(d, sub_lines, sub_font, cx, sub_top, soft, line_gap=1.2, shadow=(0, 0, 0, 90))

    # Medalhão decorativo no espaço livre
    badge_y = y0 + h * 0.79
    badge_size = int(w * 0.025)
    free_top = end_sub + h * 0.015
    free_bottom = badge_y - badge_size * 1.6
    if free_bottom - free_top > w * 0.16:
        med_r = min(w * 0.115, (free_bottom - free_top) * 0.44)
        _medallion(d, cx, (free_top + free_bottom) / 2, med_r, accent + (120,))

    # Selo com quantidade de páginas
    badge_text = f"{page_count} desenhos exclusivos"
    bf = _font(badge_size, bold=True, serif=False)
    bw = d.textlength(badge_text, font=bf)
    pad_x = w * 0.03
    pad_y = badge_size * 0.65
    d.rounded_rectangle(
        (cx - bw / 2 - pad_x, badge_y - pad_y, cx + bw / 2 + pad_x, badge_y + pad_y + badge_size * 0.3),
        radius=badge_size,
        outline=accent + (210,),
        width=max(1, int(w * 0.0016)),
    )
    d.text((cx, badge_y), badge_text, font=bf, fill=cream, anchor="ma")

    if theme_label:
        tf = _font(int(w * 0.022), bold=False, serif=True, italic=True)
        d.text((cx, badge_y + h * 0.055), theme_label, font=tf, fill=soft, anchor="ma")

    # Autor
    if show_author and author.strip():
        af = _fit_single(d, author.upper(), w * 0.6, int(w * 0.028), bold=True, serif=False)
        d.text((cx, y0 + h * 0.925), author.upper(), font=af, fill=cream, anchor="ma")
        line_w = d.textlength(author.upper(), font=af) * 0.55
        d.line((cx - line_w, y0 + h * 0.953, cx + line_w, y0 + h * 0.953), fill=accent + (180,), width=max(1, int(w * 0.0014)))


# ---------------------------------------------------------------------------
# Capas
# ---------------------------------------------------------------------------

def _seed_from(text: str) -> int:
    return sum((i + 1) * ord(ch) for i, ch in enumerate(text)) or 7


def render_front_cover(
    title: str,
    subtitle: str,
    author: str,
    theme: str,
    page_size: str = "8.5x11",
    page_count: int = 30,
    ai_background: Optional[bytes] = None,
    theme_label: str = "",
    accent: Optional[str] = None,
    kicker: str = "Livro de colorir",
) -> Image.Image:
    trim_w, trim_h = TRIM_SIZES.get(page_size, TRIM_SIZES["8.5x11"])
    size = (int(trim_w * DPI), int(trim_h * DPI))
    palette = PALETTES.get(theme, DEFAULT_PALETTE)
    if accent:
        palette = (palette[0], palette[1], accent, palette[3])
    img = _background(size, theme, palette, _seed_from(title), ai_background)
    _frame(img, palette)
    margin_x = int(size[0] * 0.055)
    margin_y = int(size[1] * 0.045)
    _draw_front_content(
        img,
        (margin_x, margin_y, size[0] - margin_x, size[1] - margin_y),
        title,
        subtitle,
        author,
        theme,
        palette,
        page_count,
        theme_label=theme_label,
        kicker=kicker,
    )
    return img


def render_full_wrap(
    title: str,
    subtitle: str,
    author: str,
    theme: str,
    page_size: str = "8.5x11",
    page_count: int = 30,
    ai_background: Optional[bytes] = None,
    theme_label: str = "",
    blurb: str = "",
    accent: Optional[str] = None,
    kicker: str = "Livro de colorir",
) -> Tuple[Image.Image, float]:
    trim_w, trim_h = TRIM_SIZES.get(page_size, TRIM_SIZES["8.5x11"])
    spine_in = max(0.06, page_count * 0.002252)
    total_w_in = BLEED_IN * 2 + trim_w * 2 + spine_in
    total_h_in = BLEED_IN * 2 + trim_h
    size = (int(total_w_in * DPI), int(total_h_in * DPI))
    palette = PALETTES.get(theme, DEFAULT_PALETTE)
    if accent:
        palette = (palette[0], palette[1], accent, palette[3])

    img = _background(size, theme, palette, _seed_from(title + "wrap"), ai_background)
    _frame(img, palette, inset_ratio=0.018)

    bleed = int(BLEED_IN * DPI)
    trim_w_px = int(trim_w * DPI)
    trim_h_px = int(trim_h * DPI)
    spine_px = int(spine_in * DPI)
    front_x0 = bleed + trim_w_px + spine_px
    front_box = (front_x0, bleed, front_x0 + trim_w_px, bleed + trim_h_px)
    back_box = (bleed, bleed, bleed + trim_w_px, bleed + trim_h_px)
    spine_box = (bleed + trim_w_px, bleed, bleed + trim_w_px + spine_px, bleed + trim_h_px)

    d = ImageDraw.Draw(img, "RGBA")
    cream = _rgb(palette[3]) + (255,)
    accent_rgb = _rgb(palette[2]) + (235,)
    soft = _rgb(palette[3]) + (205,)

    # Sombra suave nas dobras
    for x in (spine_box[0], spine_box[2]):
        d.rectangle((x - 5, 0, x + 5, size[1]), fill=(0, 0, 0, 40))
    d.rectangle(spine_box, fill=(0, 0, 0, 26))

    # Contracapa -----------------------------------------------------------------
    bx0, by0, bx1, by1 = back_box
    bw, bh = bx1 - bx0, by1 - by0
    inset = int(bw * 0.06)
    d.rectangle((bx0 + inset, by0 + inset, bx1 - inset, by1 - inset), outline=accent_rgb, width=max(1, int(bw * 0.0016)))
    d.text((bx0 + bw / 2, by0 + bh * 0.1), "SOBRE ESTE LIVRO", font=_font(int(bw * 0.026), bold=True, serif=False), fill=cream, anchor="ma")
    _ornament(d, bx0 + bw / 2, by0 + bh * 0.19, bw * 0.035, accent_rgb, width=max(1, int(bw * 0.0018)))

    default_blurb = (
        f"Um convite para desacelerar. Este livro reúne {page_count} desenhos "
        "em preto e branco, criados com traços limpos e áreas generosas para "
        "colorir com lápis, canetinhas ou marcadores."
    )
    blurb_text = blurb or default_blurb
    bf, blines = _fit_font(d, blurb_text, bw * 0.78, 7, int(bw * 0.028), bold=False, serif=True, min_size=int(bw * 0.018))
    _draw_lines(d, blines, bf, bx0 + bw / 2, by0 + bh * 0.27, soft, line_gap=1.35)

    # Lista de destaques
    features = [
        f"{page_count} páginas para colorir",
        "Uma página por folha (sem vazamento)",
        "Formato pronto para impressão em casa",
        "Papel de 300 DPI, traços nítidos",
    ]
    fy = by0 + bh * 0.53
    ff = _font(int(bw * 0.022), bold=False, serif=False)
    for item in features:
        d.ellipse((bx0 + bw * 0.11, fy + bw * 0.006, bx0 + bw * 0.11 + bw * 0.012, fy + bw * 0.018), fill=accent_rgb)
        d.text((bx0 + bw * 0.14, fy), item, font=ff, fill=soft, anchor="la")
        fy += bw * 0.043

    # Selo do tema
    if theme_label:
        tf = _font(int(bw * 0.024), bold=True, serif=True, italic=True)
        d.text((bx0 + bw / 2, by0 + bh * 0.83), theme_label, font=tf, fill=cream, anchor="ma")

    d.text((bx0 + bw / 2, by1 - inset - bw * 0.025), author.upper() if author else "ATELIÊ DE COLORIR", font=_font(int(bw * 0.024), bold=True, serif=False), fill=cream, anchor="ma")

    # Lombada --------------------------------------------------------------------
    sx0, sy0, sx1, sy1 = spine_box
    if spine_in >= 79 * 0.002252:  # A KDP só permite texto na lombada a partir de 79 páginas
        spine_img = Image.new("RGBA", (spine_px, trim_h_px), (0, 0, 0, 0))
        sd = ImageDraw.Draw(spine_img)
        sf = _fit_single(sd, title.upper(), trim_h_px * 0.55, int(spine_px * 0.46), bold=True, serif=True)
        sd.text((spine_px / 2, trim_h_px / 2), title.upper(), font=sf, fill=cream, anchor="mm")
        spine_img = spine_img.rotate(90, expand=True)
        img.paste(spine_img, (sx0 + (spine_px - spine_img.width) // 2, sy0 + (trim_h_px - spine_img.height) // 2), spine_img)
        d.text((sx0 + spine_px / 2, sy0 + trim_h_px * 0.93), author.upper() if author else "", font=_font(int(spine_px * 0.24), bold=False, serif=False), fill=soft, anchor="ma")

    # Capa frontal ---------------------------------------------------------------
    fx0, fy0, fx1, fy1 = front_box
    _draw_front_content(
        img,
        (fx0 + int(trim_w_px * 0.055), fy0 + int(trim_h_px * 0.045), fx1 - int(trim_w_px * 0.055), fy1 - int(trim_h_px * 0.045)),
        title,
        subtitle,
        author,
        theme,
        palette,
        page_count,
        theme_label=theme_label,
        kicker=kicker,
    )

    return img, spine_in


def build_cover(
    out_dir: Path,
    title: str,
    subtitle: str = "Livro de Colorir para Adultos",
    author: str = "",
    theme: str = "mandala",
    page_size: str = "8.5x11",
    page_count: int = 30,
    theme_label: str = "",
    blurb: str = "",
    ai_background: Optional[bytes] = None,
    accent: Optional[str] = None,
    kicker: str = "Livro de colorir",
    make_wrap: bool = True,
    front_filename: str = "capa.png",
    wrap_filename: str = "capa_para_capa.png",
) -> dict:
    """Gera a capa frontal e, opcionalmente, a capa completa para KDP."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    result: dict = {"spine_inches": None, "front": None, "wrap": None}

    front = render_front_cover(
        title=title,
        subtitle=subtitle,
        author=author,
        theme=theme,
        page_size=page_size,
        page_count=page_count,
        ai_background=ai_background,
        theme_label=theme_label,
        accent=accent,
        kicker=kicker,
    )
    front_path = out_dir / front_filename
    front.save(front_path, format="PNG", dpi=(DPI, DPI), optimize=True)
    result["front"] = str(front_path)
    result["front_size"] = front.size

    if make_wrap:
        wrap, spine_in = render_full_wrap(
            title=title,
            subtitle=subtitle,
            author=author,
            theme=theme,
            page_size=page_size,
            page_count=page_count,
            ai_background=ai_background,
            theme_label=theme_label,
            blurb=blurb,
            accent=accent,
            kicker=kicker,
        )
        wrap_path = out_dir / wrap_filename
        wrap.save(wrap_path, format="PNG", dpi=(DPI, DPI), optimize=True)
        result["wrap"] = str(wrap_path)
        result["wrap_size"] = wrap.size
        result["spine_inches"] = round(spine_in, 4)

    return result


def render_thumbnail(cover: Image.Image, width: int = 700) -> bytes:
    ratio = width / cover.width
    thumb = cover.resize((width, max(1, int(cover.height * ratio))), Image.LANCZOS)
    out = io.BytesIO()
    thumb.save(out, format="JPEG", quality=88, optimize=True)
    return out.getvalue()
