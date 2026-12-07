<?php
declare(strict_types=1);

require_once __DIR__ . DIRECTORY_SEPARATOR . 'lib' . DIRECTORY_SEPARATOR . 'bootstrap.php';

$pageSizes = Storage::pageSizes();
$lineStyles = Storage::lineStyles();
$providers = Storage::providers();

if (is_post()) {
    if (!csrf_valid(is_string($_POST['csrf'] ?? null) ? $_POST['csrf'] : '')) {
        flash('error', 'Sua sessão expirou. Tente novamente.');
        redirect('settings.php');
    }

    $provider = input_string('provider', 'local');
    $pageSize = input_string('default_page_size', '8.5x11');
    $lineStyle = input_string('default_line_style', 'enhanced');
    $pages = input_int('default_pages', 30);
    $coverMode = input_string('cover_mode', 'auto');

    $errors = [];
    if (!isset($providers[$provider])) {
        $errors[] = 'Modo de geração padrão inválido.';
    }
    if (!isset($pageSizes[$pageSize])) {
        $errors[] = 'Formato de página padrão inválido.';
    }
    if (!isset($lineStyles[$lineStyle])) {
        $errors[] = 'Estilo de traço padrão inválido.';
    }
    if ($pages < MIN_PAGES || $pages > MAX_PAGES) {
        $errors[] = 'A quantidade padrão deve ficar entre ' . MIN_PAGES . ' e ' . MAX_PAGES . ' páginas.';
    }
    if (!in_array($coverMode, ['auto', 'local'], true)) {
        $coverMode = 'auto';
    }

    if ($errors) {
        foreach ($errors as $error) {
            flash('error', $error);
        }
        redirect('settings.php');
    }

    $keys = is_array($_POST['api_keys'] ?? null) ? $_POST['api_keys'] : [];
    $clear = is_array($_POST['clear_keys'] ?? null) ? $_POST['clear_keys'] : [];
    $apiKeys = [];
    foreach (['pollinations_key', 'horde', 'huggingface', 'replicate'] as $keyName) {
        if (!empty($clear[$keyName])) {
            $apiKeys[$keyName] = '';
            continue;
        }
        $value = $keys[$keyName] ?? null;
        if (is_string($value) && trim($value) !== '') {
            $apiKeys[$keyName] = trim($value);
        }
    }

    Storage::saveSettings([
        'provider' => $provider,
        'default_page_size' => $pageSize,
        'default_pages' => $pages,
        'default_line_style' => $lineStyle,
        'allow_fallback' => input_bool('allow_fallback'),
        'cover_mode' => $coverMode,
        'author_name' => input_string('author_name'),
        'api_keys' => $apiKeys,
    ]);
    flash('success', 'Ajustes salvos.');
    redirect('settings.php');
}

$settings = settings();

/* -------------------------------------------------------------------------
   Diagnóstico do ambiente (com cache de 10 minutos)
   ------------------------------------------------------------------------- */
