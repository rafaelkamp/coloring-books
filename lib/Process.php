<?php
declare(strict_types=1);

final class Process
{
    public static function python(): string
    {
        $candidates = [
            PYTHON_BIN,
            'C:\\Python313\\python.exe',
            'C:\\Python311\\python.exe',
            'C:\\Users\\' . get_current_user() . '\\AppData\\Local\\Programs\\Python\\Python313\\python.exe',
            'C:\\Users\\' . get_current_user() . '\\AppData\\Local\\Programs\\Python\\Python312\\python.exe',
        ];
        foreach ($candidates as $path) {
            if (is_file($path)) {
                return $path;
            }
        }
        return 'python';
    }

    public static function createJob(string $bookId, string $mode, array $config, ?int $pageIndex = null): array
    {
        $jobId = 'j' . bin2hex(random_bytes(8));
        $dir = Storage::jobPath($jobId);
        if (!is_dir($dir) && !@mkdir($dir, 0777, true)) {
            throw new RuntimeException('Não foi possível criar a pasta do trabalho.');
        }
        $job = [
            'job_id' => $jobId,
            'mode' => $mode,
            'book_id' => $bookId,
            'book_dir' => Storage::bookPath($bookId),
            'status_path' => $dir . DIRECTORY_SEPARATOR . 'status.json',
            'cancel_path' => $dir . DIRECTORY_SEPARATOR . 'cancel.flag',
            'config' => $config,
            'page_index' => $pageIndex,
            'created_at' => gmdate('c'),
        ];
        if (!write_json($dir . DIRECTORY_SEPARATOR . 'job.json', $job)) {
            throw new RuntimeException('Não foi possível gravar o pedido de geração.');
        }
        $status = [
            'job_id' => $jobId,
            'book_id' => $bookId,
            'mode' => $mode,
            'state' => 'queued',
            'progress' => 0,
            'current' => 0,
            'total' => (int) ($config['page_count'] ?? 30),
            'message' => 'Preparando o ateliê...',
            'logs' => [],
            'started_at' => gmdate('c'),
            'updated_at' => gmdate('c'),
            'finished_at' => null,
            'pages' => [],
            'error' => null,
            'result' => [],
        ];
        write_json($dir . DIRECTORY_SEPARATOR . 'status.json', $status);
        return ['id' => $jobId, 'dir' => $dir];
    }

    public static function start(string $jobId): bool
    {
        if (!Storage::validId($jobId)) {
            return false;
        }
        if (!function_exists('popen')) {
            app_log('popen indisponível; não é possível iniciar o worker.');
            return false;
        }
        $dir = Storage::jobPath($jobId);
        $jobFile = $dir . DIRECTORY_SEPARATOR . 'job.json';
        if (!is_file($jobFile)) {
            return false;
        }
        $logFile = $dir . DIRECTORY_SEPARATOR . 'worker.log';
        $python = self::python();
        $worker = ENGINE_DIR . DIRECTORY_SEPARATOR . 'worker.py';

        // start /B destaca o processo e devolve o controle na hora.
        $cmd = 'start /B "" '
            . '"' . $python . '" '
            . '"' . $worker . '" '
            . '"' . $jobFile . '" '
            . '>> "' . $logFile . '" 2>&1';

        app_log('Iniciando worker: ' . $cmd);
        $handle = @popen($cmd, 'r');
        if (!is_resource($handle)) {
            app_log('popen falhou ao iniciar o worker.');
            return false;
        }
        pclose($handle);

        // Confere se o processo realmente saiu da fila em até 1,2 s.
        $deadline = microtime(true) + 1.2;
        while (microtime(true) < $deadline) {
            usleep(150000);
            $status = Storage::jobStatus($jobId);
            if ($status && ($status['state'] ?? 'queued') !== 'queued') {
                return true;
            }
        }
        return true;
    }

    public static function cancel(string $jobId): bool
    {
        if (!Storage::validId($jobId)) {
            return false;
        }
        $dir = Storage::jobPath($jobId);
        if (!is_dir($dir)) {
            return false;
        }
        $ok = @file_put_contents($dir . DIRECTORY_SEPARATOR . 'cancel.flag', '1') !== false;
        $status = Storage::jobStatus($jobId);
        if ($status) {
            $status['message'] = 'Cancelamento solicitado. Aguardando a página atual terminar...';
            $status['updated_at'] = gmdate('c');
            write_json($dir . DIRECTORY_SEPARATOR . 'status.json', $status);
        }
        return $ok;
    }

