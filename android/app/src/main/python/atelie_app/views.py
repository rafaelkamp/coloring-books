"""Páginas HTML do Ateliê de Colorir para o app Android."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

from . import jobs, storage, story_helpers

e = storage.e


def _checked(value: bool) -> str:
    return " checked" if value else ""


def _selected(value: bool) -> str:
    return " selected" if value else ""


def _hidden(value: bool) -> str:
    return " hidden" if value else ""


def _disabled(value: bool) -> str:
    return " disabled" if value else ""


def layout(page_title: str, body_class: str, content: str, active: str) -> str:
    flashes = storage.take_flashes()
    flash_html = ""
    if flashes:
        items = []
        for item in flashes:
            kind = item.get("type") or "info"
            icon = "✓" if kind == "success" else ("!" if kind == "error" else "i")
            items.append(
                f'<div class="flash flash-{e(kind)}">'
                f'<span class="flash-icon" aria-hidden="true">{e(icon)}</span>'
                f'<span>{e(item.get("message") or "")}</span></div>'
            )
        flash_html = '<div class="shell flash-stack" role="status">' + "".join(items) + "</div>"

    def nav(page: str) -> str:
        return " is-active" if page == active else ""

    return f"""<!doctype html>
<html lang="pt-BR">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="description" content="Crie livros de colorir personalizados, com capa e PDF prontos para imprimir.">
    <meta name="csrf-token" content="{e(storage.csrf_token())}">
    <meta name="app-name" content="{e(storage.APP_NAME)}">
    <title>{e(page_title)} · {e(storage.APP_NAME)}</title>
    <link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%2326211c'/%3E%3Ccircle cx='16' cy='16' r='7' fill='none' stroke='%23e3b45c' stroke-width='2'/%3E%3Ccircle cx='16' cy='9' r='2' fill='%23e3b45c'/%3E%3Ccircle cx='16' cy='23' r='2' fill='%23e3b45c'/%3E%3Ccircle cx='9' cy='16' r='2' fill='%23e3b45c'/%3E%3Ccircle cx='23' cy='16' r='2' fill='%23e3b45c'/%3E%3C/svg%3E">
    <link rel="stylesheet" href="{e(storage.asset("assets/css/app.css"))}">
</head>
<body class="{e(body_class)}">
<a class="skip-link" href="#main">Pular para o conteúdo</a>

<header class="site-header">
    <div class="shell header-inner">
        <a class="brand" href="index.php" aria-label="{e(storage.APP_NAME)} — início">
            <span class="brand-mark" aria-hidden="true">
                <svg viewBox="0 0 32 32" width="32" height="32" fill="none">
                    <circle cx="16" cy="16" r="9.5" stroke="currentColor" stroke-width="1.7"/>
                    <circle cx="16" cy="16" r="3.2" stroke="currentColor" stroke-width="1.7"/>
                    <path d="M16 3.5v3M16 25.5v3M3.5 16h3M25.5 16h3M7.2 7.2l2.1 2.1M22.7 22.7l2.1 2.1M24.8 7.2l-2.1 2.1M9.3 22.7l-2.1 2.1" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>
                </svg>
            </span>
            <span class="brand-text">
                <strong>Ateliê de Colorir</strong>
                <small>livros feitos à mão, com carinho</small>
            </span>
        </a>

        <nav class="main-nav" aria-label="Navegação principal">
            <a class="nav-link{nav("index.php")}" href="index.php">Meus livros</a>
            <a class="nav-link{nav("create.php")}" href="create.php">Criar</a>
            <a class="nav-link{nav("settings.php")}" href="settings.php" aria-label="Ajustes">
                <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
                    <circle cx="12" cy="12" r="3.2"/>
                    <path d="M19.4 15a1.7 1.7 0 0 0 .34 1.87l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.7 1.7 0 0 0-1.87-.34 1.7 1.7 0 0 0-1 1.55V21a2 2 0 1 1-4 0v-.09a1.7 1.7 0 0 0-1.11-1.55 1.7 1.7 0 0 0-1.87.34l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.7 1.7 0 0 0 4.6 15a1.7 1.7 0 0 0-1.55-1H3a2 2 0 1 1 0-4h.09A1.7 1.7 0 0 0 4.6 8.9a1.7 1.7 0 0 0-.34-1.87l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.7 1.7 0 0 0 8.96 4.6a1.7 1.7 0 0 0 1-1.55V3a2 2 0 1 1 4 0v.09a1.7 1.7 0 0 0 1 1.55 1.7 1.7 0 0 0 1.87-.34l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.7 1.7 0 0 0-.34 1.87V9a1.7 1.7 0 0 0 1.55 1H21a2 2 0 1 1 0 4h-.09a1.7 1.7 0 0 0-1.55 1Z"/>
                </svg>
                <span class="nav-settings-label">Ajustes</span>
            </a>
            <a class="btn btn-primary btn-sm nav-cta" href="create.php">Criar livro</a>
        </nav>
    </div>