function diagnostics(): array
{
    $cacheFile = DATA_DIR . DIRECTORY_SEPARATOR . 'diagnostics.json';
    $cache = read_json($cacheFile, []);
    $python = Process::python();
    $pythonExists = is_file($python) || $python === 'python';

    $libs = [
        'ok' => null,
        'message' => 'Não verificado',
    ];
    if (($cache['checked_at'] ?? 0) > time() - 600 && isset($cache['libs'])) {
        $libs = $cache['libs'];
    } elseif ($pythonExists) {
        $cmd = escapeshellarg($python) . ' -c "import PIL, cv2, reportlab, requests; print(\'ok\')" 2>&1';
        $output = [];
        $code = 1;
        @exec($cmd, $output, $code);
        $libs = [
            'ok' => $code === 0,
            'message' => $code === 0
                ? 'Pillow, OpenCV, ReportLab e Requests'
                : trim(implode(' ', array_slice($output, 0, 3))),
        ];
        write_json($cacheFile, [
            'checked_at' => time(),
            'libs' => $libs,
        ]);
    }

    $writable = true;
    foreach ([DATA_DIR, BOOKS_DIR, JOBS_DIR, TMP_DIR] as $dir) {
        if (!is_dir($dir) || !is_writable($dir)) {
            $writable = false;
            break;
        }
    }

    $themes = count(Storage::themes());
    $worker = is_file(ENGINE_DIR . DIRECTORY_SEPARATOR . 'worker.py');

    return [
        'python' => [
            'label' => 'Python',
            'ok' => $pythonExists,
            'value' => $python . ($pythonExists ? '' : ' (não encontrado)'),
        ],
        'libs' => [
            'label' => 'Bibliotecas Python',
            'ok' => $libs['ok'] === true,
            'value' => (string) $libs['message'],
        ],
        'data' => [
            'label' => 'Pastas de dados',
            'ok' => $writable,
            'value' => $writable ? 'Graváveis' : 'Sem permissão de escrita',
        ],
        'zip' => [
            'label' => 'Pacote ZIP',
            'ok' => class_exists('ZipArchive'),
            'value' => class_exists('ZipArchive') ? 'Disponível' : 'Indisponível',
        ],
        'worker' => [
            'label' => 'Motor de geração',
            'ok' => $worker && function_exists('popen'),
            'value' => $worker
                ? (function_exists('popen') ? 'Pronto para gerar' : 'popen desabilitado no PHP')
                : 'worker.py não encontrado',
        ],
        'themes' => [
            'label' => 'Catálogo de temas',
            'ok' => $themes > 0,
            'value' => $themes . ' temas carregados',
        ],
        'php' => [
            'label' => 'PHP',
            'ok' => version_compare(PHP_VERSION, '8.1', '>='),
            'value' => PHP_VERSION,
        ],
        'image' => [
            'label' => 'Extensões de imagem',
            'ok' => extension_loaded('gd') && extension_loaded('curl') && extension_loaded('fileinfo'),
            'value' => 'GD, cURL e Fileinfo',
        ],
        'mbstring' => [
            'label' => 'mbstring',
            'ok' => extension_loaded('mbstring'),
            'value' => extension_loaded('mbstring') ? 'Disponível' : 'Indisponível',
        ],
        'server' => [
            'label' => 'Servidor',
            'ok' => true,
            'value' => (string) ($_SERVER['SERVER_SOFTWARE'] ?? 'Servidor local'),
        ],
    ];
}

$diag = diagnostics();
$pageTitle = 'Ajustes';
$bodyClass = 'page-settings';

$keyProviders = [
    'pollinations_key' => [
        'label' => 'Pollinations (com chave)',
        'placeholder' => 'sk_...',
        'help' => 'Crie uma chave em pollinations.ai. Gera arte limpa e mais rápida.',
        'url' => 'https://pollinations.ai',
    ],
    'horde' => [
        'label' => 'AI Horde (opcional)',
        'placeholder' => 'sua chave da Horde (opcional)',
        'help' => 'Sem chave, o Ateliê usa a fila anônima. Uma chave dá prioridade e mais resolução.',
        'url' => 'https://stablehorde.net',
    ],
    'huggingface' => [
        'label' => 'Hugging Face',
        'placeholder' => 'hf_...',
        'help' => 'Token com permissão para a Inference API de imagens.',
        'url' => 'https://huggingface.co/settings/tokens',
    ],
    'replicate' => [
        'label' => 'Replicate',
        'placeholder' => 'r8_...',
        'help' => 'Modelos profissionais, cobrados por uso. O token fica só no seu computador.',
        'url' => 'https://replicate.com/account/api-tokens',
    ],
];

require __DIR__ . DIRECTORY_SEPARATOR . 'partials' . DIRECTORY_SEPARATOR . 'header.php';
?>

<div class="page-head shell">
    <span class="eyebrow">Preferências</span>
    <h1>Ajustes do ateliê</h1>
    <p>Defina como os novos livros vêm ao mundo. Suas chaves de API ficam salvas apenas neste computador.</p>
</div>

