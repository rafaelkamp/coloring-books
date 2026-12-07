/* ==========================================================================
   Ateliê de Colorir — interações da interface
   ========================================================================== */
(function () {
    'use strict';

    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const CSRF = csrfMeta ? csrfMeta.getAttribute('content') : '';
    const toastRegion = document.getElementById('toast-region');

    /* ----------------------------------------------------------------------
       Utilidades
       ---------------------------------------------------------------------- */
    function toast(message, type) {
        if (!toastRegion) {
            return;
        }
        const el = document.createElement('div');
        el.className = 'toast' + (type === 'error' ? ' is-error' : '');
        el.setAttribute('role', 'status');
        el.textContent = message;
        toastRegion.appendChild(el);
        window.setTimeout(function () {
            el.style.opacity = '0';
            el.style.transform = 'translateY(8px)';
            el.style.transition = 'opacity .25s ease, transform .25s ease';
            window.setTimeout(function () {
                el.remove();
            }, 280);
        }, 4200);
    }

    async function postAction(action, data) {
        const body = new URLSearchParams(Object.assign({ action: action }, data || {}));
        const response = await fetch('api.php', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8',
                'X-CSRF-Token': CSRF,
                'Accept': 'application/json'
            },
            body: body.toString()
        });
        let payload = null;
        try {
            payload = await response.json();
        } catch (error) {
            throw new Error('Resposta inesperada do servidor.');
        }
        if (!response.ok || !payload || !payload.ok) {
            throw new Error((payload && payload.error) || 'Não foi possível concluir a ação.');
        }
        return payload;
    }

    async function getStatus(bookId, jobId) {
        const params = new URLSearchParams({ action: 'status', book: bookId });
        if (jobId) {
            params.set('job', jobId);
        }
        const response = await fetch('api.php?' + params.toString(), {
            headers: { 'Accept': 'application/json' }
        });
        if (!response.ok) {
            throw new Error('Não foi possível consultar o progresso.');
        }
        return response.json();
    }

    function escapeHtml(value) {
        return String(value == null ? '' : value)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function setBusy(button, busy, label) {
        if (!button) {
            return;
        }
        if (busy) {
            if (!button.dataset.originalLabel) {
                button.dataset.originalLabel = button.innerHTML;
            }
            button.disabled = true;
            button.classList.add('is-disabled');
            if (label) {
                button.textContent = label;
            }
        } else {
            button.disabled = false;
            button.classList.remove('is-disabled');
            if (button.dataset.originalLabel) {
                button.innerHTML = button.dataset.originalLabel;
            }
        }
    }

    function confirmDialog(options) {
        const opts = Object.assign({
            title: 'Confirmar',
            message: '',
            confirmLabel: 'Confirmar',
            cancelLabel: 'Voltar',
            danger: false
        }, options || {});

        return new Promise(function (resolve) {
            const overlay = document.createElement('div');
            overlay.className = 'modal is-open';
            overlay.innerHTML =
                '<div class="modal-dialog confirm-dialog" role="dialog" aria-modal="true" aria-label="' + escapeHtml(opts.title) + '">' +
                    '<div class="modal-head">' +
                        '<h3>' + escapeHtml(opts.title) + '</h3>' +
                        '<button class="modal-close" type="button" data-confirm-cancel aria-label="Fechar">×</button>' +
                    '</div>' +
                    '<div class="confirm-body">' +
                        '<p>' + escapeHtml(opts.message) + '</p>' +
                        '<div class="confirm-actions">' +
                            '<button class="btn btn-ghost" type="button" data-confirm-cancel>' + escapeHtml(opts.cancelLabel) + '</button>' +
                            '<button class="btn ' + (opts.danger ? 'btn-danger' : 'btn-accent') + '" type="button" data-confirm-ok>' + escapeHtml(opts.confirmLabel) + '</button>' +
                        '</div>' +
                    '</div>' +
                '</div>';
            document.body.appendChild(overlay);
            document.body.style.overflow = 'hidden';

            const okButton = overlay.querySelector('[data-confirm-ok]');
            okButton.focus();

            function finish(result) {
                overlay.remove();
                document.body.style.overflow = '';
                document.removeEventListener('keydown', onKey);
                resolve(result);
            }

            function onKey(event) {
                if (event.key === 'Escape') {
                    event.preventDefault();
                    finish(false);
                }
            }

            overlay.addEventListener('click', function (event) {
                if (event.target === overlay) {
                    finish(false);
                    return;
                }
                if (event.target.closest('[data-confirm-cancel]')) {
                    finish(false);
                } else if (event.target.closest('[data-confirm-ok]')) {
                    finish(true);
                }
            });
            document.addEventListener('keydown', onKey);
        });
    }

    /* ----------------------------------------------------------------------
       Página inicial — acompanhar livros em criação e excluir
       ---------------------------------------------------------------------- */
    const progressCards = Array.prototype.slice.call(document.querySelectorAll('.book-progress[data-book]'));
    if (progressCards.length) {
        const tracked = progressCards.map(function (el) {
            return el.getAttribute('data-book');
        });
        let pollTimer = null;
        let hasReloaded = false;

        const pollOverview = async function () {
            if (document.hidden || hasReloaded) {
                return;
            }
            let payload = null;
            try {
                const response = await fetch('api.php?action=overview', { headers: { 'Accept': 'application/json' } });
                payload = await response.json();
            } catch (error) {
                return;
            }
            if (!payload || !payload.ok) {
                return;
            }
            const current = {};
            (payload.books || []).forEach(function (book) {
                current[book.id] = book;
            });

            tracked.forEach(function (id) {
                const card = document.querySelector('.book-progress[data-book="' + id + '"]');
                if (!card) {
                    return;
                }
                const data = current[id];
                if (!data) {
                    if (!hasReloaded) {
                        hasReloaded = true;
                        window.setTimeout(function () { window.location.reload(); }, 900);
                    }
                    return;
                }
                const fill = card.querySelector('.progress-fill');
                const count = card.querySelector('.book-progress-count');
                if (fill) {
                    fill.classList.toggle('is-indeterminate', data.progress <= 0);
                    fill.style.width = Math.max(3, data.progress) + '%';
                }
                if (count) {
                    count.textContent = data.pages_done + '/' + data.page_count;
                }
            });
        };

        pollTimer = window.setInterval(pollOverview, 7000);
        document.addEventListener('visibilitychange', function () {
            if (!document.hidden) {
                pollOverview();
            }
        });
    }

    document.addEventListener('click', async function (event) {
        const deleteButton = event.target.closest('.js-delete-book');
        if (!deleteButton) {
            return;
        }
        const bookId = deleteButton.getAttribute('data-book');
        const title = deleteButton.getAttribute('data-title') || 'este livro';
        const confirmed = await confirmDialog({
            title: 'Excluir livro?',
            message: 'O PDF, a capa e todas as páginas de “' + title + '” serão apagados do seu computador. Não dá para desfazer.',
            confirmLabel: 'Excluir',
            danger: true
        });
        if (!confirmed) {
            return;
        }
        setBusy(deleteButton, true, 'Excluindo...');
        try {
            const result = await postAction('delete', { book: bookId });
            toast(result.message || 'Livro excluído.');
            const card = deleteButton.closest('.book-card');
            if (card) {
                card.style.opacity = '0';
                card.style.transform = 'translateY(8px)';
                card.style.transition = 'opacity .25s ease, transform .25s ease';
                window.setTimeout(function () { card.remove(); }, 260);
            }
            window.setTimeout(function () { window.location.reload(); }, 700);
        } catch (error) {
            toast(error.message, 'error');
            setBusy(deleteButton, false);
        }
    });

    /* ----------------------------------------------------------------------
       Criar livro — resumo ao vivo
       ---------------------------------------------------------------------- */
    const createForm = document.getElementById('create-form');
    if (createForm) {
        const titleInput = document.getElementById('title');
        const pageRange = document.getElementById('page_count');
        const pageCountValue = document.getElementById('page-count-value');
        const summaryTitle = document.getElementById('summary-cover-title');
        const summaryTheme = document.getElementById('summary-theme');
        const summaryPages = document.getElementById('summary-pages');
        const summaryType = document.getElementById('summary-type');
        const summarySize = document.getElementById('summary-size');
        const summaryStyle = document.getElementById('summary-style');
        const summaryProvider = document.getElementById('summary-provider');
        const summaryTime = document.getElementById('summary-time');
        const summaryCover = document.getElementById('summary-cover-img');
        const themeGrid = document.getElementById('theme-grid');
        const filterButtons = Array.prototype.slice.call(document.querySelectorAll('.filter-chip'));

        /* ---------------- Livro com história ---------------- */
        const storySection = document.getElementById('section-historia');
        const storyText = document.getElementById('story-text');
        const storyStatus = document.getElementById('story-status');
        const storyStatusText = document.getElementById('story-status-text');
        const storyCountValue = document.getElementById('story-count-value');
        const fieldPageCount = document.getElementById('field-page-count');
        const fieldStoryCount = document.getElementById('field-story-count');
        const btnStoryExample = document.getElementById('btn-story-example');
        const btnStoryAi = document.getElementById('btn-story-ai');
        const btnStoryClear = document.getElementById('btn-story-clear');
        const btnCopyTemplate = document.getElementById('btn-copy-template');
        const storyExample = document.getElementById('story-example');
        const templateText = document.getElementById('story-template-text');

        function selectedRadio(name) {
            return createForm.querySelector('input[name="' + name + '"]:checked');
        }

        function countStoryPages(text) {
            const matches = String(text || '').match(/^\s*(?:#{1,6}\s*)?(?:\*+|_+)?\s*p[áa]gina\s+\d{1,2}\b/gim);
            return matches ? matches.length : 0;
        }

        function isStoryMode() {
            const radio = selectedRadio('book_type');
            return radio ? radio.value === 'story' : false;
        }

        function updateStoryStatus() {
            if (!storyText) {
                return 0;
            }
            const value = storyText.value.trim();
            const pages = countStoryPages(value);
            const hasScript = pages >= 2;

            if (storyCountValue) {
                storyCountValue.textContent = pages + (pages === 1 ? ' página' : ' páginas');
            }

            if (storyStatus && storyStatusText) {
                storyStatus.classList.remove('is-ready', 'is-pending', 'is-empty');
                if (hasScript) {
                    storyStatus.classList.add('is-ready');
                    storyStatusText.textContent = 'Roteiro com ' + pages + ' páginas. Pronto para criar o livro!';
                } else if (value !== '') {
                    storyStatus.classList.add('is-pending');
                    storyStatusText.textContent = 'Vamos escrever a história a partir deste pedido (10 páginas).';
                } else {
                    storyStatus.classList.add('is-empty');
                    storyStatusText.textContent = 'Cole um roteiro ou escreva um pedido para a história.';
                }
            }

            if (btnStoryAi) {
                btnStoryAi.disabled = hasScript;
                btnStoryAi.title = hasScript ? 'Você já colou um roteiro pronto.' : '';
            }
            return pages;
        }

        function updateStoryMode() {
            const story = isStoryMode();
            if (storySection) {
                storySection.hidden = !story;
            }
            if (fieldPageCount) {
                fieldPageCount.hidden = story;
            }
            if (fieldStoryCount) {
                fieldStoryCount.hidden = !story;
            }
            if (pageRange) {
                pageRange.disabled = story;
            }
            if (summaryType) {
                summaryType.textContent = story ? 'Livro com história' : 'Desenhos para colorir';
            }
            updateStoryStatus();
        }

        if (storyText) {
            storyText.addEventListener('input', function () {
                const pages = updateStoryStatus();
                if (summaryPages) {
                    if (isStoryMode()) {
                        summaryPages.textContent = pages > 0 ? pages + ' páginas' : 'a definir';
                    }
                }
            });
        }

        if (btnStoryExample && storyExample) {
            btnStoryExample.addEventListener('click', function () {
                storyText.value = storyExample.innerHTML;
                updateStoryStatus();
                if (summaryPages) {
                    summaryPages.textContent = countStoryPages(storyText.value) + ' páginas';
                }
                toast('Exemplo de roteiro colocado no campo. Edite à vontade.');
            });
        }

        if (btnStoryClear && storyText) {
            btnStoryClear.addEventListener('click', function () {
                storyText.value = '';
                updateStoryStatus();
                storyText.focus();
            });
        }

        if (btnCopyTemplate && templateText) {
            btnCopyTemplate.addEventListener('click', async function () {
                const text = templateText.textContent || '';
                try {
                    if (navigator.clipboard && navigator.clipboard.writeText) {
                        await navigator.clipboard.writeText(text);
                    } else {
                        const area = document.createElement('textarea');
                        area.value = text;
                        area.style.position = 'fixed';
                        area.style.opacity = '0';
                        document.body.appendChild(area);
                        area.select();
                        document.execCommand('copy');
                        area.remove();
                    }
                    toast('Modelo de roteiro copiado.');
                } catch (error) {
                    toast('Não foi possível copiar. Selecione o texto à mão.', 'error');
                }
            });
        }

        if (btnStoryAi && storyText) {
            btnStoryAi.addEventListener('click', async function () {
                const request = storyText.value.trim();
                if (request === '') {
                    toast('Escreva o que você quer que a história conte.', 'error');
                    storyText.focus();
                    return;
                }
                const themeRadio = selectedRadio('theme');
                const providerRadio = selectedRadio('provider');
                setBusy(btnStoryAi, true, 'Escrevendo...');
                try {
                    const result = await postAction('generate-story', {
                        prompt: request,
                        theme: themeRadio ? themeRadio.value : 'mandalas',
                        provider: providerRadio ? providerRadio.value : 'local'
                    });
                    storyText.value = result.text || '';
                    const pages = updateStoryStatus();
                    if (summaryPages) {
                        summaryPages.textContent = pages + ' páginas';
                    }
                    toast(result.message || 'História pronta!');
                } catch (error) {
                    toast(error.message, 'error');
                }
                setBusy(btnStoryAi, false);
            });
        }

        function themeTitleFallback() {
            const selected = selectedRadio('theme');
            if (!selected) {
                return 'Meu livro de colorir';
            }
            const card = selected.closest('.theme-card');
            const nameEl = card ? card.querySelector('.theme-card-body strong') : null;
            return (nameEl ? nameEl.textContent.trim() : 'Meu livro') + ' para Colorir';
        }

        function humanDuration(seconds) {
            if (seconds < 50) {
                return 'Menos de 1 minuto';
            }
            const minutes = Math.round(seconds / 60);
            if (minutes < 60) {
                return 'Cerca de ' + minutes + ' min';
            }
            const hours = Math.floor(minutes / 60);
            const rest = minutes % 60;
            return 'Cerca de ' + hours + 'h' + (rest ? ' ' + rest + 'min' : '');
        }

        function updateSummary() {
            const themeRadio = selectedRadio('theme');
            if (themeRadio) {
                const card = themeRadio.closest('.theme-card');
                const nameEl = card ? card.querySelector('.theme-card-body strong') : null;
                const key = themeRadio.value;
                if (nameEl && summaryTheme) {
                    summaryTheme.textContent = nameEl.textContent.trim();
                }
                if (summaryCover) {
                    summaryCover.src = 'assets/img/themes/' + encodeURIComponent(key) + '.png';
                }
            }

            const title = titleInput && titleInput.value.trim() !== '' ? titleInput.value.trim() : themeTitleFallback();
            if (summaryTitle) {
                summaryTitle.textContent = title;
            }

            const pages = pageRange ? parseInt(pageRange.value, 10) || 30 : 30;
            if (pageCountValue) {
                pageCountValue.textContent = pages;
            }
            if (summaryPages) {
                if (isStoryMode()) {
                    const storyPages = countStoryPages(storyText ? storyText.value : '');
                    summaryPages.textContent = storyPages > 0 ? storyPages + ' páginas' : 'a definir';
                } else {
                    summaryPages.textContent = pages + ' desenhos';
                }
            }

            const sizeRadio = selectedRadio('page_size');
            if (sizeRadio && summarySize) {
                const sizeCard = sizeRadio.closest('.choice-card');
                summarySize.textContent = sizeCard ? sizeCard.getAttribute('data-label') : sizeRadio.value;
            }

            const styleRadio = selectedRadio('line_style');
            if (styleRadio && summaryStyle) {
                const styleCard = styleRadio.closest('.choice-card');
                summaryStyle.textContent = styleCard ? styleCard.getAttribute('data-label') : styleRadio.value;
            }

            const providerRadio = selectedRadio('provider');
            let speed = 2;
            let isLocal = false;
            if (providerRadio && summaryProvider) {
                const providerCard = providerRadio.closest('.provider-card');
                summaryProvider.textContent = providerCard ? providerCard.getAttribute('data-label') : providerRadio.value;
                speed = providerCard ? parseInt(providerCard.getAttribute('data-speed'), 10) || 2 : 2;
                isLocal = providerRadio.value === 'local';
            }
            if (summaryTime) {
                const overhead = isLocal ? 4 : 30;
                summaryTime.textContent = isLocal
                    ? 'Pronto em menos de 1 minuto, sem internet.'
                    : humanDuration(pages * speed + overhead) + ' · pode variar com a fila do serviço.';
            }
        }

        if (pageRange) {
            pageRange.addEventListener('input', updateSummary);
        }
        if (titleInput) {
            titleInput.addEventListener('input', updateSummary);
        }
        Array.prototype.slice.call(createForm.querySelectorAll('input[type="radio"]')).forEach(function (radio) {
            radio.addEventListener('change', updateSummary);
        });

        // Ao trocar o tipo de livro, mostra a seção da história e o resumo.
        Array.prototype.slice.call(createForm.querySelectorAll('input[name="book_type"]')).forEach(function (radio) {
            radio.addEventListener('change', function () {
                Array.prototype.slice.call(document.querySelectorAll('.type-card')).forEach(function (card) {
                    card.classList.toggle('is-active', card.getAttribute('data-type') === radio.value);
                });
                updateStoryMode();
                updateSummary();
            });
        });
        let lastThemeDefault = themeTitleFallback();
        if (themeGrid) {
            themeGrid.addEventListener('change', function () {
                const newDefault = themeTitleFallback();
                if (titleInput) {
                    const current = titleInput.value.trim();
                    if (current === '' || current === lastThemeDefault) {
                        titleInput.value = newDefault;
                    }
                }
                lastThemeDefault = newDefault;
                updateSummary();
            });
        }

        filterButtons.forEach(function (button) {
            button.addEventListener('click', function () {
                const filter = button.getAttribute('data-filter');
                filterButtons.forEach(function (other) {
                    other.classList.toggle('is-active', other === button);
                });
                Array.prototype.slice.call(document.querySelectorAll('.theme-card')).forEach(function (card) {
                    const category = card.getAttribute('data-category') || '';
                    card.style.display = filter === 'all' || category === filter ? '' : 'none';
                });
            });
        });

        createForm.addEventListener('submit', function (event) {
            if (titleInput && titleInput.value.trim().length < 2) {
                event.preventDefault();
                toast('Dê um nome ao seu livro antes de continuar.', 'error');
                titleInput.focus();
                return;
            }
            if (isStoryMode() && storyText && storyText.value.trim() === '') {
                event.preventDefault();
                toast('Escreva a história (ou peça para a IA criar) antes de continuar.', 'error');
                storyText.focus();
                return;
            }
            const submitButton = document.getElementById('create-submit');
            if (submitButton) {
                setBusy(submitButton, true, 'Preparando o ateliê...');
            }
        });

        updateStoryMode();
        updateSummary();
    }

    /* ----------------------------------------------------------------------
       Página do livro — progresso ao vivo
       ---------------------------------------------------------------------- */
    const bookProgress = document.getElementById('book-progress');
    if (bookProgress) {
        const bookId = bookProgress.getAttribute('data-book');
        const initialJob = bookProgress.getAttribute('data-job') || '';
        let currentJob = initialJob;
        let finished = false;
        let failures = 0;
        let lastLogs = '';
        const percentEl = document.getElementById('progress-percent');
        const fillEl = document.getElementById('progress-fill');
        const messageEl = document.getElementById('progress-message');
        const subEl = document.getElementById('progress-sub');
        const logsEl = document.getElementById('progress-logs');
        const placeholder = document.getElementById('live-placeholder');
        const grid = document.getElementById('pages-grid');
        const countLabel = document.getElementById('page-count-label');

        function appendPage(page) {
            if (!grid || grid.querySelector('.page-card[data-index="' + page.index + '"]')) {
                return;
            }
            const article = document.createElement('article');
            article.className = 'page-card';
            article.setAttribute('data-index', String(page.index));
            article.setAttribute('data-file', page.file);
            article.setAttribute('data-thumb', page.thumb);
            article.setAttribute('data-provider', page.provider_label || '');
            if (page.story_text) {
                article.setAttribute('data-story-text', page.story_text);
            }
            article.innerHTML =
                '<span class="page-index">' + String(page.index).padStart(2, '0') + '</span>' +
                '<img src="' + escapeHtml(page.thumb) + '" alt="Página ' + page.index + '" loading="lazy">' +
                '<div class="page-hover">' +
                    '<button class="btn btn-soft js-view-page" type="button">Ampliar</button>' +
                    '<button class="btn btn-soft js-regen-page" type="button" data-page="' + page.index + '">Regenerar</button>' +
                '</div>' +
                (page.fallback ? '<span class="page-provider" title="Gerado pelo motor local porque a IA falhou">reserva</span>' : '');
            if (placeholder && placeholder.parentNode === grid) {
                grid.insertBefore(article, placeholder);
            } else {
                grid.appendChild(article);
            }
        }

        function updateFromStatus(payload) {
            if (!payload || !payload.ok) {
                return;
            }
            const job = payload.job;
            const book = payload.book;
            if (!job) {
                return;
            }
            currentJob = job.id || currentJob;
            const progress = Math.max(0, Math.min(100, Number(job.progress) || 0));
            if (percentEl) {
                percentEl.textContent = Math.round(progress) + '%';
            }
            if (fillEl) {
                fillEl.classList.toggle('is-indeterminate', progress <= 0);
                fillEl.style.width = Math.max(1, progress) + '%';
            }
            if (messageEl && job.message) {
                messageEl.textContent = job.message;
            }
            if (subEl && book) {
                subEl.textContent = book.pages_done + ' de ' + book.page_count + ' desenhos prontos';
            }
            if (logsEl && Array.isArray(job.logs)) {
                const text = job.logs.join('\n');
                if (text !== lastLogs) {
                    lastLogs = text;
                    logsEl.textContent = text;
                    logsEl.scrollTop = logsEl.scrollHeight;
                }
            }
            if (Array.isArray(payload.pages)) {
                payload.pages.forEach(appendPage);
                if (countLabel) {
                    countLabel.textContent = payload.pages.length;
                }
            }

            const state = String(job.state || '');
            if (state === 'done' || state === 'error' || state === 'cancelled') {
                finished = true;
                window.setTimeout(function () { window.location.reload(); }, 900);
            }
        }

        const poll = async function () {
            if (document.hidden || finished) {
                return;
            }
            try {
                const payload = await getStatus(bookId, currentJob);
                failures = 0;
                updateFromStatus(payload);
            } catch (error) {
                failures += 1;
                if (failures >= 4 && messageEl) {
                    messageEl.textContent = 'Não conseguimos falar com o servidor. Verifique se o Apache continua rodando.';
                }
            }
        };

        window.setInterval(poll, 2800);
        document.addEventListener('visibilitychange', function () {
            if (!document.hidden) {
                poll();
            }
        });
    }

    /* ----------------------------------------------------------------------
       Ações dos botões da página do livro
       ---------------------------------------------------------------------- */
    document.addEventListener('click', async function (event) {
        const cancelButton = event.target.closest('#btn-cancel-job');
        if (cancelButton) {
            const jobId = cancelButton.getAttribute('data-job');
            if (!jobId) {
                return;
            }
            const confirmed = await confirmDialog({
                title: 'Cancelar a geração?',
                message: 'Os desenhos já prontos ficam salvos e você pode continuar depois de onde parou.',
                confirmLabel: 'Cancelar geração',
                cancelLabel: 'Continuar criando',
                danger: true
            });
            if (!confirmed) {
                return;
            }
            setBusy(cancelButton, true, 'Cancelando...');
            try {
                const result = await postAction('cancel', { job: jobId });
                toast(result.message || 'Cancelamento solicitado.');
            } catch (error) {
                toast(error.message, 'error');
                setBusy(cancelButton, false);
            }
            return;
        }

        const resumeButton = event.target.closest('#btn-resume');
        if (resumeButton) {
            setBusy(resumeButton, true, 'Retomando...');
            try {
                const result = await postAction('resume', { book: resumeButton.getAttribute('data-book') || bookIdFromProgress() });
                toast(result.message || 'Retomando a geração...');
                window.setTimeout(function () { window.location.reload(); }, 900);
            } catch (error) {
                toast(error.message, 'error');
                setBusy(resumeButton, false);
            }
            return;
        }

        const coverButton = event.target.closest('#btn-regen-cover');
        if (coverButton) {
            const bookId = coverButton.getAttribute('data-book');
            const confirmed = await confirmDialog({
                title: 'Criar uma nova capa?',
                message: 'A capa atual será substituída por uma nova composição com o mesmo título e tema.',
                confirmLabel: 'Criar nova capa'
            });
            if (!confirmed) {
                return;
            }
            setBusy(coverButton, true, 'Criando capa...');
            try {
                const result = await postAction('cover', { book: bookId });
                toast(result.message || 'Criando uma nova capa...');
                window.setTimeout(function () { window.location.reload(); }, 1200);
            } catch (error) {
                toast(error.message, 'error');
                setBusy(coverButton, false);
            }
            return;
        }

        const pdfButton = event.target.closest('#btn-rebuild-pdf');
        if (pdfButton) {
            setBusy(pdfButton, true, 'Remontando...');
            try {
                const result = await postAction('pdf', { book: pdfButton.getAttribute('data-book') });
                toast(result.message || 'Remontando o PDF...');
                window.setTimeout(function () { window.location.reload(); }, 2200);
            } catch (error) {
                toast(error.message, 'error');
                setBusy(pdfButton, false);
            }
            return;
        }

        const regenButton = event.target.closest('.js-regen-page');
        if (regenButton) {
            const pageNumber = regenButton.getAttribute('data-page');
            const grid = document.getElementById('pages-grid');
            const bookId = grid ? grid.getAttribute('data-book') : '';
            const confirmed = await confirmDialog({
                title: 'Regenerar a página ' + pageNumber + '?',
                message: 'Uma nova versão deste desenho será criada e o PDF será atualizado. A página atual será substituída.',
                confirmLabel: 'Regenerar página'
            });
            if (!confirmed) {
                return;
            }
            setBusy(regenButton, true, '...');
            try {
                const result = await postAction('regenerate', { book: bookId, page: pageNumber });
                toast(result.message || 'Regenerando a página...');
                window.setTimeout(function () { window.location.reload(); }, 900);
            } catch (error) {
                toast(error.message, 'error');
                setBusy(regenButton, false);
            }
            return;
        }

        const deleteButton = event.target.closest('#btn-delete-book');
        if (deleteButton) {
            const title = deleteButton.getAttribute('data-title') || 'este livro';
            const confirmed = await confirmDialog({
                title: 'Excluir este livro?',
                message: 'Todos os arquivos de “' + title + '” serão apagados do seu computador. Não dá para desfazer.',
                confirmLabel: 'Excluir livro',
                danger: true
            });
            if (!confirmed) {
                return;
            }
            setBusy(deleteButton, true, 'Excluindo...');
            try {
                const result = await postAction('delete', { book: deleteButton.getAttribute('data-book') });
                toast(result.message || 'Livro excluído.');
                window.setTimeout(function () {
                    window.location.href = result.redirect || 'index.php';
                }, 600);
            } catch (error) {
                toast(error.message, 'error');
                setBusy(deleteButton, false);
            }
        }
    });

    function bookIdFromProgress() {
        const progress = document.getElementById('book-progress');
        return progress ? progress.getAttribute('data-book') : '';
    }

    /* ----------------------------------------------------------------------
       Modal de visualização das páginas
       ---------------------------------------------------------------------- */
    const pageModal = document.getElementById('page-modal');
    if (pageModal) {
        const modalImage = document.getElementById('modal-image');
        const modalTitle = document.getElementById('modal-title');
        const modalStoryText = document.getElementById('modal-story-text');
        const prevButton = document.getElementById('modal-prev');
        const nextButton = document.getElementById('modal-next');
        let currentIndex = -1;

        function pageCards() {
            return Array.prototype.slice.call(document.querySelectorAll('#pages-grid .page-card[data-file]'));
        }

        function showPage(index) {
            const cards = pageCards();
            if (!cards.length) {
                return;
            }
            currentIndex = (index + cards.length) % cards.length;
            const card = cards[currentIndex];
            const pageNumber = card.getAttribute('data-index') || String(currentIndex + 1);
            const file = card.getAttribute('data-file');
            modalImage.src = file;
            modalImage.alt = 'Página ' + pageNumber;
            modalTitle.textContent = 'Página ' + pageNumber + ' de ' + cards.length;
            if (modalStoryText) {
                const story = card.getAttribute('data-story-text') || '';
                modalStoryText.textContent = story;
                modalStoryText.hidden = story === '';
            }
            pageModal.hidden = false;
            pageModal.classList.add('is-open');
            document.body.style.overflow = 'hidden';
        }

        function closeModal() {
            pageModal.classList.remove('is-open');
            pageModal.hidden = true;
            document.body.style.overflow = '';
            modalImage.src = '';
            if (modalStoryText) {
                modalStoryText.textContent = '';
                modalStoryText.hidden = true;
            }
        }

        document.addEventListener('click', function (event) {
            const viewButton = event.target.closest('.js-view-page');
            if (viewButton) {
                const card = viewButton.closest('.page-card');
                const cards = pageCards();
                showPage(cards.indexOf(card));
                return;
            }
            if (event.target === pageModal || event.target.closest('#modal-close')) {
                closeModal();
            } else if (event.target.closest('#modal-prev')) {
                showPage(currentIndex - 1);
            } else if (event.target.closest('#modal-next')) {
                showPage(currentIndex + 1);
            }
        });

        document.addEventListener('keydown', function (event) {
            if (pageModal.hidden) {
                return;
            }
            if (event.key === 'Escape') {
                closeModal();
            } else if (event.key === 'ArrowLeft') {
                showPage(currentIndex - 1);
            } else if (event.key === 'ArrowRight') {
                showPage(currentIndex + 1);
            }
        });
    }
})();
