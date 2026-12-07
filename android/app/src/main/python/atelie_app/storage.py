"""
Armazenamento e regras leves do Ateliê de Colorir no Android.

Espelha o comportamento de lib/Storage.php e lib/bootstrap.php, mas grava
tudo na pasta privada do aplicativo (definida por ATELIE_DATA_DIR).
"""

from __future__ import annotations

import html
import json
import math
import os
import re
import secrets
import shutil
import threading
import time
import unicodedata
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

APP_NAME = "Ateliê de Colorir"
APP_TAGLINE = "Transforme ideias em livros de colorir prontos para imprimir."
APP_VERSION = "1.0.0"

MIN_PAGES = 4
MAX_PAGES = 60

SAO_PAULO = timezone(timedelta(hours=-3))


def _data_root() -> Path:
    configured = os.environ.get("ATELIE_DATA_DIR", "").strip()
    if configured:
        return Path(configured)
    home = os.environ.get("HOME") or os.environ.get("USERPROFILE") or str(Path.home())
    return Path(home) / "atelie-data"


DATA_DIR = _data_root()
BOOKS_DIR = DATA_DIR / "books"
JOBS_DIR = DATA_DIR / "jobs"
TMP_DIR = DATA_DIR / "tmp"

for _dir in (DATA_DIR, BOOKS_DIR, JOBS_DIR, TMP_DIR):
    _dir.mkdir(parents=True, exist_ok=True)

PACKAGE_DIR = Path(__file__).resolve().parent
PYTHON_ROOT = PACKAGE_DIR.parent

_ENGINE_OVERRIDE = os.environ.get("ATELIE_ENGINE_DIR", "").strip()
_WEB_OVERRIDE = os.environ.get("ATELIE_WEB_DIR", "").strip()
ENGINE_DIR = Path(_ENGINE_OVERRIDE) if _ENGINE_OVERRIDE else PYTHON_ROOT / "engine"
WEB_DIR = Path(_WEB_OVERRIDE) if _WEB_OVERRIDE else PYTHON_ROOT / "web"

_LOCK = threading.RLock()
_SETTINGS_CACHE: Optional[Dict[str, Any]] = None
_THEMES_CACHE: Optional[Dict[str, Any]] = None
_CSRF = secrets.token_hex(24)
_FLASHES: List[Dict[str, str]] = []
_CREATE_OLD: Dict[str, str] = {}


# ---------------------------------------------------------------------------
# Utilidades de arquivo e texto
# ---------------------------------------------------------------------------

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_json(path: Path, default: Optional[Any] = None) -> Any:
    try:
        if not path.is_file():
            return default
        raw = ""
        for attempt in range(20):
            try:
                raw = path.read_text(encoding="utf-8")
                break
            except PermissionError:
                if attempt == 19:
                    return default
                time.sleep(0.03)
        if not raw.strip():
            return default
        data = json.loads(raw)
        return data
    except Exception:
        return default


def write_json(path: Path, data: Any) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        # No Windows, um leitor concorrente pode bloquear o replace por alguns
        # milissegundos. Tentamos novamente antes de desistir.
        last_error: Optional[Exception] = None
        for _ in range(40):
            try:
                os.replace(tmp, path)
                return True
            except PermissionError as exc:
                last_error = exc
                time.sleep(0.05)
        if last_error:
            raise last_error
        return False
    except Exception:
        return False


def app_log(message: str) -> None:
    try:
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(DATA_DIR / "app.log", "a", encoding="utf-8") as fh:
            fh.write(f"[{stamp}] {message}\n")
    except Exception:
        pass


def e(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def csrf_token() -> str:
    return _CSRF


def csrf_valid(token: Optional[str]) -> bool:
    return bool(token) and secrets.compare_digest(str(token), _CSRF)


def flash(kind: str, message: str) -> None:
    with _LOCK:
        _FLASHES.append({"type": kind, "message": message})


def take_flashes() -> List[Dict[str, str]]:
    with _LOCK:
        items = list(_FLASHES)
        _FLASHES.clear()
        return items


def set_create_old(values: Dict[str, str]) -> None:
    global _CREATE_OLD
    with _LOCK:
        _CREATE_OLD = dict(values)


def take_create_old() -> Dict[str, str]:
    global _CREATE_OLD
    with _LOCK:
        values = dict(_CREATE_OLD)
        _CREATE_OLD = {}
        return values


def slugify(text: str, fallback: str = "livro") -> str:
    text = (text or "").strip()
    if not text:
        return fallback
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:60] or fallback


