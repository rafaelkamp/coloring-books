"""Criação e acompanhamento dos trabalhos de geração no app Android."""

from __future__ import annotations

import random
import secrets
import sys
import threading
import time
import traceback
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from . import storage

if str(storage.ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(storage.ENGINE_DIR))

import story as story_engine  # noqa: E402
import worker  # noqa: E402

_THREADS: Dict[str, threading.Thread] = {}
_LOCK = threading.RLock()


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def book_job_config(book: Dict[str, Any]) -> Dict[str, Any]:
    """Monta a configuração do worker a partir dos dados do livro."""
    provider = str(book.get("provider") or "local")
    settings = storage.settings()
    api_key = str((settings.get("api_keys") or {}).get(provider) or "")
    return {
        "book_id": str(book.get("id") or ""),
        "title": str(book.get("title") or "Meu Livro de Colorir"),
        "subtitle": str(book.get("subtitle") or ""),
        "author": str(book.get("author") or ""),
        "blurb": str(book.get("blurb") or ""),
        "theme": str(book.get("theme") or "mandalas"),
        "book_type": str(book.get("book_type") or "coloring"),
        "story_mode": str(book.get("story_mode") or ""),
        "story_text": str(book.get("story_text") or ""),
        "page_count": int(book.get("page_count") or 30),
        "page_size": str(book.get("page_size") or "8.5x11"),
        "line_style": str(book.get("line_style") or "enhanced"),
        "provider": provider,
        "api_key": api_key,
        "seed": int(book.get("seed") or 0) or random.randint(100000, 999999999),
        "allow_fallback": True,
        "cover_mode": str(book.get("cover_mode") or "auto"),
        "include_title_page": bool(book.get("include_title_page", True)),
        "include_belongs_page": bool(book.get("include_belongs_page", True)),
    }


def create_job(book_id: str, mode: str, config: Dict[str, Any],
               page_index: Optional[int] = None) -> Dict[str, str]:
    job_id = "j" + secrets.token_hex(8)
    directory = storage.job_path(job_id)
    directory.mkdir(parents=True, exist_ok=True)
    job = {
        "job_id": job_id,
        "mode": mode,
        "book_id": book_id,
        "book_dir": str(storage.book_path(book_id)),
        "status_path": str(directory / "status.json"),
        "cancel_path": str(directory / "cancel.flag"),
        "config": config,
        "page_index": page_index,
        "created_at": _iso_now(),
    }
    if not storage.write_json(directory / "job.json", job):
        raise RuntimeError("Não foi possível gravar o pedido de geração.")
    status = {
        "job_id": job_id,
        "book_id": book_id,
        "mode": mode,
        "state": "queued",
        "progress": 0,
        "current": 0,
        "total": int(config.get("page_count") or 30),
        "message": "Preparando o ateliê...",
        "logs": [],
        "started_at": _iso_now(),
        "updated_at": _iso_now(),
        "finished_at": None,
        "pages": [],
        "error": None,
        "result": {},
    }
    storage.write_json(directory / "status.json", status)
    return {"id": job_id, "dir": str(directory)}


def start_job(job_id: str) -> bool:
    if not storage.valid_id(job_id):
        return False
    job_file = storage.job_path(job_id) / "job.json"
    if not job_file.is_file():
        return False

    def run() -> None:
        try:
            worker.run_job(job_file)
        except Exception as exc:
            storage.app_log(f"Worker {job_id} falhou: {exc}\n{traceback.format_exc()}")
            status = storage.job_status(job_id) or {}
            status.update({
                "state": "error",
                "message": str(exc) or "Ocorreu um erro na geração.",
                "error": str(exc) or "Ocorreu um erro na geração.",
                "updated_at": _iso_now(),
            })
            storage.write_json(storage.job_path(job_id) / "status.json", status)
        finally:
            with _LOCK:
                _THREADS.pop(job_id, None)

    with _LOCK:
        thread = threading.Thread(target=run, name=f"atelie-{job_id}", daemon=True)
        _THREADS[job_id] = thread
        thread.start()
    return True


def cancel_job(job_id: str) -> bool:
    if not storage.valid_id(job_id):
        return False
    directory = storage.job_path(job_id)
    if not directory.is_dir():
        return False
    try:
        (directory / "cancel.flag").write_text("1", encoding="utf-8")
    except Exception:
        return False
    status = storage.job_status(job_id)
    if status:
        status["message"] = "Cancelamento solicitado. Aguardando a página atual terminar..."
        status["updated_at"] = _iso_now()
        storage.write_json(directory / "status.json", status)
    return True


def is_worker_alive(job_id: str) -> bool:
    with _LOCK:
        thread = _THREADS.get(job_id)
        if thread is not None and thread.is_alive():
            return True
    status = storage.job_status(job_id)
    if status and status.get("state") in ("done", "error", "cancelled"):
        return False
    directory = storage.job_path(job_id)
    latest = 0.0
    for name in ("status.json", "worker.log"):
        try:
            path = directory / name
            if path.is_file():
                latest = max(latest, path.stat().st_mtime)
        except Exception:
            pass
    return latest > time.time() - 90


def active_job_for_book(book_id: str) -> Optional[Dict[str, Any]]:
    status = storage.latest_job_for_book(book_id)
    if not status:
        return None
    state = str(status.get("state") or "")
    if state not in ("queued", "running"):
        return None
    job_id = str(status.get("job_id") or "")
    if job_id and not is_worker_alive(job_id):
        parsed = storage._parse_iso(status.get("updated_at"))
        if not parsed or parsed.timestamp() < time.time() - 180:
            return None
    return status


def run_story(options: Dict[str, Any]) -> Dict[str, Any]:
    mode = str(options.get("mode") or "local").lower()
    request_text = str(options.get("prompt") or "")
    theme_key = str(options.get("theme") or "")
    theme_name = str(options.get("theme_name") or "")
    provider = str(options.get("provider") or "local")
    api_key = str(options.get("api_key") or "")
    pages = int(options.get("pages") or 10)

    if mode == "ai":
        import providers  # noqa: E402

        prompt = story_engine.build_story_prompt(request_text, theme_name, pages)
        raw = providers.generate_text(prompt, provider=provider, api_key=api_key)
        parsed = story_engine.parse_story(raw)
        if len(parsed.get("pages", [])) < 2:
            raise ValueError("A IA não devolveu um roteiro no formato esperado.")
        parsed["source"] = "ia"
    else:
        parsed = story_engine.local_story(request_text, theme_key, seed=int(time.time()))
        parsed["source"] = "local"

    return {
        "ok": True,
        "story": parsed,
        "text": story_engine.format_story(parsed),
    }
