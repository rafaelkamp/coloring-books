<?php
declare(strict_types=1);

require_once __DIR__ . DIRECTORY_SEPARATOR . 'lib' . DIRECTORY_SEPARATOR . 'bootstrap.php';

$bookId = input_string('id');
$book = Storage::book($bookId);

if (!$book) {
    http_response_code(404);
    $pageTitle = 'Livro não encontrado';
    require __DIR__ . DIRECTORY_SEPARATOR . 'partials' . DIRECTORY_SEPARATOR . 'header.php';
    ?>
    <section class="section">
        <div class="empty-state">
            <div class="empty-art" aria-hidden="true">?</div>
            <h3>Não encontramos este livro</h3>
            <p>Ele pode ter sido excluído ou o endereço está incompleto.</p>
            <a class="btn btn-accent" href="index.php">Voltar para meus livros</a>
        </div>
    </section>
    <?php
    require __DIR__ . DIRECTORY_SEPARATOR . 'partials' . DIRECTORY_SEPARATOR . 'footer.php';
    exit;
}

$id = (string) $book['id'];
$status = (string) ($book['status'] ?? 'draft');
$pageCount = (int) ($book['page_count'] ?? 0);
$pagesDone = book_pages_done($book);
$isStoryBook = (string) ($book['book_type'] ?? 'coloring') === 'story';
$storyData = $book['story'] ?? [];
$storyPages = $storyData['pages'] ?? [];
$storyMessage = (string) ($book['story_message'] ?? ($storyData['message'] ?? ''));

$pages = [];
foreach ($book['pages'] ?? [] as $page) {
    if (($page['status'] ?? '') !== 'done') {
        continue;
    }
    $file = (string) ($page['file'] ?? '');
    $thumb = (string) ($page['thumb'] ?? '');
    if ($file === '' || !Storage::mediaPath($id, $file)) {
        continue;
    }
    $pages[] = $page + [
        'url' => media_url($id, $file),
        'thumb_url' => $thumb !== '' && Storage::mediaPath($id, $thumb) ? media_url($id, $thumb) : media_url($id, $file),
    ];
}
usort($pages, static fn(array $a, array $b): int => (int) ($a['index'] ?? 0) <=> (int) ($b['index'] ?? 0));

$jobStatus = null;
$lastJob = (string) ($book['last_job'] ?? '');
if ($lastJob !== '') {
    $jobStatus = Storage::jobStatus($lastJob);
}
if (!$jobStatus) {
    $jobStatus = Storage::latestJobForBook($id);
}
$jobState = (string) ($jobStatus['state'] ?? '');
$jobId = (string) ($jobStatus['job_id'] ?? '');

$isGenerating = in_array($status, ['queued', 'generating'], true)
    || in_array($jobState, ['queued', 'running'], true);
$isStale = false;
if ($isGenerating && $jobId !== '' && !Process::isWorkerAlive($jobId)) {
    $updated = (int) (strtotime((string) ($jobStatus['updated_at'] ?? '')) ?: 0);
    $isStale = $updated < time() - 180;
}

$progress = $jobStatus ? (float) ($jobStatus['progress'] ?? 0) : 0.0;
if ($isGenerating && $progress <= 0 && $pageCount > 0) {
    $progress = min(100, $pagesDone / $pageCount * 100);
}
$progress = max(0, min(100, $progress));
$message = (string) ($jobStatus['message'] ?? ($isGenerating ? 'Preparando o ateliê...' : ''));

$displayStatus = $isGenerating ? 'generating' : $status;
[$statusLabel, $statusClass] = status_meta($displayStatus);
if ($isGenerating && ($jobState === 'queued' || (!$jobStatus && $status === 'queued'))) {
    $statusLabel = 'Na fila';
}

$pdfRel = (string) ($book['pdf'] ?? '');
$hasPdf = $pdfRel !== '' && Storage::mediaPath($id, $pdfRel) !== null;
$coverFront = (string) ($book['cover']['front'] ?? '');
$hasCover = $coverFront !== '' && Storage::mediaPath($id, $coverFront) !== null;
$wrapRel = (string) ($book['cover']['wrap'] ?? '');
$hasWrap = $wrapRel !== '' && Storage::mediaPath($id, $wrapRel) !== null;

