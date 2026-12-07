<?php
declare(strict_types=1);

final class Storage
{
    private static ?array $settingsCache = null;
    private static ?array $themesCache = null;

    public static function validId(string $id): bool
    {
        return (bool) preg_match('/^[A-Za-z0-9_-]{4,64}$/', $id);
    }

    public static function bookPath(string $id): string
    {
        return BOOKS_DIR . DIRECTORY_SEPARATOR . $id;
    }

    public static function jobPath(string $id): string
    {
        return JOBS_DIR . DIRECTORY_SEPARATOR . $id;
    }

    public static function settings(): array
    {
        if (self::$settingsCache !== null) {
            return self::$settingsCache;
        }
        $defaults = [
            'provider' => 'local',
            'api_keys' => [
                'pollinations_key' => '',
                'horde' => '',
                'huggingface' => '',
                'replicate' => '',
            ],
            'default_page_size' => '8.5x11',
            'default_pages' => 30,
            'default_line_style' => 'enhanced',
            'allow_fallback' => true,
            'cover_mode' => 'auto',
            'author_name' => '',
        ];
        $saved = read_json(DATA_DIR . DIRECTORY_SEPARATOR . 'settings.json', []);
        $settings = array_replace_recursive($defaults, is_array($saved) ? $saved : []);
        $settings['api_keys'] = array_replace($defaults['api_keys'], is_array($settings['api_keys'] ?? null) ? $settings['api_keys'] : []);
        self::$settingsCache = $settings;
        return $settings;
    }

    public static function saveSettings(array $settings): bool
    {
        $current = self::settings();
        $allowed = [
            'provider', 'default_page_size', 'default_pages', 'default_line_style',
            'allow_fallback', 'cover_mode', 'author_name',
        ];
        $merged = $current;
        foreach ($allowed as $key) {
            if (array_key_exists($key, $settings)) {
                $merged[$key] = $settings[$key];
            }
        }
        $keys = is_array($settings['api_keys'] ?? null) ? $settings['api_keys'] : [];
        foreach (array_keys($current['api_keys']) as $provider) {
            if (array_key_exists($provider, $keys)) {
                $merged['api_keys'][$provider] = trim((string) $keys[$provider]);
            }
        }
        self::$settingsCache = $merged;
        return write_json(DATA_DIR . DIRECTORY_SEPARATOR . 'settings.json', $merged);
    }

    public static function themes(): array
    {
        if (self::$themesCache !== null) {
            return self::$themesCache;
        }
        $themes = read_json(ENGINE_DIR . DIRECTORY_SEPARATOR . 'themes.json', []);
        self::$themesCache = is_array($themes) ? $themes : [];
        return self::$themesCache;
    }

    public static function theme(string $key): ?array
    {
        $themes = self::themes();
        return $themes[$key] ?? null;
    }

    public static function pageSizes(): array
    {
        return [
            '8.5x11' => [
                'label' => '8,5 × 11"',
                'short' => 'Carta',
                'description' => 'O mais vendido na Amazon KDP',
                'pixels' => [2550, 3300],
            ],
            '8x10' => [
                'label' => '8 × 10"',
                'short' => 'Livro',
                'description' => 'Ótimo equilíbrio entre área e portabilidade',
                'pixels' => [2400, 3000],
            ],
            '6x9' => [
                'label' => '6 × 9"',
                'short' => 'Bolso',
                'description' => 'Compacto, fácil de imprimir em casa',
                'pixels' => [1800, 2700],
            ],
            '8.25x8.25' => [
                'label' => '8,25 × 8,25"',
                'short' => 'Quadrado',
                'description' => 'Formato quadrado para mandalas',
                'pixels' => [2475, 2475],
            ],
        ];
    }

    public static function lineStyles(): array
    {
        return [
            'enhanced' => [
                'label' => 'Equilibrado',
                'description' => 'Traços nítidos com bom espaço para colorir.',
            ],
            'standard' => [
                'label' => 'Traço forte',
                'description' => 'Contornos mais grossos, ideais para iniciantes.',
            ],
            'detailed' => [
                'label' => 'Traço delicado',
                'description' => 'Linhas mais finas, com mais leveza nos detalhes.',
            ],
        ];
    }

