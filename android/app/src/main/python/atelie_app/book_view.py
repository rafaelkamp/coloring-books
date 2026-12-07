"""Tela de acompanhamento e download de um livro no app Android."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import quote, urlencode

from . import jobs, storage
from .views import layout

e = storage.e


def _download_url(book_id: str, kind: str) -> str:
    return "download.php?" + urlencode({"b": book_id, "type": kind})


def _status_of(book: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    book_id = str(book.get("id") or "")
    last_job = str(book.get("last_job") or "")
    status = storage.job_status(last_job) if last_job else None
    if not status:
        status = storage.latest_job_for_book(book_id)
    return status


def not_found_page() -> str:
    content = """
<section class="section">
    <div class="empty-state">
        <div class="empty-art" aria-hidden="true">?</div>
        <h3>Não encontramos este livro</h3>
        <p>Ele pode ter sido excluído ou o endereço está incompleto.</p>
        <a class="btn btn-accent" href="index.php">Voltar para meus livros</a>
    </div>
</section>"""
    return layout("Livro não encontrado", "page-book", content, "index.php")


def book_page(book_id: str) -> Optional[str]:
    book = storage.book(book_id)
    if not book:
        return None

    book_id = str(book.get("id") or "")
    status = str(book.get("status") or "draft")
    page_count = int(book.get("page_count") or 0)
    pages_done = storage.book_pages_done(book)
    is_story_book = str(book.get("book_type") or "coloring") == "story"
    story_data = book.get("story") or {}
    story_pages = story_data.get("pages") or []
    story_message = str(book.get("story_message") or story_data.get("message") or "")

    pages: List[Dict[str, Any]] = []
    for page in book.get("pages") or []:
        if (page.get("status") or "") != "done":
            continue
        file_rel = str(page.get("file") or "")
        thumb_rel = str(page.get("thumb") or "")
        if not file_rel or not storage.media_path(book_id, file_rel):
            continue
        item = dict(page)
        item["url"] = storage.media_url(book_id, file_rel)
        item["thumb_url"] = (
            storage.media_url(book_id, thumb_rel)
            if thumb_rel and storage.media_path(book_id, thumb_rel)
            else storage.media_url(book_id, file_rel)
        )
        pages.append(item)
    pages.sort(key=lambda item: int(item.get("index") or 0))

    job_status = _status_of(book)
    job_state = str((job_status or {}).get("state") or "")
    job_id = str((job_status or {}).get("job_id") or "")

    is_generating = status in ("queued", "generating") or job_state in ("queued", "running")
    is_stale = False
    if is_generating and job_id and not jobs.is_worker_alive(job_id):
        parsed = storage._parse_iso((job_status or {}).get("updated_at"))
        if not parsed or parsed.timestamp() < time.time() - 180:
            is_stale = True

    progress = float((job_status or {}).get("progress") or 0)
    if is_generating and progress <= 0 and page_count > 0:
        progress = min(100, pages_done / page_count * 100)
    progress = max(0, min(100, progress))
    message = str(
        (job_status or {}).get("message")
        or ("Preparando o ateliê..." if is_generating else "")
    )

    display_status = "generating" if is_generating else status
    status_label, status_class = storage.status_meta(display_status)
    if is_generating and (job_state == "queued" or (not job_status and status == "queued")):
        status_label = "Na fila"

    pdf_rel = str(book.get("pdf") or "")
    pdf_path = storage.media_path(book_id, pdf_rel) if pdf_rel else None
    has_pdf = pdf_path is not None
    cover_front = str((book.get("cover") or {}).get("front") or "")
    cover_path = storage.media_path(book_id, cover_front) if cover_front else None
    has_cover = cover_path is not None
    wrap_rel = str((book.get("cover") or {}).get("wrap") or "")
    wrap_path = storage.media_path(book_id, wrap_rel) if wrap_rel else None
    has_wrap = wrap_path is not None

    cover_img = (
        storage.media_url(book_id, cover_front)
        if has_cover
        else storage.theme_preview_url(str(book.get("theme") or "mandalas"))
    )
    wrap_img = storage.media_url(book_id, wrap_rel) if has_wrap else None

    logs = list((job_status or {}).get("logs") or [])[-25:]

    # -- cabeçalho ---------------------------------------------------------
    if has_pdf:
        primary_actions = (
            f'<a class="btn btn-accent" href="{e(_download_url(book_id, "pdf"))}">'
            '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
            '<path d="M12 3v12M7 10l5 5 5-5M5 21h14" stroke-linecap="round" stroke-linejoin="round"/></svg>'
            "Baixar PDF</a>"
            f'<a class="btn btn-soft" href="{e(_download_url(book_id, "zip"))}">Pacote completo (ZIP)</a>'
        )
    elif is_generating:
        primary_actions = '<span class="btn btn-soft is-disabled" aria-disabled="true">PDF em preparação...</span>'
    else:
        primary_actions = (
            f'<button class="btn btn-accent" type="button" id="btn-resume" data-book="{e(book_id)}">'
            "Gerar o livro</button>"
        )

    extra_actions = ""
    if has_cover:
        extra_actions += (
            f'<a class="btn btn-ghost" href="{e(_download_url(book_id, "cover"))}">Baixar capa</a>'
        )
    if not is_generating:
        extra_actions += (
            f'<button class="btn btn-ghost" type="button" id="btn-regen-cover" '
            f'data-book="{e(book_id)}">Nova capa</button>'
        )

    # -- painel de progresso / erro ---------------------------------------
    if is_generating:
        stale_note = ""
        if is_stale:
            stale_note = (
                '<div class="flash flash-info" style="margin-top:14px">'
                '<span class="flash-icon" aria-hidden="true">i</span>'
                "<span>O processo parece ter sido interrompido. Você pode continuar de onde parou.</span>"
                "</div>"
            )
        if is_stale or not job_id:
            progress_action = (
                f'<button class="btn btn-accent btn-sm" type="button" id="btn-resume" '
                f'data-book="{e(book_id)}">Continuar de onde parou</button>'
            )
        else:
            progress_action = (
                f'<button class="btn btn-ghost btn-sm" type="button" id="btn-cancel-job" '
                f'data-job="{e(job_id)}">Cancelar geração</button>'
            )
        logs_html = ""
        if logs:
            logs_html = (
                '<details class="log-box"><summary>Ver detalhes da criação</summary>'
                f'<div class="log-lines" id="progress-logs">{e(chr(10).join(str(item) for item in logs))}</div>'
                "</details>"
            )
        progress_panel = f"""
    <section class="panel progress-panel" id="book-progress"
             data-book="{e(book_id)}"
             data-job="{e(job_id)}"
             data-state="{e(job_state)}">
        <div class="progress-top">
            <div>
                <h2>Seu livro está ganhando vida</h2>
                <p class="progress-sub" id="progress-sub">{e(pages_done)} de {e(page_count)} desenhos prontos</p>
            </div>
            <span class="progress-percent" id="progress-percent">{e(int(round(progress)))}%</span>
        </div>
        <div class="progress-track">
            <div class="progress-fill{' is-indeterminate' if progress < 1 else ''}" id="progress-fill" style="width: {e(max(1, int(progress)))}%"></div>
        </div>
        <p class="progress-message" id="progress-message">{e(message)}</p>
        {stale_note}
        <div class="progress-actions">
            {progress_action}
            <a class="btn btn-ghost btn-sm" href="{e(storage.book_url(book_id))}">Atualizar página</a>
        </div>
        {logs_html}
    </section>"""
    elif status == "error":
        error_message = str(book.get("error") or (job_status or {}).get("error") or "Não foi possível concluir o livro.")
        progress_panel = f"""
    <section class="panel" style="border-color:#e2b8b0;background:#fff9f7">
        <div class="panel-head">
            <div>
                <h2>A geração encontrou um obstáculo</h2>
                <p>{e(error_message)}</p>
            </div>
        </div>
        <p style="color:var(--muted);font-size:.86rem;margin-bottom:14px">
            As páginas já criadas continuam salvas. Você pode continuar de onde parou ou tentar novamente com outro modo de geração.
        </p>
        <div class="book-actions">
            <button class="btn btn-accent" type="button" id="btn-resume" data-book="{e(book_id)}">Tentar continuar</button>
            <a class="btn btn-ghost" href="create.php">Criar outro livro</a>
        </div>
    </section>"""
    elif status == "cancelled":
        progress_panel = f"""
    <section class="panel">
        <div class="panel-head">
            <div>
                <h2>Geração cancelada</h2>
                <p>As {e(pages_done)} páginas prontas foram mantidas.</p>
            </div>
        </div>
        <div class="book-actions">
            <button class="btn btn-accent" type="button" id="btn-resume" data-book="{e(book_id)}">Continuar geração</button>
        </div>
    </section>"""
    else:
        progress_panel = ""

    # -- história ----------------------------------------------------------
    story_section = ""
    if is_story_book:
        if story_pages:
            story_items = []
            for story_page in story_pages:
                index = int(story_page.get("index") or 0)
                text = str(story_page.get("text") or "")
                note = str(story_page.get("note") or "")
                note_html = ""
                if note:
                    note_html = f'<p class="story-read-note"><span>Ilustração:</span> {e(note)}</p>'
                story_items.append(
                    '<li class="story-read-item">'
                    f'<span class="story-read-index">{index:02d}</span>'
                    '<div class="story-read-body">'
                    f'<p class="story-read-text">{e(text)}</p>'
                    f"{note_html}"
                    "</div></li>"
                )
            story_body = '<ol class="story-read" id="story-read">' + "".join(story_items) + "</ol>"
            if story_message:
                story_body += (
                    '<div class="story-message">'
                    '<span class="story-message-label">Mensagem educativa do conto</span>'
                    f"<p>{e(story_message)}</p></div>"
                )
        else:
            story_body = (
                '<div class="empty-state" style="border-style:solid">'
                '<div class="empty-art" aria-hidden="true">📖</div>'
                "<h3>A história ainda não foi escrita</h3>"
                "<p>Quando a geração começar, o texto de cada página aparece aqui.</p>"
                "</div>"
            )
        summary = str(story_data.get("summary") or "O texto que acompanha cada ilustração do livro.")
        story_chip = (
            f'<span class="chip chip-gold">{e(len(story_pages))} páginas</span>'
            if story_pages
            else ""
        )
        story_section = f"""
