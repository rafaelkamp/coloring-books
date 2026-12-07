"""
Processamento de imagens: conversão para arte-final em preto e branco,
validação de qualidade, redimensionamento e miniaturas.

No desktop usamos OpenCV (mais qualidade). No Android, onde o OpenCV não é
empacotado, o mesmo contrato é atendido com Pillow, sem dependências nativas.
"""

from __future__ import annotations

import io
from typing import Optional, Tuple

from PIL import Image, ImageFilter, ImageOps

try:
    import cv2
    import numpy as np

    HAS_CV2 = True
except Exception:  # Android / ambiente sem OpenCV
    cv2 = None  # type: ignore[assignment]
    np = None  # type: ignore[assignment]
    HAS_CV2 = False


def decode_image(image_bytes: bytes):
    if not HAS_CV2:
        raise RuntimeError("decode_image com OpenCV não está disponível neste ambiente.")
    arr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Não foi possível decodificar a imagem recebida.")
    return img


def encode_png(img, dpi: int = 300) -> bytes:
    if not HAS_CV2:
        pil = img if isinstance(img, Image.Image) else Image.fromarray(img)
        out = io.BytesIO()
        pil.save(out, format="PNG", dpi=(dpi, dpi), optimize=True)
        return out.getvalue()
    if len(img.shape) == 2:
        pil = Image.fromarray(img, mode="L")
    else:
        pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    out = io.BytesIO()
    pil.save(out, format="PNG", dpi=(dpi, dpi), optimize=True)
    return out.getvalue()


def fit_to_size(img, target: Tuple[int, int]):
    """Recorta no centro para a proporção alvo e redimensiona com qualidade."""
    tw, th = target
    if not HAS_CV2:
        pil = img if isinstance(img, Image.Image) else Image.open(io.BytesIO(img))
        return _fit_pillow(pil, target)
    h, w = img.shape[:2]
    target_ratio = tw / th
    ratio = w / h
    if abs(ratio - target_ratio) > 0.01:
        if ratio > target_ratio:
            new_w = int(round(h * target_ratio))
            x0 = (w - new_w) // 2
            img = img[:, x0 : x0 + new_w]
        else:
            new_h = int(round(w / target_ratio))
            y0 = (h - new_h) // 2
            img = img[y0 : y0 + new_h, :]
    interpolation = cv2.INTER_LANCZOS4 if (tw * th) > (img.shape[0] * img.shape[1]) else cv2.INTER_AREA
    return cv2.resize(img, (tw, th), interpolation=interpolation)


def _fit_pillow(img: Image.Image, target: Tuple[int, int]) -> Image.Image:
    tw, th = target
    img = img.convert("RGB")
    w, h = img.size
    target_ratio = tw / th
    ratio = w / h
    if abs(ratio - target_ratio) > 0.01:
        if ratio > target_ratio:
            new_w = int(round(h * target_ratio))
            x0 = (w - new_w) // 2
            img = img.crop((x0, 0, x0 + new_w, h))
        else:
            new_h = int(round(w / target_ratio))
            y0 = (h - new_h) // 2
            img = img.crop((0, y0, w, y0 + new_h))
    resample = Image.LANCZOS if (tw * th) > (w * h) else Image.BICUBIC
    return img.resize((tw, th), resample)


def _remove_small_components(binary, min_area: int):
    """Remove pontinhos isolados que só sujam a página (caminho OpenCV)."""
    if min_area <= 0:
        return binary
    num, labels, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    cleaned = np.zeros_like(binary)
    for i in range(1, num):
        if stats[i, cv2.CC_STAT_AREA] >= min_area:
            cleaned[labels == i] = 255
    return cleaned


def _adaptive_lines(gray, block: int, c: int):
    block = block if block % 2 == 1 else block + 1
    return cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV,
        block,
        c,
    )


def _convert_cv2(
    image_bytes: bytes,
    target_size: Tuple[int, int],
    method: str,
    dpi: int,
) -> Tuple[bytes, dict]:
    img = decode_image(image_bytes)
    img = fit_to_size(img, target_size)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Suaviza preservando contornos fortes
    smooth = cv2.bilateralFilter(gray, 9, 60, 60)

    if method == "detailed":
        block, c, dilate_iter, min_area = 19, 7, 0, 6
    elif method == "standard":
        block, c, dilate_iter, min_area = 23, 9, 1, 12
    else:  # enhanced
        block, c, dilate_iter, min_area = 27, 11, 2, 18

    # Linhas escuras locais
    lines = _adaptive_lines(smooth, block, c)

    # Bordas reais (ajudam em ilustrações com áreas chapadas)
    low = 40 if method != "detailed" else 25
    high = 120 if method != "detailed" else 80
    edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), low, high)

    # Une as duas máscaras, mas evita bordas soltas demais
    combined = cv2.bitwise_or(lines, edges)

    # Fecha pequenas falhas e engrossa o traço
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    if dilate_iter > 0:
        combined = cv2.dilate(combined, kernel, iterations=dilate_iter)
    combined = cv2.morphologyEx(combined, cv2.MORPH_CLOSE, kernel, iterations=1)
    combined = _remove_small_components(combined, min_area)

    # Preto sobre branco
    result = cv2.bitwise_not(combined)
    _, result = cv2.threshold(result, 127, 255, cv2.THRESH_BINARY)

    black_ratio = float(np.mean(result < 128))
    metrics = {
        "black_ratio": round(black_ratio, 4),
        "method": method,
        "width": target_size[0],
        "height": target_size[1],
    }

    # Se ficou quase vazio, tenta Otsu (imagens já em alto contraste)
    if black_ratio < 0.004:
        _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        otsu_inv = cv2.bitwise_not(otsu)
        otsu_inv = _remove_small_components(otsu_inv, min_area)
        ratio2 = float(np.mean(otsu_inv < 128))
        if ratio2 > black_ratio:
            result = cv2.bitwise_not(otsu_inv)
            _, result = cv2.threshold(result, 127, 255, cv2.THRESH_BINARY)
            black_ratio = ratio2
            metrics["fallback"] = "otsu"
            metrics["black_ratio"] = round(black_ratio, 4)

    # Se ficou escuro demais, clareia os traços finos
    if black_ratio > 0.42:
        result = cv2.erode(result, np.ones((2, 2), np.uint8), iterations=1)
        _, result = cv2.threshold(result, 127, 255, cv2.THRESH_BINARY)
        black_ratio = float(np.mean(result < 128))
        metrics["black_ratio"] = round(black_ratio, 4)
        metrics["adjusted"] = "erode"

    metrics["ink_coverage_percent"] = round(black_ratio * 100, 2)
    metrics["valid"] = 0.002 <= black_ratio <= 0.55
    return encode_png(result, dpi=dpi), metrics


