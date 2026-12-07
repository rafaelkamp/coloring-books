<?php
declare(strict_types=1);

require_once __DIR__ . DIRECTORY_SEPARATOR . 'lib' . DIRECTORY_SEPARATOR . 'bootstrap.php';

$pageTitle = 'Meus livros';
$books = Storage::listBooks();
$themeCount = count(theme_catalog());
$totalBooks = count($books);
$totalPages = 0;
$readyBooks = 0;
$totalSize = 0;
foreach ($books as $book) {
    $totalPages += book_pages_done($book);
    if (($book['status'] ?? '') === 'ready') {
        $readyBooks++;
    }
    $totalSize += Storage::bookSize((string) $book['id']);
}

require __DIR__ . DIRECTORY_SEPARATOR . 'partials' . DIRECTORY_SEPARATOR . 'header.php';
?>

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
            Sem complicação — e sem sair do seu computador.
        </p>
        <div class="hero-actions">
            <a class="btn btn-accent btn-lg" href="create.php">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                    <path d="M12 5v14M5 12h14" stroke-linecap="round"/>
                </svg>
                Criar meu livro
            </a>
            <a class="btn btn-ghost btn-lg" href="#meus-livros">Ver meus livros</a>
        </div>
        <div class="hero-trust">
            <span>
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M20 6 9 17l-5-5" stroke-linecap="round" stroke-linejoin="round"/></svg>
                PDF em 300 DPI
            </span>
            <span>
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M20 6 9 17l-5-5" stroke-linecap="round" stroke-linejoin="round"/></svg>
                Capa inclusa
            </span>
            <span>
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M20 6 9 17l-5-5" stroke-linecap="round" stroke-linejoin="round"/></svg>
                Arquivos só no seu PC
            </span>
        </div>
    </div>

    <div class="hero-visual" aria-hidden="true">
        <div class="hero-halo"></div>
        <div class="hero-stack">
            <div class="hero-card hero-card--back">
                <img src="<?= e(theme_preview_url('flowers')) ?>" alt="">
            </div>
            <div class="hero-card hero-card--mid">
                <img src="<?= e(theme_preview_url('animals')) ?>" alt="">
            </div>
            <div class="hero-card hero-card--front">
                <img src="<?= e(theme_preview_url('mandalas')) ?>" alt="">
            </div>
        </div>
        <span class="hero-float"><?= e((string) $themeCount) ?> temas para explorar</span>
        <div class="hero-badge">
            <span class="hero-badge-icon">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                    <path d="M12 3v12M7 10l5 5 5-5M5 21h14" stroke-linecap="round" stroke-linejoin="round"/>
                </svg>
            </span>
            <span><strong>PDF + PNG</strong><br>prontos para imprimir</span>
        </div>
    </div>
</section>

<?php if ($totalBooks > 0): ?>
    <section class="stats-row" aria-label="Resumo do ateliê">
        <div class="stat-card">
            <strong><?= e((string) $totalBooks) ?></strong>
            <span>livro<?= $totalBooks > 1 ? 's' : '' ?> no ateliê</span>
        </div>
        <div class="stat-card">
            <strong><?= e((string) $totalPages) ?></strong>
            <span>desenho<?= $totalPages !== 1 ? 's' : '' ?> criado<?= $totalPages !== 1 ? 's' : '' ?></span>
        </div>
        <div class="stat-card">
            <strong><?= e((string) $readyBooks) ?></strong>
            <span>pronto<?= $readyBooks !== 1 ? 's' : '' ?> para baixar</span>
        </div>
        <div class="stat-card">
            <strong><?= e(format_bytes($totalSize)) ?></strong>
            <span>de arte no seu computador</span>
        </div>
    </section>
<?php endif; ?>