<section class="section" style="padding-top:26px">
    <div class="panel story-panel">
        <div class="panel-head">
            <div>
                <h2>A história</h2>
                <p>{e(summary)}</p>
            </div>
            {story_chip}
        </div>
        {story_body}
    </div>
</section>"""

    # -- downloads ---------------------------------------------------------
    pdf_size = storage.format_bytes(pdf_path.stat().st_size) if has_pdf and pdf_path else "Ainda não disponível"
    roteiro_card = ""
    if is_story_book:
        roteiro_card = f"""
            <a class="download-card{'' if story_pages else ' is-disabled'}" href="{e(_download_url(book_id, "roteiro"))}" {'aria-disabled="true" tabindex="-1"' if not story_pages else ''}>
                <span class="download-icon">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><path d="M5 4h9l5 5v11H5z" stroke-linejoin="round"/><path d="M14 4v5h5M8 13h8M8 17h5" stroke-linecap="round"/></svg>
                </span>
                <strong>Roteiro do conto</strong>
                <small>Texto e notas de ilustração</small>
            </a>"""

    wrap_preview = ""
    if has_wrap and wrap_img:
        wrap_preview = f"""
            <details class="log-box" style="border-top:0;padding-top:0;margin-top:16px">
                <summary>Ver capa completa para publicação</summary>
                <div style="margin-top:12px;background:#efe9dd;border-radius:10px;padding:10px">
                    <img src="{e(wrap_img)}" alt="Capa completa de {e(str(book.get('title') or ''))}" style="border-radius:4px;box-shadow:0 8px 24px rgba(0,0,0,.16)">
                </div>
            </details>"""

    # -- páginas -----------------------------------------------------------
    if not pages and not is_generating:
        pages_body = f"""
            <div class="empty-state" style="border-style:solid">
                <div class="empty-art" aria-hidden="true">✎</div>
                <h3>Nenhum desenho ainda</h3>
                <p>Este livro ainda não tem páginas geradas. Você pode começar a criação agora.</p>
                <button class="btn btn-accent" type="button" id="btn-resume" data-book="{e(book_id)}">Gerar os desenhos</button>
            </div>"""
    else:
        page_cards = []
        for page in pages:
            index = int(page.get("index") or 0)
            fallback = ""
            if (page.get("provider") or "") == "local" and page.get("fallback_reason"):
                fallback = '<span class="page-provider" title="Gerado pelo motor local porque a IA falhou">reserva</span>'
            regen = ""
            if not is_generating:
                regen = (
                    f'<button class="btn btn-soft js-regen-page" type="button" data-page="{index}" '
                    f'aria-label="Regenerar página {index}">Regenerar</button>'
                )
            page_cards.append(f"""
                    <article class="page-card"
                             data-index="{index}"
                             data-file="{e(page['url'])}"
                             data-thumb="{e(page['thumb_url'])}"
                             data-provider="{e(str(page.get('provider_label') or ''))}"
                             data-story-text="{e(str(page.get('story_text') or ''))}">
                        <span class="page-index">{index:02d}</span>
                        <img src="{e(page['thumb_url'])}" alt="Página {index}" loading="lazy">
                        <div class="page-hover">
                            <button class="btn btn-soft js-view-page" type="button" aria-label="Ampliar página {index}">Ampliar</button>
                            {regen}
                        </div>
                        {fallback}
                    </article>""")
        placeholder = ""
        if is_generating:
            placeholder = (
                '<div class="page-placeholder" id="live-placeholder">'
                '<span class="spinner" aria-hidden="true"></span>'
                "<span>Desenhando...</span></div>"
            )
        pages_body = (
            f'<div class="pages-grid" id="pages-grid" data-book="{e(book_id)}">'
            + "".join(page_cards)
            + placeholder
            + "</div>"
        )

    rebuild_pdf = ""
    if not is_generating and has_pdf:
        rebuild_pdf = (
            f'<button class="btn btn-ghost btn-sm" type="button" id="btn-rebuild-pdf" '
            f'data-book="{e(book_id)}">Remontar PDF</button>'
        )

    title = str(book.get("title") or "Sem título")
    subtitle = str(book.get("subtitle") or "")
    author = str(book.get("author") or "")
    subtitle_html = e(subtitle) + (f" · por {e(author)}" if author else "")

    content = f"""