    /**
     * Roda um script do motor Python esperando a resposta (usado para
     * escrever a história antes de criar o livro).
     *
     * As opções vão para um arquivo JSON temporário, para que textos com
     * acentos e quebras de linha não se perca na linha de comando.
     */
    public static function runEngine(string $script, array $options = [], int $timeoutSeconds = 240): array
    {
        $path = ENGINE_DIR . DIRECTORY_SEPARATOR . $script;
        if (!is_file($path)) {
            return ['ok' => false, 'error' => 'Script do motor não encontrado: ' . $script];
        }

        $requestFile = TMP_DIR . DIRECTORY_SEPARATOR . 'request-' . bin2hex(random_bytes(6)) . '.json';
        if (!write_json($requestFile, $options)) {
            return ['ok' => false, 'error' => 'Não foi possível preparar o pedido para o motor.'];
        }

        $command = '"' . self::python() . '" "' . $path . '" --request "' . $requestFile . '"';
        $descriptors = [
            0 => ['pipe', 'r'],
            1 => ['pipe', 'w'],
            2 => ['pipe', 'w'],
        ];

        $process = @proc_open($command, $descriptors, $pipes);
        if (!is_resource($process)) {
            @unlink($requestFile);
            return ['ok' => false, 'error' => 'Não foi possível iniciar o motor Python. Verifique o caminho em config.php.'];
        }

        fclose($pipes[0]);
        stream_set_blocking($pipes[1], false);
        stream_set_blocking($pipes[2], false);

        $stdout = '';
        $stderr = '';
        $deadline = microtime(true) + $timeoutSeconds;
        while (true) {
            $stdout .= (string) stream_get_contents($pipes[1]);
            $stderr .= (string) stream_get_contents($pipes[2]);
            $status = proc_get_status($process);
            if (!$status['running']) {
                break;
            }
            if (microtime(true) > $deadline) {
                proc_terminate($process);
                proc_close($process);
                @unlink($requestFile);
                return ['ok' => false, 'error' => 'O motor demorou demais para responder. Tente novamente ou use um roteiro pronto.'];
            }
            usleep(120000);
        }

        $stdout .= (string) stream_get_contents($pipes[1]);
        $stderr .= (string) stream_get_contents($pipes[2]);
        fclose($pipes[1]);
        fclose($pipes[2]);
        proc_close($process);
        @unlink($requestFile);

        $decoded = json_decode(trim($stdout), true);
        if (!is_array($decoded)) {
            $message = trim($stderr) !== '' ? trim($stderr) : 'Resposta inesperada do motor Python.';
            app_log('Falha em ' . $script . ': ' . $message);
            return ['ok' => false, 'error' => mb_substr($message, 0, 400)];
        }
        if (empty($decoded['ok'])) {
            return ['ok' => false, 'error' => (string) ($decoded['error'] ?? 'O motor não conseguiu escrever a história.')];
        }
        return $decoded;
    }

    public static function workerLog(string $jobId): string
    {
        if (!Storage::validId($jobId)) {
            return '';
        }
        $file = Storage::jobPath($jobId) . DIRECTORY_SEPARATOR . 'worker.log';
        if (!is_file($file)) {
            return '';
        }
        $size = filesize($file) ?: 0;
        if ($size > 12000) {
            $fh = fopen($file, 'rb');
            if ($fh) {
                fseek($fh, -12000, SEEK_END);
                $data = fread($fh, 12000);
                fclose($fh);
                return is_string($data) ? $data : '';
            }
        }
        return (string) @file_get_contents($file);
    }

    public static function isWorkerAlive(string $jobId): bool
    {
        // Heurística: status atualizado nos últimos 90 s ou worker.log recente.
        $status = Storage::jobStatus($jobId);
        if ($status && in_array($status['state'] ?? '', ['done', 'error', 'cancelled'], true)) {
            return false;
        }
        $dir = Storage::jobPath($jobId);
        $statusFile = $dir . DIRECTORY_SEPARATOR . 'status.json';
        $logFile = $dir . DIRECTORY_SEPARATOR . 'worker.log';
        $latest = max(
            is_file($statusFile) ? (int) filemtime($statusFile) : 0,
            is_file($logFile) ? (int) filemtime($logFile) : 0
        );
        return $latest > time() - 90;
    }
}
