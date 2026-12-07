<?php
declare(strict_types=1);
?>
</main>

<footer class="site-footer">
    <div class="shell footer-inner">
        <div class="footer-brand">
            <span class="footer-mark" aria-hidden="true">✿</span>
            <div>
                <strong><?= e(APP_NAME) ?></strong>
                <p>Um cantinho tranquilo para criar, colorir e presentear.</p>
            </div>
        </div>
        <div class="footer-links">
            <a href="index.php">Meus livros</a>
            <a href="create.php">Criar livro</a>
            <a href="settings.php">Ajustes</a>
        </div>
        <p class="footer-note">Seus arquivos ficam no seu computador. Nada é enviado para a nuvem.</p>
    </div>
</footer>

<div class="toast-region" id="toast-region" aria-live="polite"></div>

<script src="<?= e(asset('assets/js/app.js')) ?>" defer></script>
</body>
</html>