</header>

{flash_html}

<main id="main">
{content}
</main>

<footer class="site-footer">
    <div class="shell footer-inner">
        <div class="footer-brand">
            <span class="footer-mark" aria-hidden="true">✿</span>
            <div>
                <strong>{e(storage.APP_NAME)}</strong>
                <p>Um cantinho tranquilo para criar, colorir e presentear.</p>
            </div>
        </div>
        <div class="footer-links">
            <a href="index.php">Meus livros</a>
            <a href="create.php">Criar livro</a>
            <a href="settings.php">Ajustes</a>
        </div>
        <p class="footer-note">Seus arquivos ficam no seu aparelho. Nada é enviado para a nuvem.</p>
    </div>
</footer>

<div class="toast-region" id="toast-region" aria-live="polite"></div>

<script src="{e(storage.asset("assets/js/app.js"))}" defer></script>
</body>
</html>"""


# ---------------------------------------------------------------------------
# Página inicial
# ---------------------------------------------------------------------------

def index_page() -> str:
    books = storage.list_books()
    theme_count = len(storage.themes())
    total_books = len(books)
    total_pages = sum(storage.book_pages_done(book) for book in books)
    ready_books = sum(1 for book in books if book.get("status") == "ready")
    total_size = sum(storage.book_size(str(book.get("id") or "")) for book in books)

    stats = ""
    if total_books > 0:
        stats = f"""
    <section class="stats-row" aria-label="Resumo do ateliê">
        <div class="stat-card"><strong>{e(total_books)}</strong><span>livro{"s" if total_books > 1 else ""} no ateliê</span></div>
        <div class="stat-card"><strong>{e(total_pages)}</strong><span>desenho{"s" if total_pages != 1 else ""} criado{"s" if total_pages != 1 else ""}</span></div>
        <div class="stat-card"><strong>{e(ready_books)}</strong><span>pronto{"s" if ready_books != 1 else ""} para baixar</span></div>
        <div class="stat-card"><strong>{e(storage.format_bytes(total_size))}</strong><span>de arte no seu aparelho</span></div>
    </section>"""

    if not books:
        library = f"""
        <div class="empty-state">
            <div class="empty-art" aria-hidden="true">✿</div>
            <h3>Seu primeiro livro começa aqui</h3>
            <p>Escolha entre mandalas, animais, flores, oceanos e outros temas. Em poucos minutos você terá um livro completo para imprimir.</p>
            <a class="btn btn-accent btn-lg" href="create.php">Criar meu primeiro livro</a>
        </div>"""
    else:
        cards: List[str] = []
        for book in books:
            book_id = str(book.get("id") or "")
            status = str(book.get("status") or "draft")
            status_label, status_class = storage.status_meta(status)
            pages_done = storage.book_pages_done(book)
            page_count = int(book.get("page_count") or 0)
            percent = min(100, int(round(pages_done / page_count * 100))) if page_count else 0
            is_generating = status in ("generating", "queued")
            pdf_rel = str(book.get("pdf") or "")
            can_download = bool(pdf_rel) and (storage.book_path(book_id) / pdf_rel).is_file()
            progress = ""
            if is_generating:
                progress = f"""
                <div class="book-progress" data-book="{e(book_id)}">
                    <div class="book-progress-label">
                        <span>Criando os desenhos...</span>
                        <span class="book-progress-count">{e(pages_done)}/{e(page_count)}</span>
                    </div>
                    <div class="progress-track">
                        <div class="progress-fill{' is-indeterminate' if pages_done == 0 else ''}" style="width: {e(max(3, percent))}%"></div>
                    </div>
                </div>"""
            story_chip = '<span class="chip chip-accent">Com história</span>' if (book.get("book_type") or "coloring") == "story" else ""
            download_link = ""
            if can_download:
                download_link = (
                    f'<a class="btn-icon" href="download.php?b={quote(book_id)}&amp;type=pdf" '
                    f'title="Baixar PDF" aria-label="Baixar PDF de {e(book.get("title") or "")}">'
                    '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
                    '<path d="M12 3v12M7 10l5 5 5-5M5 21h14" stroke-linecap="round" stroke-linejoin="round"/></svg></a>'
                )
            delete_button = ""
            if not is_generating:
                delete_button = (
                    f'<button class="btn-icon js-delete-book" type="button" data-book="{e(book_id)}" '
                    f'data-title="{e(book.get("title") or "")}" title="Excluir livro" '
                    f'aria-label="Excluir {e(book.get("title") or "")}">'
                    '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true">'
                    '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5" stroke-linecap="round" stroke-linejoin="round"/></svg></button>'
                )
            cards.append(f"""
                <article class="book-card">
                    <a class="book-cover" href="{e(storage.book_url(book_id))}" aria-label="Abrir {e(book.get("title") or "")}">
                        <img src="{e(storage.book_cover_thumb(book))}" alt="Capa de {e(book.get("title") or "livro de colorir")}" loading="lazy">
                        <span class="chip book-cover-chip {e(status_class)}" style="border:0">{e(status_label)}</span>
                        <span class="book-cover-emoji" aria-hidden="true">{e(book.get("theme_emoji") or "🎨")}</span>
                    </a>
                    <div class="book-body">
                        <h3><a href="{e(storage.book_url(book_id))}" style="color:inherit;text-decoration:none">{e(book.get("title") or "Sem título")}</a></h3>
                        <div class="book-meta">
                            <span>{e(book.get("theme_name") or "")}</span>
                            <span>{e(page_count)} páginas</span>
                            <span>{e(book.get("size_label") or "")}</span>
                            {story_chip}
                        </div>
                        {progress}
                        <div class="book-card-foot">
                            <span class="book-meta">{e(storage.time_ago_pt(str(book.get("updated_at") or book.get("created_at") or "")))}</span>
                            <div class="book-card-actions">
                                <a class="btn btn-sm btn-soft" href="{e(storage.book_url(book_id))}">Abrir</a>
                                {download_link}
                                {delete_button}
                            </div>
                        </div>
                    </div>
                </article>""")
        library = '<div class="books-grid">' + "".join(cards) + "</div>"

    content = f"""
