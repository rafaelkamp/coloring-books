<?php
declare(strict_types=1);

require_once __DIR__ . DIRECTORY_SEPARATOR . 'lib' . DIRECTORY_SEPARATOR . 'bootstrap.php';

$bookId = input_string('b');
$type = input_string('type', 'pdf');
$book = Storage::book($bookId);
if (!$book) {
    http_response_code(404);
    header('Content-Type: text/plain; charset=utf-8');
    echo 'Livro não encontrado.';
    exit;
}

$base = Storage::bookPath($bookId);
$slug = slugify((string) ($book['title'] ?? 'livro'));
$downloadName = $slug;
$path = null;
$contentType = 'application/octet-stream';

if ($type === 'pdf') {
    $rel = (string) ($book['pdf'] ?? 'livro.pdf');
    $path = Storage::mediaPath($bookId, $rel);
    $downloadName .= '.pdf';
    $contentType = 'application/pdf';
} elseif ($type === 'cover') {
    $rel = (string) ($book['cover']['front'] ?? 'capa.png');
    $path = Storage::mediaPath($bookId, $rel);
    $downloadName .= '-capa.png';
    $contentType = 'image/png';
} elseif ($type === 'wrap') {
    $rel = (string) ($book['cover']['wrap'] ?? '');
    $path = $rel !== '' ? Storage::mediaPath($bookId, $rel) : null;
    $downloadName .= '-capa-completa.png';
    $contentType = 'image/png';
} elseif ($type === 'roteiro') {
    $rel = (string) ($book['story_file'] ?? 'roteiro.txt');
    $path = Storage::mediaPath($bookId, $rel);
    $downloadName .= '-roteiro.txt';
    $contentType = 'text/plain; charset=utf-8';
} elseif ($type === 'zip') {
    $zipPath = TMP_DIR . DIRECTORY_SEPARATOR . 'pacote-' . $bookId . '.zip';
    $bookMtime = (int) @filemtime($base . DIRECTORY_SEPARATOR . 'book.json');
    if (!is_file($zipPath) || (int) @filemtime($zipPath) < $bookMtime) {
        if (!class_exists('ZipArchive')) {
            http_response_code(500);
            header('Content-Type: text/plain; charset=utf-8');
            echo 'A extensão ZIP do PHP não está habilitada.';
            exit;
        }
        @unlink($zipPath);
        $zip = new ZipArchive();
        if ($zip->open($zipPath, ZipArchive::CREATE | ZipArchive::OVERWRITE) !== true) {
            http_response_code(500);
            header('Content-Type: text/plain; charset=utf-8');
            echo 'Não foi possível criar o pacote ZIP.';
            exit;
        }
        $zip->addEmptyDir('paginas');
        foreach (glob($base . DIRECTORY_SEPARATOR . 'images' . DIRECTORY_SEPARATOR . '*.png') ?: [] as $image) {
            $zip->addFile($image, 'paginas/' . basename($image));
        }
        // Livros com história: os desenhos sem texto, para colorir à vontade.
        $drawings = glob($base . DIRECTORY_SEPARATOR . 'desenhos' . DIRECTORY_SEPARATOR . '*.png') ?: [];
        if ($drawings) {
            $zip->addEmptyDir('desenhos');
            foreach ($drawings as $drawing) {
                $zip->addFile($drawing, 'desenhos/' . basename($drawing));
            }
        }
        foreach (['capa.png' => 'capa.png', 'capa_para_capa.png' => 'capa-completa.png'] as $source => $dest) {
            $file = $base . DIRECTORY_SEPARATOR . $source;
            if (is_file($file)) {
                $zip->addFile($file, $dest);
            }
        }
        $pdf = $base . DIRECTORY_SEPARATOR . (string) ($book['pdf'] ?? 'livro.pdf');
        if (is_file($pdf)) {
            $zip->addFile($pdf, $slug . '.pdf');
        }
        $roteiro = $base . DIRECTORY_SEPARATOR . (string) ($book['story_file'] ?? 'roteiro.txt');
        if (is_file($roteiro)) {
            $zip->addFile($roteiro, 'roteiro.txt');
        }
        $readme = "ATELIÊ DE COLORIR\n=================\n\n"
            . ($book['title'] ?? 'Meu livro de colorir') . "\n"
            . 'Tema: ' . ($book['theme_name'] ?? '') . "\n"
            . 'Páginas: ' . (int) ($book['page_count'] ?? 0) . "\n"
            . 'Formato: ' . ($book['size_label'] ?? '') . "\n\n"
            . "O que vem neste pacote:\n"
            . "- paginas/: cada desenho em PNG, 300 DPI, preto e branco.\n"
            . ($drawings ? "- desenhos/: os mesmos desenhos, sem o texto da história.\n" : '')
            . ($roteiro ? "- roteiro.txt: o texto e as notas de ilustração do conto.\n" : '')
            . "- " . $slug . ".pdf: arquivo pronto para impressão.\n"
            . "- capa.png: capa frontal.\n"
            . "- capa-completa.png: contracapa + lombada + capa (quando disponível).\n\n"
            . "Dica de impressão: use papel sulfite 75g ou superior, imprima em\n"
            . "qualidade alta e escolha 'ajustar à página'. Uma página por folha\n"
            . "evita que a cor atravesse para o desenho seguinte.\n";
        $zip->addFromString('LEIA-ME.txt', $readme);
        $zip->close();
    }
    if (!is_file($zipPath)) {
        http_response_code(500);
        header('Content-Type: text/plain; charset=utf-8');
        echo 'Pacote ZIP não encontrado.';
        exit;
    }
    $path = $zipPath;
    $downloadName .= '-pacote.zip';
    $contentType = 'application/zip';
} else {
    http_response_code(400);
    header('Content-Type: text/plain; charset=utf-8');
    echo 'Tipo de download inválido.';
    exit;
}

if (!$path || !is_file($path)) {
    http_response_code(404);
    header('Content-Type: text/plain; charset=utf-8');
    echo 'Arquivo ainda não disponível.';
    exit;
}

header('Content-Type: ' . $contentType);
header('Content-Length: ' . (string) filesize($path));
header('Content-Disposition: attachment; filename="' . $downloadName . '"');
header('X-Content-Type-Options: nosniff');
header('Cache-Control: private, max-age=0');
readfile($path);
