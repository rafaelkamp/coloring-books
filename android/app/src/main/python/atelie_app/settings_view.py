"""Tela de ajustes do app Android."""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

from . import storage
from .views import layout

e = storage.e

KEY_PROVIDERS = {
    "pollinations_key": {
        "label": "Pollinations (com chave)",
        "placeholder": "sk_...",
        "help": "Crie uma chave em pollinations.ai. Gera arte limpa e mais rápida.",
        "url": "https://pollinations.ai",
    },
    "horde": {
        "label": "AI Horde (opcional)",
        "placeholder": "sua chave da Horde (opcional)",
        "help": "Sem chave, o Ateliê usa a fila anônima. Uma chave dá prioridade e mais resolução.",
        "url": "https://stablehorde.net",
    },
    "huggingface": {
        "label": "Hugging Face",
        "placeholder": "hf_...",
        "help": "Token com permissão para a Inference API de imagens.",
        "url": "https://huggingface.co/settings/tokens",
    },
    "replicate": {
        "label": "Replicate",
        "placeholder": "r8_...",
        "help": "Modelos profissionais, cobrados por uso. O token fica só no seu aparelho.",
        "url": "https://replicate.com/account/api-tokens",
    },
}


def _diagnostics() -> List[Dict[str, Any]]:
    writable = True
    for directory in (storage.DATA_DIR, storage.BOOKS_DIR, storage.JOBS_DIR, storage.TMP_DIR):
        try:
            directory.mkdir(parents=True, exist_ok=True)
            probe = directory / ".probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
        except Exception:
            writable = False
            break

    try:
        import PIL  # noqa: F401

        pillow_version = getattr(PIL, "__version__", "disponível")
        pillow_ok = True
    except Exception:
        pillow_version = "não encontrada"
        pillow_ok = False

    themes = len(storage.themes())
    worker_file = storage.ENGINE_DIR / "worker.py"
    fonts_dir = storage.ENGINE_DIR / "fonts"

    return [
        {
            "label": "Python",
            "ok": True,
            "value": sys.version.split()[0],
        },
        {
            "label": "Pillow (imagens)",
            "ok": pillow_ok,
            "value": pillow_version,
        },
        {
            "label": "Pastas de dados",
            "ok": writable,
            "value": "Graváveis" if writable else "Sem permissão de escrita",
        },
        {
            "label": "Pacote ZIP",
            "ok": True,
            "value": "Disponível",
        },
        {
            "label": "Motor de geração",
            "ok": worker_file.is_file(),
            "value": "Pronto para gerar" if worker_file.is_file() else "worker.py não encontrado",
        },
        {
            "label": "Catálogo de temas",
            "ok": themes > 0,
            "value": f"{themes} temas carregados",
        },
        {
            "label": "Fontes do ateliê",
            "ok": fonts_dir.is_dir() and any(fonts_dir.glob("*.ttf")),
            "value": "Empacotadas no aplicativo" if fonts_dir.is_dir() else "Não encontradas",
        },
        {
            "label": "Servidor",
            "ok": True,
            "value": "Servidor local do aplicativo",
        },
    ]


def save_from_form(form: Dict[str, Any]) -> List[str]:
    page_sizes = storage.page_sizes()
    line_styles = storage.line_styles()
    providers = storage.providers()

    provider = str(form.get("provider") or "local")
    page_size = str(form.get("default_page_size") or "8.5x11")
    line_style = str(form.get("default_line_style") or "enhanced")
    try:
        pages = int(form.get("default_pages") or 30)
    except Exception:
        pages = 30
    cover_mode = str(form.get("cover_mode") or "auto")

    errors: List[str] = []
    if provider not in providers:
        errors.append("Modo de geração padrão inválido.")
    if page_size not in page_sizes:
        errors.append("Formato de página padrão inválido.")
    if line_style not in line_styles:
        errors.append("Estilo de traço padrão inválido.")
    if pages < storage.MIN_PAGES or pages > storage.MAX_PAGES:
        errors.append(
            f"A quantidade padrão deve ficar entre {storage.MIN_PAGES} e {storage.MAX_PAGES} páginas."
        )
    if cover_mode not in ("auto", "local"):
        cover_mode = "auto"
    if errors:
        return errors

    keys = form.get("api_keys") or {}
    clear = form.get("clear_keys") or {}
    if not isinstance(keys, dict):
        keys = {}
    if not isinstance(clear, dict):
        clear = {}
    api_keys: Dict[str, str] = {}
    for name in ("pollinations_key", "horde", "huggingface", "replicate"):
        if clear.get(name):
            api_keys[name] = ""
            continue
        value = keys.get(name)
        if isinstance(value, str) and value.strip():
            api_keys[name] = value.strip()

    storage.save_settings(
        {
            "provider": provider,
            "default_page_size": page_size,
            "default_pages": pages,
            "default_line_style": line_style,
            "allow_fallback": bool(form.get("allow_fallback")),
            "cover_mode": cover_mode,
            "author_name": str(form.get("author_name") or "").strip(),
            "api_keys": api_keys,
        }
    )
    return []