def _convert_pillow(
    image_bytes: bytes,
    target_size: Tuple[int, int],
    method: str,
    dpi: int,
) -> Tuple[bytes, dict]:
    """Conversão de reserva usando apenas Pillow (Android e ambientes sem OpenCV)."""
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception as exc:
        raise ValueError("Não foi possível decodificar a imagem recebida.") from exc

    img = _fit_pillow(img, target_size)
    gray = ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=1)
    smooth = gray.filter(ImageFilter.GaussianBlur(radius=1.1))

    edges = smooth.filter(ImageFilter.FIND_EDGES)
    edges = ImageOps.invert(edges)
    threshold = {"detailed": 200, "standard": 170}.get(method, 185)
    lines = edges.point(lambda p: 0 if p < threshold else 255)

    # Espessura e limpeza conforme o estilo escolhido.
    if method == "standard":
        lines = lines.filter(ImageFilter.MinFilter(3))
    elif method == "enhanced":
        lines = lines.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MedianFilter(3))
    else:
        lines = lines.filter(ImageFilter.MedianFilter(3))

    total = max(1, lines.width * lines.height)
    black_ratio = sum(lines.histogram()[:128]) / total
    metrics = {
        "black_ratio": round(black_ratio, 4),
        "method": method,
        "width": target_size[0],
        "height": target_size[1],
        "engine": "pillow",
    }

    # Se ficou quase vazio, tenta um limiar global na imagem em tons de cinza.
    if black_ratio < 0.004:
        for candidate_threshold in (150, 175, 200, 220):
            candidate = smooth.point(lambda p: 0 if p < candidate_threshold else 255)
            ratio = sum(candidate.histogram()[:128]) / total
            if ratio > black_ratio:
                lines = candidate
                black_ratio = ratio
                metrics["fallback"] = "threshold"
                if 0.004 <= ratio <= 0.42:
                    break

    # Se ficou escuro demais, afina os traços.
    if black_ratio > 0.42:
        lines = lines.filter(ImageFilter.MaxFilter(3))
        black_ratio = sum(lines.histogram()[:128]) / total
        metrics["adjusted"] = "erode"

    metrics["black_ratio"] = round(black_ratio, 4)
    metrics["ink_coverage_percent"] = round(black_ratio * 100, 2)
    metrics["valid"] = 0.002 <= black_ratio <= 0.55

    out = io.BytesIO()
    lines.convert("L").save(out, format="PNG", dpi=(dpi, dpi), optimize=True)
    return out.getvalue(), metrics


def convert_to_lineart(
    image_bytes: bytes,
    target_size: Tuple[int, int],
    method: str = "enhanced",
    dpi: int = 300,
) -> Tuple[bytes, dict]:
    """Converte uma imagem em página de colorir pura (preto sobre branco).

    Retorna (png_bytes, métricas).
    """
    if HAS_CV2:
        return _convert_cv2(image_bytes, target_size, method, dpi)
    return _convert_pillow(image_bytes, target_size, method, dpi)


def make_thumbnail(image_bytes: bytes, width: int = 420, quality: int = 86) -> bytes:
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    ratio = width / img.width
    height = max(1, int(img.height * ratio))
    img = img.resize((width, height), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=quality, optimize=True)
    return out.getvalue()


def make_cover_thumbnail(image_bytes: bytes, width: int = 600, quality: int = 88) -> bytes:
    return make_thumbnail(image_bytes, width=width, quality=quality)


def image_dimensions(image_bytes: bytes) -> Tuple[int, int]:
    with Image.open(io.BytesIO(image_bytes)) as img:
        return img.size


def crop_bottom_percent(image_bytes: bytes, percent: float) -> bytes:
    """Corta uma faixa inferior (usado apenas se o usuário pedir)."""
    if percent <= 0:
        return image_bytes
    img = Image.open(io.BytesIO(image_bytes))
    new_h = max(1, int(img.height * (1 - percent / 100)))
    img = img.crop((0, 0, img.width, new_h))
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()