<form class="settings-layout shell" method="post" action="settings.php">
    <input type="hidden" name="csrf" value="<?= e(csrf_token()) ?>">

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
                           value="<?= e((string) $settings['author_name']) ?>" placeholder="Como você assina seus livros">
                </div>
                <div class="field">
                    <label for="default_pages">Páginas padrão</label>
                    <input class="input" type="number" id="default_pages" name="default_pages"
                           min="<?= e((string) MIN_PAGES) ?>" max="<?= e((string) MAX_PAGES) ?>"
                           value="<?= e((string) $settings['default_pages']) ?>">
                </div>
            </div>

            <div class="field-row">
                <div class="field">
                    <label for="default_page_size">Formato padrão</label>
                    <select class="select" id="default_page_size" name="default_page_size">
                        <?php foreach ($pageSizes as $key => $size): ?>
                            <option value="<?= e($key) ?>" <?= $key === $settings['default_page_size'] ? 'selected' : '' ?>>
                                <?= e($size['label']) ?> · <?= e($size['short']) ?>
                            </option>
                        <?php endforeach; ?>
                    </select>
                </div>
                <div class="field">
                    <label for="default_line_style">Traço padrão</label>
                    <select class="select" id="default_line_style" name="default_line_style">
                        <?php foreach ($lineStyles as $key => $style): ?>
                            <option value="<?= e($key) ?>" <?= $key === $settings['default_line_style'] ? 'selected' : '' ?>>
                                <?= e($style['label']) ?>
                            </option>
                        <?php endforeach; ?>
                    </select>
                </div>
            </div>

            <div class="field-row">
                <div class="field">
                    <label for="provider">Modo de geração padrão</label>
                    <select class="select" id="provider" name="provider">
                        <?php foreach ($providers as $key => $provider): ?>
                            <option value="<?= e($key) ?>" <?= $key === $settings['provider'] ? 'selected' : '' ?>>
                                <?= e($provider['label']) ?><?= $provider['needs_key'] ? ' (precisa de chave)' : '' ?>
                            </option>
                        <?php endforeach; ?>
                    </select>
                </div>
                <div class="field">
                    <label for="cover_mode">Arte da capa padrão</label>
                    <select class="select" id="cover_mode" name="cover_mode">
                        <option value="auto" <?= $settings['cover_mode'] === 'auto' ? 'selected' : '' ?>>Automática</option>
                        <option value="local" <?= $settings['cover_mode'] === 'local' ? 'selected' : '' ?>>Somente padrões locais</option>
                    </select>
                </div>
            </div>

            <label class="check-row">
                <input type="checkbox" name="allow_fallback" value="1" <?= !empty($settings['allow_fallback']) ? 'checked' : '' ?>>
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

            <?php foreach ($keyProviders as $key => $info):
                $value = (string) ($settings['api_keys'][$key] ?? '');
            ?>
                <div class="key-card">
                    <div class="key-head">
                        <strong><?= e($info['label']) ?></strong>
                        <span class="key-status<?= $value === '' ? ' is-empty' : '' ?>"><?= $value === '' ? 'não configurada' : 'configurada' ?></span>
                    </div>
                    <p><?= e($info['help']) ?> <a href="<?= e($info['url']) ?>" target="_blank" rel="noopener">Abrir site ↗</a></p>
                    <div class="key-input-row">
                        <input class="input" type="password" name="api_keys[<?= e($key) ?>]" autocomplete="off"
                               value="<?= e($value) ?>" placeholder="<?= e($info['placeholder']) ?>">
                    </div>
                    <?php if ($value !== ''): ?>
                        <label class="key-clear">
                            <input type="checkbox" name="clear_keys[<?= e($key) ?>]" value="1">
                            Apagar esta chave ao salvar
                        </label>
                    <?php endif; ?>
                </div>
            <?php endforeach; ?>

            <p class="field-help" style="margin-top:12px">
                As chaves ficam em <code>data/settings.json</code>, no seu computador. Nada é enviado para outros servidores além do próprio serviço de imagens escolhido.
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
            <?php foreach ($diag as $item): ?>
                <div class="diag-item">
                    <span><?= e((string) $item['label']) ?></span>
                    <strong class="<?= !empty($item['ok']) ? 'diag-ok' : 'diag-bad' ?>" title="<?= e((string) $item['value']) ?>">
                        <?= !empty($item['ok']) ? '✓ ' : '! ' ?><?= e((string) $item['value']) ?>
                    </strong>
                </div>
            <?php endforeach; ?>
        </div>
        <p style="margin-top:14px">
            Se o Python não for encontrado, ajuste o caminho em <code>config.php</code>.
        </p>
    </aside>
</form>

<?php require __DIR__ . DIRECTORY_SEPARATOR . 'partials' . DIRECTORY_SEPARATOR . 'footer.php'; ?>
