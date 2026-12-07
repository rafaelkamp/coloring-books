<?php
declare(strict_types=1);

require_once dirname(__DIR__) . DIRECTORY_SEPARATOR . 'config.php';

if (session_status() !== PHP_SESSION_ACTIVE) {
    session_set_cookie_params([
        'lifetime' => 0,
        'path' => '/',
        'httponly' => true,
        'samesite' => 'Lax',
    ]);
    session_start();
}

require_once __DIR__ . DIRECTORY_SEPARATOR . 'Storage.php';
require_once __DIR__ . DIRECTORY_SEPARATOR . 'Story.php';
require_once __DIR__ . DIRECTORY_SEPARATOR . 'Process.php';

function e(mixed $value): string
{
    return htmlspecialchars((string) $value, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
}

function read_json(string $path, array $default = []): array
{
    if (!is_file($path)) {
        return $default;
    }
    $raw = @file_get_contents($path);
    if ($raw === false || trim($raw) === '') {
        return $default;
    }
    $data = json_decode($raw, true);
    return is_array($data) ? $data : $default;
}

function write_json(string $path, array $data): bool
{
    $dir = dirname($path);
    if (!is_dir($dir) && !@mkdir($dir, 0777, true)) {
        return false;
    }
    $json = json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_PRETTY_PRINT);
    if ($json === false) {
        return false;
    }
    return @file_put_contents($path, $json, LOCK_EX) !== false;
}