<div class="shell">

<div class="book-page-head">
    <a class="back-link" href="index.php">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M19 12H5M11 6l-6 6 6 6" stroke-linecap="round" stroke-linejoin="round"/></svg>
        Meus livros
    </a>
    <span class="status-chip {e(status_class)}">{e(status_label)}</span>
</div>

<section class="book-hero">
    <div class="book-cover-large">
        <img src="{e(cover_img)}" alt="Capa de {e(title)}">
    </div>
    <div class="book-info">
        <span class="eyebrow">{e(str(book.get('theme_emoji') or '🎨'))} {e(str(book.get('theme_name') or 'Livro de colorir'))}</span>
        <h1>{e(title)}</h1>
        <p class="book-subtitle">{subtitle_html}</p>

        <div class="book-facts">
            <span class="chip chip-gold">{e(pages_done)} de {e(page_count)} {'páginas' if is_story_book else 'desenhos'}</span>
            {'<span class="chip chip-accent">Livro com história</span>' if is_story_book else ''}
            <span class="chip">{e(str(book.get('size_label') or ''))}</span>
            <span class="chip">{e(str(book.get('line_style_label') or ''))}</span>
            <span class="chip">{e(str(book.get('provider_label') or ''))}</span>
            <span class="chip">Criado em {e(storage.format_date_pt(str(book.get('created_at') or '')))}</span>
        </div>

        <div class="book-actions">
            {primary_actions}
            {extra_actions}
        </div>
    </div>
