"""
Montagem do PDF de impressão (KDP) a partir das páginas PNG.

No desktop usamos ReportLab (texto vetorial). No Android, onde o ReportLab
não está disponível, o mesmo PDF é montado com Pillow e um pequeno escritor
PDF que embute uma página JPEG por vez — assim o app não estoura a memória.
"""

from __future__ import annotations

import io
import math
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont, ImageOps

try:
    from fonts import font_candidates
except ImportError:  # quando importado como pacote
    from .fonts import font_candidates

try:
    from reportlab.lib.colors import Color, black, white
    from reportlab.lib.pagesizes import inch
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    HAS_REPORTLAB = True
except Exception:  # Android / ambiente sem ReportLab
    Color = black = white = None  # type: ignore[assignment]
    inch = 72.0  # type: ignore[assignment]
    ImageReader = None  # type: ignore[assignment]
    canvas = None  # type: ignore[assignment]
    HAS_REPORTLAB = False


PAGE_SIZES = {
    "8.5x11": (8.5 * inch, 11 * inch),
    "8x10": (8 * inch, 10 * inch),
    "6x9": (6 * inch, 9 * inch),
    "8.25x8.25": (8.25 * inch, 8.25 * inch),
}

PAGE_INCHES = {
    "8.5x11": (8.5, 11.0),
    "8x10": (8.0, 10.0),
    "6x9": (6.0, 9.0),
    "8.25x8.25": (8.25, 8.25),
}

DPI = 300


# ---------------------------------------------------------------------------
# Implementação com ReportLab (desktop)
# ---------------------------------------------------------------------------

def _wrap_text(c, text: str, font: str, size: int, max_width: float) -> List[str]:
    words = text.split()
    lines: List[str] = []
    current = ""
    for word in words:
        candidate = (current + " " + word).strip()
        if c.stringWidth(candidate, font, size) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _title_page(c, width: float, height: float, title: str, subtitle: str, author: str) -> None:
    margin = 0.9 * inch
    # Moldura dupla
    c.setStrokeColor(black)
    c.setLineWidth(1.6)
    c.rect(margin, margin, width - 2 * margin, height - 2 * margin)
    c.setLineWidth(0.7)
    c.rect(margin + 10, margin + 10, width - 2 * margin - 20, height - 2 * margin - 20)

    # Ornamento central superior
    cx = width / 2
    top = height - 1.9 * inch
    c.setLineWidth(0.8)
    c.circle(cx, top, 26, stroke=1, fill=0)
    c.circle(cx, top, 10, stroke=1, fill=0)
    for i in range(8):
        a = i * math.pi / 4
        c.line(cx + 32 * math.cos(a), top + 32 * math.sin(a), cx + 48 * math.cos(a), top + 48 * math.sin(a))

    # Título
    c.setFillColor(black)
    font_size = 34
    lines = _wrap_text(c, title, "Times-Bold", font_size, width - 2.2 * inch)
    while len(lines) > 3 and font_size > 20:
        font_size -= 2
        lines = _wrap_text(c, title, "Times-Bold", font_size, width - 2.2 * inch)
    y = height * 0.62
    for line in lines:
        c.setFont("Times-Bold", font_size)
        c.drawCentredString(cx, y, line)
        y -= font_size * 1.25

    # Linha decorativa
    y -= 10
    c.setLineWidth(1.0)
    c.line(cx - 90, y, cx + 90, y)
    c.circle(cx, y, 3, stroke=0, fill=1)
    c.circle(cx - 100, y, 2.5, stroke=0, fill=1)
    c.circle(cx + 100, y, 2.5, stroke=0, fill=1)

    # Subtítulo
    y -= 34
    c.setFont("Helvetica", 15)
    c.drawCentredString(cx, y, subtitle or "Livro de Colorir")

    # Autor
    if author:
        c.setFont("Helvetica-Oblique", 11)
        c.drawCentredString(cx, margin + 0.55 * inch, author)

    # Rodapé
    c.setFont("Helvetica", 8)
    c.setFillColor(Color(0.35, 0.35, 0.35))
    c.drawCentredString(cx, margin + 0.25 * inch, "Páginas em preto e branco • 300 DPI • Pronto para impressão")
    c.showPage()