$coverImg = $hasCover ? media_url($id, $coverFront) : theme_preview_url((string) ($book['theme'] ?? 'mandalas'));
$wrapImg = $hasWrap ? media_url($id, $wrapRel) : null;

$pageTitle = (string) ($book['title'] ?? 'Meu livro');
$bodyClass = 'page-book';

$logs = array_slice($jobStatus['logs'] ?? [], -25);

require __DIR__ . DIRECTORY_SEPARATOR . 'partials' . DIRECTORY_SEPARATOR . 'header.php';
?>

<div class="shell">

<div class="book-page-head">
    <a class="back-link" href="index.php">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M19 12H5M11 6l-6 6 6 6" stroke-linecap="round" stroke-linejoin="round"/></svg>
        Meus livros
    </a>
    <span class="status-chip <?= e($statusClass) ?>"><?= e($statusLabel) ?></span>
</div>

<section class="book-hero">
    <div class="book-cover-large">
        <img src="<?= e($coverImg) ?>" alt="Capa de <?= e((string) $book['title']) ?>">
    </div>
    <div class="book-info">
        <span class="eyebrow"><?= e((string) ($book['theme_emoji'] ?? '🎨')) ?> <?= e((string) ($book['theme_name'] ?? 'Livro de colorir')) ?></span>
        <h1><?= e((string) ($book['title'] ?? 'Sem título')) ?></h1>
        <p class="book-subtitle"><?= e((string) ($book['subtitle'] ?? '')) ?><?= !empty($book['author']) ? ' · por ' . e((string) $book['author']) : '' ?></p>

        <div class="book-facts">
            <span class="chip chip-gold"><?= e((string) $pagesDone) ?> de <?= e((string) $pageCount) ?> <?= $isStoryBook ? 'páginas' : 'desenhos' ?></span>
            <?php if ($isStoryBook): ?>
                <span class="chip chip-accent">Livro com história</span>
            <?php endif; ?>
            <span class="chip"><?= e((string) ($book['size_label'] ?? '')) ?></span>
            <span class="chip"><?= e((string) ($book['line_style_label'] ?? '')) ?></span>
            <span class="chip"><?= e((string) ($book['provider_label'] ?? '')) ?></span>
            <span class="chip">Criado em <?= e(format_date_pt((string) ($book['created_at'] ?? ''))) ?></span>
        </div>

        <div class="book-actions">
            <?php if ($hasPdf): ?>
                <a class="btn btn-accent" href="download.php?b=<?= e(rawurlencode($id)) ?>&amp;type=pdf">
                    <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 3v12M7 10l5 5 5-5M5 21h14" stroke-linecap="round" stroke-linejoin="round"/></svg>
                    Baixar PDF
                </a>
                <a class="btn btn-soft" href="download.php?b=<?= e(rawurlencode($id)) ?>&amp;type=zip">Pacote completo (ZIP)</a>
            <?php elseif ($isGenerating): ?>
                <span class="btn btn-soft is-disabled" aria-disabled="true">PDF em preparação...</span>
            <?php else: ?>
                <button class="btn btn-accent" type="button" id="btn-resume" data-book="<?= e($id) ?>">Gerar o livro</button>
            <?php endif; ?>

            <?php if ($hasCover): ?>
                <a class="btn btn-ghost" href="download.php?b=<?= e(rawurlencode($id)) ?>&amp;type=cover">Baixar capa</a>
            <?php endif; ?>
            <?php if (!$isGenerating): ?>
                <button class="btn btn-ghost" type="button" id="btn-regen-cover" data-book="<?= e($id) ?>">Nova capa</button>
            <?php endif; ?>
        </div>
    </div>
</section>

