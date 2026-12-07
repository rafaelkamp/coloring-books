<?php
declare(strict_types=1);

require_once __DIR__ . DIRECTORY_SEPARATOR . 'lib' . DIRECTORY_SEPARATOR . 'bootstrap.php';

$action = input_string('action');

/** Monta a configuração do worker a partir dos dados do livro. */
function book_job_config(array $book): array
{
    $provider = (string) ($book['provider'] ?? 'local');
    $settings = settings();
    $apiKey = (string) ($settings['api_keys'][$provider] ?? '');

    return [
        'book_id' => (string) ($book['id'] ?? ''),
        'title' => (string) ($book['title'] ?? 'Meu Livro de Colorir'),
        'subtitle' => (string) ($book['subtitle'] ?? ''),
        'author' => (string) ($book['author'] ?? ''),
        'blurb' => (string) ($book['blurb'] ?? ''),
        'theme' => (string) ($book['theme'] ?? 'mandalas'),
        'book_type' => (string) ($book['book_type'] ?? 'coloring'),
        'story_mode' => (string) ($book['story_mode'] ?? ''),
        'story_text' => (string) ($book['story_text'] ?? ''),
        'page_count' => (int) ($book['page_count'] ?? 30),
        'page_size' => (string) ($book['page_size'] ?? '8.5x11'),
        'line_style' => (string) ($book['line_style'] ?? 'enhanced'),
        'provider' => $provider,
        'api_key' => $apiKey,
        'seed' => (int) ($book['seed'] ?? random_int(100000, 999999999)),
        'allow_fallback' => true,
        'cover_mode' => (string) ($book['cover_mode'] ?? 'auto'),
        'include_title_page' => (bool) ($book['include_title_page'] ?? true),
        'include_belongs_page' => (bool) ($book['include_belongs_page'] ?? true),
    ];
}

function active_job_for_book(string $bookId): ?array
{
    $status = Storage::latestJobForBook($bookId);
    if (!$status) {
        return null;
    }
    $state = (string) ($status['state'] ?? '');
    if (!in_array($state, ['queued', 'running'], true)) {
        return null;
    }
    $jobId = (string) ($status['job_id'] ?? '');
    if ($jobId !== '' && !Process::isWorkerAlive($jobId) && (int) (strtotime((string) ($status['updated_at'] ?? '')) ?: 0) < time() - 180) {
        return null;
    }
    return $status;
}

function job_payload(array $status, ?array $book): array
{
    $pages = [];
    foreach ($book['pages'] ?? [] as $page) {
        if (($page['status'] ?? '') !== 'done') {
            continue;
        }
        $pages[] = [
            'index' => (int) ($page['index'] ?? 0),
            'thumb' => media_url((string) $book['id'], (string) ($page['thumb'] ?? '')),
            'file' => media_url((string) $book['id'], (string) ($page['file'] ?? '')),
            'provider_label' => (string) ($page['provider_label'] ?? ''),
            'fallback' => !empty($page['fallback_reason']),
            'story_text' => (string) ($page['story_text'] ?? ''),
        ];
    }

    $coverThumb = null;
    $thumb = (string) ($book['cover']['thumb'] ?? '');
    if ($book && $thumb !== '' && Storage::mediaPath((string) $book['id'], $thumb)) {
        $coverThumb = media_url((string) $book['id'], $thumb);
    }

    return [
        'job' => [
            'id' => (string) ($status['job_id'] ?? ''),
            'state' => (string) ($status['state'] ?? ''),
            'progress' => (float) ($status['progress'] ?? 0),
            'current' => (int) ($status['current'] ?? 0),
            'total' => (int) ($status['total'] ?? 0),
            'message' => (string) ($status['message'] ?? ''),
            'error' => $status['error'] ?? null,
            'logs' => array_slice($status['logs'] ?? [], -8),
            'updated_at' => $status['updated_at'] ?? null,
        ],
        'book' => $book ? [
            'id' => (string) $book['id'],
            'status' => (string) ($book['status'] ?? ''),
            'pages_done' => book_pages_done($book),
            'page_count' => (int) ($book['page_count'] ?? 0),
            'cover_thumb' => $coverThumb,
            'has_pdf' => (string) ($book['pdf'] ?? '') !== '',
            'has_cover' => (string) ($book['cover']['front'] ?? '') !== '',
        ] : null,
        'pages' => $pages,
    ];
}

