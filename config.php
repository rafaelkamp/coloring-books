<?php
declare(strict_types=1);

/**
 * Configuração geral do Ateliê de Colorir.
 *
 * Ajuste PYTHON_BIN se o Python estiver instalado em outro caminho.
 */

const APP_NAME    = 'Ateliê de Colorir';
const APP_TAGLINE = 'Transforme ideias em livros de colorir prontos para imprimir.';
const APP_VERSION = '1.0.0';

const APP_ROOT   = __DIR__;
const ENGINE_DIR = APP_ROOT . DIRECTORY_SEPARATOR . 'engine';
const DATA_DIR   = APP_ROOT . DIRECTORY_SEPARATOR . 'data';
const BOOKS_DIR  = DATA_DIR . DIRECTORY_SEPARATOR . 'books';
const JOBS_DIR   = DATA_DIR . DIRECTORY_SEPARATOR . 'jobs';
const TMP_DIR    = DATA_DIR . DIRECTORY_SEPARATOR . 'tmp';

// Python 3.12 com Pillow, OpenCV, ReportLab e Requests.
const PYTHON_BIN = 'C:\\Python312\\python.exe';

const MAX_PAGES = 60;
const MIN_PAGES = 4;

date_default_timezone_set('America/Sao_Paulo');

foreach ([DATA_DIR, BOOKS_DIR, JOBS_DIR, TMP_DIR] as $dir) {
    if (!is_dir($dir)) {
        @mkdir($dir, 0777, true);
    }
}