def settings_page() -> str:
    settings = storage.settings()
    page_sizes = storage.page_sizes()
    line_styles = storage.line_styles()
    providers = storage.providers()
    diag = _diagnostics()

    size_options = "".join(
        f'<option value="{e(key)}"{" selected" if key == settings.get("default_page_size") else ""}>'
        f'{e(size["label"])} · {e(size["short"])}</option>'
        for key, size in page_sizes.items()
    )
    style_options = "".join(
        f'<option value="{e(key)}"{" selected" if key == settings.get("default_line_style") else ""}>'
        f'{e(style["label"])}</option>'
        for key, style in line_styles.items()
    )
    provider_options = "".join(
        f'<option value="{e(key)}"{" selected" if key == settings.get("provider") else ""}>'
        f'{e(provider["label"])}{" (precisa de chave)" if provider.get("needs_key") else ""}</option>'
        for key, provider in providers.items()
    )

    key_cards = []
    for key, info in KEY_PROVIDERS.items():
        value = str((settings.get("api_keys") or {}).get(key) or "")
        status = "configurada" if value else "não configurada"
        status_class = "" if value else " is-empty"
        clear_row = ""
        if value:
            clear_row = (
                f'<label class="key-clear"><input type="checkbox" name="clear_keys[{e(key)}]" value="1">'
                "Apagar esta chave ao salvar</label>"
            )
        key_cards.append(f"""
                <div class="key-card">
                    <div class="key-head">
                        <strong>{e(info['label'])}</strong>
                        <span class="key-status{status_class}">{e(status)}</span>
                    </div>
                    <p>{e(info['help'])} <a href="{e(info['url'])}" target="_blank" rel="noopener">Abrir site ↗</a></p>
                    <div class="key-input-row">
                        <input class="input" type="password" name="api_keys[{e(key)}]" autocomplete="off"
                               value="{e(value)}" placeholder="{e(info['placeholder'])}">
                    </div>
                    {clear_row}
                </div>""")

    diag_items = []
    for item in diag:
        ok = bool(item.get("ok"))
        diag_items.append(
            '<div class="diag-item">'
            f'<span>{e(item.get("label"))}</span>'
            f'<strong class="{"diag-ok" if ok else "diag-bad"}" title="{e(item.get("value"))}">'
            f'{"✓ " if ok else "! "}{e(item.get("value"))}</strong>'
            "</div>"
        )

    content = f"""
<div class="page-head shell">
    <span class="eyebrow">Preferências</span>
    <h1>Ajustes do ateliê</h1>
    <p>Defina como os novos livros vêm ao mundo. Suas chaves de API ficam salvas apenas neste aparelho.</p>
</div>

<form class="settings-layout shell" method="post" action="settings.php">
    <input type="hidden" name="csrf" value="{e(storage.csrf_token())}">

    <div class="settings-main">
        <section class="form-card">
            <div class="form-card-head">
                <span class="form-step">1</span>
                <div>
                    <h2>Preferências de criação</h2>
                    <p>Esses valores já vêm preenchidos ao criar um livro novo.</p>
                </div>
            </div>

            <div class="field-row">
                <div class="field">
                    <label for="author_name">Seu nome (autor)</label>
                    <input class="input" type="text" id="author_name" name="author_name" maxlength="60"
                           value="{e(str(settings.get('author_name') or ''))}" placeholder="Como você assina seus livros">
                </div>
                <div class="field">
                    <label for="default_pages">Páginas padrão</label>
                    <input class="input" type="number" id="default_pages" name="default_pages"
                           min="{e(storage.MIN_PAGES)}" max="{e(storage.MAX_PAGES)}"
                           value="{e(int(settings.get('default_pages') or 30))}">
                </div>
            </div>

            <div class="field-row">
                <div class="field">
                    <label for="default_page_size">Formato padrão</label>
                    <select class="select" id="default_page_size" name="default_page_size">{size_options}</select>
                </div>
                <div class="field">
                    <label for="default_line_style">Traço padrão</label>
                    <select class="select" id="default_line_style" name="default_line_style">{style_options}</select>
                </div>
            </div>

            <div class="field-row">
                <div class="field">
                    <label for="provider">Modo de geração padrão</label>
                    <select class="select" id="provider" name="provider">{provider_options}</select>
                </div>
                <div class="field">
                    <label for="cover_mode">Arte da capa padrão</label>
                    <select class="select" id="cover_mode" name="cover_mode">
                        <option value="auto"{" selected" if settings.get("cover_mode") == "auto" else ""}>Automática</option>
                        <option value="local"{" selected" if settings.get("cover_mode") == "local" else ""}>Somente padrões locais</option>
                    </select>
                </div>
            </div>

            <label class="check-row">
                <input type="checkbox" name="allow_fallback" value="1"{" checked" if settings.get("allow_fallback") else ""}>
                <span>Usar o motor local quando a IA falhar<small>O livro nunca fica pela metade por causa de uma fila ou limite de serviço.</small></span>
            </label>
        </section>

        <section class="form-card">
            <div class="form-card-head">
                <span class="form-step">2</span>
                <div>
                    <h2>Chaves de API</h2>
                    <p>Opcionais. O modo local funciona sem nenhuma chave e sem internet.</p>
                </div>
            </div>
            {''.join(key_cards)}
            <p class="field-help" style="margin-top:12px">
                As chaves ficam em um arquivo privado do aplicativo. Nada é enviado para outros servidores além do próprio serviço de imagens escolhido.
            </p>
        </section>

        <div class="book-actions">
            <button class="btn btn-accent btn-lg" type="submit">Salvar ajustes</button>
            <a class="btn btn-ghost btn-lg" href="index.php">Voltar</a>
        </div>
    </div>

    <aside class="side-card">
        <h3>Diagnóstico do ateliê</h3>
        <p>Confira se tudo está no lugar para gerar e baixar seus livros.</p>
        <div class="diag-list">
            {''.join(diag_items)}
        </div>
        <p style="margin-top:14px">
            O motor roda dentro do aplicativo, sem precisar de computador ou internet.
        </p>
    </aside>
</form>
"""
    return layout("Ajustes", "page-settings", content, "settings.php")