<?php if ($isGenerating): ?>
    <section class="panel progress-panel" id="book-progress"
             data-book="<?= e($id) ?>"
             data-job="<?= e($jobId) ?>"
             data-state="<?= e($jobState) ?>">
        <div class="progress-top">
            <div>
                <h2>Seu livro está ganhando vida</h2>
                <p class="progress-sub" id="progress-sub"><?= e((string) $pagesDone) ?> de <?= e((string) $pageCount) ?> desenhos prontos</p>
            </div>
            <span class="progress-percent" id="progress-percent"><?= e((string) (int) round($progress)) ?>%</span>
        </div>
        <div class="progress-track">
            <div class="progress-fill<?= $progress < 1 ? ' is-indeterminate' : '' ?>" id="progress-fill" style="width: <?= e((string) max(1, $progress)) ?>%"></div>
        </div>
        <p class="progress-message" id="progress-message"><?= e($message) ?></p>

        <?php if ($isStale): ?>
            <div class="flash flash-info" style="margin-top:14px">
                <span class="flash-icon" aria-hidden="true">i</span>
                <span>O processo parece ter sido interrompido (talvez o computador tenha reiniciado). Você pode continuar de onde parou.</span>
            </div>
        <?php endif; ?>

        <div class="progress-actions">
            <?php if ($isStale || !$jobId): ?>
                <button class="btn btn-accent btn-sm" type="button" id="btn-resume" data-book="<?= e($id) ?>">Continuar de onde parou</button>
            <?php else: ?>
                <button class="btn btn-ghost btn-sm" type="button" id="btn-cancel-job" data-job="<?= e($jobId) ?>">Cancelar geração</button>
            <?php endif; ?>
            <a class="btn btn-ghost btn-sm" href="<?= e(book_url($id)) ?>">Atualizar página</a>
        </div>

        <?php if ($logs): ?>
            <details class="log-box">
                <summary>Ver detalhes da criação</summary>
                <div class="log-lines" id="progress-logs"><?= e(implode("\n", $logs)) ?></div>
            </details>
        <?php endif; ?>
    </section>
<?php elseif ($status === 'error'): ?>
    <section class="panel" style="border-color:#e2b8b0;background:#fff9f7">
        <div class="panel-head">
            <div>
                <h2>A geração encontrou um obstáculo</h2>
                <p><?= e((string) ($book['error'] ?? $jobStatus['error'] ?? 'Não foi possível concluir o livro.')) ?></p>
            </div>
        </div>
        <p style="color:var(--muted);font-size:.86rem;margin-bottom:14px">
            As páginas já criadas continuam salvas. Você pode continuar de onde parou ou tentar novamente com outro modo de geração.
        </p>
        <div class="book-actions">
            <button class="btn btn-accent" type="button" id="btn-resume" data-book="<?= e($id) ?>">Tentar continuar</button>
            <a class="btn btn-ghost" href="create.php">Criar outro livro</a>
        </div>
    </section>
<?php elseif ($status === 'cancelled'): ?>
    <section class="panel">
        <div class="panel-head">
            <div>
                <h2>Geração cancelada</h2>
                <p>As <?= e((string) $pagesDone) ?> páginas prontas foram mantidas.</p>
            </div>
        </div>
        <div class="book-actions">
            <button class="btn btn-accent" type="button" id="btn-resume" data-book="<?= e($id) ?>">Continuar geração</button>
        </div>
    </section>
<?php endif; ?>

<?php if ($isStoryBook): ?>
<section class="section" style="padding-top:26px">
    <div class="panel story-panel">
        <div class="panel-head">
            <div>
                <h2>A história</h2>
                <p>
                    <?php if (!empty($storyData['summary'])): ?>
                        <?= e((string) $storyData['summary']) ?>
                    <?php else: ?>
                        O texto que acompanha cada ilustração do livro.
                    <?php endif; ?>
                </p>
            </div>
            <?php if ($storyPages): ?>
                <span class="chip chip-gold"><?= e((string) count($storyPages)) ?> páginas</span>
            <?php endif; ?>
        </div>

        <?php if (!$storyPages): ?>
            <div class="empty-state" style="border-style:solid">
                <div class="empty-art" aria-hidden="true">📖</div>
                <h3>A história ainda não foi escrita</h3>
                <p>Quando a geração começar, o texto de cada página aparece aqui.</p>
            </div>
        <?php else: ?>
            <ol class="story-read" id="story-read">
                <?php foreach ($storyPages as $storyPage): ?>
                    <li class="story-read-item">
                        <span class="story-read-index"><?= e(str_pad((string) ($storyPage['index'] ?? 0), 2, '0', STR_PAD_LEFT)) ?></span>
                        <div class="story-read-body">
                            <p class="story-read-text"><?= e((string) ($storyPage['text'] ?? '')) ?></p>
                            <?php if (!empty($storyPage['note'])): ?>
                                <p class="story-read-note"><span>Ilustração:</span> <?= e((string) $storyPage['note']) ?></p>
                            <?php endif; ?>
                        </div>
                    </li>
                <?php endforeach; ?>
            </ol>

            <?php if ($storyMessage !== ''): ?>
                <div class="story-message">
                    <span class="story-message-label">Mensagem educativa do conto</span>
                    <p><?= e($storyMessage) ?></p>
                </div>
            <?php endif; ?>
        <?php endif; ?>
    </div>
