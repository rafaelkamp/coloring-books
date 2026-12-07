<?php
declare(strict_types=1);

/**
 * Ajuda do PHP para ler e validar roteiros de história.
 *
 * A leitura completa (com texto e notas de ilustração) é feita pelo motor
 * Python, em engine/story.py. Aqui ficam apenas as operações leves usadas
 * pela interface: contar páginas, descobrir o título e mostrar o modelo.
 */
final class Story
{
    private static ?array $cache = null;

    public static function template(): array
    {
        if (self::$cache !== null) {
            return self::$cache;
        }
        $file = ENGINE_DIR . DIRECTORY_SEPARATOR . 'story_template.json';
        $data = is_file($file) ? read_json($file, []) : [];
        self::$cache = [
            'prompt' => (string) ($data['prompt'] ?? ''),
            'example' => (string) ($data['example'] ?? ''),
        ];
        return self::$cache;
    }

    public static function promptTemplate(): string
    {
        return (string) (self::template()['prompt'] ?? '');
    }

    public static function example(): string
    {
        return (string) (self::template()['example'] ?? '');
    }

    /** Quantas páginas "Página X" o roteiro tem. */
    public static function pageCount(string $text): int
    {
        if (trim($text) === '') {
            return 0;
        }
        // A mesma expressão usada em engine/story.py, para que a contagem
        // da tela e a contagem do motor nunca discordem.
        // O modificador "u" é essencial: sem ele "Página" não casaria com "Pá".
        $count = preg_match_all(
            '/^[ \t]*(?:#{1,6}[ \t]*)?(?:[-*•][ \t]*)?(?:\*+|_+)?[ \t]*'
            . 'p[áa]gina[ \t]+(\d{1,2})[ \t]*(?:\*+|_+)?[ \t]*(?::)?[ \t]*(?:\*+|_+)?[ \t]*$/imu',
            $text
        );
        return (int) $count;
    }

    /** O roteiro já vem no formato de páginas? */
    public static function hasPages(string $text): bool
    {
        return self::pageCount($text) >= 2;
    }

    /** Primeira linha útil do roteiro: normalmente é o título. */
    public static function title(string $text): string
    {
        foreach (preg_split('/\R/', $text) ?: [] as $line) {
            $line = trim($line);
            if ($line === '') {
                continue;
            }
            if (preg_match('/^(p[áa]gina\s+\d|texto\s+d[ao]|notas?\s+d[ae]|mensagem\s+educativa|fim)/iu', $line)) {
                return '';
            }
            $clean = preg_replace('/^[ \t]*(?:#{1,6}[ \t]*)?(?:[-*•][ \t]*)?(?:\*+|_+)?[ \t]*/u', '', $line) ?? $line;
            $clean = preg_replace('/(?:\*+|_+)[ \t]*$/u', '', $clean) ?? $clean;
            $clean = trim($clean, " \t-–—:");
            if (mb_strlen($clean) > 2 && mb_strlen($clean) <= 120) {
                return $clean;
            }
            return '';
        }
        return '';
    }
}