def _belongs_page(c, width: float, height: float) -> None:
    margin = 0.9 * inch
    c.setStrokeColor(black)
    c.setLineWidth(1.4)
    c.rect(margin, margin, width - 2 * margin, height - 2 * margin)
    c.setFillColor(black)
    c.setFont("Times-Bold", 26)
    c.drawCentredString(width / 2, height * 0.68, "Este livro pertence a")
    c.setLineWidth(1.0)
    c.line(width * 0.22, height * 0.55, width * 0.78, height * 0.55)
    c.setFont("Helvetica", 10)
    c.setFillColor(Color(0.4, 0.4, 0.4))
    c.drawCentredString(width / 2, height * 0.51, "Escreva seu nome e comece a colorir")
    c.showPage()


def _message_page(c, width: float, height: float, message: str) -> None:
    """Página final com a mensagem educativa do conto."""
    margin = 0.9 * inch
    c.setStrokeColor(black)
    c.setLineWidth(1.4)
    c.rect(margin, margin, width - 2 * margin, height - 2 * margin)
    c.setLineWidth(0.6)
    c.rect(margin + 9, margin + 9, width - 2 * margin - 18, height - 2 * margin - 18)

    cx = width / 2
    c.setFillColor(black)
    c.setFont("Helvetica-Bold", 13)
    c.drawCentredString(cx, height * 0.76, "MENSAGEM EDUCATIVA DO CONTO")

    # Ornamento
    c.setLineWidth(0.8)
    c.circle(cx, height * 0.69, 18, stroke=1, fill=0)
    c.circle(cx, height * 0.69, 7, stroke=1, fill=0)
    for i in range(8):
        a = i * math.pi / 4
        c.line(cx + 22 * math.cos(a), height * 0.69 + 22 * math.sin(a),
               cx + 34 * math.cos(a), height * 0.69 + 34 * math.sin(a))

    size = 20
    lines = _wrap_text(c, message, "Times-Roman", size, width - 2.4 * inch)
    while len(lines) > 6 and size > 14:
        size -= 2
        lines = _wrap_text(c, message, "Times-Roman", size, width - 2.4 * inch)
    y = height * 0.56
    c.setFont("Times-Roman", size)
    for line in lines:
        c.drawCentredString(cx, y, line)
        y -= size * 1.5

    c.setFont("Helvetica-Oblique", 10)
    c.setFillColor(Color(0.4, 0.4, 0.4))
    c.drawCentredString(cx, margin + 0.5 * inch, "Fim!")
    c.showPage()


def _build_pdf_reportlab(
    book_dir: Path,
    title: str,
    subtitle: str = "Livro de Colorir para Adultos",
    author: str = "",
    page_size: str = "8.5x11",
    include_title_page: bool = True,
    include_belongs_page: bool = True,
    story_message: str = "",
    filename: Optional[str] = None,
) -> Path:
    images_dir = book_dir / "images"
    images = sorted(images_dir.glob("*.png"))
    if not images:
        raise ValueError("Nenhuma página encontrada para montar o PDF.")

    width, height = PAGE_SIZES.get(page_size, PAGE_SIZES["8.5x11"])
    pdf_path = book_dir / (filename or "livro.pdf")

    c = canvas.Canvas(str(pdf_path), pagesize=(width, height), pageCompression=1)
    c.setTitle(title)
    c.setAuthor(author or "Ateliê de Colorir")
    c.setSubject(subtitle)
    c.setCreator("Ateliê de Colorir")

    if include_title_page:
        _title_page(c, width, height, title, subtitle, author)
    if include_belongs_page:
        _belongs_page(c, width, height)

    margin = 0.45 * inch
    content_w = width - 2 * margin
    content_h = height - 2 * margin

    for img_path in images:
        try:
            with Image.open(img_path) as img:
                iw, ih = img.size
            scale = min(content_w / iw, content_h / ih)
            nw, nh = iw * scale, ih * scale
            x = (width - nw) / 2
            y = (height - nh) / 2
            c.drawImage(ImageReader(str(img_path)), x, y, nw, nh, preserveAspectRatio=True, mask="auto")
            c.showPage()
        except Exception:
            continue

    if story_message.strip():
        _message_page(c, width, height, story_message.strip())

    c.save()
    return pdf_path