<section class="section" id="meus-livros">
    <div class="section-head">
        <div>
            <span class="eyebrow">Biblioteca</span>
            <h2>Meus livros</h2>
            <p>Cada livro guarda as páginas, a capa e o PDF prontos para baixar.</p>
        </div>
        <?php if ($books): ?>
            <a class="section-link" href="create.php">Criar outro livro →</a>
        <?php endif; ?>
    </div>

    <?php if (!$books): ?>
        <div class="empty-state">
            <div class="empty-art" aria-hidden="true">✿</div>
            <h3>Seu primeiro livro começa aqui</h3>
            <p>
                Escolha entre mandalas, animais, flores, oceanos e outros temas.
                Em poucos minutos você terá um livro completo para imprimir.
            </p>
            <a class="btn btn-accent btn-lg" href="create.php">Criar meu primeiro livro</a>
        </div>
    <?php else: ?>
        <div class="books-grid">
            <?php foreach ($books as $book):
                $id = (string) ($book['id'] ?? '');
                $status = (string) ($book['status'] ?? 'draft');
                [$statusLabel, $statusClass] = status_meta($status);
                $pagesDone = book_pages_done($book);
                $pageCount = (int) ($book['page_count'] ?? 0);
                $percent = $pageCount > 0 ? min(100, (int) round($pagesDone / $pageCount * 100)) : 0;
                $isGenerating = in_array($status, ['generating', 'queued'], true);
                $canDownload = ($book['pdf'] ?? '') !== '' && is_file(Storage::bookPath($id) . DIRECTORY_SEPARATOR . (string) $book['pdf']);
            ?>
                <article class="book-card">
                    <a class="book-cover" href="<?= e(book_url($id)) ?>" aria-label="Abrir <?= e((string) ($book['title'] ?? '')) ?>">
                        <img src="<?= e(book_cover_thumb($book)) ?>" alt="Capa de <?= e((string) ($book['title'] ?? 'livro de colorir')) ?>" loading="lazy">
                        <span class="chip book-cover-chip <?= e($statusClass) ?>" style="border:0"><?= e($statusLabel) ?></span>
                        <span class="book-cover-emoji" aria-hidden="true"><?= e((string) ($book['theme_emoji'] ?? '🎨')) ?></span>
                    </a>
                    <div class="book-body">
                        <h3><a href="<?= e(book_url($id)) ?>" style="color:inherit;text-decoration:none"><?= e((string) ($book['title'] ?? 'Sem título')) ?></a></h3>
                        <div class="book-meta">
                            <span><?= e((string) ($book['theme_name'] ?? '')) ?></span>
                            <span><?= e((string) $pageCount) ?> páginas</span>
                            <span><?= e((string) ($book['size_label'] ?? '')) ?></span>
                            <?php if ((string) ($book['book_type'] ?? 'coloring') === 'story'): ?>
                                <span class="chip chip-accent">Com história</span>
                            <?php endif; ?>
                        </div>

                        <?php if ($isGenerating): ?>
                            <div class="book-progress" data-book="<?= e($id) ?>">
                                <div class="book-progress-label">
                                    <span>Criando os desenhos...</span>
                                    <span class="book-progress-count"><?= e((string) $pagesDone) ?>/<?= e((string) $pageCount) ?></span>
                                </div>
                                <div class="progress-track">
                                    <div class="progress-fill<?= $pagesDone === 0 ? ' is-indeterminate' : '' ?>" style="width: <?= e((string) max(3, $percent)) ?>%"></div>
                                </div>
                            </div>
                        <?php endif; ?>

                        <div class="book-card-foot">
                            <span class="book-meta"><?= e(time_ago_pt((string) ($book['updated_at'] ?? $book['created_at'] ?? ''))) ?></span>
                            <div class="book-card-actions">
                                <a class="btn btn-sm btn-soft" href="<?= e(book_url($id)) ?>">Abrir</a>
                                <?php if ($canDownload): ?>
                                    <a class="btn-icon" href="download.php?b=<?= e(rawurlencode($id)) ?>&type=pdf" title="Baixar PDF" aria-label="Baixar PDF de <?= e((string) ($book['title'] ?? '')) ?>">
                                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 3v12M7 10l5 5 5-5M5 21h14" stroke-linecap="round" stroke-linejoin="round"/></svg>
                                    </a>
                                <?php endif; ?>
                                <?php if (!$isGenerating): ?>
                                    <button class="btn-icon js-delete-book" type="button" data-book="<?= e($id) ?>" data-title="<?= e((string) ($book['title'] ?? '')) ?>" title="Excluir livro" aria-label="Excluir <?= e((string) ($book['title'] ?? '')) ?>">
                                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5" stroke-linecap="round" stroke-linejoin="round"/></svg>
                                    </button>
                                <?php endif; ?>
                            </div>
                        </div>
                    </div>
                </article>
            <?php endforeach; ?>
        </div>
    <?php endif; ?>
</section>

<section class="section">
    <div class="section-head">
        <div>
            <span class="eyebrow">Simples assim</span>
            <h2>Do tema ao livro impresso</h2>
            <p>Três passos, nenhum aplicativo para instalar. O trabalho pesado fica com o ateliê.</p>
        </div>
    </div>
    <div class="steps-grid">
        <article class="step-card">
            <span class="step-num">1</span>
            <h3>Escolha o tema</h3>
            <p>Mandalas, animais, flores, oceanos, festas e mais. Cada tema tem seu próprio clima e estilo de traço.</p>
        </article>
        <article class="step-card">
            <span class="step-num">2</span>
            <h3>Personalize</h3>
            <p>Dê um nome ao livro, escolha o formato, a quantidade de páginas e o estilo das linhas. No modo história, cole o roteiro (ou peça para a IA escrever).</p>
        </article>
        <article class="step-card">
            <span class="step-num">3</span>
            <h3>Baixe e imprima</h3>
            <p>Acompanhe a criação em tempo real e baixe o PDF, a capa e o pacote com todas as páginas em PNG.</p>
        </article>
    </div>

    <div class="feature-strip">
        <div>
            <strong>300 DPI</strong>
            <span>Resolução de impressão profissional.</span>
        </div>
        <div>
            <strong>Uma página por folha</strong>
            <span>Sem vazamento de cor para o próximo desenho.</span>
        </div>
        <div>
            <strong>Capa para KDP</strong>
            <span>Frente, contracapa e lombada calculadas.</span>
        </div>
        <div>
            <strong>Seus arquivos, seu PC</strong>
            <span>Nada sai do seu computador sem você pedir.</span>
        </div>
    </div>
</section>

</div>

<?php require __DIR__ . DIRECTORY_SEPARATOR . 'partials' . DIRECTORY_SEPARATOR . 'footer.php'; ?>
