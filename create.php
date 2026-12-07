<?php
declare(strict_types=1);

require_once __DIR__ . DIRECTORY_SEPARATOR . 'lib' . DIRECTORY_SEPARATOR . 'bootstrap.php';

$themes = Storage::themes();
$pageSizes = Storage::pageSizes();
$lineStyles = Storage::lineStyles();
$providers = Storage::providers();
$settings = settings();

$categoryLabels = [
    'all' => 'Todos',
    'patterns' => 'Padrões',
    'nature' => 'Natureza',
    'fantasy' => 'Fantasia',
    'words' => 'Palavras',
    'seasonal' => 'Sazonal',
    'culture' => 'Cultura',
    'fun' => 'Diversão',
];

if (is_post()) {
    if (!csrf_valid(is_string($_POST['csrf'] ?? null) ? $_POST['csrf'] : '')) {
        flash('error', 'Sua sessão expirou. Tente novamente.');
        redirect('create.php');
    }

    $old = [
        'theme' => input_string('theme', 'mandalas'),
        'title' => input_string('title'),
        'subtitle' => input_string('subtitle'),
        'author' => input_string('author'),
        'blurb' => input_string('blurb'),
        'page_count' => input_string('page_count', '30'),
        'page_size' => input_string('page_size', '8.5x11'),
        'line_style' => input_string('line_style', 'enhanced'),
        'provider' => input_string('provider', 'local'),
        'cover_mode' => input_string('cover_mode', 'auto'),
        'book_type' => input_string('book_type', 'coloring'),
        'story_text' => input_string('story_text', ''),
        'include_title_page' => input_bool('include_title_page') ? '1' : '0',
        'include_belongs_page' => input_bool('include_belongs_page') ? '1' : '0',
        'allow_fallback' => input_bool('allow_fallback') ? '1' : '0',
    ];

    $errors = [];
    $themeKey = $old['theme'];
    $theme = $themes[$themeKey] ?? null;
    if (!$theme) {
        $errors[] = 'Escolha um dos temas disponíveis.';
    }

    $bookType = in_array($old['book_type'], ['coloring', 'story'], true) ? $old['book_type'] : 'coloring';
    $storyText = mb_substr($old['story_text'], 0, 20000);
    $storyMode = 'none';
    $storyPages = 0;
    if ($bookType === 'story') {
        $storyPages = Story::pageCount($storyText);
        if (Story::hasPages($storyText)) {
            $storyMode = 'roteiro';
            if ($storyPages > MAX_PAGES) {
                $errors[] = 'A história tem mais de ' . MAX_PAGES . ' páginas. Divida em partes menores.';
            }
        } elseif (trim($storyText) !== '') {
            // Ainda não é um roteiro: o ateliê escreve a história a partir do pedido.
            $storyMode = 'prompt';
            $storyPages = 10;
        } else {
            $errors[] = 'Escreva a história (ou peça para a IA criar) antes de continuar.';
        }
    }

    $title = $old['title'];
    if ($title === '' && $bookType === 'story') {
        $title = Story::title($storyText);
    }
    if ($title === '' && $theme) {
        $title = (string) $theme['name_pt'] . ' para Colorir';
    }
    if (mb_strlen($title) < 2) {
        $errors[] = 'Dê um nome ao seu livro (pelo menos 2 letras).';
    }
    if (mb_strlen($title) > 80) {
        $errors[] = 'O nome do livro pode ter no máximo 80 caracteres.';
    }
    if (mb_strlen($old['subtitle']) > 90) {
        $errors[] = 'O subtítulo pode ter no máximo 90 caracteres.';
    }
    if (mb_strlen($old['author']) > 60) {
        $errors[] = 'O nome do autor pode ter no máximo 60 caracteres.';
    }
    if (mb_strlen($old['blurb']) > 600) {
        $errors[] = 'A descrição pode ter no máximo 600 caracteres.';
    }

    $pageCount = (int) $old['page_count'];
    if ($bookType === 'story') {
        $pageCount = max(2, min(MAX_PAGES, $storyPages));
    } elseif ($pageCount < MIN_PAGES || $pageCount > MAX_PAGES) {
        $errors[] = 'Escolha entre ' . MIN_PAGES . ' e ' . MAX_PAGES . ' páginas.';
    }
    if (!isset($pageSizes[$old['page_size']])) {
        $errors[] = 'Escolha um formato de página válido.';
    }
    if (!isset($lineStyles[$old['line_style']])) {
        $errors[] = 'Escolha um estilo de traço válido.';
    }
    if (!isset($providers[$old['provider']])) {
        $errors[] = 'Escolha um modo de geração válido.';
    }
    if (!in_array($old['cover_mode'], ['auto', 'local'], true)) {
        $old['cover_mode'] = 'auto';
    }

    $providerKey = $old['provider'];
    $providerInfo = $providers[$providerKey] ?? null;
    $apiKey = (string) ($settings['api_keys'][$providerKey] ?? '');
    if ($providerInfo && $providerInfo['needs_key'] && $apiKey === '') {
        $errors[] = 'O modo ' . $providerInfo['label'] . ' precisa de uma chave configurada em Ajustes.';
    }

    if ($errors) {
        $_SESSION['create_old'] = $old;
        foreach ($errors as $error) {
            flash('error', $error);
        }
        redirect('create.php');
    }

    $bookId = 'b' . bin2hex(random_bytes(8));
    $bookDir = Storage::bookPath($bookId);
    $imagesDir = $bookDir . DIRECTORY_SEPARATOR . 'images';
    $thumbsDir = $bookDir . DIRECTORY_SEPARATOR . 'thumbs';
    if (!is_dir($imagesDir) && !@mkdir($imagesDir, 0777, true)) {
        flash('error', 'Não foi possível criar a pasta do livro. Verifique as permissões de data/books.');
        redirect('create.php');
    }
    @mkdir($thumbsDir, 0777, true);

    $pageSize = $old['page_size'];
    $dimensions = $pageSizes[$pageSize]['pixels'];
    $created = gmdate('c');
    $book = [
        'id' => $bookId,
        'title' => $title,
        'subtitle' => $old['subtitle'] !== ''
            ? $old['subtitle']
            : ($bookType === 'story' ? 'Conto de fadas para colorir' : 'Livro de Colorir'),
        'author' => $old['author'],
        'blurb' => $old['blurb'],
        'theme' => $themeKey,
        'theme_name' => (string) ($theme['name_pt'] ?? $themeKey),
        'theme_emoji' => (string) ($theme['emoji'] ?? '🎨'),
        'theme_description' => (string) ($theme['description_pt'] ?? ''),
        'accent' => (string) ($theme['accent'] ?? '#C9A227'),
        'book_type' => $bookType,
        'story_mode' => $storyMode,
        'story_text' => $storyText,
        'story' => [],
        'story_message' => '',
        'page_count' => $pageCount,
        'page_size' => $pageSize,
        'size_label' => $pageSizes[$pageSize]['label'],
        'dimensions' => $dimensions,
        'line_style' => $old['line_style'],
        'line_style_label' => $lineStyles[$old['line_style']]['label'],
        'provider' => $providerKey,
        'provider_label' => $providerInfo['label'],
        'seed' => random_int(100000, 999999999),
        'include_title_page' => $old['include_title_page'] === '1',
        'include_belongs_page' => $old['include_belongs_page'] === '1',
        'cover_mode' => $old['cover_mode'],
        'status' => 'queued',
        'created_at' => $created,
        'updated_at' => $created,
        'pages' => [],
        'cover' => [],
        'pdf' => '',
        'stats' => [],
    ];

    if (!Storage::saveBook($bookId, $book)) {
        flash('error', 'Não foi possível gravar os dados do livro.');
        redirect('create.php');
    }

    $config = [
        'book_id' => $bookId,
        'title' => $book['title'],
        'subtitle' => $book['subtitle'],
        'author' => $book['author'],
        'blurb' => $book['blurb'],
        'theme' => $themeKey,
        'book_type' => $bookType,
        'story_mode' => $storyMode,
        'story_text' => $storyText,
        'page_count' => $pageCount,
        'page_size' => $pageSize,
        'line_style' => $old['line_style'],
        'provider' => $providerKey,
        'api_key' => $apiKey,
        'seed' => $book['seed'],
        'allow_fallback' => $old['allow_fallback'] === '1',
        'cover_mode' => $old['cover_mode'],
        'include_title_page' => $book['include_title_page'],
        'include_belongs_page' => $book['include_belongs_page'],
    ];

    try {
        $job = Process::createJob($bookId, 'book', $config);
        $book['last_job'] = $job['id'];
        Storage::saveBook($bookId, $book);
        if (!Process::start($job['id'])) {
            throw new RuntimeException('O processo de geração não pôde ser iniciado. Verifique o caminho do Python em config.php.');
        }
        flash('success', 'Seu livro entrou no ateliê! Acompanhe o progresso abaixo.');
        redirect(book_url($bookId) . '&novo=1');
    } catch (Throwable $exception) {
        $book['status'] = 'error';
        $book['error'] = $exception->getMessage();
        Storage::saveBook($bookId, $book);
        app_log('Falha ao iniciar livro ' . $bookId . ': ' . $exception->getMessage());
        flash('error', 'Não foi possível iniciar a geração: ' . $exception->getMessage());
        redirect(book_url($bookId));
    }
}