</section>

{progress_panel}

{story_section}

<section class="section" style="padding-top:26px">
    <div class="panel">
        <div class="panel-head">
            <div>
                <h2>Baixar e imprimir</h2>
                <p>Tudo em 300 DPI, pronto para impressão caseira ou publicação na Amazon KDP.</p>
            </div>
        </div>
        <div class="download-grid">
            <a class="download-card{'' if has_pdf else ' is-disabled'}" href="{e(_download_url(book_id, "pdf"))}" {'aria-disabled="true" tabindex="-1"' if not has_pdf else ''}>
                <span class="download-icon">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><path d="M7 3h7l5 5v13H7z" stroke-linejoin="round"/><path d="M14 3v5h5M10 13h6M10 17h6" stroke-linecap="round"/></svg>
                </span>
                <strong>Livro em PDF</strong>
                <small>{e(pdf_size)}</small>
            </a>

            <a class="download-card{'' if has_cover else ' is-disabled'}" href="{e(_download_url(book_id, "cover"))}" {'aria-disabled="true" tabindex="-1"' if not has_cover else ''}>
                <span class="download-icon">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><rect x="4" y="5" width="16" height="14" rx="2"/><path d="M4 15l4-4 4 4 3-3 5 5" stroke-linejoin="round"/></svg>
                </span>
                <strong>Capa frontal</strong>
                <small>PNG para divulgação</small>
            </a>

            <a class="download-card{'' if has_wrap else ' is-disabled'}" href="{e(_download_url(book_id, "wrap"))}" {'aria-disabled="true" tabindex="-1"' if not has_wrap else ''}>
                <span class="download-icon">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><path d="M3 6h8l2 2h8v11H3z" stroke-linejoin="round"/><path d="M12 2v6" stroke-linecap="round"/></svg>
                </span>
                <strong>Capa completa</strong>
                <small>Contracapa + lombada (KDP)</small>
            </a>

            <a class="download-card{'' if pages else ' is-disabled'}" href="{e(_download_url(book_id, "zip"))}" {'aria-disabled="true" tabindex="-1"' if not pages else ''}>
                <span class="download-icon">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><path d="M4 7h16v13H4z" stroke-linejoin="round"/><path d="M4 7l2-3h12l2 3M10 11h4" stroke-linecap="round"/></svg>
                </span>
                <strong>Pacote completo</strong>
                <small>Todas as páginas + PDF + capas</small>
            </a>
            {roteiro_card}
        </div>
        {wrap_preview}
    </div>
