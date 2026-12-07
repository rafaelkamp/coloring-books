"""
Servidor HTTP local do Ateliê de Colorir para Android.

O aplicativo inicia este servidor em 127.0.0.1 (porta dinâmica) e carrega a
interface em uma WebView. As rotas imitam os arquivos PHP do projeto web para
que o mesmo CSS/JS funcione sem alterações.
"""

from __future__ import annotations

import email.utils
import hashlib
import html
import json
import mimetypes
import os
import random
import re
import sys
import threading
import time
import traceback
import zipfile
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, quote, urlsplit

_storage = None
_jobs = None
_views = None
_book_view = None
_settings_view = None
_story_helpers = None

_SERVER: Optional[ThreadingHTTPServer] = None
_PORT = 0


# ---------------------------------------------------------------------------
# Utilidades de requisição/resposta
# ---------------------------------------------------------------------------

def parse_form(raw: bytes) -> Dict[str, Any]:
    try:
        text = raw.decode("utf-8", errors="replace")
    except Exception:
        text = ""
    pairs = parse_qs(text, keep_blank_values=True)
    out: Dict[str, Any] = {}
    for key, values in pairs.items():
        value = values[-1] if values else ""
        match = re.match(r"^([^\[]+)\[([^\]]+)\]$", key)
        if match:
            bucket = out.setdefault(match.group(1), {})
            if isinstance(bucket, dict):
                bucket[match.group(2)] = value
        else:
            out[key] = value
    return out


def _json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(str(value).strip())
    except Exception:
        return default


def _bool(value: Any) -> bool:
    return str(value or "").strip().lower() in ("1", "true", "on", "yes")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Configuração de jobs / payloads da API
# ---------------------------------------------------------------------------

def _book_job_config(book: Dict[str, Any]) -> Dict[str, Any]:
    return _jobs.book_job_config(book)