$old = $_SESSION['create_old'] ?? [];
unset($_SESSION['create_old']);

$defaultBookType = (string) ($old['book_type'] ?? 'coloring');
if (!in_array($defaultBookType, ['coloring', 'story'], true)) {
    $defaultBookType = 'coloring';
}
$defaultStoryText = (string) ($old['story_text'] ?? '');
$defaultStoryPages = Story::pageCount($defaultStoryText);
$defaultStoryTitle = Story::title($defaultStoryText);

$selectedTheme = (string) ($old['theme'] ?? 'mandalas');
if (!isset($themes[$selectedTheme])) {
    $selectedTheme = 'mandalas';
}
$selectedThemeData = $themes[$selectedTheme];

$defaultProvider = (string) ($old['provider'] ?? $settings['provider']);
if (!isset($providers[$defaultProvider])) {
    $defaultProvider = 'local';
}
if ($providers[$defaultProvider]['needs_key'] && empty($settings['api_keys'][$defaultProvider])) {
    $defaultProvider = 'local';
}

$defaultTitle = (string) ($old['title'] ?? '');
if ($defaultTitle === '' && $defaultBookType === 'story' && $defaultStoryTitle !== '') {
    $defaultTitle = $defaultStoryTitle;
}
if ($defaultTitle === '') {
    $defaultTitle = $selectedThemeData['name_pt'] . ' para Colorir';
}
$defaultSubtitle = (string) ($old['subtitle'] ?? '');
if ($defaultSubtitle === '' && $defaultBookType === 'story') {
    $defaultSubtitle = 'Conto de fadas para colorir';
}
if ($defaultSubtitle === '') {
    $defaultSubtitle = 'Livro de Colorir';
}
$defaultAuthor = (string) ($old['author'] ?? $settings['author_name']);
$defaultBlurb = (string) ($old['blurb'] ?? '');
$defaultPages = max(MIN_PAGES, min(MAX_PAGES, (int) ($old['page_count'] ?? $settings['default_pages'])));
$defaultSize = (string) ($old['page_size'] ?? $settings['default_page_size']);
if (!isset($pageSizes[$defaultSize])) {
    $defaultSize = '8.5x11';
}
$defaultStyle = (string) ($old['line_style'] ?? $settings['default_line_style']);
if (!isset($lineStyles[$defaultStyle])) {
    $defaultStyle = 'enhanced';
}
$defaultCoverMode = (string) ($old['cover_mode'] ?? $settings['cover_mode']);
if (!in_array($defaultCoverMode, ['auto', 'local'], true)) {
    $defaultCoverMode = 'auto';
}
$includeTitle = !isset($old['include_title_page']) || $old['include_title_page'] === '1';
$includeBelongs = !isset($old['include_belongs_page']) || $old['include_belongs_page'] === '1';
$allowFallback = !isset($old['allow_fallback']) || $old['allow_fallback'] === '1';