</section>

<section class="section" style="padding-top:6px">
    <div class="panel">
        <div class="panel-head">
            <div>
                <h2>Páginas do livro</h2>
                <p><span id="page-count-label">{e(len(pages))}</span> de {e(page_count)} desenhos visíveis. Clique para ampliar.</p>
            </div>
            {rebuild_pdf}
        </div>
        {pages_body}
    </div>
</section>

<div class="danger-zone">
    <div>
        <strong>Excluir este livro</strong>
        <p>Apaga o PDF, a capa e todas as páginas deste livro do seu aparelho. Não dá para desfazer.</p>
    </div>
    <button class="btn btn-danger btn-sm" type="button" id="btn-delete-book" data-book="{e(book_id)}" data-title="{e(title)}">Excluir livro</button>
</div>

</div>

<div class="modal" id="page-modal" role="dialog" aria-modal="true" aria-label="Visualizar página" hidden>
    <div class="modal-dialog">
        <div class="modal-head">
            <h3 id="modal-title">Página</h3>
            <button class="modal-close" type="button" id="modal-close" aria-label="Fechar">×</button>
        </div>
        <div class="modal-body">
            <button class="modal-nav prev" type="button" id="modal-prev" aria-label="Página anterior">‹</button>
            <div class="modal-figure">
                <img id="modal-image" src="" alt="">
                <p class="modal-story-text" id="modal-story-text" hidden></p>
            </div>
            <button class="modal-nav next" type="button" id="modal-next" aria-label="Próxima página">›</button>
        </div>
    </div>
</div>
"""
    return layout(title, "page-book", content, "book.php")