<div class="shell">
    <section class="hero">
        <div class="hero-copy">
            <span class="eyebrow">Seu ateliê criativo</span>
            <h1>Livros de colorir feitos <em>por você</em>, para você.</h1>
            <p class="hero-lead">
                Escolha um tema, personalize a capa e receba um livro completo em PDF,
                com desenhos em preto e branco, prontos para imprimir e colorir.
                Também dá para criar um <strong>livro com história</strong>, em que cada
                página tem o texto do conto e a ilustração que combina com ele.
                Sem complicação — e sem sair do seu aparelho.
            </p>
            <div class="hero-actions">
                <a class="btn btn-accent btn-lg" href="create.php">
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 5v14M5 12h14" stroke-linecap="round"/></svg>
                    Criar meu livro
                </a>
                <a class="btn btn-ghost btn-lg" href="#meus-livros">Ver meus livros</a>
            </div>
            <div class="hero-trust">
                <span><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M20 6 9 17l-5-5" stroke-linecap="round" stroke-linejoin="round"/></svg> PDF em 300 DPI</span>
                <span><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M20 6 9 17l-5-5" stroke-linecap="round" stroke-linejoin="round"/></svg> Capa inclusa</span>
                <span><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M20 6 9 17l-5-5" stroke-linecap="round" stroke-linejoin="round"/></svg> Arquivos só no seu aparelho</span>
            </div>
        </div>
        <div class="hero-visual" aria-hidden="true">
            <div class="hero-halo"></div>
            <div class="hero-stack">
                <div class="hero-card hero-card--back"><img src="{e(storage.theme_preview_url("flowers"))}" alt=""></div>
                <div class="hero-card hero-card--mid"><img src="{e(storage.theme_preview_url("animals"))}" alt=""></div>
                <div class="hero-card hero-card--front"><img src="{e(storage.theme_preview_url("mandalas"))}" alt=""></div>
            </div>
            <span class="hero-float">{e(theme_count)} temas para explorar</span>
            <div class="hero-badge">
                <span class="hero-badge-icon"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 3v12M7 10l5 5 5-5M5 21h14" stroke-linecap="round" stroke-linejoin="round"/></svg></span>
                <span><strong>PDF + PNG</strong><br>prontos para imprimir</span>
            </div>
        </div>
    </section>

    {stats}

    <section class="section" id="meus-livros">
        <div class="section-head">
            <div>
                <span class="eyebrow">Biblioteca</span>
                <h2>Meus livros</h2>
                <p>Cada livro guarda as páginas, a capa e o PDF prontos para baixar.</p>
            </div>
            {'<a class="section-link" href="create.php">Criar outro livro →</a>' if books else ''}
        </div>
        {library}
    </section>

    <section class="section">
        <div class="section-head">
            <div>
                <span class="eyebrow">Simples assim</span>
                <h2>Do tema ao livro impresso</h2>
                <p>Três passos, nenhum aplicativo extra. O trabalho pesado fica com o ateliê.</p>
            </div>
        </div>
        <div class="steps-grid">
            <article class="step-card"><span class="step-num">1</span><h3>Escolha o tema</h3><p>Mandalas, animais, flores, oceanos, festas e mais. Cada tema tem seu próprio clima e estilo de traço.</p></article>
            <article class="step-card"><span class="step-num">2</span><h3>Personalize</h3><p>Dê um nome ao livro, escolha o formato, a quantidade de páginas e o estilo das linhas. No modo história, cole o roteiro (ou peça para a IA escrever).</p></article>
            <article class="step-card"><span class="step-num">3</span><h3>Baixe e imprima</h3><p>Acompanhe a criação em tempo real e baixe o PDF, a capa e o pacote com todas as páginas em PNG.</p></article>
        </div>
        <div class="feature-strip">
            <div><strong>300 DPI</strong><span>Resolução de impressão profissional.</span></div>
            <div><strong>Uma página por folha</strong><span>Sem vazamento de cor para o próximo desenho.</span></div>
            <div><strong>Capa para KDP</strong><span>Frente, contracapa e lombada calculadas.</span></div>
            <div><strong>Seus arquivos, seu aparelho</strong><span>Nada sai do seu aparelho sem você pedir.</span></div>
        </div>
    </section>