def format_bytes(size: int) -> str:
    if size <= 0:
        return "0 KB"
    units = ["B", "KB", "MB", "GB"]
    power = min(len(units) - 1, int(math.floor(math.log(size, 1024))))
    value = size / (1024 ** power)
    if power == 0:
        return f"{int(value)} B"
    return f"{value:.1f}".replace(".", ",") + " " + units[power]


def _parse_iso(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except Exception:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def format_date_pt(value: Optional[str]) -> str:
    parsed = _parse_iso(value)
    if not parsed:
        return "—"
    local = parsed.astimezone(SAO_PAULO)
    months = ["jan", "fev", "mar", "abr", "mai", "jun",
              "jul", "ago", "set", "out", "nov", "dez"]
    return f"{local.day:02d} {months[local.month - 1]} {local.year}"


def time_ago_pt(value: Optional[str]) -> str:
    parsed = _parse_iso(value)
    if not parsed:
        return "agora"
    diff = int(datetime.now(timezone.utc).timestamp() - parsed.timestamp())
    if diff < 60:
        return "agora mesmo"
    if diff < 3600:
        return f"há {diff // 60} min"
    if diff < 86400:
        return f"há {diff // 3600} h"
    if diff < 604800:
        days = diff // 86400
        return f"há {days} dia" + ("s" if days > 1 else "")
    return format_date_pt(value)


def valid_id(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_-]{4,64}", value or ""))


def media_url(book_id: str, file: str) -> str:
    from urllib.parse import quote
    return f"media.php?b={quote(book_id)}&f={quote(file)}"


def book_url(book_id: str) -> str:
    from urllib.parse import quote
    return f"book.php?id={quote(book_id)}"


def asset(path: str) -> str:
    return f"{path}?v={APP_VERSION}"


# ---------------------------------------------------------------------------
# Configurações e catálogo
# ---------------------------------------------------------------------------

def settings() -> Dict[str, Any]:
    global _SETTINGS_CACHE
    with _LOCK:
        if _SETTINGS_CACHE is not None:
            return _SETTINGS_CACHE
        defaults: Dict[str, Any] = {
            "provider": "local",
            "api_keys": {
                "pollinations_key": "",
                "horde": "",
                "huggingface": "",
                "replicate": "",
            },
            "default_page_size": "8.5x11",
            "default_pages": 30,
            "default_line_style": "enhanced",
            "allow_fallback": True,
            "cover_mode": "auto",
            "author_name": "",
        }
        saved = read_json(DATA_DIR / "settings.json", {})
        if isinstance(saved, dict):
            for key, value in saved.items():
                if key == "api_keys" and isinstance(value, dict):
                    defaults["api_keys"].update(value)
                else:
                    defaults[key] = value
        _SETTINGS_CACHE = defaults
        return defaults


def save_settings(values: Dict[str, Any]) -> bool:
    global _SETTINGS_CACHE
    current = settings()
    allowed = [
        "provider", "default_page_size", "default_pages", "default_line_style",
        "allow_fallback", "cover_mode", "author_name",
    ]
    merged = dict(current)
    for key in allowed:
        if key in values:
            merged[key] = values[key]
    incoming_keys = values.get("api_keys") if isinstance(values.get("api_keys"), dict) else {}
    merged["api_keys"] = dict(current.get("api_keys") or {})
    for provider in list(merged["api_keys"].keys()):
        if provider in incoming_keys:
            merged["api_keys"][provider] = str(incoming_keys[provider] or "").strip()
    _SETTINGS_CACHE = merged
    return write_json(DATA_DIR / "settings.json", merged)


def themes() -> Dict[str, Any]:
    global _THEMES_CACHE
    with _LOCK:
        if _THEMES_CACHE is not None:
            return _THEMES_CACHE
        data = read_json(ENGINE_DIR / "themes.json", {})
        _THEMES_CACHE = data if isinstance(data, dict) else {}
        return _THEMES_CACHE


def page_sizes() -> Dict[str, Dict[str, Any]]:
    return {
        "8.5x11": {
            "label": '8,5 × 11"',
            "short": "Carta",
            "description": "O mais vendido na Amazon KDP",
            "pixels": [2550, 3300],
        },
        "8x10": {
            "label": '8 × 10"',
            "short": "Livro",
            "description": "Ótimo equilíbrio entre área e portabilidade",
            "pixels": [2400, 3000],
        },
        "6x9": {
            "label": '6 × 9"',
            "short": "Bolso",
            "description": "Compacto, fácil de imprimir em casa",
            "pixels": [1800, 2700],
        },
        "8.25x8.25": {
            "label": '8,25 × 8,25"',
            "short": "Quadrado",
            "description": "Formato quadrado para mandalas",
            "pixels": [2475, 2475],
        },
    }


def line_styles() -> Dict[str, Dict[str, str]]:
    return {
        "enhanced": {
            "label": "Equilibrado",
            "description": "Traços nítidos com bom espaço para colorir.",
        },
        "standard": {
            "label": "Traço forte",
            "description": "Contornos mais grossos, ideais para iniciantes.",
        },
        "detailed": {
            "label": "Traço delicado",
            "description": "Linhas mais finas, com mais leveza nos detalhes.",
        },
    }


def providers() -> Dict[str, Dict[str, Any]]:
    return {
        "local": {
            "label": "Padrões locais",
            "badge": "Recomendado",
            "needs_key": False,
            "free": True,
            "speed": "Instantâneo",
            "description": "Desenhos decorativos criados no seu aparelho, sem internet, sem marca d’água e sem espera.",
            "note": "Ideal para começar. Estilo ornamental e geométrico.",
        },
        "pollinations": {
            "label": "Pollinations grátis",
            "badge": "Grátis",
            "needs_key": False,
            "free": True,
            "speed": "~45 s por página",
            "description": "Arte generativa gratuita. Tem limite de uma imagem a cada 45 segundos e pode incluir marca d’água.",
            "note": "Bom para testar. A marca d’água pode aparecer na arte final.",
        },
        "horde": {
            "label": "AI Horde",
            "badge": "Grátis",
            "needs_key": False,
            "free": True,
            "speed": "1–3 min por página",
            "description": "Rede colaborativa gratuita. Entra na fila e gera arte limpa, mas em resolução menor.",
            "note": "Paciência é recompensada: a fila pode demorar alguns minutos.",
        },
        "pollinations_key": {
            "label": "Pollinations com chave",
            "badge": "Chave",
            "needs_key": True,
            "free": False,
            "speed": "Rápido",
            "description": "Arte limpa e rápida com uma chave da Pollinations. Requer conta no serviço.",
            "note": "Configure a chave em Ajustes.",
        },
        "huggingface": {
            "label": "Hugging Face",
            "badge": "Token",
            "needs_key": True,
            "free": False,
            "speed": "Variável",
            "description": "Modelos FLUX e SDXL via Inference API. Requer token com permissão de imagem.",
            "note": "Configure o token em Ajustes.",
        },
        "replicate": {
            "label": "Replicate",
            "badge": "Pago",
            "needs_key": True,
            "free": False,
            "speed": "Variável",
            "description": "Modelos profissionais com cobrança por uso. Requer token da Replicate.",
            "note": "Configure o token em Ajustes.",
        },
    }


def status_meta(status: str) -> Tuple[str, str]:
    return {
        "ready": ("Pronto", "status-ready"),
        "generating": ("Criando...", "status-generating"),
        "queued": ("Na fila", "status-queued"),
        "error": ("Precisa de atenção", "status-error"),
        "cancelled": ("Cancelado", "status-cancelled"),
    }.get(status, ("Rascunho", "status-cancelled"))


def theme_preview_url(key: str) -> str:
    clean = re.sub(r"[^a-z0-9_-]", "", (key or "").lower()) or "mandalas"
    relative = f"assets/img/themes/{clean}.png"
    if (WEB_DIR / relative).is_file():
        return relative
    return "assets/img/themes/mandalas.png"


def book_cover_thumb(book: Dict[str, Any]) -> str:
    book_id = str(book.get("id") or "")
    thumb = str((book.get("cover") or {}).get("thumb") or "")
    if book_id and thumb and media_path(book_id, thumb):
        return media_url(book_id, thumb)
    front = str((book.get("cover") or {}).get("front") or "")
    if book_id and front and media_path(book_id, front):
        return media_url(book_id, front)
    return theme_preview_url(str(book.get("theme") or "mandalas"))


def book_cover_full(book: Dict[str, Any]) -> Optional[str]:
    book_id = str(book.get("id") or "")
    front = str((book.get("cover") or {}).get("front") or "")
    if book_id and front and media_path(book_id, front):
        return media_url(book_id, front)
    return None


def book_pages_done(book: Dict[str, Any]) -> int:
    return sum(1 for page in (book.get("pages") or []) if page.get("status") == "done")


# ---------------------------------------------------------------------------
# Livros, jobs e mídia
# ---------------------------------------------------------------------------

def book_path(book_id: str) -> Path:
    return BOOKS_DIR / book_id


def job_path(job_id: str) -> Path:
    return JOBS_DIR / job_id


def list_books() -> List[Dict[str, Any]]:
    books: List[Dict[str, Any]] = []
    if not BOOKS_DIR.is_dir():
        return books
    for directory in BOOKS_DIR.iterdir():
        if not directory.is_dir():
            continue
        book = read_json(directory / "book.json", None)
        if isinstance(book, dict) and book.get("id"):
            books.append(book)
    books.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
    return books


def book(book_id: str) -> Optional[Dict[str, Any]]:
    if not valid_id(book_id):
        return None
    data = read_json(book_path(book_id) / "book.json", None)
    return data if isinstance(data, dict) and data else None


def save_book(book_id: str, data: Dict[str, Any]) -> bool:
    if not valid_id(book_id):
        return False
    data["updated_at"] = now_iso()
    return write_json(book_path(book_id) / "book.json", data)


def delete_directory(directory: Path) -> bool:
    try:
        resolved = directory.resolve()
        root = DATA_DIR.resolve()
        if root not in resolved.parents and resolved != root:
            return False
        if resolved.is_dir():
            shutil.rmtree(resolved)
            return True
    except Exception:
        pass
    return False


def delete_book(book_id: str) -> bool:
    if not valid_id(book_id):
        return False
    directory = book_path(book_id)
    if not directory.is_dir():
        return False
    for job_dir in JOBS_DIR.iterdir() if JOBS_DIR.is_dir() else []:
        if not job_dir.is_dir():
            continue
        job = read_json(job_dir / "job.json", {})
        if isinstance(job, dict) and job.get("book_id") == book_id:
            delete_directory(job_dir)
    try:
        (TMP_DIR / f"pacote-{book_id}.zip").unlink(missing_ok=True)
    except Exception:
        pass
    return delete_directory(directory)


def job_status(job_id: str) -> Optional[Dict[str, Any]]:
    if not valid_id(job_id):
        return None
    data = read_json(job_path(job_id) / "status.json", None)
    return data if isinstance(data, dict) and data else None


def job_config(job_id: str) -> Optional[Dict[str, Any]]:
    if not valid_id(job_id):
        return None
    data = read_json(job_path(job_id) / "job.json", None)
    return data if isinstance(data, dict) and data else None


def latest_job_for_book(book_id: str) -> Optional[Dict[str, Any]]:
    best: Optional[Dict[str, Any]] = None
    best_time = 0.0
    if not JOBS_DIR.is_dir():
        return None
    for directory in JOBS_DIR.iterdir():
        if not directory.is_dir():
            continue
        job = read_json(directory / "job.json", {})
        if not isinstance(job, dict) or job.get("book_id") != book_id:
            continue
        status_file = directory / "status.json"
        if not status_file.is_file():
            continue
        try:
            mtime = status_file.stat().st_mtime
        except Exception:
            mtime = 0
        if mtime > best_time:
            best_time = mtime
            data = read_json(status_file, None)
            if isinstance(data, dict):
                best = data
    return best


def media_path(book_id: str, file: str) -> Optional[Path]:
    if not valid_id(book_id):
        return None
    base = book_path(book_id).resolve()
    if not base.is_dir():
        return None
    relative = str(file or "").replace("\\", "/").lstrip("/")
    if ".." in relative.split("/"):
        return None
    candidate = (base / relative).resolve()
    if base not in candidate.parents or not candidate.is_file():
        return None
    return candidate


def book_size(book_id: str) -> int:
    directory = book_path(book_id)
    if not directory.is_dir():
        return 0
    total = 0
    for item in directory.rglob("*"):
        if item.is_file():
            try:
                total += item.stat().st_size
            except Exception:
                pass
    return total