$pageTitle = 'Criar livro';
$bodyClass = 'page-create';

require __DIR__ . DIRECTORY_SEPARATOR . 'partials' . DIRECTORY_SEPARATOR . 'header.php';
?>

<div class="page-head shell">
    <span class="eyebrow">Novo livro</span>
    <h1>Vamos criar algo bonito?</h1>
    <p>Escolha o tema, ajuste os detalhes e deixe o ateliê desenhar. Você pode acompanhar cada página sendo criada.</p>
</div>

<form class="create-layout shell" method="post" action="create.php" id="create-form" novalidate>
    <input type="hidden" name="csrf" value="<?= e(csrf_token()) ?>">

    <div class="create-main">
        <section class="form-card" id="section-tipo">
            <div class="form-card-head">
                <span class="form-step">1</span>
                <div>
                    <h2>O que vamos criar?</h2>
                    <p>Desenhos soltos para relaxar ou um livro com história para ler e colorir.</p>
                </div>
            </div>

            <div class="type-grid">
                <label class="type-card<?= $defaultBookType === 'coloring' ? ' is-active' : '' ?>" data-type="coloring">
                    <input type="radio" name="book_type" value="coloring" <?= $defaultBookType === 'coloring' ? 'checked' : '' ?>>
                    <span class="type-icon" aria-hidden="true">✎</span>
                    <strong>Desenhos para colorir</strong>
                    <small>Páginas soltas com desenhos do tema escolhido. É o modo mais rápido.</small>
                </label>
                <label class="type-card<?= $defaultBookType === 'story' ? ' is-active' : '' ?>" data-type="story">
                    <input type="radio" name="book_type" value="story" <?= $defaultBookType === 'story' ? 'checked' : '' ?>>
                    <span class="type-icon" aria-hidden="true">📖</span>
                    <strong>Livro com história</strong>
                    <small>Cada página tem o texto do conto e a ilustração que combina com ele.</small>
                    <span class="choice-badge">Novo</span>
                </label>
            </div>
        </section>

        <section class="form-card story-card" id="section-historia" <?= $defaultBookType === 'story' ? '' : 'hidden' ?>>
            <div class="form-card-head">
                <span class="form-step">2</span>
                <div>
                    <h2>A história do livro</h2>
                    <p>Cole o roteiro pronto ou escreva um pedido: o ateliê escreve o conto e ilustra cada página.</p>
                </div>
            </div>

            <div class="field">
                <label for="story-text">Roteiro da história</label>
                <textarea class="textarea story-textarea" id="story-text" name="story_text" rows="12"
                          placeholder="Cole aqui o roteiro no formato:

Página 1
Texto da história:
...
Notas de ilustração:
..."><?= e($defaultStoryText) ?></textarea>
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
                <pre class="story-template-text" id="story-template-text"><?= e(Story::promptTemplate()) ?></pre>
                <button class="btn btn-ghost btn-sm" type="button" id="btn-copy-template">Copiar modelo</button>
            </details>

            <template id="story-example"><?= e(Story::example()) ?></template>
        </section>

        <section class="form-card" id="section-tema">
            <div class="form-card-head">
                <span class="form-step">3</span>
                <div>
                    <h2>Escolha um tema</h2>
                    <p>O tema define o clima dos desenhos e da capa.</p>
                </div>
            </div>

            <div class="filter-row" role="group" aria-label="Filtrar temas">
                <?php foreach ($categoryLabels as $key => $label):
                    $count = 0;
                    foreach ($themes as $themeItem) {
                        if ($key === 'all' || ($themeItem['category'] ?? '') === $key) {
                            $count++;
                        }
                    }
                ?>
                    <button class="filter-chip<?= $key === 'all' ? ' is-active' : '' ?>" type="button" data-filter="<?= e($key) ?>">
                        <?= e($label) ?> <span style="opacity:.6"><?= e((string) $count) ?></span>
                    </button>
                <?php endforeach; ?>
            </div>

            <div class="theme-grid" id="theme-grid">
                <?php foreach ($themes as $key => $theme):
                    $isSelected = $key === $selectedTheme;
                ?>
                    <label class="theme-card" data-category="<?= e((string) ($theme['category'] ?? '')) ?>">
                        <input type="radio" name="theme" value="<?= e($key) ?>" <?= $isSelected ? 'checked' : '' ?>>
                        <img src="<?= e(theme_preview_url($key)) ?>" alt="Prévia do tema <?= e((string) ($theme['name_pt'] ?? $key)) ?>" loading="lazy">
                        <span class="theme-check" aria-hidden="true">✓</span>
                        <span class="theme-card-body">
                            <strong><?= e((string) ($theme['name_pt'] ?? $key)) ?></strong>
                            <small><?= e((string) ($theme['description_pt'] ?? '')) ?></small>
                        </span>
                    </label>
                <?php endforeach; ?>
            </div>
        </section>

        <section class="form-card">
            <div class="form-card-head">
                <span class="form-step">4</span>
                <div>
                    <h2>Dê personalidade ao livro</h2>
                    <p>Esses dados aparecem na capa, na página de título e no PDF.</p>
                </div>
            </div>

            <div class="field">
                <label for="title">Nome do livro</label>
                <input class="input" type="text" id="title" name="title" maxlength="80" required
                       value="<?= e($defaultTitle) ?>" placeholder="Ex.: Mandalas para acalmar a mente">
                <p class="field-help">Um nome curto e descritivo funciona melhor na capa.</p>
            </div>

            <div class="field">
                <label for="subtitle">Subtítulo <span class="optional">opcional</span></label>
                <input class="input" type="text" id="subtitle" name="subtitle" maxlength="90"
                       value="<?= e($defaultSubtitle) ?>" placeholder="Livro de Colorir">
            </div>

            <div class="field-row">
                <div class="field">
                    <label for="author">Autor(a) <span class="optional">opcional</span></label>
                    <input class="input" type="text" id="author" name="author" maxlength="60"
                           value="<?= e($defaultAuthor) ?>" placeholder="Seu nome">
                </div>
                <div class="field">
                    <label for="cover_mode">Arte da capa</label>
                    <select class="select" id="cover_mode" name="cover_mode">
                        <option value="auto" <?= $defaultCoverMode === 'auto' ? 'selected' : '' ?>>Automática (usa o modo escolhido)</option>
                        <option value="local" <?= $defaultCoverMode === 'local' ? 'selected' : '' ?>>Somente padrões locais</option>
                    </select>
                </div>
            </div>

            <div class="field">
                <label for="blurb">Descrição da contracapa <span class="optional">opcional</span></label>
                <textarea class="textarea" id="blurb" name="blurb" maxlength="600"
                          placeholder="Uma frase que convida a pessoa a colorir..."><?= e($defaultBlurb) ?></textarea>
                <p class="field-help">Se ficar em branco, escrevemos uma descrição carinhosa para você.</p>
            </div>
        </section>

        <section class="form-card">
            <div class="form-card-head">
                <span class="form-step">5</span>
                <div>
                    <h2>Formato e acabamento</h2>
                    <p>Pense em como você quer imprimir ou publicar o livro.</p>
                </div>
            </div>

            <div class="field">
                <span class="field-label">Tamanho da página</span>
                <div class="size-grid">
                    <?php foreach ($pageSizes as $sizeKey => $size): ?>
                        <label class="choice-card" data-label="<?= e($size['label']) ?>">
                            <input type="radio" name="page_size" value="<?= e($sizeKey) ?>" <?= $sizeKey === $defaultSize ? 'checked' : '' ?>>
                            <strong><?= e($size['label']) ?> <span style="font-weight:500;color:var(--muted);font-size:.76rem">· <?= e($size['short']) ?></span></strong>
                            <small><?= e($size['description']) ?></small>
                            <small style="margin-top:4px"><?= e((string) $size['pixels'][0]) ?> × <?= e((string) $size['pixels'][1]) ?> px</small>
                            <?php if ($sizeKey === '8.5x11'): ?><span class="choice-badge">Popular</span><?php endif; ?>
                        </label>
                    <?php endforeach; ?>
                </div>
            </div>

            <div class="field" id="field-page-count">
                <span class="field-label">Quantidade de desenhos</span>
                <div class="range-field">
                    <input type="range" id="page_count" name="page_count" min="<?= e((string) MIN_PAGES) ?>" max="<?= e((string) MAX_PAGES) ?>" step="1" value="<?= e((string) $defaultPages) ?>">
                    <output class="range-value" for="page_count"><span id="page-count-value"><?= e((string) $defaultPages) ?></span><br><span>páginas</span></output>
                </div>
                <div class="range-scale"><span><?= e((string) MIN_PAGES) ?></span><span><?= e((string) MAX_PAGES) ?></span></div>
                <p class="field-help">Cada desenho ocupa uma página inteira, com verso em branco para não vazar.</p>
            </div>

            <div class="field story-count" id="field-story-count" <?= $defaultBookType === 'story' ? '' : 'hidden' ?>>
                <span class="field-label">Quantidade de páginas da história</span>
                <p class="story-count-value" id="story-count-value"><?= e((string) max(0, $defaultStoryPages)) ?> páginas</p>
                <p class="field-help">A quantidade vem do roteiro. Se você ainda não tem a história, o ateliê escreve uma com 10 páginas.</p>
            </div>

            <div class="field">
                <span class="field-label">Estilo do traço</span>
                <div class="size-grid" style="grid-template-columns:repeat(3,minmax(0,1fr))">
                    <?php foreach ($lineStyles as $styleKey => $style): ?>
                        <label class="choice-card" data-label="<?= e($style['label']) ?>">
                            <input type="radio" name="line_style" value="<?= e($styleKey) ?>" <?= $styleKey === $defaultStyle ? 'checked' : '' ?>>
                            <strong><?= e($style['label']) ?></strong>
                            <small><?= e($style['description']) ?></small>
                        </label>
                    <?php endforeach; ?>
                </div>
                <p class="field-help">No modo local, o estilo muda a espessura dos traços. Nos modos de IA, ele ajusta a conversão para linha.</p>
            </div>

            <div class="field">
                <span class="field-label">Páginas extras</span>
                <label class="check-row">
                    <input type="checkbox" name="include_title_page" value="1" <?= $includeTitle ? 'checked' : '' ?>>
                    <span>Página de título<small>Uma abertura elegante com o nome do livro e do autor.</small></span>
                </label>
                <label class="check-row">
                    <input type="checkbox" name="include_belongs_page" value="1" <?= $includeBelongs ? 'checked' : '' ?>>
                    <span>Página “Este livro pertence a”<small>Um espaço para escrever o nome de quem vai colorir.</small></span>
                </label>
            </div>
        </section>

        <section class="form-card">
            <div class="form-card-head">
                <span class="form-step">6</span>
                <div>
                    <h2>Como gerar os desenhos</h2>
                    <p>O modo local é instantâneo. Os modos de IA trazem outro estilo, mas podem ter fila.</p>
                </div>
            </div>

            <div class="provider-grid">
                <?php foreach ($providers as $providerKey => $provider):
                    $needsKey = $provider['needs_key'];
                    $hasKey = !empty($settings['api_keys'][$providerKey]);
                    $locked = $needsKey && !$hasKey;
                    $isSelected = $providerKey === $defaultProvider;
                    $speedSeconds = [
                        'local' => 1,
                        'pollinations' => 46,
                        'horde' => 90,
                        'pollinations_key' => 8,
                        'huggingface' => 15,
                        'replicate' => 12,
                    ][$providerKey] ?? 10;
                ?>
                    <label class="provider-card<?= $locked ? ' is-locked' : '' ?>"
                           data-provider="<?= e($providerKey) ?>"
                           data-speed="<?= e((string) $speedSeconds) ?>"
                           data-label="<?= e($provider['label']) ?>"
                           data-locked="<?= $locked ? '1' : '0' ?>">
                        <input type="radio" name="provider" value="<?= e($providerKey) ?>"
                            <?= $isSelected ? 'checked' : '' ?> <?= $locked ? 'disabled' : '' ?>>
                        <span class="provider-top">
                            <strong><?= e($provider['label']) ?></strong>
                            <span class="chip <?= $provider['badge'] === 'Recomendado' ? 'chip-sage' : ($provider['free'] ? 'chip-gold' : 'chip-accent') ?>"><?= e($provider['badge']) ?></span>
                        </span>
                        <p><?= e($provider['description']) ?></p>
                        <span class="provider-meta">
                            <span class="chip"><?= e($provider['speed']) ?></span>
                            <?php if ($provider['free']): ?><span class="chip chip-sage">Sem custo</span><?php endif; ?>
                        </span>
                        <?php if ($locked): ?>
                            <a class="provider-config-link" href="settings.php">Configurar chave em Ajustes →</a>
                        <?php elseif ($needsKey): ?>
                            <span class="provider-note" style="color:var(--sage)">Chave configurada ✓</span>
                        <?php else: ?>
                            <span class="provider-note"><?= e($provider['note']) ?></span>
                        <?php endif; ?>
                    </label>
                <?php endforeach; ?>
            </div>

            <label class="check-row" style="margin-top:14px">
                <input type="checkbox" name="allow_fallback" value="1" <?= $allowFallback ? 'checked' : '' ?>>
                <span>Usar o motor local se a IA falhar<small>Garante que o livro fique completo mesmo com instabilidade nos serviços gratuitos.</small></span>
            </label>
        </section>
    </div>

    <aside class="create-summary" aria-label="Resumo do livro">
        <div class="summary-cover">
            <img src="<?= e(theme_preview_url($selectedTheme)) ?>" alt="" id="summary-cover-img">
            <div class="summary-cover-text">
                <small>Seu livro</small>
                <strong id="summary-cover-title"><?= e($defaultTitle) ?></strong>
            </div>
        </div>
        <div class="summary-body">
            <div class="summary-rows">
                <div class="summary-row"><span>Tipo</span><strong id="summary-type"><?= $defaultBookType === 'story' ? 'Livro com história' : 'Desenhos para colorir' ?></strong></div>
                <div class="summary-row"><span>Tema</span><strong id="summary-theme"><?= e((string) $selectedThemeData['name_pt']) ?></strong></div>
                <div class="summary-row"><span>Páginas</span><strong id="summary-pages"><?= e((string) $defaultPages) ?> desenhos</strong></div>
                <div class="summary-row"><span>Formato</span><strong id="summary-size"><?= e($pageSizes[$defaultSize]['label']) ?></strong></div>
                <div class="summary-row"><span>Traço</span><strong id="summary-style"><?= e($lineStyles[$defaultStyle]['label']) ?></strong></div>
                <div class="summary-row"><span>Geração</span><strong id="summary-provider"><?= e($providers[$defaultProvider]['label']) ?></strong></div>
            </div>

            <div class="summary-time">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                    <circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2" stroke-linecap="round"/>
                </svg>
                <span id="summary-time">Preparando o ateliê...</span>
            </div>

            <div class="summary-warning" id="provider-warning">
                Esse modo precisa de uma chave. <a href="settings.php">Configurar agora</a>.
            </div>

            <button class="btn btn-accent btn-lg btn-block" type="submit" id="create-submit">
                Criar meu livro
            </button>
            <p class="summary-note">Você poderá acompanhar cada página e baixar o PDF ao final.</p>
        </div>
    </aside>
</form>

<?php require __DIR__ . DIRECTORY_SEPARATOR . 'partials' . DIRECTORY_SEPARATOR . 'footer.php'; ?>
