#!/usr/bin/env python3
"""
Operário de geração do Ateliê de Colorir.

Recebe um arquivo JSON com a descrição do trabalho, gera as páginas
(com IA ou com o motor local), monta capa e PDF, e mantém um status
atualizado para a interface acompanhar tudo em tempo real.

Uso:
    python worker.py caminho/para/job.json

O status é escrito de forma atômica em status_path (indicado no job).
"""

from __future__ import annotations

import json
import os
import random
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ENGINE_DIR = Path(__file__).resolve().parent
if not (ENGINE_DIR / "themes.json").exists():
    _alt = os.environ.get("ATELIE_ENGINE_DIR", "")
    if _alt and (Path(_alt) / "themes.json").exists():
        ENGINE_DIR = Path(_alt)
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import cover as cover_engine
import lineart
import pdf as pdf_engine
import procedural
import providers
import scenes
import story

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

PAGE_PIXELS = {
    "8.5x11": (2550, 3300),
    "8x10": (2400, 3000),
    "6x9": (1800, 2700),
    "8.25x8.25": (2475, 2475),
}

PAGE_SIZE_LABELS = {
    "8.5x11": '8,5 × 11"',
    "8x10": '8 × 10"',
    "6x9": '6 × 9"',
    "8.25x8.25": '8,25 × 8,25"',
}

LINE_STYLE_LABELS = {
    "enhanced": "Equilibrado",
    "standard": "Traço forte",
    "detailed": "Traço delicado",
}

PROMPT_VARIATIONS = [
    "unique composition, intricate decorative details",
    "centered symmetrical design, clean outlines",
    "rich ornamental details, balanced white space",
    "elegant flowing lines, highly detailed",
    "professional coloring page, crisp black linework",
]

# Nos livros com história, o desenho ocupa a parte de cima da página
# e o texto da história fica na faixa de baixo.
ART_HEIGHT_RATIO = 0.70


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def atomic_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    # No Windows, leitores concorrentes podem bloquear o replace por instantes.
    for attempt in range(40):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.05)