    public static function providers(): array
    {
        return [
            'local' => [
                'label' => 'Padrões locais',
                'badge' => 'Recomendado',
                'needs_key' => false,
                'free' => true,
                'speed' => 'Instantâneo',
                'description' => 'Desenhos decorativos criados no seu computador, sem internet, sem marca d’água e sem espera.',
                'note' => 'Ideal para começar. Estilo ornamental e geométrico.',
            ],
            'pollinations' => [
                'label' => 'Pollinations grátis',
                'badge' => 'Grátis',
                'needs_key' => false,
                'free' => true,
                'speed' => '~45 s por página',
                'description' => 'Arte generativa gratuita. Tem limite de uma imagem a cada 45 segundos e pode incluir marca d’água.',
                'note' => 'Bom para testar. A marca d’água pode aparecer na arte final.',
            ],
            'horde' => [
                'label' => 'AI Horde',
                'badge' => 'Grátis',
                'needs_key' => false,
                'free' => true,
                'speed' => '1–3 min por página',
                'description' => 'Rede colaborativa gratuita. Entra na fila e gera arte limpa, mas em resolução menor.',
                'note' => 'Paciência é recompensada: a fila pode demorar alguns minutos.',
            ],
            'pollinations_key' => [
                'label' => 'Pollinations com chave',
                'badge' => 'Chave',
                'needs_key' => true,
                'free' => false,
                'speed' => 'Rápido',
                'description' => 'Arte limpa e rápida com uma chave da Pollinations. Requer conta no serviço.',
                'note' => 'Configure a chave em Ajustes.',
            ],
            'huggingface' => [
                'label' => 'Hugging Face',
                'badge' => 'Token',
                'needs_key' => true,
                'free' => false,
                'speed' => 'Variável',
                'description' => 'Modelos FLUX e SDXL via Inference API. Requer token com permissão de imagem.',
                'note' => 'Configure o token em Ajustes.',
            ],
            'replicate' => [
                'label' => 'Replicate',
                'badge' => 'Pago',
                'needs_key' => true,
                'free' => false,
                'speed' => 'Variável',
                'description' => 'Modelos profissionais com cobrança por uso. Requer token da Replicate.',
                'note' => 'Configure o token em Ajustes.',
            ],
        ];
    }

    public static function provider(string $key): ?array
    {
        return self::providers()[$key] ?? null;
    }

    public static function listBooks(): array
    {
        $books = [];
        foreach (glob(BOOKS_DIR . DIRECTORY_SEPARATOR . '*', GLOB_ONLYDIR) ?: [] as $dir) {
            $file = $dir . DIRECTORY_SEPARATOR . 'book.json';
            if (!is_file($file)) {
                continue;
            }
            $book = read_json($file, []);
            if (!$book || empty($book['id'])) {
                continue;
            }
            $books[] = $book;
        }
        usort($books, static function (array $a, array $b): int {
            return strcmp((string) ($b['created_at'] ?? ''), (string) ($a['created_at'] ?? ''));
        });
        return $books;
    }

    public static function book(string $id): ?array
    {
        if (!self::validId($id)) {
            return null;
        }
        $file = self::bookPath($id) . DIRECTORY_SEPARATOR . 'book.json';
        if (!is_file($file)) {
            return null;
        }
        $book = read_json($file, []);
        return $book ?: null;
    }

    public static function saveBook(string $id, array $book): bool
    {
        if (!self::validId($id)) {
            return false;
        }
        $book['updated_at'] = gmdate('c');
        return write_json(self::bookPath($id) . DIRECTORY_SEPARATOR . 'book.json', $book);
    }

