(function () {
    const storageKey = 'meusistema-tema';
    const root = document.documentElement;

    function temaInicial() {
        try {
            const salvo = localStorage.getItem(storageKey);
            if (salvo === 'light' || salvo === 'dark') return salvo;
        } catch (error) {
            // O tema ainda funciona quando o armazenamento estiver bloqueado.
        }
        return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    }

    function aplicarTema(tema) {
        root.dataset.theme = tema;
        const botao = document.querySelector('.theme-toggle');
        if (botao) {
            const escuro = tema === 'dark';
            botao.innerHTML = escuro
                ? '<svg class="ui-icon" viewBox="0 0 24 24"><path d="M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm0-14v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>'
                : '<svg class="ui-icon" viewBox="0 0 24 24"><path d="M20 15a8 8 0 0 1-11-11 9 9 0 1 0 11 11Z"/></svg>';
            botao.title = escuro ? 'Ativar modo claro' : 'Ativar modo escuro';
            botao.setAttribute('aria-label', botao.title);
        }
    }

    aplicarTema(temaInicial());

    document.addEventListener('DOMContentLoaded', function () {
        const sidebar = document.querySelector('.app-sidebar');
        const sidebarToggle = document.querySelector('.sidebar-mobile-toggle');
        const sidebarDesktopToggle = document.querySelector('.sidebar-desktop-toggle');
        const sidebarBackdrop = document.querySelector('.sidebar-backdrop');
        const sidebarPreferenceKey = 'ncinterno-menu-recolhido';

        function definirSidebar(aberta) {
            document.body.classList.toggle('sidebar-open', aberta);
            if (sidebarToggle) {
                sidebarToggle.setAttribute('aria-expanded', String(aberta));
                sidebarToggle.setAttribute('aria-label', aberta ? 'Fechar menu' : 'Abrir menu');
            }
        }

        if (sidebar && sidebarToggle) {
            sidebarToggle.addEventListener('click', function () {
                definirSidebar(!document.body.classList.contains('sidebar-open'));
            });
            if (sidebarBackdrop) {
                sidebarBackdrop.addEventListener('click', function () { definirSidebar(false); });
            }
            sidebar.querySelectorAll('a').forEach(function (link) {
                link.addEventListener('click', function () {
                    if (window.innerWidth <= 900) definirSidebar(false);
                });
            });
            document.addEventListener('keydown', function (event) {
                if (event.key === 'Escape') definirSidebar(false);
            });
            window.addEventListener('resize', function () {
                if (window.innerWidth > 900) definirSidebar(false);
            });
        }

        function definirSidebarDesktop(recolhida, salvar) {
            document.body.classList.toggle('sidebar-collapsed', recolhida);
            if (sidebar) {
                sidebar.querySelectorAll('a[data-label]').forEach(function (link) {
                    if (recolhida) link.title = link.dataset.label;
                    else link.removeAttribute('title');
                });
            }
            if (sidebarDesktopToggle) {
                sidebarDesktopToggle.classList.toggle('is-collapsed', recolhida);
                sidebarDesktopToggle.setAttribute('aria-expanded', String(!recolhida));
                sidebarDesktopToggle.setAttribute(
                    'aria-label',
                    recolhida ? 'Expandir menu' : 'Recolher menu'
                );
                sidebarDesktopToggle.title = recolhida ? 'Expandir menu' : 'Recolher menu';
            }
            if (salvar) {
                try {
                    localStorage.setItem(sidebarPreferenceKey, recolhida ? '1' : '0');
                } catch (error) {
                    // Mantém o controle funcional mesmo sem armazenamento local.
                }
            }
        }

        if (sidebar && sidebarDesktopToggle) {
            let recolhida = false;
            try {
                recolhida = localStorage.getItem(sidebarPreferenceKey) === '1';
            } catch (error) {
                recolhida = false;
            }
            definirSidebarDesktop(recolhida, false);
            sidebarDesktopToggle.addEventListener('click', function () {
                definirSidebarDesktop(
                    !document.body.classList.contains('sidebar-collapsed'),
                    true
                );
            });
        }

        document.querySelectorAll('.inline-edit-row').forEach(function (linha) {
            const botaoEditar = linha.querySelector('.inline-edit-toggle');
            const exibicoes = linha.querySelectorAll('.inline-edit-display');
            if (!botaoEditar) return;

            function definirEdicao(ativa) {
                linha.classList.toggle('is-editing', ativa);
                botaoEditar.textContent = ativa ? 'Cancelar' : 'Editar';
                botaoEditar.setAttribute('aria-pressed', String(ativa));
                if (!ativa) {
                    const controle = linha.querySelector('.inline-edit-control[form]');
                    const formulario = controle && controle.form;
                    if (formulario) formulario.reset();
                }
            }

            botaoEditar.addEventListener('click', function () {
                definirEdicao(!linha.classList.contains('is-editing'));
            });
            exibicoes.forEach(function (exibicao) {
                exibicao.tabIndex = 0;
                exibicao.title = 'Clique para editar';
                exibicao.addEventListener('click', function () { definirEdicao(true); });
                exibicao.addEventListener('keydown', function (event) {
                    if (event.key === 'Enter' || event.key === ' ') {
                        event.preventDefault();
                        definirEdicao(true);
                    }
                });
            });
        });

        let botao = document.querySelector('.theme-toggle');
        if (!botao) {
            botao = document.createElement('button');
            botao.type = 'button';
            botao.className = 'theme-toggle theme-toggle-floating';
            document.body.appendChild(botao);
        }
        botao.addEventListener('click', function () {
            const tema = root.dataset.theme === 'dark' ? 'light' : 'dark';
            aplicarTema(tema);
            try {
                localStorage.setItem(storageKey, tema);
            } catch (error) {
                // Ignora somente a persistência quando ela não estiver disponível.
            }
        });
        aplicarTema(root.dataset.theme || temaInicial());

        const loginForm = document.getElementById('loginForm');
        if (loginForm) {
            loginForm.addEventListener('submit', function () {
                try {
                    sessionStorage.setItem('ncinterno-som-apos-login', '1');
                } catch (error) {
                    // O aviso continua funcionando nas próximas atualizações.
                }
            });
        }

        document.querySelectorAll('.kanban-scroll-shell').forEach(function (shell) {
            const area = shell.querySelector('.kanban-scroll-area');
            const anterior = shell.querySelector('.kanban-scroll-button.prev');
            const proxima = shell.querySelector('.kanban-scroll-button.next');
            if (!area) return;
            const barra = document.createElement('div');
            barra.className = 'kanban-top-scroll';
            barra.tabIndex = 0;
            barra.setAttribute('aria-label', 'Rolagem horizontal do Kanban');
            const largura = document.createElement('div');
            barra.append(largura);
            shell.prepend(barra);
            function ajustarBarra() {
                largura.style.width = area.scrollWidth + 'px';
                barra.scrollLeft = area.scrollLeft;
                atualizarRolagem();
            }
            barra.addEventListener('scroll', function () {
                if (Math.abs(area.scrollLeft - barra.scrollLeft) > 1) area.scrollLeft = barra.scrollLeft;
            }, { passive: true });
            area.addEventListener('scroll', function () {
                if (Math.abs(barra.scrollLeft - area.scrollLeft) > 1) barra.scrollLeft = area.scrollLeft;
            }, { passive: true });
            area.querySelectorAll('.coluna').forEach(coluna => {
                const lista = coluna.querySelector('.kanban-column-cards');
                if (!lista) return;
                lista.addEventListener('dragover', evento => {
                    const limites = lista.getBoundingClientRect();
                    if (evento.clientY < limites.top + 45) lista.scrollTop -= 12;
                    else if (evento.clientY > limites.bottom - 45) lista.scrollTop += 12;
                });
            });
            function atualizarRolagem() {
                shell.classList.toggle('can-left', area.scrollLeft > 5);
                shell.classList.toggle(
                    'can-right',
                    area.scrollLeft + area.clientWidth < area.scrollWidth - 5
                );
            }
            if (anterior) anterior.addEventListener('click', function () {
                area.scrollBy({ left: -Math.max(300, area.clientWidth * .75), behavior: 'smooth' });
            });
            if (proxima) proxima.addEventListener('click', function () {
                area.scrollBy({ left: Math.max(300, area.clientWidth * .75), behavior: 'smooth' });
            });
            area.addEventListener('scroll', atualizarRolagem, { passive: true });
            window.addEventListener('resize', ajustarBarra);
            if (typeof ResizeObserver !== 'undefined') new ResizeObserver(ajustarBarra).observe(area);
            ajustarBarra();
        });

        const painel = document.getElementById('notificationPanel');
        if (!painel) return;

        const chavePainel = 'ncinterno-avisos-minimizado';
        const chavePosicao = 'ncinterno-avisos-posicao-y';
        const chavePosicaoMinimizada = 'ncinterno-avisos-posicao-y-minimizado';
        const toggle = document.getElementById('notificationToggle');
        const close = document.getElementById('notificationClose');
        const header = painel.querySelector('.notification-header');
        const conteudoPainel = document.getElementById('notificationContent');
        let arrastouToggle = false;

        function ajustarAlturaPainel() {
            if (!conteudoPainel || painel.classList.contains('is-minimized')) return;
            const topo = painel.getBoundingClientRect().top;
            const alturaDisponivel = Math.max(220, window.innerHeight - topo - 8);
            conteudoPainel.style.maxHeight = alturaDisponivel + 'px';
        }

        function tocarAviso() {
            return new Promise(function (resolve, reject) {
                const AudioContext = window.AudioContext || window.webkitAudioContext;
                if (!AudioContext) {
                    reject(new Error('Áudio não suportado.'));
                    return;
                }
                try {
                    const contexto = new AudioContext();
                    function criarNota(frequencia, inicio, duracao, volume) {
                        const oscilador = contexto.createOscillator();
                        const ganho = contexto.createGain();
                        oscilador.type = 'sine';
                        oscilador.frequency.setValueAtTime(frequencia, inicio);
                        ganho.gain.setValueAtTime(0.0001, inicio);
                        ganho.gain.exponentialRampToValueAtTime(volume, inicio + 0.025);
                        ganho.gain.exponentialRampToValueAtTime(0.0001, inicio + duracao);
                        oscilador.connect(ganho);
                        ganho.connect(contexto.destination);
                        oscilador.start(inicio);
                        oscilador.stop(inicio + duracao);
                    }
                    function iniciar() {
                        const agora = contexto.currentTime + 0.03;
                        criarNota(659.25, agora, 0.22, 0.78);
                        criarNota(783.99, agora + 0.15, 0.30, 0.70);
                        window.setTimeout(function () {
                            contexto.close().finally(resolve);
                        }, 650);
                    }
                    if (contexto.state === 'suspended') {
                        contexto.resume().then(iniciar).catch(reject);
                    } else {
                        iniciar();
                    }
                } catch (error) {
                    reject(error);
                }
            });
        }

        let somPendente = false;
        function tocarOuAguardarInteracao() {
            tocarAviso().catch(function () {
                if (somPendente) return;
                somPendente = true;
                function tentarNovamente() {
                    document.removeEventListener('pointerdown', tentarNovamente);
                    document.removeEventListener('keydown', tentarNovamente);
                    somPendente = false;
                    tocarAviso().catch(function () {});
                }
                document.addEventListener('pointerdown', tentarNovamente, { once: true });
                document.addEventListener('keydown', tentarNovamente, { once: true });
            });
        }

        const usuarioId = painel.dataset.userId;
        const chaveAssinatura = 'ncinterno-avisos-assinatura-' + usuarioId;
        const chaveSessao = 'ncinterno-avisos-sessao-' + usuarioId;
        let assinaturaAtual = painel.dataset.unreadSignature || '0:0';
        let totalAtual = Number(painel.dataset.unreadCount || 0);
        const desktopSettings = document.getElementById('notificationDesktopSettings');
        const desktopEnable = document.getElementById('notificationDesktopEnable');
        const desktopStatus = document.getElementById('notificationDesktopStatus');
        const chaveDesktop = 'ncinterno-desktop-avisos-' + usuarioId;
        let desktopVistos = idsDaAssinatura(assinaturaAtual).slice(0, 2);
        let desktopAtivo = false;
        const notificacoesDesktop = new Set();

        function atualizarPermissaoDesktop() {
            if (!desktopSettings || !('Notification' in window) || !window.isSecureContext) return;
            desktopSettings.hidden = false;
            desktopEnable.disabled = Notification.permission === 'denied';
            desktopEnable.textContent = desktopAtivo && Notification.permission === 'granted' ? 'Desativar notificações do Windows' : 'Ativar notificações do Windows';
            desktopStatus.textContent = Notification.permission === 'denied' ? 'Permissão bloqueada nas configurações do navegador.' : '';
        }

        try { desktopAtivo = localStorage.getItem(chaveDesktop) === '1'; } catch (error) {}
        atualizarPermissaoDesktop();
        if (desktopEnable) desktopEnable.addEventListener('click', async () => {
            if (desktopAtivo && Notification.permission === 'granted') desktopAtivo = false;
            else {
                try { desktopAtivo = await Notification.requestPermission() === 'granted'; }
                catch (error) { desktopAtivo = false; }
            }
            desktopVistos = idsDaAssinatura(assinaturaAtual).slice(0, 2);
            try { localStorage.setItem(chaveDesktop, desktopAtivo ? '1' : '0'); } catch (error) {}
            atualizarPermissaoDesktop();
        });

        function avisarDesktop(assinatura) {
            const ids = idsDaAssinatura(assinatura).slice(0, 2);
            const novidade = ids.some((id, indice) => id > (desktopVistos[indice] || 0));
            desktopVistos = ids.map((id, indice) => Math.max(id, desktopVistos[indice] || 0));
            if (!novidade || !desktopAtivo || !('Notification' in window) || Notification.permission !== 'granted' || (!document.hidden && document.hasFocus())) return;
            const chave = chaveDesktop + '-entregues';
            const publicar = () => {
                try {
                    if (localStorage.getItem(chaveDesktop) !== '1') return;
                    const entregues = JSON.parse(localStorage.getItem(chave) || '[0,0]');
                    if (!ids.some((id, indice) => id > (entregues[indice] || 0))) return;
                    const aviso = new Notification('NC Interno', {
                        body: 'Você recebeu novas atualizações. Abra o sistema para conferir.',
                        tag: 'nc-interno-atualizacoes-' + usuarioId,
                        silent: true,
                    });
                    localStorage.setItem(chave, JSON.stringify(ids.map((id, indice) => Math.max(id, entregues[indice] || 0))));
                    notificacoesDesktop.add(aviso);
                    aviso.onclick = () => { window.focus(); aviso.close(); };
                    aviso.onclose = () => notificacoesDesktop.delete(aviso);
                } catch (error) { /* O aviso interno continua disponível. */ }
            };
            if (navigator.locks) navigator.locks.request(chave, publicar).catch(() => {});
            else publicar();
        }
        window.addEventListener('pagehide', () => notificacoesDesktop.forEach(aviso => aviso.close()));
        window.addEventListener('storage', evento => {
            if (evento.key === chaveDesktop) {
                desktopAtivo = evento.newValue === '1';
                desktopVistos = idsDaAssinatura(assinaturaAtual).slice(0, 2);
                atualizarPermissaoDesktop();
            }
        });
        const secaoNovosClientes = document.getElementById('notificationNewClients');
        const linhasNovosClientes = document.getElementById('notificationNewClientsRows');
        let confirmacaoNovoClienteEmCurso = false;

        function atualizarNovosClientes(avisos, secaoNovosClientes = document.getElementById('notificationNewClients'), linhasNovosClientes = document.getElementById('notificationNewClientsRows'), cancelados = false) {
            if (!linhasNovosClientes || !Array.isArray(avisos) || confirmacaoNovoClienteEmCurso) return false;
            const anteriores = new Set(Array.from(linhasNovosClientes.children, linha => linha.dataset.newClientId));
            const novidade = avisos.some(aviso => !anteriores.has(String(aviso.id)));
            const diferenca = avisos.length - anteriores.size;
            if (diferenca || novidade) {
                linhasNovosClientes.replaceChildren();
                avisos.forEach(aviso => {
                    const linha = document.createElement('div');
                    linha.className = 'notification-update-row';
                    linha.dataset.newClientId = aviso.id;
                    const link = document.createElement('a');
                    link.className = cancelados ? 'notification-item deadline overdue' : 'notification-item finance';
                    link.href = aviso.url;
                    const ponto = document.createElement('span');
                    ponto.className = 'notification-dot';
                    const texto = document.createElement('span');
                    const titulo = document.createElement('strong');
                    titulo.textContent = aviso.titulo;
                    const subtitulo = document.createElement('small');
                    subtitulo.textContent = aviso.subtitulo || 'Aprovado, aguardando implantação';
                    texto.append(titulo, subtitulo);
                    link.append(ponto, texto);
                    const botao = document.createElement('button');
                    botao.type = 'button';
                    botao.className = 'notification-dismiss';
                    botao.dataset.dismissUrl = aviso.confirmar_url;
                    botao.textContent = 'OK';
                    botao.setAttribute('aria-label', 'Confirmar aviso de ' + aviso.titulo);
                    linha.append(link, botao);
                    linhasNovosClientes.append(linha);
                });
                const badge = document.getElementById('notificationBadge');
                const total = Math.max(0, Number(badge ? badge.textContent : 0) + diferenca);
                if (total && !badge) {
                    const novoBadge = document.createElement('span');
                    novoBadge.id = 'notificationBadge';
                    novoBadge.className = 'notification-badge';
                    novoBadge.textContent = total;
                    document.querySelector('.notification-chevron').before(novoBadge);
                } else if (badge && total) badge.textContent = total;
                else if (badge) badge.remove();
            }
            secaoNovosClientes.hidden = !avisos.length;
            return novidade;
        }

        function idsDaAssinatura(assinatura) {
            return String(assinatura).split(':').map(function (valor) {
                return Number(valor) || 0;
            });
        }

        function assinaturaTemNovidade(nova, anterior) {
            const idsNovos = idsDaAssinatura(nova);
            const idsAnteriores = idsDaAssinatura(anterior);
            return idsNovos.some(function (id, indice) {
                return id > (idsAnteriores[indice] || 0);
            });
        }

        try {
            const assinaturaSalva = localStorage.getItem(chaveAssinatura);
            const veioDoLogin = sessionStorage.getItem('ncinterno-som-apos-login') === '1';
            const primeiraPaginaDaSessao = sessionStorage.getItem(chaveSessao) !== '1';
            sessionStorage.removeItem('ncinterno-som-apos-login');
            sessionStorage.setItem(chaveSessao, '1');
            if (
                totalAtual > 0
                && (
                    veioDoLogin
                    || primeiraPaginaDaSessao
                    || (assinaturaSalva && assinaturaTemNovidade(assinaturaAtual, assinaturaSalva))
                )
            ) {
                window.setTimeout(tocarOuAguardarInteracao, 350);
            }
            localStorage.setItem(chaveAssinatura, assinaturaAtual);
        } catch (error) {
            // O acompanhamento em memória continua disponível.
        }

        let consultandoStatus = false;
        function consultarNovidades() {
            if (consultandoStatus) return;
            consultandoStatus = true;
            fetch(painel.dataset.statusUrl, {
                credentials: 'same-origin',
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
                cache: 'no-store'
            })
                .then(function (resposta) {
                    if (!resposta.ok) throw new Error('Não foi possível consultar os avisos.');
                    return resposta.json();
                })
                .then(function (dados) {
                    const novaAssinatura = dados.assinatura || '0:0';
                    avisarDesktop(novaAssinatura);
                    const novoTotal = Number(dados.total || 0);
                    const novoCliente = atualizarNovosClientes(dados.novos_clientes);
                    const cancelamento = atualizarNovosClientes(dados.clientes_cancelados, document.getElementById('notificationCancelledClients'), document.getElementById('notificationCancelledClientsRows'), true);
                    if (
                        novoTotal > 0
                        && (novoCliente || cancelamento || assinaturaTemNovidade(novaAssinatura, assinaturaAtual))
                    ) {
                        tocarOuAguardarInteracao();
                    }
                    assinaturaAtual = novaAssinatura;
                    totalAtual = novoTotal;
                    try {
                        localStorage.setItem(chaveAssinatura, assinaturaAtual);
                    } catch (error) {
                        // Mantém apenas o acompanhamento desta página.
                    }
                })
                .catch(function () {
                    // Falhas temporárias não interrompem a página.
                })
                .finally(function () {
                    consultandoStatus = false;
                });
        }
        window.setInterval(consultarNovidades, 20000);
        document.addEventListener('visibilitychange', consultarNovidades);

        function definirMinimizado(minimizado) {
            painel.classList.toggle('is-minimized', minimizado);
            if (toggle) toggle.setAttribute('aria-expanded', String(!minimizado));
            if (minimizado) aplicarPosicaoMinimizada();
            else {
                aplicarPosicaoSalva();
                ajustarAlturaPainel();
            }
            try {
                localStorage.setItem(chavePainel, minimizado ? '1' : '0');
            } catch (error) {
                // O painel continua funcional sem persistência local.
            }
        }

        try {
            definirMinimizado(localStorage.getItem(chavePainel) === '1');
        } catch (error) {
            definirMinimizado(false);
        }

        if (close) close.addEventListener('click', function () { definirMinimizado(true); });
        if (toggle) {
            toggle.addEventListener('click', function () {
                if (arrastouToggle) {
                    arrastouToggle = false;
                    return;
                }
                definirMinimizado(false);
            });
        }

        function limitarPosicao(top) {
            const margem = 8;
            const altura = painel.offsetHeight;
            const maximo = Math.max(margem, window.innerHeight - altura - margem);
            return Math.min(Math.max(top, margem), maximo);
        }

        function aplicarPosicaoSalva() {
            if (painel.classList.contains('is-minimized')) return;
            try {
                const salva = Number(localStorage.getItem(chavePosicao));
                if (Number.isFinite(salva) && salva > 0) {
                    painel.style.top = limitarPosicao(salva) + 'px';
                    painel.style.bottom = 'auto';
                } else {
                    painel.style.top = (window.innerWidth <= 700 ? 74 : 86) + 'px';
                    painel.style.bottom = 'auto';
                }
            } catch (error) {
                // Mantém a posição padrão quando o armazenamento estiver bloqueado.
            }
        }

        function aplicarPosicaoMinimizada() {
            if (!painel.classList.contains('is-minimized')) return;
            try {
                const salva = Number(localStorage.getItem(chavePosicaoMinimizada));
                if (Number.isFinite(salva) && salva > 0) {
                    painel.style.top = limitarPosicao(salva) + 'px';
                    painel.style.bottom = 'auto';
                } else {
                    painel.style.top = 'auto';
                    painel.style.bottom = '80px';
                }
            } catch (error) {
                painel.style.top = 'auto';
                painel.style.bottom = '80px';
            }
        }

        aplicarPosicaoSalva();
        ajustarAlturaPainel();
        window.addEventListener('resize', ajustarAlturaPainel);

        if (header) {
            header.addEventListener('pointerdown', function (event) {
                if (event.target.closest('button')) return;
                event.preventDefault();
                const inicioY = event.clientY;
                const inicioTop = painel.getBoundingClientRect().top;
                painel.classList.add('is-dragging');
                header.setPointerCapture(event.pointerId);

                function mover(moveEvent) {
                    const top = limitarPosicao(inicioTop + moveEvent.clientY - inicioY);
                    painel.style.top = top + 'px';
                    painel.style.bottom = 'auto';
                    ajustarAlturaPainel();
                }

                function finalizar() {
                    painel.classList.remove('is-dragging');
                    header.removeEventListener('pointermove', mover);
                    header.removeEventListener('pointerup', finalizar);
                    header.removeEventListener('pointercancel', finalizar);
                    try {
                        localStorage.setItem(
                            chavePosicao,
                            String(Math.round(painel.getBoundingClientRect().top))
                        );
                    } catch (error) {
                        // A movimentação continua funcional sem persistência.
                    }
                }

                header.addEventListener('pointermove', mover);
                header.addEventListener('pointerup', finalizar);
                header.addEventListener('pointercancel', finalizar);
            });
        }

        if (toggle) {
            toggle.addEventListener('pointerdown', function (event) {
                event.preventDefault();
                const inicioY = event.clientY;
                const inicioTop = painel.getBoundingClientRect().top;
                arrastouToggle = false;
                painel.classList.add('is-dragging');
                toggle.setPointerCapture(event.pointerId);

                function mover(moveEvent) {
                    if (Math.abs(moveEvent.clientY - inicioY) > 4) {
                        arrastouToggle = true;
                    }
                    if (!arrastouToggle) return;
                    const top = limitarPosicao(inicioTop + moveEvent.clientY - inicioY);
                    painel.style.top = top + 'px';
                    painel.style.bottom = 'auto';
                }

                function finalizar() {
                    painel.classList.remove('is-dragging');
                    toggle.removeEventListener('pointermove', mover);
                    toggle.removeEventListener('pointerup', finalizar);
                    toggle.removeEventListener('pointercancel', finalizar);
                    if (!arrastouToggle) return;
                    try {
                        localStorage.setItem(
                            chavePosicaoMinimizada,
                            String(Math.round(painel.getBoundingClientRect().top))
                        );
                    } catch (error) {
                        // A movimentação continua funcional sem persistência.
                    }
                }

                toggle.addEventListener('pointermove', mover);
                toggle.addEventListener('pointerup', finalizar);
                toggle.addEventListener('pointercancel', finalizar);
            });
        }

        window.addEventListener('resize', function () {
            painel.style.top = limitarPosicao(painel.getBoundingClientRect().top) + 'px';
            painel.style.bottom = 'auto';
        });

        function csrfToken() {
            const campo = painel.querySelector('[name=csrfmiddlewaretoken]');
            if (campo) return campo.value;
            const item = document.cookie.split('; ').find(function (cookie) {
                return cookie.startsWith('csrftoken=');
            });
            return item ? decodeURIComponent(item.split('=').slice(1).join('=')) : '';
        }

        function postar(url) {
            return fetch(url, {
                method: 'POST',
                headers: {
                    'X-CSRFToken': csrfToken(),
                    'X-Requested-With': 'XMLHttpRequest'
                },
                credentials: 'same-origin'
            });
        }

        const updates = document.getElementById('notificationUpdates');

        function reduzirBadge(quantidade) {
            const badge = document.getElementById('notificationBadge');
            if (!badge) return;
            const restante = Math.max(0, Number(badge.textContent || 0) - quantidade);
            if (restante) badge.textContent = String(restante);
            else badge.remove();
        }

        function mostrarAtualizacoesVazias() {
            if (!updates || updates.querySelector('.notification-update-row')) return;
            updates.innerHTML = '<p class="notification-empty">Nenhuma atualização nova.</p>';
            const botaoTodas = document.getElementById('notificationReadAll');
            if (botaoTodas) botaoTodas.remove();
        }

        painel.querySelectorAll('[data-read-url]').forEach(function (item) {
            item.addEventListener('click', function (event) {
                event.preventDefault();
                postar(item.dataset.readUrl).finally(function () {
                    window.location.href = item.href;
                });
            });
        });

        painel.addEventListener('click', function (event) {
                const botao = event.target.closest('[data-dismiss-url]');
                if (!botao || botao.disabled) return;
                const novoCliente = botao.closest('#notificationNewClients, #notificationCancelledClients');
                if (novoCliente) confirmacaoNovoClienteEmCurso = true;
                botao.disabled = true;
                postar(botao.dataset.dismissUrl).then(function (response) {
                    if (!response.ok) throw new Error('Não foi possível confirmar a atualização.');
                    const linha = botao.closest('.notification-update-row');
                    const secaoDescartavel = linha && linha.closest('[data-dismissible-section]');
                    if (linha) linha.remove();
                    if (novoCliente && !novoCliente.querySelector('.notification-update-row')) novoCliente.hidden = true;
                    if (
                        secaoDescartavel
                        && !secaoDescartavel.querySelector('.notification-update-row')
                    ) {
                        secaoDescartavel.remove();
                    }
                    if (botao.dataset.affectsBadge !== 'false') reduzirBadge(1);
                    mostrarAtualizacoesVazias();
                }).catch(function () {
                    botao.disabled = false;
                }).finally(function () {
                    if (novoCliente) confirmacaoNovoClienteEmCurso = false;
                });
        });

        const readAll = document.getElementById('notificationReadAll');
        if (readAll) {
            readAll.addEventListener('click', function () {
                postar(readAll.dataset.url).then(function (response) {
                    if (!response.ok) return;
                    const quantidade = Number(updates && updates.dataset.updateCount || 0);
                    painel.querySelectorAll('#notificationUpdates .notification-update-row').forEach(function (item) {
                        item.remove();
                    });
                    readAll.remove();
                    reduzirBadge(quantidade);
                    mostrarAtualizacoesVazias();
                });
            });
        }
    });
})();