# ---------------------------------------------------------------------------
# Implementação com Pillow + escritor PDF (Android / sem ReportLab)
# ---------------------------------------------------------------------------

def _font(size: int, *, bold: bool = False, serif: bool = True, italic: bool = False) -> ImageFont.FreeTypeFont:
    for path in font_candidates(serif=serif, bold=bold, italic=italic):
        try:
            if Path(path).exists():
                return ImageFont.truetype(path, max(8, int(size)))
        except Exception:
            continue
    return ImageFont.load_default()


def _text_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> float:
    box = draw.textbbox((0, 0), text, font=font)
    return float(box[2] - box[0])


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: float) -> List[str]:
    words = text.split()
    lines: List[str] = []
    current = ""
    for word in words:
        candidate = (current + " " + word).strip()
        if not current or _text_width(draw, candidate, font) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _draw_centered(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    cx: float,
    y: float,
    fill=(20, 20, 20),
) -> None:
    draw.text((cx, y), text, font=font, fill=fill, anchor="ma")


def _border(draw: ImageDraw.ImageDraw, w: int, h: int, margin: int, width: int = 2) -> None:
    draw.rectangle((margin, margin, w - margin, h - margin), outline=(20, 20, 20), width=width)
    inner = max(2, width // 2)
    draw.rectangle(
        (margin + 10, margin + 10, w - margin - 10, h - margin - 10),
        outline=(20, 20, 20),
        width=inner,
    )


def _ornament(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, width: int = 1) -> None:
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(20, 20, 20), width=width)
    draw.ellipse((cx - r * 0.38, cy - r * 0.38, cx + r * 0.38, cy + r * 0.38), outline=(20, 20, 20), width=width)
    for i in range(8):
        a = i * math.pi / 4
        draw.line(
            (
                cx + r * 1.22 * math.cos(a),
                cy + r * 1.22 * math.sin(a),
                cx + r * 1.82 * math.cos(a),
                cy + r * 1.82 * math.sin(a),
            ),
            fill=(20, 20, 20),
            width=width,
        )