    public static function deleteBook(string $id): bool
    {
        if (!self::validId($id)) {
            return false;
        }
        $dir = self::bookPath($id);
        if (!is_dir($dir)) {
            return false;
        }
        // Remove jobs associados
        foreach (glob(JOBS_DIR . DIRECTORY_SEPARATOR . '*', GLOB_ONLYDIR) ?: [] as $jobDir) {
            $job = read_json($jobDir . DIRECTORY_SEPARATOR . 'job.json', []);
            if (($job['book_id'] ?? '') === $id) {
                self::deleteDirectory($jobDir);
            }
        }
        @unlink(TMP_DIR . DIRECTORY_SEPARATOR . 'pacote-' . $id . '.zip');
        return self::deleteDirectory($dir);
    }

    public static function deleteDirectory(string $dir): bool
    {
        $real = realpath($dir);
        $root = realpath(DATA_DIR);
        if (!$real || !$root || strncmp($real, $root . DIRECTORY_SEPARATOR, strlen($root) + 1) !== 0) {
            return false;
        }
        $items = new RecursiveIteratorIterator(
            new RecursiveDirectoryIterator($real, FilesystemIterator::SKIP_DOTS),
            RecursiveIteratorIterator::CHILD_FIRST
        );
        foreach ($items as $item) {
            if ($item->isDir()) {
                @rmdir($item->getPathname());
            } else {
                @unlink($item->getPathname());
            }
        }
        return @rmdir($real);
    }

    public static function jobStatus(string $id): ?array
    {
        if (!self::validId($id)) {
            return null;
        }
        $file = self::jobPath($id) . DIRECTORY_SEPARATOR . 'status.json';
        if (!is_file($file)) {
            return null;
        }
        $status = read_json($file, []);
        return $status ?: null;
    }

    public static function jobConfig(string $id): ?array
    {
        if (!self::validId($id)) {
            return null;
        }
        $file = self::jobPath($id) . DIRECTORY_SEPARATOR . 'job.json';
        if (!is_file($file)) {
            return null;
        }
        $job = read_json($file, []);
        return $job ?: null;
    }

    public static function latestJobForBook(string $bookId): ?array
    {
        $best = null;
        $bestTime = 0;
        foreach (glob(JOBS_DIR . DIRECTORY_SEPARATOR . '*', GLOB_ONLYDIR) ?: [] as $dir) {
            $job = read_json($dir . DIRECTORY_SEPARATOR . 'job.json', []);
            if (($job['book_id'] ?? '') !== $bookId) {
                continue;
            }
            $statusFile = $dir . DIRECTORY_SEPARATOR . 'status.json';
            if (!is_file($statusFile)) {
                continue;
            }
            $mtime = filemtime($statusFile) ?: 0;
            if ($mtime > $bestTime) {
                $bestTime = $mtime;
                $best = read_json($statusFile, []);
            }
        }
        return $best ?: null;
    }

    public static function mediaPath(string $bookId, string $file): ?string
    {
        if (!self::validId($bookId)) {
            return null;
        }
        $base = realpath(self::bookPath($bookId));
        if (!$base) {
            return null;
        }
        $file = str_replace(['/', '\\'], DIRECTORY_SEPARATOR, $file);
        if (str_contains($file, '..') || str_starts_with($file, DIRECTORY_SEPARATOR)) {
            return null;
        }
        $candidate = realpath($base . DIRECTORY_SEPARATOR . $file);
        if (!$candidate || !is_file($candidate)) {
            return null;
        }
        $prefix = $base . DIRECTORY_SEPARATOR;
        if (strncmp($candidate, $prefix, strlen($prefix)) !== 0) {
            return null;
        }
        return $candidate;
    }

    public static function bookSize(string $id): int
    {
        $dir = self::bookPath($id);
        if (!is_dir($dir)) {
            return 0;
        }
        $total = 0;
        foreach (new RecursiveIteratorIterator(new RecursiveDirectoryIterator($dir, FilesystemIterator::SKIP_DOTS)) as $file) {
            if ($file->isFile()) {
                $total += (int) $file->getSize();
            }
        }
        return $total;
    }
}