</section>
<?php endif; ?>

<section class="section" style="padding-top:26px">
    <div class="panel">
        <div class="panel-head">
            <div>
                <h2>Baixar e imprimir</h2>
                <p>Tudo em 300 DPI, pronto para impressão caseira ou publicação na Amazon KDP.</p>
            </div>
        </div>
        <div class="download-grid">
            <a class="download-card<?= $hasPdf ? '' : ' is-disabled' ?>" href="download.php?b=<?= e(rawurlencode($id)) ?>&amp;type=pdf" <?= $hasPdf ? '' : 'aria-disabled="true" tabindex="-1"' ?>>
                <span class="download-icon">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><path d="M7 3h7l5 5v13H7z" stroke-linejoin="round"/><path d="M14 3v5h5M10 13h6M10 17h6" stroke-linecap="round"/></svg>
                </span>
                <strong>Livro em PDF</strong>
                <small><?= $hasPdf ? format_bytes((int) @filesize(Storage::mediaPath($id, $pdfRel) ?? '')) : 'Ainda não disponível' ?></small>
            </a>

            <a class="download-card<?= $hasCover ? '' : ' is-disabled' ?>" href="download.php?b=<?= e(rawurlencode($id)) ?>&amp;type=cover" <?= $hasCover ? '' : 'aria-disabled="true" tabindex="-1"' ?>>
                <span class="download-icon">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><rect x="4" y="5" width="16" height="14" rx="2"/><path d="M4 15l4-4 4 4 3-3 5 5" stroke-linejoin="round"/></svg>
                </span>
                <strong>Capa frontal</strong>
                <small>PNG para divulgação</small>
            </a>

            <a class="download-card<?= $hasWrap ? '' : ' is-disabled' ?>" href="download.php?b=<?= e(rawurlencode($id)) ?>&amp;type=wrap" <?= $hasWrap ? '' : 'aria-disabled="true" tabindex="-1"' ?>>
                <span class="download-icon">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><path d="M3 6h8l2 2h8v11H3z" stroke-linejoin="round"/><path d="M12 2v6" stroke-linecap="round"/></svg>
                </span>
                <strong>Capa completa</strong>
                <small>Contracapa + lombada (KDP)</small>
            </a>

            <a class="download-card<?= $pages ? '' : ' is-disabled' ?>" href="download.php?b=<?= e(rawurlencode($id)) ?>&amp;type=zip" <?= $pages ? '' : 'aria-disabled="true" tabindex="-1"' ?>>
                <span class="download-icon">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><path d="M4 7h16v13H4z" stroke-linejoin="round"/><path d="M4 7l2-3h12l2 3M10 11h4" stroke-linecap="round"/></svg>
                </span>
                <strong>Pacote completo</strong>
                <small>Todas as páginas + PDF + capas</small>
            </a>

            <?php if ($isStoryBook): ?>
                <a class="download-card<?= $storyPages ? '' : ' is-disabled' ?>" href="download.php?b=<?= e(rawurlencode($id)) ?>&type=roteiro" <?= $storyPages ? '' : 'aria-disabled="true" tabindex="-1"' ?>>
                    <span class="download-icon">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><path d="M5 4h9l5 5v11H5z" stroke-linejoin="round"/><path d="M14 4v5h5M8 13h8M8 17h5" stroke-linecap="round"/></svg>
                    </span>
                    <strong>Roteiro do conto</strong>
                    <small>Texto e notas de ilustração</small>
                </a>
            <?php endif; ?>
        </div>

        <?php if ($hasWrap && $wrapImg): ?>
            <details class="log-box" style="border-top:0;padding-top:0;margin-top:16px">
                <summary>Ver capa completa para publicação</summary>
                <div style="margin-top:12px;background:#efe9dd;border-radius:10px;padding:10px">
                    <img src="<?= e($wrapImg) ?>" alt="Capa completa de <?= e((string) $book['title']) ?>" style="border-radius:4px;box-shadow:0 8px 24px rgba(0,0,0,.16)">
                </div>
            </details>
        <?php endif; ?>
    </div>
