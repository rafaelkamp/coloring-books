<?php
declare(strict_types=1);

require_once __DIR__ . DIRECTORY_SEPARATOR . 'lib' . DIRECTORY_SEPARATOR . 'bootstrap.php';

$bookId = input_string('b');
$file = input_string('f');
$path = Storage::mediaPath($bookId, $file);
if (!$path) {
    http_response_code(404);
    header('Content-Type: text/plain; charset=utf-8');
    echo 'Imagem não encontrada.';
    exit;
}

$extension = strtolower(pathinfo($path, PATHINFO_EXTENSION));
$types = [
    'png' => 'image/png',
    'jpg' => 'image/jpeg',
    'jpeg' => 'image/jpeg',
    'webp' => 'image/webp',
];
if (!isset($types[$extension])) {
    http_response_code(403);
    header('Content-Type: text/plain; charset=utf-8');
    echo 'Formato não permitido.';
    exit;
}

$mtime = (int) filemtime($path);
$etag = '"' . md5($bookId . '|' . $file . '|' . $mtime) . '"';
if (($_SERVER['HTTP_IF_NONE_MATCH'] ?? '') === $etag) {
    http_response_code(304);
    exit;
}

header('Content-Type: ' . $types[$extension]);
header('Content-Length: ' . (string) filesize($path));
header('Cache-Control: public, max-age=3600');
header('ETag: ' . $etag);
header('Last-Modified: ' . gmdate('D, d M Y H:i:s', $mtime) . ' GMT');
readfile($path);