def load_json(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


class Job:
    """Controla status, logs e gravação do book.json."""

    def __init__(self, job_path: Path):
        self.job_path = job_path
        self.job = load_json(job_path)
        self.job_id = self.job.get("job_id") or job_path.parent.name
        self.mode = self.job.get("mode", "book")
        self.book_dir = Path(self.job["book_dir"])
        self.book_id = self.job.get("book_id") or self.book_dir.name
        self.status_path = Path(self.job.get("status_path") or (job_path.parent / "status.json"))
        self.cancel_path = Path(self.job.get("cancel_path") or (job_path.parent / "cancel.flag"))
        self.config = self.job.get("config") or {}
        self.total = int(self.config.get("page_count") or 30)
        self.book: dict = {}
        self.book_path = self.book_dir / "book.json"
        self.started = now_iso()
        self.state = "running"
        self.data = {
            "job_id": self.job_id,
            "book_id": self.book_id,
            "mode": self.mode,
            "state": "running",
            "progress": 0,
            "current": 0,
            "total": self.total,
            "message": "Preparando o ateliê...",
            "logs": [],
            "started_at": self.started,
            "updated_at": self.started,
            "finished_at": None,
            "pages": [],
            "error": None,
            "result": {},
        }
        self._last_save = 0.0
        self.save(force=True)

    # -- persistência ------------------------------------------------------
    def log(self, message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        line = f"[{stamp}] {message}"
        self.data["logs"].append(line)
        if len(self.data["logs"]) > 160:
            self.data["logs"] = self.data["logs"][-160:]
        self.data["message"] = message
        self.data["updated_at"] = now_iso()
        print(line, flush=True)
        self.save()

    def set_progress(self, value: float, message: Optional[str] = None) -> None:
        self.data["progress"] = max(0.0, min(100.0, round(float(value), 1)))
        if message:
            self.data["message"] = message
        self.data["updated_at"] = now_iso()
        self.save()

    def save(self, force: bool = False) -> None:
        # Evita gravar demais em disco, mas mantém a interface fluida.
        current = time.time()
        if not force and current - self._last_save < 0.35:
            return
        self._last_save = current
        self.data["pages"] = self.book.get("pages", []) if self.book else self.data.get("pages", [])
        atomic_json(self.status_path, self.data)

    def save_book(self) -> None:
        if not self.book:
            return
        self.book["updated_at"] = now_iso()
        atomic_json(self.book_path, self.book)
        self.data["pages"] = self.book.get("pages", [])
        self.save(force=True)

    def cancelled(self) -> bool:
        return self.cancel_path.exists()

    def finish(self, state: str = "done", error: Optional[str] = None) -> None:
        self.state = state
        self.data["state"] = state
        self.data["error"] = error
        self.data["finished_at"] = now_iso()
        self.data["updated_at"] = self.data["finished_at"]
        if state == "done":
            self.data["progress"] = 100
            self.data["message"] = "Pronto! Seu livro está completo."
        elif state == "cancelled":
            self.data["message"] = "Geração cancelada. As páginas prontas foram mantidas."
        elif state == "error":
            self.data["message"] = error or "Ocorreu um erro na geração."
        if self.book:
            self.book["status"] = {"done": "ready", "cancelled": "cancelled", "error": "error"}.get(state, state)
            self.save_book()
        self.save(force=True)


# ---------------------------------------------------------------------------
# Utilidades de geração
# ---------------------------------------------------------------------------

def load_theme(theme_key: str) -> dict:
    themes_file = ENGINE_DIR / "themes.json"
    themes = load_json(themes_file)
    if theme_key in themes:
        return themes[theme_key]
    # Aceita o nome do motivo local (ex.: "mandala")
    for key, value in themes.items():
        if value.get("procedural") == theme_key:
            return value
    first_key = next(iter(themes))
    return themes[first_key]


def request_dimensions(width: int, height: int) -> Tuple[int, int]:
    ratio = width / height
    if ratio >= 0.999:
        return (1024, 1024)
    rw, rh = 1024, int(round(1024 / ratio / 64) * 64)
    if rh > 1536:
        rh = 1536
        rw = int(round(1536 * ratio / 64) * 64)
    return (max(512, rw), max(512, rh))


def page_prompt(theme: dict, index: int, seed: int) -> str:
    prompts = theme.get("prompts") or [theme.get("name", "decorative pattern")]
    base = prompts[index % len(prompts)]
    variation = PROMPT_VARIATIONS[(index + seed) % len(PROMPT_VARIATIONS)]
    return f"{base}, {variation}"


def cover_prompt(theme: dict, title: str) -> str:
    prompts = theme.get("prompts") or []
    detail = prompts[0] if prompts else theme.get("name", "decorative art")
    description = theme.get("description_pt") or theme.get("name_pt") or ""
    return (
        f"beautiful artistic cover background for the coloring book '{title}', "
        f"theme: {theme.get('name_pt', '')}. {description} {detail}, "
        "rich harmonious colors, ornamental composition, elegant mood"
    )


def make_book(config: dict, theme_key: str, theme: dict) -> dict:
    width, height = PAGE_PIXELS.get(config.get("page_size", "8.5x11"), PAGE_PIXELS["8.5x11"])
    stamp = now_iso()
    return {
        "id": config.get("book_id") or "",
        "title": config.get("title", "Meu Livro de Colorir"),
        "subtitle": config.get("subtitle") or "Livro de Colorir para Adultos",
        "author": config.get("author", ""),
        "blurb": config.get("blurb", ""),
        "theme": theme_key,
        "theme_name": theme.get("name_pt", theme_key),
        "theme_emoji": theme.get("emoji", "🎨"),
        "theme_description": theme.get("description_pt", ""),
        "accent": theme.get("accent", "#C9A227"),
        "book_type": config.get("book_type", "coloring"),
        "story_mode": config.get("story_mode", ""),
        "story": config.get("story", {}) or {},
        "story_message": "",
        "page_count": int(config.get("page_count") or 30),
        "page_size": config.get("page_size", "8.5x11"),
        "size_label": PAGE_SIZE_LABELS.get(config.get("page_size", "8.5x11"), "8,5 × 11"),
        "dimensions": [width, height],
        "line_style": config.get("line_style", "enhanced"),
        "line_style_label": LINE_STYLE_LABELS.get(config.get("line_style", "enhanced"), "Equilibrado"),
        "provider": config.get("provider", "local"),
        "provider_label": providers.PROVIDER_LABELS.get(config.get("provider", "local"), "Padrões locais"),
        "seed": int(config.get("seed") or 12345),
        "include_title_page": bool(config.get("include_title_page", True)),
        "include_belongs_page": bool(config.get("include_belongs_page", True)),
        "cover_mode": config.get("cover_mode", "auto"),
        "status": "generating",
        "created_at": stamp,
        "updated_at": stamp,
        "pages": [],
        "cover": {},
        "pdf": "",
        "stats": {},
    }


def page_filename(index: int) -> str:
    return f"pagina-{index:03d}.png"


def thumb_filename(index: int) -> str:
    return f"pagina-{index:03d}.jpg"


def generate_one_page(
    job: Job,
    theme_key: str,
    theme: dict,
    index: int,
    seed: int,
    width: int,
    height: int,
    story_page: Optional[dict] = None,
) -> dict:
    """Gera uma página e devolve o registro para o book.json."""
    cfg = job.config
    provider = (cfg.get("provider") or "local").lower()
    line_style = cfg.get("line_style", "enhanced")
    title = job.book.get("title", "")
    is_story = story_page is not None
    art_height = int(round(height * ART_HEIGHT_RATIO)) if is_story else height
    note = (story_page or {}).get("note", "")
    story_text = (story_page or {}).get("text", "")
    prompt = (
        story.illustration_prompt(note, theme.get("name_pt", ""), extra=theme.get("description_pt", ""))
        if is_story
        else page_prompt(theme, index - 1, seed)
    )
    images_dir = job.book_dir / "images"
    thumbs_dir = job.book_dir / "thumbs"
    images_dir.mkdir(parents=True, exist_ok=True)
    thumbs_dir.mkdir(parents=True, exist_ok=True)
    target = images_dir / page_filename(index)
    thumb = thumbs_dir / thumb_filename(index)
    motif = theme.get("procedural", "mandala")

    png_bytes: Optional[bytes] = None
    metrics: dict = {}
    used_provider = provider
    error_message = ""

    if provider != "local":
        req_w, req_h = request_dimensions(width, art_height)
        try:
            job.log(f"Página {index}: pedindo arte a {providers.PROVIDER_LABELS.get(provider, provider)}...")
            raw = providers.generate_image(
                prompt,
                provider=provider,
                width=req_w,
                height=req_h,
                seed=seed,
                api_key=cfg.get("api_key", ""),
                status_cb=lambda msg: job.log(f"Página {index}: {msg}"),
                mode="lineart",
            )
            png_bytes, metrics = lineart.convert_to_lineart(raw, (width, art_height), method=line_style)
            if not metrics.get("valid", True):
                raise ValueError(f"resultado com cobertura de tinta incomum ({metrics.get('ink_coverage_percent')}%)")
            job.log(f"Página {index}: arte convertida em traço ({metrics.get('ink_coverage_percent')}% de tinta).")
        except Exception as exc:
            error_message = str(exc)
            job.log(f"Página {index}: provedor falhou ({exc}).")
            png_bytes = None

    if png_bytes is None:
        if provider != "local" and not cfg.get("allow_fallback", True):
            raise RuntimeError(
                f"A página {index} não pôde ser gerada por {providers.PROVIDER_LABELS.get(provider, provider)}: {error_message}"
            )
        if provider != "local":
            job.log(f"Página {index}: usando o motor local como reserva.")
        if is_story:
            png_bytes = scenes.render_scene(
                note,
                width,
                art_height,
                seed=seed,
                line_style=line_style,
            )
            metrics = {"black_ratio": 0.0, "method": "local:scene", "width": width, "height": art_height}
        else:
            png_bytes, metrics = procedural.generate_page(
                motif,
                width,
                height,
                seed=seed,
                theme_name=job.book.get("theme_name", theme_key),
                line_style=line_style,
            )
        used_provider = "local"
        metrics["fallback_from"] = provider if provider != "local" else ""

    if is_story:
        # Guarda também o desenho sozinho, sem o texto, para quem quiser colorir limpo.
        drawings_dir = job.book_dir / "desenhos"
        drawings_dir.mkdir(parents=True, exist_ok=True)
        (drawings_dir / f"desenho-{index:03d}.png").write_bytes(png_bytes)
        png_bytes = story.compose_page(
            png_bytes,
            story_text,
            (width, height),
            accent=theme.get("accent", "#C9A227"),
            page_number=index,
        )

    target.write_bytes(png_bytes)
    try:
        thumb_bytes = lineart.make_thumbnail(png_bytes, width=460, quality=86)
        thumb.write_bytes(thumb_bytes)
    except Exception as exc:
        job.log(f"Página {index}: não foi possível criar a miniatura ({exc}).")

    entry = {
        "index": index,
        "file": f"images/{target.name}",
        "thumb": f"thumbs/{thumb.name}",
        "status": "done",
        "provider": used_provider,
        "provider_label": providers.PROVIDER_LABELS.get(used_provider, used_provider),
        "prompt": prompt,
        "metrics": metrics,
        "seed": seed,
        "created_at": now_iso(),
    }
    if is_story:
        entry["story_text"] = story_text
        entry["note"] = note
        entry["drawing"] = f"desenhos/desenho-{index:03d}.png"
    if error_message:
        entry["fallback_reason"] = error_message
    return entry


def prepare_story(job: Job) -> dict:
    """Descobre (ou escreve) a história do livro."""
    cfg = job.config
    theme_key = cfg.get("theme") or job.book.get("theme", "mandalas")
    theme = load_theme(theme_key)
    raw_text = (cfg.get("story_text") or "").strip()

    parsed = story.parse_story(raw_text)
    if len(parsed.get("pages", [])) >= 2:
        parsed["source"] = "roteiro"
        job.log(f"História lida do roteiro: {len(parsed['pages'])} páginas.")
        return parsed

    # Sem roteiro pronto: a IA escreve a história (ou usamos uma pronta).
    request = raw_text or (cfg.get("story_prompt") or "")
    provider = (cfg.get("provider") or "local").lower()
    if provider != "local":
        try:
            job.log("História: escrevendo o conto com a IA...")
            raw = providers.generate_text(
                story.build_story_prompt(request, theme.get("name_pt", "")),
                provider=provider,
                api_key=cfg.get("api_key", ""),
                status_cb=lambda msg: job.log(f"História: {msg}"),
            )
            parsed = story.parse_story(raw)
            if len(parsed.get("pages", [])) >= 2:
                parsed["source"] = "ia"
                job.log(f"História pronta: {len(parsed['pages'])} páginas escritas pela IA.")
                return parsed
            job.log("História: a IA não devolveu o roteiro esperado; usando uma história local.")
        except Exception as exc:
            job.log(f"História: a IA falhou ({exc}); usando uma história pronta.")

    local = story.local_story(request, theme_key, seed=int(cfg.get("seed") or 12345))
    job.log(f"História pronta: {len(local['pages'])} páginas.")
    return local


def generate_page_mode(job: Job) -> None:
    """Regenera uma única página de um livro existente."""
    if not job.book_path.exists():
        raise FileNotFoundError("Livro não encontrado para regenerar a página.")
    job.book = load_json(job.book_path)
    index = int(job.job.get("page_index") or 1)
    total = int(job.book.get("page_count") or job.total)
    if not 1 <= index <= total:
        raise ValueError("Número de página inválido.")

    theme_key = job.book.get("theme", "mandalas")
    theme = load_theme(theme_key)
    width, height = job.book.get("dimensions") or PAGE_PIXELS.get(job.book.get("page_size", "8.5x11"), PAGE_PIXELS["8.5x11"])
    job.book["status"] = "generating"
    job.data["state"] = "running"
    job.set_progress(8, f"Regenerando a página {index}...")

    story_page = None
    if job.book.get("book_type") == "story":
        pages = (job.book.get("story") or {}).get("pages") or []
        for page in pages:
            if int(page.get("index", 0)) == index:
                story_page = page
                break

    seed = int(job.book.get("seed", 12345)) + index * 7919 + int(time.time()) % 10000
    entry = generate_one_page(job, theme_key, theme, index, seed, int(width), int(height), story_page=story_page)
    pages = [p for p in job.book.get("pages", []) if int(p.get("index", 0)) != index]
    pages.append(entry)
    pages.sort(key=lambda p: int(p.get("index", 0)))
    job.book["pages"] = pages
    job.book["status"] = "ready"
    job.save_book()

    job.set_progress(72, "Atualizando o PDF...")
    rebuild_pdf(job)
    job.set_progress(100, "Página atualizada!")
    job.data["result"] = {"page": index, "book": job.book_id}
    job.finish("done")


def rebuild_pdf(job: Job) -> Optional[str]:
    config = job.book
    story_data = config.get("story") or {}
    try:
        pdf_path = pdf_engine.build_pdf(
            job.book_dir,
            title=config.get("title", "Meu Livro de Colorir"),
            subtitle=config.get("subtitle", "Livro de Colorir para Adultos"),
            author=config.get("author", ""),
            page_size=config.get("page_size", "8.5x11"),
            include_title_page=bool(config.get("include_title_page", True)),
            include_belongs_page=bool(config.get("include_belongs_page", True)),
            story_message=str(config.get("story_message") or story_data.get("message") or ""),
            filename="livro.pdf",
        )
        job.book["pdf"] = pdf_path.name
        job.log(f"PDF montado: {pdf_path.name} ({pdf_path.stat().st_size / 1024 / 1024:.1f} MB).")
        return pdf_path.name
    except Exception as exc:
        job.log(f"Não foi possível montar o PDF: {exc}")
        return None


def generate_cover(job: Job, theme_key: str, theme: dict) -> None:
    cfg = job.config
    page_count = int(job.book.get("page_count") or job.total)
    width, height = job.book.get("dimensions") or PAGE_PIXELS.get("8.5x11", PAGE_PIXELS["8.5x11"])
    provider = (cfg.get("provider") or job.book.get("provider") or "local").lower()
    ai_background: Optional[bytes] = None

    cover_mode = cfg.get("cover_mode") or job.book.get("cover_mode") or "auto"
    if cover_mode == "local":
        provider = "local"

    if provider != "local":
        req_w, req_h = request_dimensions(int(width), int(height))
        try:
            job.set_progress(88, "Criando a arte da capa...")
            job.log("Gerando arte de fundo para a capa...")
            ai_background = providers.generate_image(
                cover_prompt(theme, job.book.get("title", "")),
                provider=provider,
                width=req_w,
                height=req_h,
                seed=int(job.book.get("seed", 12345)) + 99,
                api_key=cfg.get("api_key", ""),
                status_cb=lambda msg: job.log(f"Capa: {msg}"),
                mode="cover",
            )
            job.log("Arte da capa recebida; aplicando tipografia.")
        except Exception as exc:
            job.log(f"Capa: provedor falhou ({exc}); usando fundo local.")
            ai_background = None

    job.set_progress(92, "Montando capa e contracapa...")
    is_story = job.book.get("book_type") == "story"
    subtitle = job.book.get("subtitle", "Livro de Colorir para Adultos")
    if is_story:
        subtitle = (job.book.get("story") or {}).get("summary") or subtitle
    result = cover_engine.build_cover(
        job.book_dir,
        title=job.book.get("title", "Meu Livro de Colorir"),
        subtitle=subtitle,
        author=job.book.get("author", ""),
        theme=theme.get("procedural", theme_key),
        page_size=job.book.get("page_size", "8.5x11"),
        page_count=page_count,
        theme_label=f"{theme.get('name_pt', '')} • {page_count} desenhos",
        blurb=job.book.get("blurb", ""),
        ai_background=ai_background,
        accent=theme.get("accent"),
        kicker="Conto de fadas para colorir" if is_story else "Livro de colorir",
        make_wrap=True,
    )

    cover_info = {
        "front": Path(result["front"]).name,
        "wrap": Path(result["wrap"]).name if result.get("wrap") else "",
        "thumb": "thumbs/capa.jpg",
        "spine_inches": result.get("spine_inches"),
        "mode": "ai" if ai_background else "local",
    }
    try:
        from PIL import Image

        with Image.open(result["front"]) as img:
            thumb_bytes = cover_engine.render_thumbnail(img, width=760)
        (job.book_dir / "thumbs").mkdir(parents=True, exist_ok=True)
        (job.book_dir / cover_info["thumb"]).write_bytes(thumb_bytes)
    except Exception as exc:
        job.log(f"Não foi possível criar a miniatura da capa ({exc}).")

    job.book["cover"] = cover_info
    job.log("Capa frontal e capa completa criadas.")


def generate_book_mode(job: Job) -> None:
    cfg = job.config
    theme_key = cfg.get("theme") or "mandalas"
    theme = load_theme(theme_key)
    width, height = PAGE_PIXELS.get(cfg.get("page_size", "8.5x11"), PAGE_PIXELS["8.5x11"])

    # Retoma um livro interrompido se a configuração for a mesma.
    existing: Optional[dict] = None
    if job.book_path.exists():
        try:
            existing = load_json(job.book_path)
        except Exception:
            existing = None
    same_pages = True
    if existing and (existing.get("book_type") or "coloring") == "story":
        same_pages = bool((existing.get("story") or {}).get("pages"))
    elif existing:
        same_pages = int(existing.get("page_count", 0)) == int(cfg.get("page_count") or 30)
    if existing and (
        any(p.get("status") == "done" for p in existing.get("pages", []))
        and existing.get("seed") == int(cfg.get("seed") or 12345)
        and existing.get("theme") == theme_key
        and existing.get("page_size") == cfg.get("page_size", "8.5x11")
        and existing.get("provider") == cfg.get("provider", "local")
        and same_pages
    ):
        job.book = existing
        job.log("Retomando um livro que já estava em andamento.")
    else:
        job.book = make_book(cfg, theme_key, theme)
        job.book["id"] = job.book_id
        job.book["provider"] = cfg.get("provider", "local")
        job.book["provider_label"] = providers.PROVIDER_LABELS.get(cfg.get("provider", "local"), "Padrões locais")

    job.save_book()
    total = int(job.book.get("page_count") or 30)

    # Livros com história: garante que o roteiro esteja pronto antes de desenhar.
    story_data = job.book.get("story") or {}
    if job.book.get("book_type") == "story":
        if not story_data.get("pages"):
            story_data = prepare_story(job)
            job.book["story"] = story_data
            job.book["story_message"] = story_data.get("message", "")
            job.book["page_count"] = len(story_data.get("pages", []))
            if story_data.get("title"):
                job.book["title"] = story_data["title"]
            if story_data.get("summary"):
                job.book["subtitle"] = story_data["summary"]
            total = int(job.book["page_count"])
            job.total = total
            job.data["total"] = total
            job.save_book()

        # Guarda o roteiro em texto para quem quiser editar ou imprimir.
        try:
            roteiro = story.format_story(job.book.get("story") or {})
            (job.book_dir / "roteiro.txt").write_text(roteiro, encoding="utf-8")
            job.book["story_file"] = "roteiro.txt"
        except Exception as exc:
            job.log(f"Não foi possível salvar o arquivo de roteiro ({exc}).")

    done = {int(p.get("index", 0)) for p in job.book.get("pages", []) if p.get("status") == "done"
            and (job.book_dir / p.get("file", "")).exists()}
    provider = (cfg.get("provider") or "local").lower()
    job.log(
        f"Começando: {total} páginas, tema {theme.get('name_pt', theme_key)}, "
        f"provedor {providers.PROVIDER_LABELS.get(provider, provider)}."
    )

    failures = 0
    for index in range(1, total + 1):
        if job.cancelled():
            job.finish("cancelled")
            return
        if index in done:
            job.set_progress(5 + 80 * index / total, f"Página {index} já estava pronta; seguindo...")
            continue

        job.set_progress(5 + 80 * (index - 1) / total, f"Criando a página {index} de {total}...")
        seed = int(job.book.get("seed", 12345)) + index * 7919
        story_page = None
        if job.book.get("book_type") == "story":
            pages = (job.book.get("story") or {}).get("pages") or []
            for candidate in pages:
                if int(candidate.get("index", 0)) == index:
                    story_page = candidate
                    break
        try:
            entry = generate_one_page(job, theme_key, theme, index, seed, width, height, story_page=story_page)
            failures = 0
            job.log(f"Página {index} de {total} pronta.")
        except Exception as exc:
            failures += 1
            entry = {
                "index": index,
                "file": "",
                "thumb": "",
                "status": "error",
                "error": str(exc),
                "created_at": now_iso(),
            }
            job.log(f"Página {index} falhou: {exc}")
            if failures >= 3 and provider != "local":
                raise RuntimeError("Muitas falhas seguidas. Verifique a chave e a conexão com o provedor de imagens.")

        pages = [p for p in job.book.get("pages", []) if int(p.get("index", 0)) != index]
        pages.append(entry)
        pages.sort(key=lambda p: int(p.get("index", 0)))
        job.book["pages"] = pages
        job.save_book()
        job.set_progress(5 + 80 * index / total, f"{index} de {total} páginas prontas.")
        if provider != "local":
            delay = providers.PROVIDER_DELAY.get(provider, 2)
            if delay and index < total and not job.cancelled():
                job.log(f"Aguardando {delay}s para respeitar o limite do provedor...")
                time.sleep(delay)

    if job.cancelled():
        job.finish("cancelled")
        return

    # Estatísticas
    done_pages = [p for p in job.book.get("pages", []) if p.get("status") == "done"]
    ink = [float(p.get("metrics", {}).get("black_ratio", 0)) for p in done_pages]
    job.book["stats"] = {
        "pages_done": len(done_pages),
        "pages_error": total - len(done_pages),
        "avg_ink_percent": round((sum(ink) / len(ink) * 100) if ink else 0, 2),
    }

    # Capa
    try:
        generate_cover(job, theme_key, theme)
    except Exception as exc:
        job.log(f"A capa não pôde ser criada: {exc}")

    if job.cancelled():
        job.finish("cancelled")
        return

    # PDF
    job.set_progress(95, "Montando o PDF para impressão...")
    rebuild_pdf(job)
    job.book["status"] = "ready"
    job.save_book()

    job.data["result"] = {
        "book": job.book_id,
        "pdf": job.book.get("pdf", ""),
        "cover": job.book.get("cover", {}).get("front", ""),
        "pages": len(done_pages),
    }
    job.finish("done")


def run_job(job_path: Path) -> int:
    """Executa um trabalho já descrito em job.json (usado pelo CLI e pelo app Android)."""
    job_path = Path(job_path).resolve()
    job: Optional[Job] = None
    try:
        job = Job(job_path)
        job.book_dir.mkdir(parents=True, exist_ok=True)
        if job.mode == "page":
            generate_page_mode(job)
        elif job.mode == "cover":
            job.book = load_json(job.book_path)
            theme_key = job.book.get("theme", "mandalas")
            generate_cover(job, theme_key, load_theme(theme_key))
            job.book["status"] = "ready"
            job.save_book()
            job.finish("done")
        elif job.mode == "pdf":
            job.book = load_json(job.book_path)
            job.set_progress(30, "Remontando o PDF...")
            rebuild_pdf(job)
            job.book["status"] = "ready"
            job.save_book()
            job.finish("done")
        else:
            generate_book_mode(job)
        return 0
    except Exception as exc:
        message = str(exc) or exc.__class__.__name__
        if job:
            job.log(f"ERRO: {message}")
            job.data["error"] = message
            job.finish("error", message)
        else:
            print(f"ERRO: {message}", file=sys.stderr)
        traceback.print_exc()
        return 1


def main() -> int:
    if len(sys.argv) < 2:
        print("Uso: python worker.py job.json", file=sys.stderr)
        return 2
    return run_job(Path(sys.argv[1]))


if __name__ == "__main__":
    raise SystemExit(main())