function is_post(): bool
{
    return ($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'POST';
}

function input(string $key, mixed $default = ''): mixed
{
    if (array_key_exists($key, $_POST)) {
        return $_POST[$key];
    }
    if (array_key_exists($key, $_GET)) {
        return $_GET[$key];
    }
    return $default;
}

function input_string(string $key, string $default = ''): string
{
    $value = input($key, $default);
    return is_string($value) ? trim($value) : $default;
}

function input_int(string $key, int $default = 0): int
{
    $value = input($key, $default);
    return is_numeric($value) ? (int) $value : $default;
}

function input_bool(string $key, bool $default = false): bool
{
    $value = input($key, $default ? '1' : '0');
    return in_array((string) $value, ['1', 'on', 'true', 'yes'], true);
}

function flash(string $type, string $message): void
{
    $_SESSION['flashes'][] = ['type' => $type, 'message' => $message];
}

function take_flashes(): array
{
    $flashes = $_SESSION['flashes'] ?? [];
    unset($_SESSION['flashes']);
    return $flashes;
}

function redirect(string $url): never
{
    header('Location: ' . $url);
    exit;
}

function csrf_token(): string
{
    if (empty($_SESSION['csrf'])) {
        $_SESSION['csrf'] = bin2hex(random_bytes(24));
    }
    return $_SESSION['csrf'];
}

function csrf_valid(?string $token): bool
{
    return is_string($token) && $token !== '' && hash_equals($_SESSION['csrf'] ?? '', $token);
}

function require_csrf_json(): void
{
    $token = $_SERVER['HTTP_X_CSRF_TOKEN'] ?? ($_POST['csrf'] ?? '');
    if (!csrf_valid(is_string($token) ? $token : '')) {
        json_response(['ok' => false, 'error' => 'Sessão expirada. Recarregue a página e tente novamente.'], 403);
    }
}

function json_response(array $data, int $status = 200): never
{
    http_response_code($status);
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store');
    echo json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}

function media_url(string $bookId, string $file): string
{
    return 'media.php?b=' . rawurlencode($bookId) . '&f=' . rawurlencode($file);
}

function book_url(string $bookId): string
{
    return 'book.php?id=' . rawurlencode($bookId);
}

function asset(string $path): string
{
    return $path . '?v=' . rawurlencode(APP_VERSION);
}

function format_bytes(int $bytes): string
{
    if ($bytes <= 0) {
        return '0 KB';
    }
    $units = ['B', 'KB', 'MB', 'GB'];
    $power = min(count($units) - 1, (int) floor(log($bytes, 1024)));
    $value = $bytes / (1024 ** $power);
    return ($power === 0 ? (string) (int) $value : number_format($value, 1, ',', '.')) . ' ' . $units[$power];
}

function slugify(string $text, string $fallback = 'livro'): string
{
    $text = trim($text);
    if ($text === '') {
        return $fallback;
    }
    if (function_exists('iconv')) {
        $converted = @iconv('UTF-8', 'ASCII//TRANSLIT//IGNORE', $text);
        if (is_string($converted) && $converted !== '') {
            $text = $converted;
        }
    }
    $text = strtolower($text);
    $text = preg_replace('/[^a-z0-9]+/', '-', $text) ?? '';
    $text = trim($text, '-');
    return $text !== '' ? substr($text, 0, 60) : $fallback;
}

function format_date_pt(?string $iso): string
{
    if (!$iso) {
        return '—';
    }
    try {
        $date = new DateTimeImmutable($iso);
        $date = $date->setTimezone(new DateTimeZone('America/Sao_Paulo'));
    } catch (Throwable) {
        return '—';
    }
    $months = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
    return $date->format('d') . ' ' . $months[(int) $date->format('n') - 1] . ' ' . $date->format('Y');
}

function time_ago_pt(?string $iso): string
{
    if (!$iso) {
        return 'agora';
    }
    try {
        $date = new DateTimeImmutable($iso);
        $now = new DateTimeImmutable('now', new DateTimeZone('UTC'));
        $diff = $now->getTimestamp() - $date->getTimestamp();
    } catch (Throwable) {
        return 'agora';
    }
    if ($diff < 60) {
        return 'agora mesmo';
    }
    if ($diff < 3600) {
        $m = (int) floor($diff / 60);
        return "há {$m} min";
    }
    if ($diff < 86400) {
        $h = (int) floor($diff / 3600);
        return "há {$h} h";
    }
    if ($diff < 604800) {
        $d = (int) floor($diff / 86400);
        return "há {$d} dia" . ($d > 1 ? 's' : '');
    }
    return format_date_pt($iso);
}

function app_log(string $message): void
{
    $line = '[' . date('Y-m-d H:i:s') . '] ' . $message . PHP_EOL;
    @file_put_contents(DATA_DIR . DIRECTORY_SEPARATOR . 'app.log', $line, FILE_APPEND | LOCK_EX);
}

function settings(): array
{
    return Storage::settings();
}

function nav_active(string $page): string
{
    $current = basename($_SERVER['SCRIPT_NAME'] ?? '');
    return $current === $page ? ' is-active' : '';
}

function theme_catalog(): array
{
    return Storage::themes();
}

function status_meta(string $status): array
{
    return match ($status) {
        'ready' => ['Pronto', 'status-ready'],
        'generating' => ['Criando...', 'status-generating'],
        'queued' => ['Na fila', 'status-queued'],
        'error' => ['Precisa de atenção', 'status-error'],
        'cancelled' => ['Cancelado', 'status-cancelled'],
        default => ['Rascunho', 'status-cancelled'],
    };
}

function theme_preview_url(string $key): string
{
    $key = preg_replace('/[^a-z0-9_-]/i', '', $key) ?: 'mandalas';
    $relative = 'assets/img/themes/' . $key . '.png';
    return is_file(APP_ROOT . DIRECTORY_SEPARATOR . str_replace('/', DIRECTORY_SEPARATOR, $relative))
        ? $relative
        : 'assets/img/themes/mandalas.png';
}

function book_cover_thumb(array $book): string
{
    $id = (string) ($book['id'] ?? '');
    $thumb = (string) ($book['cover']['thumb'] ?? '');
    if ($id !== '' && $thumb !== '' && Storage::mediaPath($id, $thumb)) {
        return media_url($id, $thumb);
    }
    $front = (string) ($book['cover']['front'] ?? '');
    if ($id !== '' && $front !== '' && Storage::mediaPath($id, $front)) {
        return media_url($id, $front);
    }
    return theme_preview_url((string) ($book['theme'] ?? 'mandalas'));
}

function book_pages_done(array $book): int
{
    $count = 0;
    foreach ($book['pages'] ?? [] as $page) {
        if (($page['status'] ?? '') === 'done') {
            $count++;
        }
    }
    return $count;
}

function book_cover_full(array $book): ?string
{
    $id = (string) ($book['id'] ?? '');
    $front = (string) ($book['cover']['front'] ?? '');
    if ($id !== '' && $front !== '' && Storage::mediaPath($id, $front)) {
        return media_url($id, $front);
    }
    return null;
}