</div>"""
    return layout("Meus livros", "", content, "index.php")


# ---------------------------------------------------------------------------
# Criar livro
# ---------------------------------------------------------------------------

def create_page() -> str:
    themes = storage.themes()
    page_sizes = storage.page_sizes()
    line_styles = storage.line_styles()
    providers = storage.providers()
    settings = storage.settings()
    old = storage.take_create_old()

    category_labels = {
        "all": "Todos",
        "patterns": "Padrões",
        "nature": "Natureza",
        "fantasy": "Fantasia",
        "words": "Palavras",
        "seasonal": "Sazonal",
        "culture": "Cultura",
        "fun": "Diversão",
    }

    default_book_type = str(old.get("book_type") or "coloring")
    if default_book_type not in ("coloring", "story"):
        default_book_type = "coloring"
    default_story_text = str(old.get("story_text") or "")
    default_story_pages = story_helpers.page_count(default_story_text)
    default_story_title = story_helpers.title(default_story_text)

    selected_theme = str(old.get("theme") or "mandalas")
    if selected_theme not in themes:
        selected_theme = "mandalas"
    if not themes:
        selected_theme = ""
    selected_theme_data = themes.get(selected_theme, {})

    default_provider = str(old.get("provider") or settings.get("provider") or "local")
    if default_provider not in providers:
        default_provider = "local"
    provider_info = providers.get(default_provider, {})
    if provider_info.get("needs_key") and not (settings.get("api_keys") or {}).get(default_provider):
        default_provider = "local"

    default_title = str(old.get("title") or "")
    if not default_title and default_book_type == "story" and default_story_title:
        default_title = default_story_title
    if not default_title:
        default_title = f"{selected_theme_data.get('name_pt') or 'Meu tema'} para Colorir"
    default_subtitle = str(old.get("subtitle") or "")
    if not default_subtitle and default_book_type == "story":
        default_subtitle = "Conto de fadas para colorir"
    if not default_subtitle:
        default_subtitle = "Livro de Colorir"
    default_author = str(old.get("author") or settings.get("author_name") or "")
    default_blurb = str(old.get("blurb") or "")
    try:
        default_pages = int(old.get("page_count") or settings.get("default_pages") or 30)
    except Exception:
        default_pages = 30
    default_pages = max(storage.MIN_PAGES, min(storage.MAX_PAGES, default_pages))
    default_size = str(old.get("page_size") or settings.get("default_page_size") or "8.5x11")
    if default_size not in page_sizes:
        default_size = "8.5x11"
    default_style = str(old.get("line_style") or settings.get("default_line_style") or "enhanced")
    if default_style not in line_styles:
        default_style = "enhanced"
    default_cover_mode = str(old.get("cover_mode") or settings.get("cover_mode") or "auto")
    if default_cover_mode not in ("auto", "local"):
        default_cover_mode = "auto"
    include_title = old.get("include_title_page", "1") == "1"
    include_belongs = old.get("include_belongs_page", "1") == "1"
    allow_fallback = old.get("allow_fallback", "1") == "1"

    filters = []
    for key, label in category_labels.items():
        count = sum(1 for item in themes.values() if key == "all" or item.get("category") == key)
        active_class = " is-active" if key == "all" else ""
        filters.append(
            f'<button class="filter-chip{active_class}" type="button" data-filter="{e(key)}">'
            f'{e(label)} <span style="opacity:.6">{e(count)}</span></button>'
        )

    theme_cards = []
    for key, theme in themes.items():
        is_selected = key == selected_theme
        theme_cards.append(f"""
            <label class="theme-card" data-category="{e(theme.get("category") or "")}">
                <input type="radio" name="theme" value="{e(key)}"{_checked(is_selected)}>
                <img src="{e(storage.theme_preview_url(key))}" alt="Prévia do tema {e(theme.get("name_pt") or key)}" loading="lazy">
                <span class="theme-check" aria-hidden="true">✓</span>
                <span class="theme-card-body">
                    <strong>{e(theme.get("name_pt") or key)}</strong>
                    <small>{e(theme.get("description_pt") or "")}</small>
                </span>
            </label>""")

    size_cards = []
    for size_key, size in page_sizes.items():
        popular = '<span class="choice-badge">Popular</span>' if size_key == "8.5x11" else ""
        size_cards.append(f"""
            <label class="choice-card" data-label="{e(size['label'])}">
                <input type="radio" name="page_size" value="{e(size_key)}"{_checked(size_key == default_size)}>
                <strong>{e(size['label'])} <span style="font-weight:500;color:var(--muted);font-size:.76rem">· {e(size['short'])}</span></strong>
                <small>{e(size['description'])}</small>
                <small style="margin-top:4px">{e(size['pixels'][0])} × {e(size['pixels'][1])} px</small>
                {popular}
            </label>""")

    style_cards = []
    for style_key, style in line_styles.items():
        style_cards.append(f"""
            <label class="choice-card" data-label="{e(style['label'])}">
                <input type="radio" name="line_style" value="{e(style_key)}"{_checked(style_key == default_style)}>
                <strong>{e(style['label'])}</strong>
                <small>{e(style['description'])}</small>
            </label>""")

    speed_seconds = {
        "local": 1, "pollinations": 46, "horde": 90,
        "pollinations_key": 8, "huggingface": 15, "replicate": 12,
    }
    provider_cards = []
    for provider_key, provider in providers.items():
        needs_key = bool(provider.get("needs_key"))
        has_key = bool((settings.get("api_keys") or {}).get(provider_key))
        locked = needs_key and not has_key
        is_selected = provider_key == default_provider
        badge_class = "chip-sage" if provider.get("badge") == "Recomendado" else ("chip-gold" if provider.get("free") else "chip-accent")
        if locked:
            note = '<a class="provider-config-link" href="settings.php">Configurar chave em Ajustes →</a>'
        elif needs_key:
            note = '<span class="provider-note" style="color:var(--sage)">Chave configurada ✓</span>'
        else:
            note = f'<span class="provider-note">{e(provider.get("note") or "")}</span>'
        provider_cards.append(f"""
            <label class="provider-card{' is-locked' if locked else ''}"
                   data-provider="{e(provider_key)}"
                   data-speed="{e(speed_seconds.get(provider_key, 10))}"
                   data-label="{e(provider.get('label') or provider_key)}"
                   data-locked="{'1' if locked else '0'}">
                <input type="radio" name="provider" value="{e(provider_key)}"{_checked(is_selected)}{_disabled(locked)}>
                <span class="provider-top">
                    <strong>{e(provider.get('label') or provider_key)}</strong>
                    <span class="chip {badge_class}">{e(provider.get('badge') or '')}</span>
                </span>
                <p>{e(provider.get('description') or '')}</p>
                <span class="provider-meta">
                    <span class="chip">{e(provider.get('speed') or '')}</span>
                    {'<span class="chip chip-sage">Sem custo</span>' if provider.get('free') else ''}
                </span>
                {note}
            </label>""")

    story_section_hidden = _hidden(default_book_type != "story")
    page_count_hidden = _hidden(default_book_type == "story")
    story_count_hidden = _hidden(default_book_type != "story")
    summary_type = "Livro com história" if default_book_type == "story" else "Desenhos para colorir"

    content = f"""