def _job_payload(status: Dict[str, Any], book: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    pages: List[Dict[str, Any]] = []
    if book:
        book_id = str(book.get("id") or "")
        for page in book.get("pages") or []:
            if (page.get("status") or "") != "done":
                continue
            file_rel = str(page.get("file") or "")
            thumb_rel = str(page.get("thumb") or file_rel)
            pages.append(
                {
                    "index": int(page.get("index") or 0),
                    "thumb": _storage.media_url(book_id, thumb_rel),
                    "file": _storage.media_url(book_id, file_rel),
                    "provider_label": str(page.get("provider_label") or ""),
                    "fallback": bool(page.get("fallback_reason")),
                    "story_text": str(page.get("story_text") or ""),
                }
            )

    cover_thumb = None
    if book:
        book_id = str(book.get("id") or "")
        thumb = str((book.get("cover") or {}).get("thumb") or "")
        if thumb and _storage.media_path(book_id, thumb):
            cover_thumb = _storage.media_url(book_id, thumb)

    return {
        "job": {
            "id": str(status.get("job_id") or ""),
            "state": str(status.get("state") or ""),
            "progress": float(status.get("progress") or 0),
            "current": int(status.get("current") or 0),
            "total": int(status.get("total") or 0),
            "message": str(status.get("message") or ""),
            "error": status.get("error"),
            "logs": list(status.get("logs") or [])[-8:],
            "updated_at": status.get("updated_at"),
        },
        "book": {
            "id": str(book.get("id") or ""),
            "status": str(book.get("status") or ""),
            "pages_done": _storage.book_pages_done(book),
            "page_count": int(book.get("page_count") or 0),
            "cover_thumb": cover_thumb,
            "has_pdf": str(book.get("pdf") or "") != "",
            "has_cover": str((book.get("cover") or {}).get("front") or "") != "",
        } if book else None,
        "pages": pages,
    }


# ---------------------------------------------------------------------------
# Criação de livros
# ---------------------------------------------------------------------------

def _create_book(form: Dict[str, Any]) -> str:
    """Processa o formulário e devolve o id do livro criado."""
    themes = _storage.themes()
    page_sizes = _storage.page_sizes()
    line_styles = _storage.line_styles()
    providers = _storage.providers()
    settings = _storage.settings()

    old = {
        "theme": str(form.get("theme") or "mandalas"),
        "title": str(form.get("title") or "").strip(),
        "subtitle": str(form.get("subtitle") or "").strip(),
        "author": str(form.get("author") or "").strip(),
        "blurb": str(form.get("blurb") or "").strip(),
        "page_count": str(form.get("page_count") or "30"),
        "page_size": str(form.get("page_size") or "8.5x11"),
        "line_style": str(form.get("line_style") or "enhanced"),
        "provider": str(form.get("provider") or "local"),
        "cover_mode": str(form.get("cover_mode") or "auto"),
        "book_type": str(form.get("book_type") or "coloring"),
        "story_text": str(form.get("story_text") or ""),
        "include_title_page": "1" if _bool(form.get("include_title_page")) else "0",
        "include_belongs_page": "1" if _bool(form.get("include_belongs_page")) else "0",
        "allow_fallback": "1" if _bool(form.get("allow_fallback")) else "0",
    }

    errors: List[str] = []
    theme_key = old["theme"]
    theme = themes.get(theme_key)
    if not theme:
        errors.append("Escolha um dos temas disponíveis.")

    book_type = old["book_type"] if old["book_type"] in ("coloring", "story") else "coloring"
    story_text = old["story_text"][:20000]
    story_mode = "none"
    story_pages = 0
    if book_type == "story":
        story_pages = _story_helpers.page_count(story_text)
        if _story_helpers.has_pages(story_text):
            story_mode = "roteiro"
            if story_pages > _storage.MAX_PAGES:
                errors.append(
                    f"A história tem mais de {_storage.MAX_PAGES} páginas. Divida em partes menores."
                )
        elif story_text.strip():
            story_mode = "prompt"
            story_pages = 10
        else:
            errors.append("Escreva a história (ou peça para a IA criar) antes de continuar.")

    title = old["title"]
    if not title and book_type == "story":
        title = _story_helpers.title(story_text)
    if not title and theme:
        title = f"{theme.get('name_pt') or theme_key} para Colorir"
    if len(title) < 2:
        errors.append("Dê um nome ao seu livro (pelo menos 2 letras).")
    if len(title) > 80:
        errors.append("O nome do livro pode ter no máximo 80 caracteres.")
    if len(old["subtitle"]) > 90:
        errors.append("O subtítulo pode ter no máximo 90 caracteres.")
    if len(old["author"]) > 60:
        errors.append("O nome do autor pode ter no máximo 60 caracteres.")
    if len(old["blurb"]) > 600:
        errors.append("A descrição pode ter no máximo 600 caracteres.")

    page_count = _int(old["page_count"], 30)
    if book_type == "story":
        page_count = max(2, min(_storage.MAX_PAGES, story_pages))
    elif page_count < _storage.MIN_PAGES or page_count > _storage.MAX_PAGES:
        errors.append(
            f"Escolha entre {_storage.MIN_PAGES} e {_storage.MAX_PAGES} páginas."
        )
    if old["page_size"] not in page_sizes:
        errors.append("Escolha um formato de página válido.")
    if old["line_style"] not in line_styles:
        errors.append("Escolha um estilo de traço válido.")
    if old["provider"] not in providers:
        errors.append("Escolha um modo de geração válido.")
    if old["cover_mode"] not in ("auto", "local"):
        old["cover_mode"] = "auto"

    provider_key = old["provider"]
    provider_info = providers.get(provider_key)
    api_key = str((settings.get("api_keys") or {}).get(provider_key) or "")
    if provider_info and provider_info.get("needs_key") and not api_key:
        errors.append(
            f"O modo {provider_info.get('label')} precisa de uma chave configurada em Ajustes."
        )

    if errors:
        _storage.set_create_old(old)
        for message in errors:
            _storage.flash("error", message)
        return ""

    book_id = "b" + os.urandom(8).hex()
    book_dir = _storage.book_path(book_id)
    (book_dir / "images").mkdir(parents=True, exist_ok=True)
    (book_dir / "thumbs").mkdir(parents=True, exist_ok=True)

    page_size = old["page_size"]
    dimensions = page_sizes[page_size]["pixels"]
    created = _now_iso()
    book: Dict[str, Any] = {
        "id": book_id,
        "title": title,
        "subtitle": old["subtitle"]
        or ("Conto de fadas para colorir" if book_type == "story" else "Livro de Colorir"),
        "author": old["author"],
        "blurb": old["blurb"],
        "theme": theme_key,
        "theme_name": str((theme or {}).get("name_pt") or theme_key),
        "theme_emoji": str((theme or {}).get("emoji") or "🎨"),
        "theme_description": str((theme or {}).get("description_pt") or ""),
        "accent": str((theme or {}).get("accent") or "#C9A227"),
        "book_type": book_type,
        "story_mode": story_mode,
        "story_text": story_text,
        "story": {},
        "story_message": "",
        "page_count": page_count,
        "page_size": page_size,
        "size_label": page_sizes[page_size]["label"],
        "dimensions": dimensions,
        "line_style": old["line_style"],
        "line_style_label": line_styles[old["line_style"]]["label"],
        "provider": provider_key,
        "provider_label": str((provider_info or {}).get("label") or provider_key),
        "seed": random.randint(100000, 999999999),
        "include_title_page": old["include_title_page"] == "1",
        "include_belongs_page": old["include_belongs_page"] == "1",
        "cover_mode": old["cover_mode"],
        "status": "queued",
        "created_at": created,
        "updated_at": created,
        "pages": [],
        "cover": {},
        "pdf": "",
        "stats": {},
    }

    if not _storage.save_book(book_id, book):
        _storage.flash("error", "Não foi possível gravar os dados do livro.")
        return ""

    config = {
        "book_id": book_id,
        "title": book["title"],
        "subtitle": book["subtitle"],
        "author": book["author"],
        "blurb": book["blurb"],
        "theme": theme_key,
        "book_type": book_type,
        "story_mode": story_mode,
        "story_text": story_text,
        "page_count": page_count,
        "page_size": page_size,
        "line_style": old["line_style"],
        "provider": provider_key,
        "api_key": api_key,
        "seed": book["seed"],
        "allow_fallback": old["allow_fallback"] == "1",
        "cover_mode": old["cover_mode"],
        "include_title_page": book["include_title_page"],
        "include_belongs_page": book["include_belongs_page"],
    }

    try:
        job = _jobs.create_job(book_id, "book", config)
        book["last_job"] = job["id"]
        _storage.save_book(book_id, book)
        if not _jobs.start_job(job["id"]):
            raise RuntimeError("O processo de geração não pôde ser iniciado.")
        _storage.flash("success", "Seu livro entrou no ateliê! Acompanhe o progresso abaixo.")
    except Exception as exc:
        book["status"] = "error"
        book["error"] = str(exc)
        _storage.save_book(book_id, book)
        _storage.app_log(f"Falha ao iniciar livro {book_id}: {exc}")
        _storage.flash("error", f"Não foi possível iniciar a geração: {exc}")
    return book_id


# ---------------------------------------------------------------------------
# Ações JSON
# ---------------------------------------------------------------------------

def _generate_story(form: Dict[str, Any]) -> Tuple[Dict[str, Any], int]:
    prompt = str(form.get("prompt") or "").strip()[:4000]
    theme_key = str(form.get("theme") or "mandalas")
    themes = _storage.themes()
    if theme_key not in themes:
        theme_key = "mandalas"
    provider = str(form.get("provider") or "local")
    providers = _storage.providers()
    if provider not in providers:
        provider = "local"
    settings = _storage.settings()
    api_key = str((settings.get("api_keys") or {}).get(provider) or "")

    if provider != "local" and not api_key and (providers.get(provider) or {}).get("needs_key"):
        return {"ok": False, "error": "Esse modo precisa de uma chave configurada em Ajustes."}, 400
    if not prompt:
        return {"ok": False, "error": "Escreva o que você quer que a história conte."}, 400

    use_ai = provider != "local"
    try:
        if use_ai:
            import providers as providers_engine  # noqa: E402

            prompt_text = _story_helpers.story_engine.build_story_prompt(
                prompt,
                str((themes.get(theme_key) or {}).get("name_pt") or theme_key),
                10,
            )
            raw = providers_engine.generate_text(
                prompt_text,
                provider=provider,
                api_key=api_key,
            )
            parsed = _story_helpers.parse(raw)
            if len(parsed.get("pages") or []) < 2:
                return {
                    "ok": False,
                    "error": "A IA não devolveu um roteiro no formato esperado. Tente novamente.",
                }, 502
            parsed["source"] = "ia"
        else:
            parsed = _story_helpers.local_story(prompt, theme_key, seed=int(time.time()))
            parsed["source"] = "local"
    except Exception as exc:
        _storage.app_log(f"Erro ao gerar história: {exc}")
        return {"ok": False, "error": f"Não foi possível escrever a história: {exc}"}, 502

    return {
        "ok": True,
        "text": _story_helpers.format_story(parsed),
        "story": parsed,
        "message": (
            "Pronto! Confira o roteiro e ajuste o que quiser antes de criar o livro."
            if use_ai
            else "Escolhemos um conto pronto do nosso acervo. Edite à vontade antes de criar o livro."
        ),
    }, 200


def _api_get(params: Dict[str, str]) -> Tuple[Dict[str, Any], int]:
    action = str(params.get("action") or "")

    if action == "status":
        book_id = str(params.get("book") or "")
        job_id = str(params.get("job") or "")
        book = _storage.book(book_id) if book_id else None
        if not book and not job_id:
            return {"ok": False, "error": "Livro não encontrado."}, 404

        status = None
        if job_id and _storage.valid_id(job_id):
            status = _storage.job_status(job_id)
        if not status and book:
            last_job = str(book.get("last_job") or "")
            if last_job:
                status = _storage.job_status(last_job)
            if not status:
                status = _storage.latest_job_for_book(str(book.get("id") or ""))
        if not status:
            return {
                "ok": True,
                "job": None,
                "book": {
                    "id": str(book.get("id") or ""),
                    "status": str(book.get("status") or ""),
                    "pages_done": _storage.book_pages_done(book),
                    "page_count": int(book.get("page_count") or 0),
                    "cover_thumb": _storage.book_cover_thumb(book),
                    "has_pdf": str(book.get("pdf") or "") != "",
                    "has_cover": str((book.get("cover") or {}).get("front") or "") != "",
                } if book else None,
                "pages": [],
            }, 200
        payload = {"ok": True}
        payload.update(_job_payload(status, book))
        return payload, 200

    if action == "overview":
        books = []
        for book in _storage.list_books():
            status = str(book.get("status") or "")
            if status not in ("queued", "generating"):
                continue
            job_status = _storage.latest_job_for_book(str(book.get("id") or ""))
            progress = int((job_status or {}).get("progress") or 0)
            if status == "generating" and progress <= 0:
                done = _storage.book_pages_done(book)
                total = max(1, int(book.get("page_count") or 1))
                progress = int(round(done / total * 100))
            books.append(
                {
                    "id": str(book.get("id") or ""),
                    "status": status,
                    "progress": max(0, min(100, progress)),
                    "pages_done": _storage.book_pages_done(book),
                    "page_count": int(book.get("page_count") or 0),
                }
            )
        return {"ok": True, "books": books}, 200

    return {"ok": False, "error": "Ação desconhecida."}, 400


def _api_post(form: Dict[str, Any]) -> Tuple[Dict[str, Any], int]:
    action = str(form.get("action") or "")

    if action == "generate-story":
        return _generate_story(form)

    if action == "cancel":
        job_id = str(form.get("job") or "")
        if not job_id or not _storage.valid_id(job_id):
            return {"ok": False, "error": "Trabalho inválido."}, 400
        status = _storage.job_status(job_id)
        if not status:
            return {"ok": False, "error": "Trabalho não encontrado."}, 404
        if str(status.get("state") or "") not in ("queued", "running"):
            return {"ok": False, "error": "Este trabalho já foi concluído."}, 409
        if not _jobs.cancel_job(job_id):
            return {"ok": False, "error": "Não foi possível cancelar."}, 500
        return {"ok": True, "message": "Cancelamento solicitado."}, 200

    if action == "regenerate":
        book_id = str(form.get("book") or "")
        book = _storage.book(book_id)
        if not book:
            return {"ok": False, "error": "Livro não encontrado."}, 404
        if _jobs.active_job_for_book(book_id):
            return {"ok": False, "error": "Já existe uma geração em andamento para este livro."}, 409
        index = _int(form.get("page"), 0)
        total = int(book.get("page_count") or 0)
        if index < 1 or index > total:
            return {"ok": False, "error": "Página inválida."}, 400
        config = _book_job_config(book)
        job = _jobs.create_job(book_id, "page", config, index)
        book["status"] = "generating"
        book["last_job"] = job["id"]
        _storage.save_book(book_id, book)
        if not _jobs.start_job(job["id"]):
            book["status"] = "ready"
            _storage.save_book(book_id, book)
            return {"ok": False, "error": "Não foi possível iniciar a geração."}, 500
        return {"ok": True, "job": job["id"], "message": f"Regenerando a página {index}..."}, 200

    if action == "cover":
        book_id = str(form.get("book") or "")
        book = _storage.book(book_id)
        if not book:
            return {"ok": False, "error": "Livro não encontrado."}, 404
        if _jobs.active_job_for_book(book_id):
            return {"ok": False, "error": "Aguarde a geração atual terminar."}, 409
        job = _jobs.create_job(book_id, "cover", _book_job_config(book))
        book["status"] = "generating"
        book["last_job"] = job["id"]
        _storage.save_book(book_id, book)
        if not _jobs.start_job(job["id"]):
            book["status"] = "ready"
            _storage.save_book(book_id, book)
            return {"ok": False, "error": "Não foi possível iniciar a capa."}, 500
        return {"ok": True, "job": job["id"], "message": "Criando uma nova capa..."}, 200

    if action == "pdf":
        book_id = str(form.get("book") or "")
        book = _storage.book(book_id)
        if not book:
            return {"ok": False, "error": "Livro não encontrado."}, 404
        if _jobs.active_job_for_book(book_id):
            return {"ok": False, "error": "Aguarde a geração atual terminar."}, 409
        job = _jobs.create_job(book_id, "pdf", _book_job_config(book))
        book["last_job"] = job["id"]
        _storage.save_book(book_id, book)
        if not _jobs.start_job(job["id"]):
            return {"ok": False, "error": "Não foi possível remontar o PDF."}, 500
        return {"ok": True, "job": job["id"], "message": "Remontando o PDF..."}, 200

    if action == "resume":
        book_id = str(form.get("book") or "")
        book = _storage.book(book_id)
        if not book:
            return {"ok": False, "error": "Livro não encontrado."}, 404
        if _jobs.active_job_for_book(book_id):
            return {"ok": False, "error": "Este livro já está sendo gerado."}, 409
        job = _jobs.create_job(book_id, "book", _book_job_config(book))
        book["status"] = "generating"
        book["last_job"] = job["id"]
        _storage.save_book(book_id, book)
        if not _jobs.start_job(job["id"]):
            book["status"] = "error"
            _storage.save_book(book_id, book)
            return {"ok": False, "error": "Não foi possível retomar a geração."}, 500
        return {"ok": True, "job": job["id"], "message": "Retomando de onde parou..."}, 200

    if action == "delete":
        book_id = str(form.get("book") or "")
        book = _storage.book(book_id)
        if not book:
            return {"ok": False, "error": "Livro não encontrado."}, 404
        if _jobs.active_job_for_book(book_id):
            return {"ok": False, "error": "Cancele a geração antes de excluir o livro."}, 409
        if not _storage.delete_book(book_id):
            return {"ok": False, "error": "Não foi possível excluir todos os arquivos do livro."}, 500
        return {"ok": True, "message": "Livro excluído.", "redirect": "index.php"}, 200

    return {"ok": False, "error": "Ação desconhecida."}, 400


# ---------------------------------------------------------------------------
# Arquivos e downloads
# ---------------------------------------------------------------------------

def _zip_package(book_id: str, book: Dict[str, Any]) -> Optional[Path]:
    base = _storage.book_path(book_id)
    zip_path = _storage.TMP_DIR / f"pacote-{book_id}.zip"
    book_file = base / "book.json"
    try:
        book_mtime = int(book_file.stat().st_mtime)
    except Exception:
        book_mtime = 0
    if zip_path.is_file():
        try:
            if int(zip_path.stat().st_mtime) >= book_mtime:
                return zip_path
        except Exception:
            pass

    slug = _storage.slugify(str(book.get("title") or "livro"))
    temp = zip_path.with_suffix(".zip.tmp")
    try:
        if temp.exists():
            temp.unlink()
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as archive:
            images = sorted((base / "images").glob("*.png"))
            if images:
                archive.writestr("paginas/", b"")
                for image in images:
                    archive.write(image, f"paginas/{image.name}")
            drawings = sorted((base / "desenhos").glob("*.png"))
            if drawings:
                archive.writestr("desenhos/", b"")
                for drawing in drawings:
                    archive.write(drawing, f"desenhos/{drawing.name}")
            for source, dest in (("capa.png", "capa.png"), ("capa_para_capa.png", "capa-completa.png")):
                candidate = base / source
                if candidate.is_file():
                    archive.write(candidate, dest)
            pdf_rel = str(book.get("pdf") or "livro.pdf")
            pdf_path = base / pdf_rel
            if pdf_path.is_file():
                archive.write(pdf_path, f"{slug}.pdf")
            roteiro_rel = str(book.get("story_file") or "roteiro.txt")
            roteiro_path = base / roteiro_rel
            if roteiro_path.is_file():
                archive.write(roteiro_path, "roteiro.txt")
            readme = (
                "ATELIÊ DE COLORIR\n=================\n\n"
                f"{book.get('title') or 'Meu livro de colorir'}\n"
                f"Tema: {book.get('theme_name') or ''}\n"
                f"Páginas: {int(book.get('page_count') or 0)}\n"
                f"Formato: {book.get('size_label') or ''}\n\n"
                "O que vem neste pacote:\n"
                "- paginas/: cada desenho em PNG, 300 DPI, preto e branco.\n"
            )
            if drawings:
                readme += "- desenhos/: os mesmos desenhos, sem o texto da história.\n"
            if roteiro_path.is_file():
                readme += "- roteiro.txt: o texto e as notas de ilustração do conto.\n"
            readme += (
                f"- {slug}.pdf: arquivo pronto para impressão.\n"
                "- capa.png: capa frontal.\n"
                "- capa-completa.png: contracapa + lombada + capa (quando disponível).\n\n"
                "Dica de impressão: use papel sulfite 75g ou superior, imprima em\n"
                "qualidade alta e escolha 'ajustar à página'. Uma página por folha\n"
                "evita que a cor atravesse para o desenho seguinte.\n"
            )
            archive.writestr("LEIA-ME.txt", readme.encode("utf-8"))
        os.replace(temp, zip_path)
        return zip_path
    except Exception as exc:
        _storage.app_log(f"Falha ao montar ZIP {book_id}: {exc}")
        try:
            if temp.exists():
                temp.unlink()
        except Exception:
            pass
        return None


def _download_target(book_id: str, kind: str) -> Tuple[Optional[Path], str, str]:
    """Devolve (caminho, nome do arquivo, content-type)."""
    book = _storage.book(book_id)
    if not book:
        return None, "", ""
    slug = _storage.slugify(str(book.get("title") or "livro"))
    if kind == "pdf":
        rel = str(book.get("pdf") or "livro.pdf")
        return _storage.media_path(book_id, rel), f"{slug}.pdf", "application/pdf"
    if kind == "cover":
        rel = str((book.get("cover") or {}).get("front") or "capa.png")
        return _storage.media_path(book_id, rel), f"{slug}-capa.png", "image/png"
    if kind == "wrap":
        rel = str((book.get("cover") or {}).get("wrap") or "")
        path = _storage.media_path(book_id, rel) if rel else None
        return path, f"{slug}-capa-completa.png", "image/png"
    if kind == "roteiro":
        rel = str(book.get("story_file") or "roteiro.txt")
        return _storage.media_path(book_id, rel), f"{slug}-roteiro.txt", "text/plain; charset=utf-8"
    if kind == "zip":
        return _zip_package(book_id, book), f"{slug}-pacote.zip", "application/zip"
    return None, "", ""


# ---------------------------------------------------------------------------
# Handler HTTP
# ---------------------------------------------------------------------------

class AtelieHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "AtelieLocal/1.0"

    # -- respostas ---------------------------------------------------------
    def _send(self, status: int, body: bytes, content_type: str,
              extra: Optional[Dict[str, str]] = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_file(self, path: Path, content_type: str,
                   extra: Optional[Dict[str, str]] = None) -> None:
        """Envia um arquivo em blocos para não carregar PDFs/ZIPs inteiros na memória."""
        try:
            size = path.stat().st_size
        except Exception:
            self._text("Arquivo não encontrado.", 404)
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(size))
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(path, "rb") as handle:
            while True:
                chunk = handle.read(256 * 1024)
                if not chunk:
                    break
                self.wfile.write(chunk)

    def _html(self, text: str, status: int = 200) -> None:
        self._send(status, text.encode("utf-8"), "text/html; charset=utf-8")

    def _json(self, payload: Any, status: int = 200) -> None:
        self._send(status, _json_bytes(payload), "application/json; charset=utf-8")

    def _text(self, text: str, status: int = 200) -> None:
        self._send(status, text.encode("utf-8"), "text/plain; charset=utf-8")

    def _redirect(self, location: str) -> None:
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _error_page(self, status: int, message: str) -> None:
        self._html(
            f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(message)}</title>
<link rel="stylesheet" href="assets/css/app.css">
</head><body><main class="shell" style="padding:48px 0">
<div class="empty-state"><div class="empty-art" aria-hidden="true">!</div>
<h3>{html.escape(message)}</h3>
<p><a class="btn btn-accent" href="index.php">Voltar para meus livros</a></p>
</div></main></body></html>""",
            status,
        )

    # -- roteamento --------------------------------------------------------
    def do_GET(self) -> None:
        try:
            parsed = urlsplit(self.path)
            path = parsed.path or "/"
            params = {key: values[-1] for key, values in parse_qs(parsed.query).items()}
            self._route_get(path, params)
        except Exception as exc:
            self._handle_exception(exc)

    def do_POST(self) -> None:
        try:
            parsed = urlsplit(self.path)
            path = parsed.path or "/"
            length = _int(self.headers.get("Content-Length"), 0)
            raw = self.rfile.read(length) if length > 0 else b""
            form = parse_form(raw)
            self._route_post(path, form)
        except Exception as exc:
            self._handle_exception(exc)

    def do_HEAD(self) -> None:
        self.do_GET()

    def _handle_exception(self, exc: Exception) -> None:
        try:
            _storage.app_log(f"Erro no servidor local: {exc}\n{traceback.format_exc()}")
        except Exception:
            pass
        try:
            self._json({"ok": False, "error": f"Ocorreu um erro inesperado: {exc}"}, 500)
        except Exception:
            pass

    def _route_get(self, path: str, params: Dict[str, str]) -> None:
        if path in ("/", "/index.php"):
            self._html(_views.index_page())
            return
        if path == "/create.php":
            self._html(_views.create_page())
            return
        if path == "/book.php":
            page = _book_view.book_page(str(params.get("id") or ""))
            if page is None:
                self._html(_book_view.not_found_page(), 404)
            else:
                self._html(page)
            return
        if path == "/settings.php":
            self._html(_settings_view.settings_page())
            return
        if path == "/api.php":
            payload, status = _api_get(params)
            self._json(payload, status)
            return
        if path == "/media.php":
            self._serve_media(str(params.get("b") or ""), str(params.get("f") or ""))
            return
        if path == "/download.php":
            self._serve_download(str(params.get("b") or ""), str(params.get("type") or "pdf"))
            return
        if path.startswith("/assets/"):
            self._serve_static(path)
            return
        if path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
            return
        self._error_page(404, "Página não encontrada")

    def _route_post(self, path: str, form: Dict[str, Any]) -> None:
        token = str(self.headers.get("X-CSRF-Token") or form.get("csrf") or "")
        if not _storage.csrf_valid(token):
            if path == "/api.php":
                self._json({"ok": False, "error": "Sua sessão expirou. Recarregue a página."}, 403)
            else:
                _storage.flash("error", "Sua sessão expirou. Tente novamente.")
                self._redirect("index.php")
            return

        if path == "/create.php":
            book_id = _create_book(form)
            if not book_id:
                self._redirect("create.php")
            else:
                self._redirect(f"book.php?id={quote(book_id)}&novo=1")
            return

        if path == "/settings.php":
            errors = _settings_view.save_from_form(form)
            if errors:
                for message in errors:
                    _storage.flash("error", message)
            else:
                _storage.flash("success", "Ajustes salvos.")
            self._redirect("settings.php")
            return

        if path == "/api.php":
            payload, status = _api_post(form)
            self._json(payload, status)
            return

        self._error_page(405, "Método não permitido")

    # -- estáticos ---------------------------------------------------------
    def _serve_static(self, path: str) -> None:
        relative = path.lstrip("/").replace("\\", "/")
        if ".." in relative.split("/"):
            self._error_page(403, "Acesso negado")
            return
        base = _storage.WEB_DIR.resolve()
        candidate = (base / relative).resolve()
        if base not in candidate.parents or not candidate.is_file():
            self._error_page(404, "Arquivo não encontrado")
            return
        content_type = mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
        try:
            data = candidate.read_bytes()
        except Exception:
            self._error_page(404, "Arquivo não encontrado")
            return
        self._send(
            200,
            data,
            content_type,
            {
                "Cache-Control": "public, max-age=86400",
                "ETag": '"' + hashlib.md5(data).hexdigest() + '"',
            },
        )

    def _serve_media(self, book_id: str, file_name: str) -> None:
        path = _storage.media_path(book_id, file_name)
        if not path:
            self._text("Imagem não encontrada.", 404)
            return
        extension = path.suffix.lower().lstrip(".")
        types = {
            "png": "image/png",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "webp": "image/webp",
        }
        if extension not in types:
            self._text("Formato não permitido.", 403)
            return
        try:
            stat = path.stat()
        except Exception:
            self._text("Imagem não encontrada.", 404)
            return
        etag = '"' + hashlib.md5(f"{book_id}|{file_name}|{int(stat.st_mtime)}".encode("utf-8")).hexdigest() + '"'
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self._send_file(
            path,
            types[extension],
            {
                "Cache-Control": "public, max-age=3600",
                "ETag": etag,
                "Last-Modified": email.utils.formatdate(stat.st_mtime, usegmt=True),
            },
        )

    def _serve_download(self, book_id: str, kind: str) -> None:
        if not book_id:
            self._text("Livro não encontrado.", 404)
            return
        path, filename, content_type = _download_target(book_id, kind)
        if not path or not path.is_file():
            self._text("Arquivo ainda não disponível.", 404)
            return
        ascii_name = re.sub(r"[^A-Za-z0-9._-]+", "-", filename).strip("-") or "atelie-download"
        disposition = (
            f'attachment; filename="{ascii_name}"; '
            f"filename*=UTF-8''{quote(filename)}"
        )
        self._send_file(
            path,
            content_type,
            {
                "Content-Disposition": disposition,
                "Cache-Control": "private, max-age=0",
            },
        )

    def log_message(self, fmt: str, *args: Any) -> None:
        # Mantém o console do Android limpo; erros vão para app.log.
        return


# ---------------------------------------------------------------------------
# Inicialização
# ---------------------------------------------------------------------------

def start(data_dir: str) -> int:
    """Inicia o servidor local e devolve a porta escolhida."""
    global _SERVER, _PORT, _storage, _jobs, _views, _book_view, _settings_view, _story_helpers

    if _SERVER is not None and _PORT:
        return _PORT

    os.environ["ATELIE_DATA_DIR"] = str(data_dir)
    os.environ.setdefault("HOME", str(data_dir))
    runtime = Path(data_dir) / "runtime"
    os.environ["ATELIE_ENGINE_DIR"] = str(runtime / "engine")
    os.environ["ATELIE_WEB_DIR"] = str(runtime / "web")

    from atelie_app import storage as storage_module
    from atelie_app import jobs as jobs_module
    from atelie_app import views as views_module
    from atelie_app import book_view as book_view_module
    from atelie_app import settings_view as settings_view_module
    from atelie_app import story_helpers as story_helpers_module

    _storage = storage_module
    _jobs = jobs_module
    _views = views_module
    _book_view = book_view_module
    _settings_view = settings_view_module
    _story_helpers = story_helpers_module

    server = ThreadingHTTPServer(("127.0.0.1", 0), AtelieHandler)
    server.daemon_threads = True
    _SERVER = server
    _PORT = int(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, name="atelie-http", daemon=True)
    thread.start()
    return _PORT
