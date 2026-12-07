<?php
declare(strict_types=1);

$pageTitle = $pageTitle ?? APP_NAME;
$bodyClass = $bodyClass ?? '';
$flashes = take_flashes();
?>
<!doctype html>
<html lang="pt-BR">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="description" content="Crie livros de colorir personalizados, com capa e PDF prontos para imprimir.">
    <meta name="csrf-token" content="<?= e(csrf_token()) ?>">
    <meta name="app-name" content="<?= e(APP_NAME) ?>">
    <title><?= e($pageTitle) ?> · <?= e(APP_NAME) ?></title>
    <link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%2326211c'/%3E%3Ccircle cx='16' cy='16' r='7' fill='none' stroke='%23e3b45c' stroke-width='2'/%3E%3Ccircle cx='16' cy='9' r='2' fill='%23e3b45c'/%3E%3Ccircle cx='16' cy='23' r='2' fill='%23e3b45c'/%3E%3Ccircle cx='9' cy='16' r='2' fill='%23e3b45c'/%3E%3Ccircle cx='23' cy='16' r='2' fill='%23e3b45c'/%3E%3C/svg%3E">
    <link rel="stylesheet" href="<?= e(asset('assets/css/app.css')) ?>">
</head>
<body class="<?= e($bodyClass) ?>">
<a class="skip-link" href="#main">Pular para o conteúdo</a>

<header class="site-header">
    <div class="shell header-inner">
        <a class="brand" href="index.php" aria-label="<?= e(APP_NAME) ?> — início">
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
            <a class="nav-link<?= nav_active('index.php') ?>" href="index.php">Meus livros</a>
            <a class="nav-link<?= nav_active('create.php') ?>" href="create.php">Criar</a>
            <a class="nav-link<?= nav_active('settings.php') ?>" href="settings.php" aria-label="Ajustes">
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

<?php if ($flashes): ?>
    <div class="shell flash-stack" role="status">
        <?php foreach ($flashes as $flash): ?>
            <div class="flash flash-<?= e($flash['type'] ?? 'info') ?>">
                <span class="flash-icon" aria-hidden="true">
                    <?= ($flash['type'] ?? '') === 'success' ? '✓' : (($flash['type'] ?? '') === 'error' ? '!' : 'i') ?>
                </span>
                <span><?= e($flash['message'] ?? '') ?></span>
            </div>
        <?php endforeach; ?>
    </div>
<?php endif; ?>

<main id="main">