</section>

<section class="section" style="padding-top:6px">
    <div class="panel">
        <div class="panel-head">
            <div>
                <h2>Páginas do livro</h2>
                <p><span id="page-count-label"><?= e((string) count($pages)) ?></span> de <?= e((string) $pageCount) ?> desenhos visíveis. Clique para ampliar.</p>
            </div>
            <?php if (!$isGenerating && $hasPdf): ?>
                <button class="btn btn-ghost btn-sm" type="button" id="btn-rebuild-pdf" data-book="<?= e($id) ?>">Remontar PDF</button>
            <?php endif; ?>
        </div>

        <?php if (!$pages && !$isGenerating): ?>
            <div class="empty-state" style="border-style:solid">
                <div class="empty-art" aria-hidden="true">✎</div>
                <h3>Nenhum desenho ainda</h3>
                <p>Este livro ainda não tem páginas geradas. Você pode começar a criação agora.</p>
                <button class="btn btn-accent" type="button" id="btn-resume" data-book="<?= e($id) ?>">Gerar os desenhos</button>
            </div>
        <?php else: ?>
            <div class="pages-grid" id="pages-grid" data-book="<?= e($id) ?>">
                <?php foreach ($pages as $page): ?>
                    <article class="page-card"
                             data-index="<?= e((string) ($page['index'] ?? 0)) ?>"
                             data-file="<?= e($page['url']) ?>"
                             data-thumb="<?= e($page['thumb_url']) ?>"
                             data-provider="<?= e((string) ($page['provider_label'] ?? '')) ?>"
                             data-story-text="<?= e((string) ($page['story_text'] ?? '')) ?>">
                        <span class="page-index"><?= e(str_pad((string) ($page['index'] ?? 0), 2, '0', STR_PAD_LEFT)) ?></span>
                        <img src="<?= e($page['thumb_url']) ?>" alt="Página <?= e((string) ($page['index'] ?? 0)) ?>" loading="lazy">
                        <div class="page-hover">
                            <button class="btn btn-soft js-view-page" type="button" aria-label="Ampliar página <?= e((string) ($page['index'] ?? 0)) ?>">Ampliar</button>
                            <?php if (!$isGenerating): ?>
                                <button class="btn btn-soft js-regen-page" type="button" data-page="<?= e((string) ($page['index'] ?? 0)) ?>" aria-label="Regenerar página <?= e((string) ($page['index'] ?? 0)) ?>">Regenerar</button>
                            <?php endif; ?>
                        </div>
                        <?php if (($page['provider'] ?? '') === 'local' && !empty($page['fallback_reason'])): ?>
                            <span class="page-provider" title="Gerado pelo motor local porque a IA falhou">reserva</span>
                        <?php endif; ?>
                    </article>
                <?php endforeach; ?>

                <?php if ($isGenerating): ?>
                    <div class="page-placeholder" id="live-placeholder">
                        <span class="spinner" aria-hidden="true"></span>
                        <span>Desenhando...</span>
                    </div>
                <?php endif; ?>
            </div>
        <?php endif; ?>
    </div>
</section>

<div class="danger-zone">
    <div>
        <strong>Excluir este livro</strong>
        <p>Apaga o PDF, a capa e todas as páginas deste livro do seu computador. Não dá para desfazer.</p>
    </div>
    <button class="btn btn-danger btn-sm" type="button" id="btn-delete-book" data-book="<?= e($id) ?>" data-title="<?= e((string) $book['title']) ?>">Excluir livro</button>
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

<?php require __DIR__ . DIRECTORY_SEPARATOR . 'partials' . DIRECTORY_SEPARATOR . 'footer.php'; ?>