<div class="page-head shell">
    <span class="eyebrow">Novo livro</span>
    <h1>Vamos criar algo bonito?</h1>
    <p>Escolha o tema, ajuste os detalhes e deixe o ateliê desenhar. Você pode acompanhar cada página sendo criada.</p>
</div>

<form class="create-layout shell" method="post" action="create.php" id="create-form" novalidate>
    <input type="hidden" name="csrf" value="{e(storage.csrf_token())}">

    <div class="create-main">
        <section class="form-card" id="section-tipo">
            <div class="form-card-head">
                <span class="form-step">1</span>
                <div><h2>O que vamos criar?</h2><p>Desenhos soltos para relaxar ou um livro com história para ler e colorir.</p></div>
            </div>
            <div class="type-grid">
                <label class="type-card{' is-active' if default_book_type == 'coloring' else ''}" data-type="coloring">
                    <input type="radio" name="book_type" value="coloring"{_checked(default_book_type == "coloring")}>
                    <span class="type-icon" aria-hidden="true">✎</span>
                    <strong>Desenhos para colorir</strong>
                    <small>Páginas soltas com desenhos do tema escolhido. É o modo mais rápido.</small>
                </label>
                <label class="type-card{' is-active' if default_book_type == 'story' else ''}" data-type="story">
                    <input type="radio" name="book_type" value="story"{_checked(default_book_type == "story")}>
                    <span class="type-icon" aria-hidden="true">📖</span>
                    <strong>Livro com história</strong>
                    <small>Cada página tem o texto do conto e a ilustração que combina com ele.</small>
                    <span class="choice-badge">Novo</span>
                </label>
            </div>
        </section>

        <section class="form-card story-card" id="section-historia"{story_section_hidden}>
            <div class="form-card-head">
                <span class="form-step">2</span>
                <div><h2>A história do livro</h2><p>Cole o roteiro pronto ou escreva um pedido: o ateliê escreve o conto e ilustra cada página.</p></div>
            </div>
            <div class="field">
                <label for="story-text">Roteiro da história</label>
                <textarea class="textarea story-textarea" id="story-text" name="story_text" rows="12"
                          placeholder="Cole aqui o roteiro no formato:

Página 1
Texto da história:
...
Notas de ilustração:
...">{e(default_story_text)}</textarea>
                <div class="story-status" id="story-status" role="status">
                    <span class="story-dot" aria-hidden="true"></span>
                    <span id="story-status-text">Cole um roteiro ou escreva um pedido para a história.</span>
                </div>
                <div class="story-actions">
                    <button class="btn btn-soft btn-sm" type="button" id="btn-story-example">Usar o exemplo</button>
                    <button class="btn btn-accent btn-sm" type="button" id="btn-story-ai">Criar história com IA</button>
                    <button class="btn btn-ghost btn-sm" type="button" id="btn-story-clear">Limpar</button>
                </div>
                <p class="field-help">O roteiro segue o modelo: uma página por cena, com 10 a 20 palavras de texto e a nota da ilustração.</p>
            </div>
            <details class="story-template">
                <summary>Ver o modelo de roteiro (prompt)</summary>
                <p>Copie este modelo para pedir a história a qualquer assistente de IA e cole o resultado aqui em cima.</p>
                <pre class="story-template-text" id="story-template-text">{e(story_helpers.prompt_template())}</pre>
                <button class="btn btn-ghost btn-sm" type="button" id="btn-copy-template">Copiar modelo</button>
            </details>
            <template id="story-example">{e(story_helpers.example())}</template>
        </section>

        <section class="form-card" id="section-tema">
            <div class="form-card-head">
                <span class="form-step">3</span>
                <div><h2>Escolha um tema</h2><p>O tema define o clima dos desenhos e da capa.</p></div>
            </div>
            <div class="filter-row" role="group" aria-label="Filtrar temas">
                {''.join(filters)}
            </div>
            <div class="theme-grid" id="theme-grid">
                {''.join(theme_cards)}
            </div>
        </section>

        <section class="form-card">
            <div class="form-card-head">
                <span class="form-step">4</span>
                <div><h2>Dê personalidade ao livro</h2><p>Esses dados aparecem na capa, na página de título e no PDF.</p></div>
            </div>
            <div class="field">
                <label for="title">Nome do livro</label>
                <input class="input" type="text" id="title" name="title" maxlength="80" required
                       value="{e(default_title)}" placeholder="Ex.: Mandalas para acalmar a mente">
                <p class="field-help">Um nome curto e descritivo funciona melhor na capa.</p>
            </div>
            <div class="field">
                <label for="subtitle">Subtítulo <span class="optional">opcional</span></label>
                <input class="input" type="text" id="subtitle" name="subtitle" maxlength="90"
                       value="{e(default_subtitle)}" placeholder="Livro de Colorir">
            </div>
            <div class="field-row">
                <div class="field">
                    <label for="author">Autor(a) <span class="optional">opcional</span></label>
                    <input class="input" type="text" id="author" name="author" maxlength="60"
                           value="{e(default_author)}" placeholder="Seu nome">
                </div>
                <div class="field">
                    <label for="cover_mode">Arte da capa</label>
                    <select class="select" id="cover_mode" name="cover_mode">
                        <option value="auto"{_selected(default_cover_mode == "auto")}>Automática (usa o modo escolhido)</option>
                        <option value="local"{_selected(default_cover_mode == "local")}>Somente padrões locais</option>
                    </select>
                </div>
            </div>
            <div class="field">
                <label for="blurb">Descrição da contracapa <span class="optional">opcional</span></label>
                <textarea class="textarea" id="blurb" name="blurb" maxlength="600"
                          placeholder="Uma frase que convida a pessoa a colorir...">{e(default_blurb)}</textarea>
                <p class="field-help">Se ficar em branco, escrevemos uma descrição carinhosa para você.</p>
            </div>
        </section>

        <section class="form-card">
            <div class="form-card-head">
                <span class="form-step">5</span>
                <div><h2>Formato e acabamento</h2><p>Pense em como você quer imprimir ou publicar o livro.</p></div>
            </div>
            <div class="field">
                <span class="field-label">Tamanho da página</span>
                <div class="size-grid">{''.join(size_cards)}</div>
            </div>
            <div class="field" id="field-page-count"{page_count_hidden}>
                <span class="field-label">Quantidade de desenhos</span>
                <div class="range-field">
                    <input type="range" id="page_count" name="page_count" min="{e(storage.MIN_PAGES)}" max="{e(storage.MAX_PAGES)}" step="1" value="{e(default_pages)}">
                    <output class="range-value" for="page_count"><span id="page-count-value">{e(default_pages)}</span><br><span>páginas</span></output>
                </div>
                <div class="range-scale"><span>{e(storage.MIN_PAGES)}</span><span>{e(storage.MAX_PAGES)}</span></div>
                <p class="field-help">Cada desenho ocupa uma página inteira, com verso em branco para não vazar.</p>
            </div>
            <div class="field story-count" id="field-story-count"{story_count_hidden}>
                <span class="field-label">Quantidade de páginas da história</span>
                <p class="story-count-value" id="story-count-value">{e(max(0, default_story_pages))} páginas</p>
                <p class="field-help">A quantidade vem do roteiro. Se você ainda não tem a história, o ateliê escreve uma com 10 páginas.</p>
            </div>
            <div class="field">
                <span class="field-label">Estilo do traço</span>
                <div class="size-grid" style="grid-template-columns:repeat(3,minmax(0,1fr))">{''.join(style_cards)}</div>
                <p class="field-help">No modo local, o estilo muda a espessura dos traços. Nos modos de IA, ele ajusta a conversão para linha.</p>
            </div>
            <div class="field">
                <span class="field-label">Páginas extras</span>
                <label class="check-row"><input type="checkbox" name="include_title_page" value="1"{_checked(include_title)}><span>Página de título<small>Uma abertura elegante com o nome do livro e do autor.</small></span></label>
                <label class="check-row"><input type="checkbox" name="include_belongs_page" value="1"{_checked(include_belongs)}><span>Página “Este livro pertence a”<small>Um espaço para escrever o nome de quem vai colorir.</small></span></label>
            </div>
        </section>

        <section class="form-card">
            <div class="form-card-head">
                <span class="form-step">6</span>
                <div><h2>Como gerar os desenhos</h2><p>O modo local é instantâneo. Os modos de IA trazem outro estilo, mas podem ter fila.</p></div>
            </div>
            <div class="provider-grid">{''.join(provider_cards)}</div>
            <label class="check-row" style="margin-top:14px">
                <input type="checkbox" name="allow_fallback" value="1"{_checked(allow_fallback)}>
                <span>Usar o motor local se a IA falhar<small>Garante que o livro fique completo mesmo com instabilidade nos serviços gratuitos.</small></span>
            </label>
        </section>
    </div>

    <aside class="create-summary" aria-label="Resumo do livro">
        <div class="summary-cover">
            <img src="{e(storage.theme_preview_url(selected_theme))}" alt="" id="summary-cover-img">
            <div class="summary-cover-text"><small>Seu livro</small><strong id="summary-cover-title">{e(default_title)}</strong></div>
        </div>
        <div class="summary-body">
            <div class="summary-rows">
                <div class="summary-row"><span>Tipo</span><strong id="summary-type">{e(summary_type)}</strong></div>
                <div class="summary-row"><span>Tema</span><strong id="summary-theme">{e(selected_theme_data.get("name_pt") or "")}</strong></div>
                <div class="summary-row"><span>Páginas</span><strong id="summary-pages">{e(default_pages)} desenhos</strong></div>
                <div class="summary-row"><span>Formato</span><strong id="summary-size">{e(page_sizes[default_size]['label'])}</strong></div>
                <div class="summary-row"><span>Traço</span><strong id="summary-style">{e(line_styles[default_style]['label'])}</strong></div>
                <div class="summary-row"><span>Geração</span><strong id="summary-provider">{e(providers[default_provider]['label'])}</strong></div>
            </div>
            <div class="summary-time">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2" stroke-linecap="round"/></svg>
                <span id="summary-time">Preparando o ateliê...</span>
            </div>
            <div class="summary-warning" id="provider-warning">Esse modo precisa de uma chave. <a href="settings.php">Configurar agora</a>.</div>
            <button class="btn btn-accent btn-lg btn-block" type="submit" id="create-submit">Criar meu livro</button>
            <p class="summary-note">Você poderá acompanhar cada página e baixar o PDF ao final.</p>
        </div>
    </aside>
</form>"""
    return layout("Criar livro", "page-create", content, "create.php")