def _make_title_page(w: int, h: int, title: str, subtitle: str, author: str) -> Image.Image:
    page = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(page)
    margin = int(w * 0.09)
    _border(draw, w, h, margin, max(2, w // 800))
    _ornament(draw, w / 2, int(h * 0.17), int(w * 0.035), max(1, w // 1200))

    title_size = int(w * 0.055)
    title_font = _font(title_size, bold=True, serif=True)
    lines = _wrap(draw, title, title_font, w - 2.4 * margin)
    while len(lines) > 3 and title_size > int(w * 0.025):
        title_size -= max(2, title_size // 12)
        title_font = _font(title_size, bold=True, serif=True)
        lines = _wrap(draw, title, title_font, w - 2.4 * margin)

    y = h * 0.34
    line_h = title_size * 1.25
    for line in lines:
        _draw_centered(draw, line, title_font, w / 2, y)
        y += line_h

    y += h * 0.02
    draw.line((w * 0.28, y, w * 0.72, y), fill=(20, 20, 20), width=max(1, w // 1000))
    draw.ellipse((w / 2 - 4, y - 4, w / 2 + 4, y + 4), fill=(20, 20, 20))

    y += h * 0.045
    sub_font = _font(int(w * 0.022), serif=False)
    sub_lines = _wrap(draw, subtitle or "Livro de Colorir", sub_font, w - 2.4 * margin)
    for line in sub_lines[:3]:
        _draw_centered(draw, line, sub_font, w / 2, y, fill=(55, 50, 45))
        y += int(w * 0.030)

    if author:
        author_font = _font(int(w * 0.018), serif=True, italic=True)
        _draw_centered(draw, author, author_font, w / 2, h * 0.84, fill=(55, 50, 45))

    foot_font = _font(int(w * 0.011), serif=False)
    _draw_centered(
        draw,
        "Páginas em preto e branco • 300 DPI • Pronto para impressão",
        foot_font,
        w / 2,
        h * 0.93,
        fill=(105, 100, 95),
    )
    return page


def _make_belongs_page(w: int, h: int) -> Image.Image:
    page = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(page)
    margin = int(w * 0.09)
    _border(draw, w, h, margin, max(2, w // 900))
    title_font = _font(int(w * 0.045), bold=True, serif=True)
    _draw_centered(draw, "Este livro pertence a", title_font, w / 2, h * 0.42)
    draw.line((w * 0.22, h * 0.54, w * 0.78, h * 0.54), fill=(20, 20, 20), width=max(1, w // 900))
    sub_font = _font(int(w * 0.016), serif=False)
    _draw_centered(draw, "Escreva seu nome e comece a colorir", sub_font, w / 2, h * 0.58, fill=(90, 85, 80))
    return page


def _make_message_page(w: int, h: int, message: str) -> Image.Image:
    page = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(page)
    margin = int(w * 0.09)
    _border(draw, w, h, margin, max(2, w // 900))
    label_font = _font(int(w * 0.014), bold=True, serif=False)
    _draw_centered(draw, "MENSAGEM EDUCATIVA DO CONTO", label_font, w / 2, h * 0.24)
    _ornament(draw, w / 2, h * 0.32, int(w * 0.022), max(1, w // 1200))

    size = int(w * 0.026)
    font = _font(size, serif=True)
    lines = _wrap(draw, message, font, w - 2.4 * margin)
    while len(lines) > 7 and size > int(w * 0.015):
        size -= max(2, size // 14)
        font = _font(size, serif=True)
        lines = _wrap(draw, message, font, w - 2.4 * margin)

    y = h * 0.44
    line_h = size * 1.5
    for line in lines:
        _draw_centered(draw, line, font, w / 2, y)
        y += line_h

    foot_font = _font(int(w * 0.013), serif=True, italic=True)
    _draw_centered(draw, "Fim!", foot_font, w / 2, h * 0.88, fill=(90, 85, 80))
    return page


def _make_content_page(w: int, h: int, img_path: Path) -> Image.Image:
    page = Image.new("RGB", (w, h), "white")
    try:
        with Image.open(img_path) as source:
            art = source.convert("RGB")
            margin = int(w * 0.045)
            max_w = w - 2 * margin
            max_h = h - 2 * margin
            scale = min(max_w / art.width, max_h / art.height)
            new_w = max(1, int(art.width * scale))
            new_h = max(1, int(art.height * scale))
            art = art.resize((new_w, new_h), Image.LANCZOS)
            page.paste(art, ((w - new_w) // 2, (h - new_h) // 2))
    except Exception:
        pass
    return page


class _PdfWriter:
    """Escritor PDF mínimo: uma página JPEG por vez, sem carregar o livro inteiro."""

    def __init__(self, path: Path):
        self.path = path
        self.fh = open(path, "wb")
        self.offsets = {0: 0}
        self.next_obj = 1
        self.page_objects: List[int] = []
        self.pages_obj = self._reserve()
        self.catalog_obj = self._reserve()
        self.fh.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")

    def _reserve(self) -> int:
        number = self.next_obj
        self.next_obj += 1
        return number

    def _write_obj(self, number: int, data: bytes) -> None:
        self.offsets[number] = self.fh.tell()
        self.fh.write(f"{number} 0 obj\n".encode("ascii"))
        self.fh.write(data)
        self.fh.write(b"\nendobj\n")

    def add_jpeg_page(self, jpeg: bytes, width_px: int, height_px: int) -> None:
        img_obj = self._reserve()
        content_obj = self._reserve()
        page_obj = self._reserve()

        width_pt = width_px * 72.0 / DPI
        height_pt = height_px * 72.0 / DPI
        content = (
            f"q\n{width_pt:.3f} 0 0 {height_pt:.3f} 0 0 cm\n/Im0 Do\nQ\n"
        ).encode("ascii")

        self._write_obj(
            img_obj,
            (
                f"<< /Type /XObject /Subtype /Image /Width {width_px} /Height {height_px} "
                f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode "
                f"/Length {len(jpeg)} >>\nstream\n"
            ).encode("ascii") + jpeg + b"\nendstream",
        )
        self._write_obj(
            content_obj,
            f"<< /Length {len(content)} >>\nstream\n".encode("ascii") + content + b"endstream",
        )
        self._write_obj(
            page_obj,
            (
                f"<< /Type /Page /Parent {self.pages_obj} 0 R "
                f"/MediaBox [0 0 {width_pt:.3f} {height_pt:.3f}] "
                f"/Resources << /XObject << /Im0 {img_obj} 0 R >> >> "
                f"/Contents {content_obj} 0 R >>"
            ).encode("ascii"),
        )
        self.page_objects.append(page_obj)

    def finish(self) -> None:
        kids = " ".join(f"{number} 0 R" for number in self.page_objects)
        self._write_obj(
            self.pages_obj,
            f"<< /Type /Pages /Count {len(self.page_objects)} /Kids [ {kids} ] >>".encode("ascii"),
        )
        self._write_obj(
            self.catalog_obj,
            f"<< /Type /Catalog /Pages {self.pages_obj} 0 R >>".encode("ascii"),
        )

        xref_offset = self.fh.tell()
        self.fh.write(f"xref\n0 {self.next_obj}\n".encode("ascii"))
        self.fh.write(b"0000000000 65535 f \n")
        for number in range(1, self.next_obj):
            offset = self.offsets.get(number, 0)
            self.fh.write(f"{offset:010d} 00000 n \n".encode("ascii"))
        self.fh.write(
            (
                f"trailer\n<< /Size {self.next_obj} /Root {self.catalog_obj} 0 R >>\n"
                f"startxref\n{xref_offset}\n%%EOF\n"
            ).encode("ascii")
        )
        self.fh.close()


def _build_pdf_pillow(
    book_dir: Path,
    title: str,
    subtitle: str = "Livro de Colorir para Adultos",
    author: str = "",
    page_size: str = "8.5x11",
    include_title_page: bool = True,
    include_belongs_page: bool = True,
    story_message: str = "",
    filename: Optional[str] = None,
) -> Path:
    images_dir = book_dir / "images"
    images = sorted(images_dir.glob("*.png"))
    if not images:
        raise ValueError("Nenhuma página encontrada para montar o PDF.")

    inches = PAGE_INCHES.get(page_size, PAGE_INCHES["8.5x11"])
    width_px = int(round(inches[0] * DPI))
    height_px = int(round(inches[1] * DPI))
    pdf_path = book_dir / (filename or "livro.pdf")
    writer = _PdfWriter(pdf_path)

    def add_page(page: Image.Image) -> None:
        page = page.convert("RGB")
        buffer = io.BytesIO()
        page.save(buffer, format="JPEG", quality=90, optimize=True)
        writer.add_jpeg_page(buffer.getvalue(), page.width, page.height)

    try:
        if include_title_page:
            add_page(_make_title_page(width_px, height_px, title, subtitle, author))
        if include_belongs_page:
            add_page(_make_belongs_page(width_px, height_px))
        for img_path in images:
            add_page(_make_content_page(width_px, height_px, img_path))
        if story_message.strip():
            add_page(_make_message_page(width_px, height_px, story_message.strip()))
    finally:
        writer.finish()

    return pdf_path


# ---------------------------------------------------------------------------
# Fachada
# ---------------------------------------------------------------------------

def build_pdf(
    book_dir: Path,
    title: str,
    subtitle: str = "Livro de Colorir para Adultos",
    author: str = "",
    page_size: str = "8.5x11",
    include_title_page: bool = True,
    include_belongs_page: bool = True,
    story_message: str = "",
    filename: Optional[str] = None,
) -> Path:
    if HAS_REPORTLAB:
        return _build_pdf_reportlab(
            book_dir,
            title=title,
            subtitle=subtitle,
            author=author,
            page_size=page_size,
            include_title_page=include_title_page,
            include_belongs_page=include_belongs_page,
            story_message=story_message,
            filename=filename,
        )
    return _build_pdf_pillow(
        book_dir,
        title=title,
        subtitle=subtitle,
        author=author,
        page_size=page_size,
        include_title_page=include_title_page,
        include_belongs_page=include_belongs_page,
        story_message=story_message,
        filename=filename,
    )