try {
    switch ($action) {
        case 'generate-story':
            if (!is_post()) {
                json_response(['ok' => false, 'error' => 'Método não permitido.'], 405);
            }
            require_csrf_json();
            $prompt = mb_substr(input_string('prompt'), 0, 4000);
            $themeKey = input_string('theme', 'mandalas');
            $themes = Storage::themes();
            if (!isset($themes[$themeKey])) {
                $themeKey = 'mandalas';
            }
            $provider = input_string('provider', 'local');
            if (!isset(Storage::providers()[$provider])) {
                $provider = 'local';
            }
            $settings = settings();
            $apiKey = (string) ($settings['api_keys'][$provider] ?? '');

            if ($provider !== 'local' && $apiKey === '' && Storage::providers()[$provider]['needs_key']) {
                json_response([
                    'ok' => false,
                    'error' => 'Esse modo precisa de uma chave configurada em Ajustes.',
                ], 400);
            }

            if ($prompt === '') {
                json_response([
                    'ok' => false,
                    'error' => 'Escreva o que você quer que a história conte.',
                ], 400);
            }

            $useAi = $provider !== 'local';
            $result = Process::runEngine('story.py', [
                'mode' => $useAi ? 'ai' : 'local',
                'prompt' => $prompt,
                'theme' => $themeKey,
                'theme_name' => (string) ($themes[$themeKey]['name_pt'] ?? $themeKey),
                'provider' => $provider,
                'api_key' => $apiKey,
                'pages' => 10,
            ], $useAi ? 240 : 60);

            if (empty($result['ok'])) {
                json_response([
                    'ok' => false,
                    'error' => (string) ($result['error'] ?? 'Não foi possível escrever a história.'),
                ], 502);
            }

            json_response([
                'ok' => true,
                'text' => (string) ($result['text'] ?? ''),
                'story' => $result['story'] ?? [],
                'message' => $useAi
                    ? 'Pronto! Confira o roteiro e ajuste o que quiser antes de criar o livro.'
                    : 'Escolhemos um conto pronto do nosso acervo. Edite à vontade antes de criar o livro.',
            ]);

        case 'status':
            $bookId = input_string('book');
            $jobId = input_string('job');
            $book = $bookId !== '' ? Storage::book($bookId) : null;
            if (!$book && $jobId === '') {
                json_response(['ok' => false, 'error' => 'Livro não encontrado.'], 404);
            }

            $status = null;
            if ($jobId !== '' && Storage::validId($jobId)) {
                $status = Storage::jobStatus($jobId);
            }
            if (!$status && $book) {
                $lastJob = (string) ($book['last_job'] ?? '');
                if ($lastJob !== '') {
                    $status = Storage::jobStatus($lastJob);
                }
                if (!$status) {
                    $status = Storage::latestJobForBook((string) $book['id']);
                }
            }
            if (!$status) {
                json_response([
                    'ok' => true,
                    'job' => null,
                    'book' => $book ? [
                        'id' => (string) $book['id'],
                        'status' => (string) ($book['status'] ?? ''),
                        'pages_done' => book_pages_done($book),
                        'page_count' => (int) ($book['page_count'] ?? 0),
                        'cover_thumb' => book_cover_thumb($book),
                        'has_pdf' => (string) ($book['pdf'] ?? '') !== '',
                        'has_cover' => (string) ($book['cover']['front'] ?? '') !== '',
                    ] : null,
                    'pages' => [],
                ]);
            }
            json_response(['ok' => true] + job_payload($status, $book));

        case 'overview':
            $out = [];
            foreach (Storage::listBooks() as $book) {
                $status = (string) ($book['status'] ?? '');
                if (!in_array($status, ['queued', 'generating'], true)) {
                    continue;
                }
                $jobStatus = Storage::latestJobForBook((string) $book['id']);
                $progress = (int) ($jobStatus['progress'] ?? 0);
                if ($status === 'generating' && $progress <= 0) {
                    $done = book_pages_done($book);
                    $total = max(1, (int) ($book['page_count'] ?? 1));
                    $progress = (int) round($done / $total * 100);
                }
                $out[] = [
                    'id' => (string) $book['id'],
                    'status' => $status,
                    'progress' => max(0, min(100, $progress)),
                    'pages_done' => book_pages_done($book),
                    'page_count' => (int) ($book['page_count'] ?? 0),
                ];
            }
            json_response(['ok' => true, 'books' => $out]);

        case 'cancel':
            if (!is_post()) {
                json_response(['ok' => false, 'error' => 'Método não permitido.'], 405);
            }
            require_csrf_json();
            $jobId = input_string('job');
            if ($jobId === '' || !Storage::validId($jobId)) {
                json_response(['ok' => false, 'error' => 'Trabalho inválido.'], 400);
            }
            $status = Storage::jobStatus($jobId);
            if (!$status) {
                json_response(['ok' => false, 'error' => 'Trabalho não encontrado.'], 404);
            }
            if (!in_array((string) ($status['state'] ?? ''), ['queued', 'running'], true)) {
                json_response(['ok' => false, 'error' => 'Este trabalho já foi concluído.'], 409);
            }
            Process::cancel($jobId);
            json_response(['ok' => true, 'message' => 'Cancelamento solicitado.']);

        case 'regenerate':
            if (!is_post()) {
                json_response(['ok' => false, 'error' => 'Método não permitido.'], 405);
            }
            require_csrf_json();
            $bookId = input_string('book');
            $book = Storage::book($bookId);
            if (!$book) {
                json_response(['ok' => false, 'error' => 'Livro não encontrado.'], 404);
            }
            if (active_job_for_book($bookId)) {
                json_response(['ok' => false, 'error' => 'Já existe uma geração em andamento para este livro.'], 409);
            }
            $index = input_int('page');
            $total = (int) ($book['page_count'] ?? 0);
            if ($index < 1 || $index > $total) {
                json_response(['ok' => false, 'error' => 'Página inválida.'], 400);
            }
            $config = book_job_config($book);
            $job = Process::createJob($bookId, 'page', $config, $index);
            $book['status'] = 'generating';
            $book['last_job'] = $job['id'];
            Storage::saveBook($bookId, $book);
            if (!Process::start($job['id'])) {
                $book['status'] = 'ready';
                Storage::saveBook($bookId, $book);
                json_response(['ok' => false, 'error' => 'Não foi possível iniciar o processo de geração. Verifique o caminho do Python em config.php.'], 500);
            }
            json_response(['ok' => true, 'job' => $job['id'], 'message' => 'Regenerando a página ' . $index . '...']);

        case 'cover':
            if (!is_post()) {
                json_response(['ok' => false, 'error' => 'Método não permitido.'], 405);
            }
            require_csrf_json();
            $bookId = input_string('book');
            $book = Storage::book($bookId);
            if (!$book) {
                json_response(['ok' => false, 'error' => 'Livro não encontrado.'], 404);
            }
            if (active_job_for_book($bookId)) {
                json_response(['ok' => false, 'error' => 'Aguarde a geração atual terminar.'], 409);
            }
            $job = Process::createJob($bookId, 'cover', book_job_config($book));
            $book['status'] = 'generating';
            $book['last_job'] = $job['id'];
            Storage::saveBook($bookId, $book);
            if (!Process::start($job['id'])) {
                $book['status'] = 'ready';
                Storage::saveBook($bookId, $book);
                json_response(['ok' => false, 'error' => 'Não foi possível iniciar a capa.'], 500);
            }
            json_response(['ok' => true, 'job' => $job['id'], 'message' => 'Criando uma nova capa...']);

        case 'pdf':
            if (!is_post()) {
                json_response(['ok' => false, 'error' => 'Método não permitido.'], 405);
            }
            require_csrf_json();
            $bookId = input_string('book');
            $book = Storage::book($bookId);
            if (!$book) {
                json_response(['ok' => false, 'error' => 'Livro não encontrado.'], 404);
            }
            if (active_job_for_book($bookId)) {
                json_response(['ok' => false, 'error' => 'Aguarde a geração atual terminar.'], 409);
            }
            $job = Process::createJob($bookId, 'pdf', book_job_config($book));
            $book['last_job'] = $job['id'];
            Storage::saveBook($bookId, $book);
            if (!Process::start($job['id'])) {
                json_response(['ok' => false, 'error' => 'Não foi possível remontar o PDF.'], 500);
            }
            json_response(['ok' => true, 'job' => $job['id'], 'message' => 'Remontando o PDF...']);

        case 'resume':
            if (!is_post()) {
                json_response(['ok' => false, 'error' => 'Método não permitido.'], 405);
            }
            require_csrf_json();
            $bookId = input_string('book');
            $book = Storage::book($bookId);
            if (!$book) {
                json_response(['ok' => false, 'error' => 'Livro não encontrado.'], 404);
            }
            if (active_job_for_book($bookId)) {
                json_response(['ok' => false, 'error' => 'Este livro já está sendo gerado.'], 409);
            }
            $job = Process::createJob($bookId, 'book', book_job_config($book));
            $book['status'] = 'generating';
            $book['last_job'] = $job['id'];
            Storage::saveBook($bookId, $book);
            if (!Process::start($job['id'])) {
                $book['status'] = 'error';
                Storage::saveBook($bookId, $book);
                json_response(['ok' => false, 'error' => 'Não foi possível retomar a geração.'], 500);
            }
            json_response(['ok' => true, 'job' => $job['id'], 'message' => 'Retomando de onde parou...']);

        case 'delete':
            if (!is_post()) {
                json_response(['ok' => false, 'error' => 'Método não permitido.'], 405);
            }
            require_csrf_json();
            $bookId = input_string('book');
            $book = Storage::book($bookId);
            if (!$book) {
                json_response(['ok' => false, 'error' => 'Livro não encontrado.'], 404);
            }
            if (active_job_for_book($bookId)) {
                json_response(['ok' => false, 'error' => 'Cancele a geração antes de excluir o livro.'], 409);
            }
            if (!Storage::deleteBook($bookId)) {
                json_response(['ok' => false, 'error' => 'Não foi possível excluir todos os arquivos do livro.'], 500);
            }
            json_response(['ok' => true, 'message' => 'Livro excluído.', 'redirect' => 'index.php']);

        default:
            json_response(['ok' => false, 'error' => 'Ação desconhecida.'], 400);
    }
} catch (Throwable $exception) {
    app_log('Erro na API (' . $action . '): ' . $exception->getMessage());
    json_response(['ok' => false, 'error' => 'Ocorreu um erro inesperado: ' . $exception->getMessage()], 500);
}
