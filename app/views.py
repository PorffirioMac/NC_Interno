from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from calendar import monthrange
from pathlib import Path
from django.shortcuts import render, get_object_or_404, redirect
from django.http import FileResponse, JsonResponse
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth import authenticate, logout
from django.core.exceptions import PermissionDenied
from django.contrib.auth.hashers import check_password, make_password
from django.contrib import messages
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Case, Count, F, IntegerField, Max, Q, Sum, Value, When
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.urls import reverse
from .forms import (
    ClienteForm, ClienteProtestadoForm, CreditoMatrizForm, DespesaFinanceiraForm,
    ErroConhecidoForm,
    ProcedimentoInternoForm, ReleaseForm, RotinaForm, SolicitacaoReleaseForm,
    SugestaoDesenvolvimentoForm,
)
from .models import LoteClientes, ItemLoteCliente, VisitaComercial, ConfirmacaoNovoCliente, novos_clientes_pendentes, AvisoClienteCancelado, clientes_cancelados_pendentes
from .forms import VisitaComercialForm
from .models import (
    AnexoErroConhecido, AnexoProcedimento, AnexoSugestaoDesenvolvimento,
    AcessoAreaGabriel, AnexoTicket, Cliente, ComentarioSolicitacao, ComentarioTarefaPessoal,
    Comunicacao, ComunicacaoDestinatario, ConfirmacaoDespesaFinanceira,
    ClienteProtestado, CreditoMatriz, DespesaFinanceira, ErroConhecido,
    ProcedimentoInterno, Release, Rotina, RotinaConclusao,
    SolicitacaoRelease, SugestaoDesenvolvimento, Task, ChecklistItem, Comment,
    Notificacao, TarefaPessoal, ModeloProcesso, EtapaModeloProcesso,
)
from .rotinas import periodo_referencia, rotinas_pendentes_usuario


EXTENSOES_ANEXOS_PERMITIDAS = {
    '.pdf', '.png', '.jpg', '.jpeg', '.gif', '.webp',
    '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx',
    '.txt', '.csv', '.zip', '.rar', '.7z',
}
TAMANHO_MAXIMO_ANEXO = 20 * 1024 * 1024
USUARIO_AREA_GABRIEL = 'gabriel.porfirio'
TEMPO_AREA_GABRIEL = 2 * 60 * 60


def sair(request):
    logout(request)
    return redirect('login')


def _pode_acessar_area_gabriel(usuario):
    return (
        usuario.is_authenticated
        and usuario.username == USUARIO_AREA_GABRIEL
        and (
            usuario.is_superuser
            or usuario.has_perm('app.acessar_area_gabriel')
        )
    )


def _area_gabriel_desbloqueada(request):
    return request.session.get('area_gabriel_pin_ate', 0) > timezone.now().timestamp()


def _ordenar_tarefas_pessoais(queryset):
    return queryset.annotate(
        ordem_prioridade=Case(
            When(prioridade='alta', then=Value(1)),
            When(prioridade='media', then=Value(2)),
            When(prioridade='baixa', then=Value(3)),
            default=Value(4),
            output_field=IntegerField(),
        ),
    ).order_by('ordem_prioridade', 'data_conclusao', 'titulo')


def notificar_atribuicao(tarefa, destinatario, ator):
    if destinatario and destinatario != ator:
        Notificacao.objects.create(
            destinatario=destinatario,
            ator=ator,
            tarefa=tarefa,
            tipo='atribuicao',
            mensagem=f'Ticket "{tarefa.titulo}" foi atribuído para você por {ator.username}.',
        )


def notificar_comentario(tarefa, ator):
    destinatarios = list(tarefa.participantes.exclude(id=ator.id))
    if tarefa.responsavel and tarefa.responsavel != ator:
        destinatarios.append(tarefa.responsavel)
    for destinatario in {usuario.id: usuario for usuario in destinatarios}.values():
        Notificacao.objects.create(
            destinatario=destinatario,
            ator=ator,
            tarefa=tarefa,
            tipo='comentario',
            mensagem=f'{ator.username} comentou no ticket "{tarefa.titulo}".',
        )


def publicar_comunicacao(categoria, titulo, conteudo, autor, destinatarios, release=None):
    comunicacao = Comunicacao.objects.create(
        categoria=categoria,
        titulo=titulo,
        conteudo=conteudo,
        autor=autor,
        release=release,
    )
    ComunicacaoDestinatario.objects.bulk_create([
        ComunicacaoDestinatario(comunicacao=comunicacao, destinatario=usuario)
        for usuario in destinatarios
    ])
    return comunicacao


@login_required(login_url='/login/')
@require_POST
def marcar_notificacao_lida(request, notificacao_id):
    notificacao = get_object_or_404(
        Notificacao, id=notificacao_id, destinatario=request.user,
    )
    notificacao.lida = True
    notificacao.save(update_fields=['lida'])
    return JsonResponse({'ok': True})


@login_required(login_url='/login/')
@require_POST
def marcar_todas_notificacoes_lidas(request):
    atualizadas = Notificacao.objects.filter(
        destinatario=request.user, lida=False,
    ).update(lida=True)
    return JsonResponse({'ok': True, 'atualizadas': atualizadas})


@login_required(login_url='/login/')
@permission_required('app.acessar_financeiro', raise_exception=True)
@require_POST
def confirmar_despesa_popup(request, despesa_id):
    despesa = get_object_or_404(DespesaFinanceira, id=despesa_id, ativa=True)
    competencia = date.today().replace(day=1)
    ConfirmacaoDespesaFinanceira.objects.get_or_create(
        despesa=despesa,
        usuario=request.user,
        competencia=competencia,
    )
    return JsonResponse({'ok': True})


@login_required(login_url='/login/')
@require_POST
def confirmar_novo_cliente_popup(request, tarefa_id):
    tarefa = get_object_or_404(Task, pk=tarefa_id, area='comercial', fase='aprovado_aguardando_implantacao', tarefa_comercial_simples=False, encerrada=False)
    ConfirmacaoNovoCliente.objects.get_or_create(tarefa=tarefa, usuario=request.user)
    return JsonResponse({'ok': True})


@login_required(login_url='/login/')
@require_POST
def confirmar_cliente_cancelado_popup(request, aviso_id):
    aviso = get_object_or_404(AvisoClienteCancelado, pk=aviso_id)
    aviso.confirmados.add(request.user)
    return JsonResponse({'ok': True})


@login_required(login_url='/login/')
def status_notificacoes(request):
    resumo_notificacoes = Notificacao.objects.filter(
        destinatario=request.user,
        lida=False,
        tarefa__encerrada=False,
    ).aggregate(total=Count('id'), ultima=Max('id'))
    resumo_comunicacoes = ComunicacaoDestinatario.objects.filter(
        destinatario=request.user,
        lida=False,
    ).aggregate(total=Count('id'), ultima=Max('id'))
    total_despesas = 0
    ultima_despesa = 0
    if request.user.has_perm('app.acessar_financeiro'):
        hoje = date.today()
        confirmadas = ConfirmacaoDespesaFinanceira.objects.filter(
            usuario=request.user,
            competencia=hoje.replace(day=1),
        ).values_list('despesa_id', flat=True)
        ultimo_dia = monthrange(hoje.year, hoje.month)[1]
        filtro_dia = (
            {'dia_vencimento__gte': hoje.day}
            if hoje.day == ultimo_dia
            else {'dia_vencimento': hoje.day}
        )
        resumo_despesas = DespesaFinanceira.objects.filter(
            ativa=True,
            **filtro_dia,
        ).exclude(id__in=confirmadas).aggregate(total=Count('id'), ultima=Max('id'))
        total_despesas = resumo_despesas['total']
        ultima_despesa = resumo_despesas['ultima'] or 0
    hoje = date.today()
    tarefas_pessoais = []
    if _pode_acessar_area_gabriel(request.user):
        tarefas_pessoais = list(TarefaPessoal.objects.filter(
            concluida=False,
            data_conclusao__lte=hoje,
        ))
    marcador_pessoal = max(
        (item.data_conclusao.toordinal() * 1_000_000 + item.id for item in tarefas_pessoais),
        default=0,
    )
    rotinas_pendentes = rotinas_pendentes_usuario(request.user, hoje)
    marcador_rotina = max(
        (
            periodo_referencia(item, hoje).toordinal() * 1_000_000 + item.id
            for item in rotinas_pendentes
        ),
        default=0,
    )
    tickets_plantao = Task.objects.filter(
        responsavel=request.user,
        encerrada=False,
        area='tickets',
        fase='pendencias_plantao',
    )
    resumo_plantao = tickets_plantao.aggregate(
        total=Count('id'),
        ultima_atualizacao=Max('atualizado_em'),
    )
    marcador_plantao = (
        int(resumo_plantao['ultima_atualizacao'].timestamp() * 1000)
        if resumo_plantao['ultima_atualizacao'] else 0
    )
    novos_clientes = list(novos_clientes_pendentes(request.user))
    cancelados = list(clientes_cancelados_pendentes(request.user))
    resposta = JsonResponse({
        'total': (
            resumo_notificacoes['total']
            + resumo_comunicacoes['total']
            + total_despesas
            + len(rotinas_pendentes)
            + resumo_plantao['total']
            + len(novos_clientes)
            + len(cancelados)
        ),
        'assinatura': (
            f"{resumo_notificacoes['ultima'] or 0}:"
            f"{resumo_comunicacoes['ultima'] or 0}:"
            f"{ultima_despesa}:"
            f"{marcador_rotina}:"
            f"{marcador_plantao}:"
            f"{marcador_pessoal}:{max((tarefa.id for tarefa in novos_clientes), default=0)}:{max((aviso.id for aviso in cancelados), default=0)}"
        ),
        'novos_clientes': [{'id': tarefa.id, 'titulo': tarefa.titulo, 'url': reverse('detalhes_tarefa', args=[tarefa.id]), 'confirmar_url': reverse('confirmar_novo_cliente_popup', args=[tarefa.id])} for tarefa in novos_clientes],
        'clientes_cancelados': [{'id': aviso.id, 'titulo': aviso.cliente.nome_fantasia, 'subtitulo': aviso.motivo, 'url': reverse('detalhes_cliente', args=[aviso.cliente_id]), 'confirmar_url': reverse('confirmar_cliente_cancelado_popup', args=[aviso.id])} for aviso in cancelados],
    })
    resposta['Cache-Control'] = 'no-store'
    return resposta


@login_required(login_url='/login/')
def caixa_entrada(request):
    if request.method == 'POST' and request.user.is_superuser:
        titulo = request.POST.get('titulo', '').strip()
        conteudo = request.POST.get('conteudo', '').strip()
        categoria = request.POST.get('categoria', 'aviso')
        if categoria not in dict(Comunicacao.CATEGORIAS):
            categoria = 'aviso'

        if request.POST.get('para_todos'):
            destinatarios = User.objects.filter(is_active=True)
        else:
            ids = request.POST.getlist('destinatarios')
            destinatarios = User.objects.filter(is_active=True, id__in=ids)

        if not titulo or not conteudo:
            messages.error(request, 'Informe o título e o conteúdo do comunicado.')
        elif not destinatarios.exists():
            messages.error(request, 'Selecione pelo menos um destinatário.')
        else:
            publicar_comunicacao(
                categoria, titulo, conteudo, request.user, destinatarios,
            )
            messages.success(request, 'Comunicado enviado com sucesso!')
            return redirect('caixa_entrada')

    entregas = (
        ComunicacaoDestinatario.objects.filter(destinatario=request.user)
        .select_related('comunicacao', 'comunicacao__autor')
        .order_by('-comunicacao__criado_em')
    )
    categoria_filtro = request.GET.get('categoria', '')
    if categoria_filtro in dict(Comunicacao.CATEGORIAS):
        entregas = entregas.filter(comunicacao__categoria=categoria_filtro)
    else:
        categoria_filtro = ''

    entrega_aberta = None
    mensagem_id = request.GET.get('mensagem')
    if mensagem_id and mensagem_id.isdigit():
        entrega_aberta = get_object_or_404(
            ComunicacaoDestinatario.objects.select_related(
                'comunicacao', 'comunicacao__autor',
            ),
            comunicacao_id=mensagem_id,
            destinatario=request.user,
        )
        if not entrega_aberta.lida:
            entrega_aberta.lida = True
            entrega_aberta.lida_em = timezone.now()
            entrega_aberta.save(update_fields=['lida', 'lida_em'])

    return render(request, 'app/caixa_entrada.html', {
        'entregas': entregas,
        'entrega_aberta': entrega_aberta,
        'categoria_filtro': categoria_filtro,
        'categorias': Comunicacao.CATEGORIAS,
        'usuarios': User.objects.filter(is_active=True).order_by('username')
        if request.user.is_superuser else None,
    })


@login_required(login_url='/login/')
@require_POST
def alterar_leitura_comunicacao(request, comunicacao_id):
    entrega = get_object_or_404(
        ComunicacaoDestinatario,
        comunicacao_id=comunicacao_id,
        destinatario=request.user,
    )
    lida = request.POST.get('lida') == '1'
    entrega.lida = lida
    entrega.lida_em = timezone.now() if lida else None
    entrega.save(update_fields=['lida', 'lida_em'])
    proxima = request.POST.get('next', '')
    if proxima.startswith('/'):
        return redirect(proxima)
    return redirect(f"{reverse('caixa_entrada')}?mensagem={comunicacao_id}")


@login_required(login_url='/login/')
def releases(request):
    release_form = ReleaseForm()
    solicitacao_form = SolicitacaoReleaseForm()

    if request.method == 'POST' and 'publicar_release' in request.POST and request.user.is_superuser:
        release_form = ReleaseForm(request.POST)
        if release_form.is_valid():
            release = release_form.save(commit=False)
            release.publicado_por = request.user
            release.conteudo = '\n\n'.join(filter(None, [
                f"NOVIDADES\n{release.novidades}" if release.novidades else '',
                f"CORREÇÕES\n{release.correcoes}" if release.correcoes else '',
                f"MANUAL OPERACIONAL\n{release.manual_operacional}" if release.manual_operacional else '',
            ]))
            release.save()
            publicar_comunicacao(
                'release',
                f'Nova versão {release.versao}: {release.titulo}',
                release.conteudo,
                request.user,
                User.objects.filter(is_active=True),
                release=release,
            )
            messages.success(request, 'Release publicado com sucesso!')
            return redirect('releases')
    elif request.method == 'POST' and 'enviar_solicitacao' in request.POST:
        solicitacao_form = SolicitacaoReleaseForm(request.POST)
        if solicitacao_form.is_valid():
            solicitacao = solicitacao_form.save(commit=False)
            solicitacao.solicitante = request.user
            solicitacao.save()
            messages.success(request, 'Solicitação enviada com sucesso!')
            return redirect('releases')

    minhas_solicitacoes = SolicitacaoRelease.objects.filter(
        solicitante=request.user
    ).prefetch_related('comentarios__autor')
    return render(request, 'app/releases.html', {
        'releases': Release.objects.select_related('publicado_por'),
        'release_form': release_form,
        'solicitacao_form': solicitacao_form,
        'minhas_solicitacoes': minhas_solicitacoes,
        'is_admin': request.user.is_superuser,
        'pendentes_count': SolicitacaoRelease.objects.filter(status='pendente').count() if request.user.is_superuser else 0,
    })


@login_required(login_url='/login/')
def solicitacoes_releases(request):
    if not request.user.is_superuser:
        messages.error(request, 'Apenas administradores podem acessar todas as solicitações.')
        return redirect('releases')
    solicitacoes = SolicitacaoRelease.objects.select_related('solicitante').prefetch_related('comentarios__autor')
    return render(request, 'app/solicitacoes_releases.html', {'solicitacoes': solicitacoes})


@login_required(login_url='/login/')
@require_POST
def comentar_solicitacao(request, solicitacao_id):
    if not request.user.is_superuser:
        return JsonResponse({'erro': 'Não autorizado.'}, status=403)
    solicitacao = get_object_or_404(SolicitacaoRelease, id=solicitacao_id)
    texto = request.POST.get('texto', '').strip()
    if texto:
        ComentarioSolicitacao.objects.create(solicitacao=solicitacao, autor=request.user, texto=texto)
        messages.success(request, 'Comentário adicionado!')
    else:
        messages.error(request, 'Digite um comentário.')
    return redirect('solicitacoes_releases')


@login_required(login_url='/login/')
@require_POST
def alterar_status_solicitacao(request, solicitacao_id):
    if not request.user.is_superuser:
        return JsonResponse({'erro': 'Não autorizado.'}, status=403)
    solicitacao = get_object_or_404(SolicitacaoRelease, id=solicitacao_id)
    novo_status = request.POST.get('status')
    if novo_status not in dict(SolicitacaoRelease.STATUS):
        messages.error(request, 'Status inválido.')
        return redirect('solicitacoes_releases')
    solicitacao.status = novo_status
    solicitacao.concluido_em = timezone.now() if novo_status == 'feito' else None
    solicitacao.save(update_fields=['status', 'concluido_em'])
    messages.success(request, 'Solicitação atualizada!')
    return redirect('solicitacoes_releases')


@login_required(login_url='/login/')
def erros_conhecidos(request):
    busca = request.GET.get('busca', '').strip()
    lista = ErroConhecido.objects.prefetch_related('clientes')
    if busca:
        lista = lista.filter(
            Q(palavra_chave__icontains=busca)
            | Q(descricao__icontains=busca)
            | Q(medida_corretiva__icontains=busca)
            | Q(versao_observada__icontains=busca)
            | Q(ticket_netcontroll__icontains=busca)
            | Q(clientes__nome_fantasia__icontains=busca)
        ).distinct()
    return render(request, 'app/erros_conhecidos.html', {'erros': lista, 'busca': busca})


@login_required(login_url='/login/')
def criar_erro_conhecido(request):
    form = ErroConhecidoForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        erro = form.save()
        messages.success(request, 'Erro conhecido cadastrado com sucesso!')
        return redirect('detalhes_erro_conhecido', erro_id=erro.id)
    return render(request, 'app/form_erro_conhecido.html', {
        'form': form,
        'titulo_pagina': 'Novo Erro Conhecido',
        'texto_botao': 'Salvar Erro Conhecido',
    })


@login_required(login_url='/login/')
def editar_erro_conhecido(request, erro_id):
    erro = get_object_or_404(ErroConhecido, id=erro_id)
    form = ErroConhecidoForm(request.POST or None, instance=erro)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Erro conhecido atualizado com sucesso!')
        return redirect('detalhes_erro_conhecido', erro_id=erro.id)
    return render(request, 'app/form_erro_conhecido.html', {
        'form': form,
        'titulo_pagina': 'Editar Erro Conhecido',
        'texto_botao': 'Salvar Alterações',
    })


@login_required(login_url='/login/')
def detalhes_erro_conhecido(request, erro_id):
    erro = get_object_or_404(
        ErroConhecido.objects.prefetch_related('clientes', 'anexos'),
        id=erro_id,
    )
    if request.method == 'POST' and 'enviar_anexo' in request.POST:
        arquivo = request.FILES.get('arquivo')
        if not arquivo:
            messages.error(request, 'Selecione um arquivo para anexar.')
        elif arquivo.size > TAMANHO_MAXIMO_ANEXO:
            messages.error(request, 'O arquivo deve ter no máximo 20 MB.')
        elif Path(arquivo.name).suffix.lower() not in EXTENSOES_ANEXOS_PERMITIDAS:
            messages.error(request, 'Este tipo de arquivo não é permitido.')
        else:
            AnexoErroConhecido.objects.create(
                erro=erro,
                arquivo=arquivo,
                nome_original=Path(arquivo.name).name[:255],
                tamanho=arquivo.size,
                enviado_por=request.user,
            )
            messages.success(request, 'Anexo enviado com sucesso!')
        return redirect('detalhes_erro_conhecido', erro_id=erro.id)
    return render(request, 'app/detalhes_erro_conhecido.html', {'erro': erro})


@login_required(login_url='/login/')
def baixar_anexo_erro_conhecido(request, anexo_id):
    anexo = get_object_or_404(AnexoErroConhecido, id=anexo_id)
    return FileResponse(
        anexo.arquivo.open('rb'),
        as_attachment=True,
        filename=anexo.nome_original,
    )


@require_POST
@login_required(login_url='/login/')
def remover_anexo_erro_conhecido(request, anexo_id):
    anexo = get_object_or_404(
        AnexoErroConhecido.objects.select_related('erro'),
        id=anexo_id,
    )
    erro_id = anexo.erro_id
    nome = anexo.nome_original
    anexo.arquivo.delete(save=False)
    anexo.delete()
    messages.success(request, f'Anexo “{nome}” removido com sucesso!')
    return redirect('detalhes_erro_conhecido', erro_id=erro_id)


@login_required(login_url='/login/')
def sugestoes_desenvolvimento(request):
    busca = request.GET.get('busca', '').strip()
    sugestoes = SugestaoDesenvolvimento.objects.select_related(
        'cliente', 'criado_por',
    ).annotate(total_anexos=Count('anexos'))
    if busca:
        sugestoes = sugestoes.filter(
            Q(titulo__icontains=busca)
            | Q(descricao__icontains=busca)
            | Q(cliente__nome_fantasia__icontains=busca)
        )
    return render(request, 'app/sugestoes_desenvolvimento.html', {
        'sugestoes': sugestoes,
        'busca': busca,
    })


@login_required(login_url='/login/')
def criar_sugestao_desenvolvimento(request):
    form = SugestaoDesenvolvimentoForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        sugestao = form.save(commit=False)
        sugestao.criado_por = request.user
        sugestao.save()
        messages.success(request, 'Sugestão de desenvolvimento cadastrada com sucesso!')
        return redirect('detalhes_sugestao_desenvolvimento', sugestao_id=sugestao.id)
    return render(request, 'app/form_sugestao_desenvolvimento.html', {
        'form': form,
        'titulo_pagina': 'Nova Sugestão de Desenvolvimento',
        'texto_botao': 'Salvar Sugestão',
    })


@login_required(login_url='/login/')
def editar_sugestao_desenvolvimento(request, sugestao_id):
    sugestao = get_object_or_404(SugestaoDesenvolvimento, id=sugestao_id)
    form = SugestaoDesenvolvimentoForm(request.POST or None, instance=sugestao)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Sugestão de desenvolvimento atualizada com sucesso!')
        return redirect('detalhes_sugestao_desenvolvimento', sugestao_id=sugestao.id)
    return render(request, 'app/form_sugestao_desenvolvimento.html', {
        'form': form,
        'titulo_pagina': 'Editar Sugestão de Desenvolvimento',
        'texto_botao': 'Salvar Alterações',
    })


@login_required(login_url='/login/')
def detalhes_sugestao_desenvolvimento(request, sugestao_id):
    sugestao = get_object_or_404(
        SugestaoDesenvolvimento.objects.select_related(
            'cliente', 'criado_por',
        ).prefetch_related('anexos'),
        id=sugestao_id,
    )
    if request.method == 'POST' and 'enviar_anexo' in request.POST:
        arquivo = request.FILES.get('arquivo')
        if not arquivo:
            messages.error(request, 'Selecione um arquivo para anexar.')
        elif arquivo.size > TAMANHO_MAXIMO_ANEXO:
            messages.error(request, 'O arquivo deve ter no máximo 20 MB.')
        elif Path(arquivo.name).suffix.lower() not in EXTENSOES_ANEXOS_PERMITIDAS:
            messages.error(request, 'Este tipo de arquivo não é permitido.')
        else:
            AnexoSugestaoDesenvolvimento.objects.create(
                sugestao=sugestao,
                arquivo=arquivo,
                nome_original=Path(arquivo.name).name[:255],
                tamanho=arquivo.size,
                enviado_por=request.user,
            )
            messages.success(request, 'Anexo enviado com sucesso!')
        return redirect('detalhes_sugestao_desenvolvimento', sugestao_id=sugestao.id)
    return render(request, 'app/detalhes_sugestao_desenvolvimento.html', {
        'sugestao': sugestao,
    })


@login_required(login_url='/login/')
def baixar_anexo_sugestao_desenvolvimento(request, anexo_id):
    anexo = get_object_or_404(AnexoSugestaoDesenvolvimento, id=anexo_id)
    return FileResponse(
        anexo.arquivo.open('rb'),
        as_attachment=True,
        filename=anexo.nome_original,
    )


@require_POST
@login_required(login_url='/login/')
def remover_anexo_sugestao_desenvolvimento(request, anexo_id):
    anexo = get_object_or_404(
        AnexoSugestaoDesenvolvimento.objects.select_related('sugestao'),
        id=anexo_id,
    )
    sugestao_id = anexo.sugestao_id
    nome = anexo.nome_original
    anexo.arquivo.delete(save=False)
    anexo.delete()
    messages.success(request, f'Anexo “{nome}” removido com sucesso!')
    return redirect('detalhes_sugestao_desenvolvimento', sugestao_id=sugestao_id)


@login_required(login_url='/login/')
def procedimentos_internos(request):
    busca = request.GET.get('busca', '').strip()
    procedimentos = ProcedimentoInterno.objects.annotate(
        total_anexos=Count('anexos'),
    ).select_related('criado_por')
    if busca:
        procedimentos = procedimentos.filter(
            Q(titulo__icontains=busca) | Q(conteudo__icontains=busca)
        )
    return render(request, 'app/procedimentos_internos.html', {
        'procedimentos': procedimentos,
        'busca': busca,
    })


@login_required(login_url='/login/')
def criar_procedimento(request):
    form = ProcedimentoInternoForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        procedimento = form.save(commit=False)
        procedimento.criado_por = request.user
        procedimento.save()
        messages.success(request, 'Procedimento interno cadastrado com sucesso!')
        return redirect('detalhes_procedimento', procedimento_id=procedimento.id)
    return render(request, 'app/form_procedimento.html', {
        'form': form,
        'titulo_pagina': 'Novo Procedimento Interno',
        'texto_botao': 'Salvar Procedimento',
    })


@login_required(login_url='/login/')
def editar_procedimento(request, procedimento_id):
    procedimento = get_object_or_404(ProcedimentoInterno, id=procedimento_id)
    form = ProcedimentoInternoForm(request.POST or None, instance=procedimento)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Procedimento interno atualizado com sucesso!')
        return redirect('detalhes_procedimento', procedimento_id=procedimento.id)
    return render(request, 'app/form_procedimento.html', {
        'form': form,
        'titulo_pagina': 'Editar Procedimento Interno',
        'texto_botao': 'Salvar Alterações',
    })


@login_required(login_url='/login/')
def detalhes_procedimento(request, procedimento_id):
    procedimento = get_object_or_404(
        ProcedimentoInterno.objects.select_related('criado_por').prefetch_related('anexos'),
        id=procedimento_id,
    )
    if request.method == 'POST' and 'enviar_anexo' in request.POST:
        arquivo = request.FILES.get('arquivo')
        if not arquivo:
            messages.error(request, 'Selecione um arquivo para anexar.')
        elif arquivo.size > TAMANHO_MAXIMO_ANEXO:
            messages.error(request, 'O arquivo deve ter no máximo 20 MB.')
        elif Path(arquivo.name).suffix.lower() not in EXTENSOES_ANEXOS_PERMITIDAS:
            messages.error(request, 'Este tipo de arquivo não é permitido.')
        else:
            AnexoProcedimento.objects.create(
                procedimento=procedimento,
                arquivo=arquivo,
                nome_original=Path(arquivo.name).name[:255],
                tamanho=arquivo.size,
                enviado_por=request.user,
            )
            messages.success(request, 'Anexo enviado com sucesso!')
        return redirect('detalhes_procedimento', procedimento_id=procedimento.id)
    return render(request, 'app/detalhes_procedimento.html', {
        'procedimento': procedimento,
    })


@login_required(login_url='/login/')
def baixar_anexo_procedimento(request, anexo_id):
    anexo = get_object_or_404(AnexoProcedimento, id=anexo_id)
    return FileResponse(
        anexo.arquivo.open('rb'),
        as_attachment=True,
        filename=anexo.nome_original,
    )


@require_POST
@login_required(login_url='/login/')
def remover_anexo_procedimento(request, anexo_id):
    anexo = get_object_or_404(
        AnexoProcedimento.objects.select_related('procedimento'),
        id=anexo_id,
    )
    procedimento_id = anexo.procedimento_id
    nome = anexo.nome_original
    anexo.arquivo.delete(save=False)
    anexo.delete()
    messages.success(request, f'Anexo “{nome}” removido com sucesso!')
    return redirect('detalhes_procedimento', procedimento_id=procedimento_id)


@login_required(login_url='/login/')
def lotes_clientes(request):
    if request.method == 'POST':
        titulo = request.POST.get('titulo', '').strip()
        nomes = [nome.strip() for nome in request.POST.getlist('checagem')]
        nomes = [nome for nome in nomes if nome]
        if not titulo or len(titulo) > 200 or not 1 <= len(nomes) <= 3 or any(len(nome) > 100 for nome in nomes):
            messages.error(request, 'Informe um título e de uma a três checagens válidas.')
        else:
            with transaction.atomic():
                clientes_ativos = list(Cliente.objects.filter(ativo=True))
                if clientes_ativos:
                    lote = LoteClientes.objects.create(titulo=titulo, checagens=nomes, observacao=request.POST.get('observacao', '').strip(), criado_por=request.user)
                    ItemLoteCliente.objects.bulk_create([
                        ItemLoteCliente(lote=lote, cliente=cliente, checagens=[False] * len(nomes))
                        for cliente in clientes_ativos
                    ])
                    return redirect('detalhes_lote_clientes', lote_id=lote.id)
            messages.error(request, 'Não há clientes ativos para criar o lote.')
    lotes = LoteClientes.objects.select_related('criado_por').annotate(
        total=Count('itens'), concluidos=Count('itens', filter=Q(itens__concluido_em__isnull=False)),
    )
    return render(request, 'app/lotes_clientes.html', {'lotes': lotes})


@login_required(login_url='/login/')
def detalhes_lote_clientes(request, lote_id):
    lote = get_object_or_404(LoteClientes, pk=lote_id)
    itens = lote.itens.select_related('cliente', 'concluido_por').order_by(F('cliente__codigo').asc(nulls_last=True), 'cliente__nome_fantasia')
    return render(request, 'app/detalhes_lote_clientes.html', {'lote': lote, 'itens': itens, 'total': itens.count(), 'concluidos': itens.filter(concluido_em__isnull=False).count()})


@login_required(login_url='/login/')
@require_POST
def atualizar_item_lote(request, lote_id, item_id):
    with transaction.atomic():
        item = get_object_or_404(ItemLoteCliente.objects.select_for_update().select_related('lote'), pk=item_id, lote_id=lote_id)
        acao = request.POST.get('acao')
        if acao == 'checagem':
            indice = request.POST.get('indice', '')
            if not indice.isdigit() or int(indice) >= len(item.lote.checagens) or request.POST.get('marcado') not in ('0', '1'):
                return JsonResponse({'erro': 'Checagem inválida.'}, status=400)
            item.checagens[int(indice)] = request.POST['marcado'] == '1'
            if all(item.checagens):
                if item.concluido_em is None:
                    item.concluido_em = timezone.now()
                    item.concluido_por = request.user
            else:
                item.concluido_em = None
                item.concluido_por = None
            item.save(update_fields=['checagens', 'concluido_em', 'concluido_por'])
        elif acao == 'observacao':
            item.observacao = request.POST.get('observacao', '').strip()
            item.save(update_fields=['observacao'])
        else:
            return JsonResponse({'erro': 'Ação inválida.'}, status=400)
    return JsonResponse({'checagens': item.checagens, 'concluido': bool(item.concluido_em), 'data': timezone.localtime(item.concluido_em).strftime('%d/%m/%Y %H:%M') if item.concluido_em else '', 'usuario': item.concluido_por.get_full_name() or item.concluido_por.username if item.concluido_por else '', 'concluidos': item.lote.itens.filter(concluido_em__isnull=False).count()})


@login_required(login_url='/login/')
def clientes(request):
    busca = request.GET.get('busca', '').strip()
    lista = Cliente.objects.filter(ativo=True).order_by(
        F('codigo').asc(nulls_last=True),
        'nome_fantasia',
    )
    if busca:
        lista = lista.filter(
            Q(nome_fantasia__icontains=busca)
            | Q(razao_social__icontains=busca)
            | Q(cnpj__icontains=busca)
            | Q(proprietario__icontains=busca)
        )
    if request.GET.get('exportar') in ('excel', 'pdf'):
        from .exportacao_clientes import exportar_clientes
        return exportar_clientes(lista, request.GET['exportar'], ativos=True)
    return render(request, 'app/clientes.html', {'clientes': lista, 'busca': busca})


@login_required(login_url='/login/')
def criar_cliente(request):
    form = ClienteForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        cliente = form.save()
        messages.success(request, 'Cliente cadastrado com sucesso!')
        return redirect('detalhes_cliente', cliente_id=cliente.id)
    return render(request, 'app/form_cliente.html', {'form': form})


@login_required(login_url='/login/')
def editar_cliente(request, cliente_id):
    cliente = get_object_or_404(Cliente, id=cliente_id)
    form = ClienteForm(request.POST or None, instance=cliente)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Cadastro do cliente atualizado com sucesso!')
        return redirect('detalhes_cliente', cliente_id=cliente.id)
    return render(request, 'app/form_cliente.html', {
        'form': form,
        'cliente': cliente,
        'editando': True,
    })


@login_required(login_url='/login/')
def detalhes_cliente(request, cliente_id):
    cliente = get_object_or_404(Cliente, id=cliente_id)
    if request.method == 'POST' and 'salvar_observacoes' in request.POST:
        cliente.observacoes = request.POST.get('observacoes', '').strip()
        cliente.save(update_fields=['observacoes', 'atualizado_em'])
        messages.success(request, 'Observações do cliente atualizadas com sucesso!')
        return redirect('detalhes_cliente', cliente_id=cliente.id)
    eventos = []
    tarefas_cliente = cliente.tarefas.select_related('responsavel').prefetch_related('comentarios__autor')
    for tarefa in tarefas_cliente:
        eventos.append({'data': tarefa.criado_em, 'tipo': 'Ticket criado', 'titulo': tarefa.titulo, 'tarefa': tarefa})
        if tarefa.encerrado_em:
            eventos.append({'data': tarefa.encerrado_em, 'tipo': 'Ticket encerrado', 'titulo': tarefa.titulo, 'tarefa': tarefa})
        for comentario in tarefa.comentarios.all():
            eventos.append({'data': comentario.criado_em, 'tipo': 'Comentário', 'titulo': comentario.texto, 'tarefa': tarefa, 'autor': comentario.autor})
    for protesto in cliente.protestos.all():
        eventos.append({'data': timezone.make_aware(datetime.combine(protesto.data_boleto, datetime.min.time())), 'tipo': 'Financeiro', 'titulo': f'Boleto protestado — R$ {protesto.valor}', 'protesto': protesto})
    eventos.sort(key=lambda evento: evento['data'], reverse=True)
    return render(request, 'app/detalhes_cliente.html', {'cliente': cliente, 'eventos': eventos})


@login_required(login_url='/login/')
@transaction.atomic
def inativar_cliente(request, cliente_id):
    cliente = get_object_or_404(Cliente.objects.select_for_update(), id=cliente_id, ativo=True)
    if request.method != 'POST':
        return redirect('detalhes_cliente', cliente_id=cliente.id)

    motivo = request.POST.get('motivo_inativacao', '').strip()
    if not motivo:
        messages.error(request, 'Informe o motivo do cancelamento para inativar o cliente.')
        return redirect('detalhes_cliente', cliente_id=cliente.id)

    cliente.ativo = False
    cliente.motivo_inativacao = motivo
    cliente.inativado_em = timezone.now()
    cliente.save(update_fields=['ativo', 'motivo_inativacao', 'inativado_em', 'atualizado_em'])
    AvisoClienteCancelado.objects.create(cliente=cliente, motivo=motivo)
    messages.success(request, 'Cliente inativado com sucesso!')
    return redirect('clientes_inativos')


@login_required(login_url='/login/')
def clientes_inativos(request):
    busca = request.GET.get('busca', '').strip()
    lista = Cliente.objects.filter(ativo=False)
    if busca:
        lista = lista.filter(
            Q(nome_fantasia__icontains=busca)
            | Q(razao_social__icontains=busca)
            | Q(cnpj__icontains=busca)
            | Q(motivo_inativacao__icontains=busca)
        )
    if request.GET.get('exportar') in ('excel', 'pdf'):
        from .exportacao_clientes import exportar_clientes
        return exportar_clientes(lista, request.GET['exportar'], ativos=False)
    return render(request, 'app/clientes_inativos.html', {'clientes': lista, 'busca': busca})


@login_required(login_url='/login/')
def reativar_cliente(request, cliente_id):
    cliente = get_object_or_404(Cliente, id=cliente_id, ativo=False)
    if request.method == 'POST':
        cliente.ativo = True
        cliente.motivo_inativacao = ''
        cliente.inativado_em = None
        cliente.save(update_fields=['ativo', 'motivo_inativacao', 'inativado_em', 'atualizado_em'])
        messages.success(request, 'Cliente reativado com sucesso!')
    return redirect('detalhes_cliente', cliente_id=cliente.id)

@login_required(login_url='/login/')
def dashboard(request):
    tarefas_visiveis = Task.objects.filter(encerrada=False, area='tickets')
    if not request.user.is_superuser:
        tarefas_visiveis = tarefas_visiveis.filter(responsavel=request.user)

    status_counts = {
        'pendente_cliente': tarefas_visiveis.filter(status='pendente_cliente').count(),
        'pendente_netcamp': tarefas_visiveis.filter(status='pendente_netcamp').count(),
        'pendente_netcontroll': tarefas_visiveis.filter(status='pendente_netcontroll').count(),
    }

    comerciais_visiveis = Task.objects.filter(encerrada=False, area='comercial')
    if not request.user.is_superuser:
        comerciais_visiveis = comerciais_visiveis.filter(responsavel=request.user)
    comercial_counts = {
        'aguardando_implantacao': comerciais_visiveis.filter(fase='aprovado_aguardando_implantacao').count(),
        'lead_inicial': comerciais_visiveis.filter(fase='lead_inicial').count(),
        'apresentacao': comerciais_visiveis.filter(fase='apresentacao').count(),
        'propostas': comerciais_visiveis.filter(fase='enviar_proposta').count(),
        'aguardando_retorno': comerciais_visiveis.filter(fase='aguardando_retorno').count(),
    }

    if request.user.is_superuser:
        hoje = date.today()
        inicio_semana = hoje - timedelta(days=hoje.weekday())
        inicio_semana_dt = timezone.make_aware(
            datetime.combine(inicio_semana, datetime.min.time())
        )
        desempenho_usuarios = User.objects.filter(is_active=True).annotate(
            tickets_abertos=Count(
                'tarefas',
                filter=Q(tarefas__area='tickets', tarefas__encerrada=False),
            ),
            tickets_em_dia=Count(
                'tarefas',
                filter=Q(
                    tarefas__area='tickets',
                    tarefas__encerrada=False,
                    tarefas__prazo__gt=hoje,
                ),
            ),
            tickets_hoje=Count(
                'tarefas',
                filter=Q(
                    tarefas__area='tickets',
                    tarefas__encerrada=False,
                    tarefas__prazo=hoje,
                ),
            ),
            tickets_atrasados=Count(
                'tarefas',
                filter=Q(
                    tarefas__area='tickets',
                    tarefas__encerrada=False,
                    tarefas__prazo__lt=hoje,
                ),
            ),
            tickets_sem_prazo=Count(
                'tarefas',
                filter=Q(
                    tarefas__area='tickets',
                    tarefas__encerrada=False,
                    tarefas__prazo__isnull=True,
                ),
            ),
            movimentados_semana=Count(
                'tarefas',
                filter=Q(
                    tarefas__area='tickets',
                    tarefas__atualizado_em__gte=inicio_semana_dt,
                ),
            ),
            finalizados_semana=Count(
                'tarefas',
                filter=Q(
                    tarefas__area='tickets',
                    tarefas__encerrada=True,
                    tarefas__encerrado_em__gte=inicio_semana_dt,
                ),
            ),
            finalizados_total=Count(
                'tarefas',
                filter=Q(tarefas__area='tickets', tarefas__encerrada=True),
            ),
        ).order_by('first_name', 'username')
        total_tarefas = Task.objects.filter(encerrada=False, area='tickets').count()
        tarefas_ativas = Task.objects.filter(encerrada=False, area='tickets', prazo__gt=hoje).count()
        tarefas_para_hoje = Task.objects.filter(encerrada=False, area='tickets', prazo=hoje).count()
        tarefas_atrasadas = Task.objects.filter(encerrada=False, area='tickets', prazo__lt=hoje).count()
        minhas_tarefas = Task.objects.filter(encerrada=False, area='tickets', responsavel=request.user).count()
        limite_parado = timezone.now() - timedelta(days=3)
        gargalos = {
            'sem_responsavel': Task.objects.filter(encerrada=False, responsavel__isnull=True).count(),
            'sem_movimento': Task.objects.filter(encerrada=False, atualizado_em__lt=limite_parado).count(),
            'bloqueados': Task.objects.filter(encerrada=False, area='relacionada', dependencias__encerrada=False).distinct().count(),
        }
        return render(request, 'app/dashboard.html', {
            'total_tarefas': total_tarefas,
            'tarefas_ativas': tarefas_ativas,
            'tarefas_para_hoje': tarefas_para_hoje,
            'tarefas_atrasadas': tarefas_atrasadas,
            'minhas_tarefas': minhas_tarefas,
            'comercial_counts': comercial_counts,
            'is_admin': True,
            'status_counts': status_counts,
            'desempenho_usuarios': desempenho_usuarios,
            'inicio_semana': inicio_semana,
            'gargalos': gargalos,
        })
    else:
        hoje = date.today()
        total_tarefas = Task.objects.filter(encerrada=False, area='tickets', responsavel=request.user).count()
        minhas_tarefas = total_tarefas
        tarefas_ativas = Task.objects.filter(encerrada=False, area='tickets', responsavel=request.user, prazo__gt=hoje).count()
        tarefas_para_hoje = Task.objects.filter(encerrada=False, area='tickets', responsavel=request.user, prazo=hoje).count()
        tarefas_atrasadas = Task.objects.filter(encerrada=False, area='tickets', responsavel=request.user, prazo__lt=hoje).count()
        return render(request, 'app/dashboard.html', {
            'total_tarefas': total_tarefas,
            'minhas_tarefas': minhas_tarefas,
            'tarefas_ativas': tarefas_ativas,
            'tarefas_para_hoje': tarefas_para_hoje,
            'tarefas_atrasadas': tarefas_atrasadas,
            'comercial_counts': comercial_counts,
            'is_admin': False,
            'status_counts': status_counts,
        })

@login_required(login_url='/login/')
def area_gabriel(request):
    if not _pode_acessar_area_gabriel(request.user):
        raise PermissionDenied

    configuracao = AcessoAreaGabriel.objects.filter(
        usuario=request.user,
    ).first()
    if not _area_gabriel_desbloqueada(request):
        erro_acesso = ''
        if request.method == 'POST' and 'cadastrar_pin' in request.POST and not configuracao:
            senha_atual = request.POST.get('senha_atual', '')
            pin = request.POST.get('pin', '').strip()
            confirmar_pin = request.POST.get('confirmar_pin', '').strip()
            usuario = authenticate(
                request,
                username=request.user.username,
                password=senha_atual,
            )
            if usuario is None:
                erro_acesso = 'Senha atual incorreta.'
            elif not pin.isdigit() or not 4 <= len(pin) <= 8:
                erro_acesso = 'O PIN deve conter entre 4 e 8 números.'
            elif pin != confirmar_pin:
                erro_acesso = 'A confirmação do PIN não confere.'
            else:
                AcessoAreaGabriel.objects.create(
                    usuario=request.user,
                    pin_hash=make_password(pin),
                )
                request.session['area_gabriel_pin_ate'] = (
                    timezone.now().timestamp() + TEMPO_AREA_GABRIEL
                )
                return redirect('area_gabriel')
        elif request.method == 'POST' and 'redefinir_pin' in request.POST and configuracao:
            usuario = authenticate(
                request,
                username=request.user.username,
                password=request.POST.get('senha_atual', ''),
            )
            pin = request.POST.get('novo_pin', '').strip()
            confirmar_pin = request.POST.get('confirmar_pin', '').strip()
            if usuario is None:
                erro_acesso = 'Senha atual incorreta.'
            elif not pin.isdigit() or not 4 <= len(pin) <= 8:
                erro_acesso = 'O PIN deve conter entre 4 e 8 números.'
            elif pin != confirmar_pin:
                erro_acesso = 'A confirmação do PIN não confere.'
            else:
                configuracao.pin_hash = make_password(pin)
                configuracao.save(update_fields=['pin_hash', 'atualizado_em'])
                request.session['area_gabriel_pin_ate'] = (
                    timezone.now().timestamp() + TEMPO_AREA_GABRIEL
                )
                messages.success(request, 'PIN redefinido com sucesso!')
                return redirect('area_gabriel')
        elif request.method == 'POST' and 'desbloquear_area' in request.POST and configuracao:
            pin = request.POST.get('pin', '').strip()
            if check_password(pin, configuracao.pin_hash):
                request.session['area_gabriel_pin_ate'] = (
                    timezone.now().timestamp() + TEMPO_AREA_GABRIEL
                )
                return redirect('area_gabriel')
            erro_acesso = 'PIN incorreto.'
        return render(request, 'app/area_gabriel_senha.html', {
            'erro_acesso': erro_acesso,
            'pin_cadastrado': configuracao is not None,
        })

    if request.method == 'POST' and 'alterar_pin' in request.POST:
        pin_atual = request.POST.get('pin_atual', '').strip()
        novo_pin = request.POST.get('novo_pin', '').strip()
        confirmar_pin = request.POST.get('confirmar_pin', '').strip()
        if not configuracao or not check_password(pin_atual, configuracao.pin_hash):
            messages.error(request, 'PIN atual incorreto.')
        elif not novo_pin.isdigit() or not 4 <= len(novo_pin) <= 8:
            messages.error(request, 'O novo PIN deve conter entre 4 e 8 números.')
        elif novo_pin != confirmar_pin:
            messages.error(request, 'A confirmação do novo PIN não confere.')
        else:
            configuracao.pin_hash = make_password(novo_pin)
            configuracao.save(update_fields=['pin_hash', 'atualizado_em'])
            messages.success(request, 'PIN alterado com sucesso!')
        return redirect('area_gabriel')

    if request.method == 'POST' and 'criar_tarefa_pessoal' in request.POST:
        titulo = request.POST.get('titulo', '').strip()
        area = request.POST.get('area', '')
        prioridade = request.POST.get('prioridade', 'media')
        data_texto = request.POST.get('data_conclusao', '')
        if data_texto:
            try:
                data_conclusao = date.fromisoformat(data_texto)
            except ValueError:
                data_conclusao = None
        else:
            data_conclusao = date.today() + timedelta(days=3)
        if (
            not titulo
            or area not in dict(TarefaPessoal.AREAS)
            or prioridade not in dict(TarefaPessoal.PRIORIDADES)
            or not data_conclusao
        ):
            messages.error(request, 'Informe a tarefa, a área e uma data válida.')
        else:
            TarefaPessoal.objects.create(
                titulo=titulo,
                area=area,
                data_conclusao=data_conclusao,
                prioridade=prioridade,
            )
            messages.success(request, 'Lembrete criado com sucesso!')
        return redirect('area_gabriel')

    tickets_netcamp = Task.objects.filter(
        responsavel=request.user,
        area='tickets',
        encerrada=False,
    ).select_related('cliente').annotate(
        ultima_atualizacao_comentario=Max('comentarios__criado_em'),
    ).order_by('-atualizado_em')
    return render(request, 'app/area_gabriel.html', {
        'tickets_netcamp': tickets_netcamp,
        'fases_netcamp': dict(Task.FASES_TICKETS),
        'tarefas_netcamp': _ordenar_tarefas_pessoais(TarefaPessoal.objects.filter(area='netcamp', concluida=False).prefetch_related('comentarios')),
        'tarefas_casa': _ordenar_tarefas_pessoais(TarefaPessoal.objects.filter(area='casa_yakisoba', concluida=False).prefetch_related('comentarios')),
        'tarefas_gabriel': _ordenar_tarefas_pessoais(TarefaPessoal.objects.filter(area='gabriel', concluida=False).prefetch_related('comentarios')),
        'tarefas_arquivadas': TarefaPessoal.objects.filter(
            concluida=True,
        ).prefetch_related('comentarios').order_by('-concluida_em', '-data_conclusao'),
        'hoje': date.today(),
    })


@login_required(login_url='/login/')
@require_POST
def concluir_tarefa_pessoal(request, tarefa_id):
    if not _pode_acessar_area_gabriel(request.user):
        raise PermissionDenied
    tarefa = get_object_or_404(TarefaPessoal, id=tarefa_id)
    tarefa.concluida = True
    tarefa.concluida_em = timezone.now()
    tarefa.save(update_fields=['concluida', 'concluida_em'])
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'ok': True})
    return redirect('area_gabriel')


@login_required(login_url='/login/')
@require_POST
def reabrir_tarefa_pessoal(request, tarefa_id):
    if not _pode_acessar_area_gabriel(request.user) or not _area_gabriel_desbloqueada(request):
        raise PermissionDenied
    tarefa = get_object_or_404(TarefaPessoal, id=tarefa_id)
    tarefa.concluida = False
    tarefa.concluida_em = None
    tarefa.save(update_fields=['concluida', 'concluida_em'])
    messages.success(request, 'Tarefa reaberta e devolvida ao checklist.')
    return redirect('area_gabriel')


@login_required(login_url='/login/')
@require_POST
def alterar_prioridade_tarefa_pessoal(request, tarefa_id):
    if not _pode_acessar_area_gabriel(request.user) or not _area_gabriel_desbloqueada(request):
        raise PermissionDenied
    tarefa = get_object_or_404(TarefaPessoal, id=tarefa_id)
    prioridade = request.POST.get('prioridade', '')
    if prioridade not in dict(TarefaPessoal.PRIORIDADES):
        messages.error(request, 'Selecione uma prioridade válida.')
    else:
        tarefa.prioridade = prioridade
        tarefa.save(update_fields=['prioridade'])
        messages.success(request, 'Prioridade atualizada.')
    return redirect(f"{reverse('area_gabriel')}?tarefa={tarefa.id}")


@login_required(login_url='/login/')
@require_POST
def excluir_tarefa_pessoal(request, tarefa_id):
    if not _pode_acessar_area_gabriel(request.user) or not _area_gabriel_desbloqueada(request):
        raise PermissionDenied
    get_object_or_404(TarefaPessoal, id=tarefa_id).delete()
    messages.success(request, 'Lembrete excluído.')
    return redirect('area_gabriel')


@login_required(login_url='/login/')
@require_POST
def adicionar_comentario_tarefa_pessoal(request, tarefa_id):
    if not _pode_acessar_area_gabriel(request.user) or not _area_gabriel_desbloqueada(request):
        raise PermissionDenied
    tarefa = get_object_or_404(TarefaPessoal, id=tarefa_id)
    texto = request.POST.get('texto', '').strip()
    if texto:
        ComentarioTarefaPessoal.objects.create(tarefa=tarefa, texto=texto)
        messages.success(request, 'Comentário adicionado.')
    else:
        messages.error(request, 'O comentário não pode ficar vazio.')
    return redirect(f"{reverse('area_gabriel')}?tarefa={tarefa.id}")


@login_required(login_url='/login/')
@require_POST
def editar_comentario_tarefa_pessoal(request, comentario_id):
    if not _pode_acessar_area_gabriel(request.user) or not _area_gabriel_desbloqueada(request):
        raise PermissionDenied
    comentario = get_object_or_404(ComentarioTarefaPessoal, id=comentario_id)
    texto = request.POST.get('texto', '').strip()
    if texto:
        comentario.texto = texto
        comentario.editado_em = timezone.now()
        comentario.save(update_fields=['texto', 'editado_em'])
        messages.success(request, 'Comentário atualizado.')
    else:
        messages.error(request, 'O comentário não pode ficar vazio.')
    return redirect(f"{reverse('area_gabriel')}?tarefa={comentario.tarefa_id}")


@login_required(login_url='/login/')
@require_POST
def excluir_comentario_tarefa_pessoal(request, comentario_id):
    if not _pode_acessar_area_gabriel(request.user) or not _area_gabriel_desbloqueada(request):
        raise PermissionDenied
    comentario = get_object_or_404(ComentarioTarefaPessoal, id=comentario_id)
    tarefa_id = comentario.tarefa_id
    comentario.delete()
    messages.success(request, 'Comentário excluído.')
    return redirect(f"{reverse('area_gabriel')}?tarefa={tarefa_id}")


@login_required(login_url='/login/')
def busca_global(request):
    termo = request.GET.get('q', '').strip()
    resultados = {
        'tickets': Task.objects.none(),
        'clientes': Cliente.objects.none(),
        'procedimentos': ProcedimentoInterno.objects.none(),
        'erros': ErroConhecido.objects.none(),
    }
    if termo:
        tickets_encontrados = Task.objects.filter(
            Q(titulo__icontains=termo)
            | Q(descricao__icontains=termo)
            | Q(cliente__nome_fantasia__icontains=termo)
            | Q(cliente__razao_social__icontains=termo)
            | Q(cliente__codigo__icontains=termo)
        )
        if not request.user.is_superuser:
            tickets_encontrados = tickets_encontrados.filter(
                Q(responsavel=request.user) | Q(participantes=request.user),
            )
        resultados = {
            'tickets': tickets_encontrados.select_related(
                'cliente', 'responsavel',
            ).distinct().order_by('-atualizado_em')[:30],
            'clientes': Cliente.objects.filter(
                Q(nome_fantasia__icontains=termo)
                | Q(razao_social__icontains=termo)
                | Q(codigo__icontains=termo)
            ).order_by('nome_fantasia')[:30],
            'procedimentos': ProcedimentoInterno.objects.filter(
                Q(titulo__icontains=termo) | Q(conteudo__icontains=termo)
            ).order_by('titulo')[:30],
            'erros': ErroConhecido.objects.filter(
                Q(palavra_chave__icontains=termo)
                | Q(descricao__icontains=termo)
                | Q(medida_corretiva__icontains=termo)
            ).order_by('-atualizado_em')[:30],
        }
    total = sum(len(lista) for lista in resultados.values())
    return render(request, 'app/busca_global.html', {
        'termo': termo,
        'resultados': resultados,
        'total_resultados': total,
    })


@login_required(login_url='/login/')
def tarefas(request):
    filtro = request.GET.get('filtro', 'todas')
    cliente_filtro = request.GET.get('cliente', '').strip()
    responsavel_filtro = request.GET.get('responsavel', '').strip()
    status_filtros = dict(Task.STATUS_CHOICES)
    hoje = date.today()
    tarefas = Task.objects.filter(encerrada=False)
    if not request.user.is_superuser:
        tarefas = tarefas.filter(
            Q(responsavel=request.user) | Q(participantes=request.user)
        )
    if filtro in status_filtros:
        tarefas = tarefas.filter(status=filtro)
    elif filtro == 'minhas':
        tarefas = tarefas.filter(responsavel=request.user)
    elif filtro == 'ativas':
        tarefas = tarefas.filter(prazo__gt=hoje)
    elif filtro == 'hoje':
        tarefas = tarefas.filter(prazo=hoje)
    elif filtro == 'atrasadas':
        tarefas = tarefas.filter(prazo__lt=hoje)
    tarefas = tarefas.order_by('-atualizado_em').distinct()
    tarefas = tarefas.filter(area='tickets')
    selected_responsavel_id = None
    if request.user.is_superuser and responsavel_filtro.isdigit() and User.objects.filter(
        id=responsavel_filtro,
        is_active=True,
    ).exists():
        selected_responsavel_id = int(responsavel_filtro)
        tarefas = tarefas.filter(responsavel_id=selected_responsavel_id)
    else:
        responsavel_filtro = ''

    selected_cliente_id = None
    if cliente_filtro == 'sem_cliente':
        tarefas = tarefas.filter(cliente__isnull=True)
    elif cliente_filtro.isdigit() and Cliente.objects.filter(id=cliente_filtro).exists():
        selected_cliente_id = int(cliente_filtro)
        tarefas = tarefas.filter(cliente_id=selected_cliente_id)
    else:
        cliente_filtro = ''

    tarefas = tarefas.select_related('cliente', 'responsavel').annotate(
        ultima_atualizacao_comentario=Max('comentarios__criado_em')
    )
    fases = dict(Task.FASES_TICKETS)
    view_mode = request.GET.get('view', 'kanban')
    if view_mode not in ['kanban', 'lista']:
        view_mode = 'kanban'
    users = User.objects.filter(is_active=True).order_by('username') if request.user.is_superuser else None
    # contador de tarefas encerradas para exibir no botão interno
    if request.user.is_superuser:
        encerradas_count = Task.objects.filter(encerrada=True, area='tickets').count()
    else:
        encerradas_count = Task.objects.filter(encerrada=True, area='tickets', responsavel=request.user).count()

    return render(request, 'app/kanban.html', {
        'tarefas': tarefas,
        'fases': fases,
        'filtro_atual': filtro,
        'view_mode': view_mode,
        'is_admin': request.user.is_superuser,
        'users': users,
        'encerradas_count': encerradas_count,
        'clientes': Cliente.objects.all(),
        'cliente_filtro': cliente_filtro,
        'selected_cliente_id': selected_cliente_id,
        'responsavel_filtro': responsavel_filtro,
        'selected_responsavel_id': selected_responsavel_id,
    })


@login_required(login_url='/login/')
def comercial(request):
    tarefas = Task.objects.filter(encerrada=False, area='comercial')
    if not request.user.is_superuser:
        tarefas = tarefas.filter(
            Q(responsavel=request.user) | Q(participantes=request.user)
        ).distinct()

    fase_filtro = request.GET.get('fase', '')
    if fase_filtro in dict(Task.FASES_COMERCIAL):
        tarefas = tarefas.filter(fase=fase_filtro)
    else:
        fase_filtro = ''

    tarefas = tarefas.select_related('cliente', 'responsavel').annotate(
        ultima_atualizacao_comentario=Max('comentarios__criado_em')
    ).order_by('-atualizado_em')
    view_mode = request.GET.get('view', 'kanban')
    if view_mode not in ('kanban', 'lista'):
        view_mode = 'kanban'

    return render(request, 'app/comercial.html', {
        'tarefas': tarefas,
        'fases': dict(Task.FASES_COMERCIAL),
        'view_mode': view_mode,
        'is_admin': request.user.is_superuser,
        'fase_filtro': fase_filtro,
    })


@login_required(login_url='/login/')
def visitas_comerciais(request):
    return render(request, 'app/visitas_comerciais.html', {
        'visitas_comerciais': VisitaComercial.objects.all(),
        'formas_contato_visita': VisitaComercial.FORMAS_CONTATO,
        'potenciais_visita': VisitaComercial.POTENCIAIS,
    })


@login_required(login_url='/login/')
@require_POST
def salvar_visita_comercial(request, visita_id=None):
    visita = get_object_or_404(VisitaComercial, pk=visita_id) if visita_id is not None else None
    form = VisitaComercialForm(request.POST, instance=visita)
    if not form.is_valid():
        return JsonResponse({'erros': form.errors.get_json_data()}, status=400)
    registro = form.save(commit=False)
    if visita is None:
        registro.criado_por = request.user
    registro.save()
    return JsonResponse({'id': registro.id, 'url': reverse('editar_visita_comercial', args=[registro.id])})


@login_required(login_url='/login/')
@require_POST
def mover_tarefa(request, tarefa_id):
    tarefas_permitidas = Task.objects.filter(encerrada=False)
    if not request.user.is_superuser:
        tarefas_permitidas = tarefas_permitidas.filter(responsavel=request.user)

    tarefa = get_object_or_404(tarefas_permitidas, id=tarefa_id)
    nova_fase = request.POST.get('fase', '')
    fases_permitidas = Task.FASES_COMERCIAL if tarefa.area == 'comercial' else Task.FASES_TICKETS
    if nova_fase not in dict(fases_permitidas):
        return JsonResponse({'erro': 'Coluna inválida.'}, status=400)

    tarefa.fase = nova_fase
    tarefa.save(update_fields=['fase', 'atualizado_em'])
    return JsonResponse({
        'sucesso': True,
        'fase': nova_fase,
        'fase_nome': tarefa.get_fase_display(),
    })


@login_required(login_url='/login/')
def gerar_ticket_implantacao(request, tarefa_id):
    permitidas = Task.objects.filter(id=tarefa_id, area='comercial', encerrada=False, tarefa_comercial_simples=False)
    if not request.user.is_superuser:
        permitidas = permitidas.filter(responsavel=request.user)
    comercial = get_object_or_404(permitidas)

    if hasattr(comercial, 'ticket_implantacao'):
        messages.info(request, 'Este ticket comercial já possui um ticket de implantação.')
        return redirect('detalhes_tarefa', tarefa_id=comercial.ticket_implantacao.id)

    usuarios = User.objects.filter(is_active=True).order_by('first_name', 'username')
    clientes = Cliente.objects.filter(ativo=True).order_by('codigo', 'nome_fantasia')
    cliente_form = ClienteForm(prefix='cliente')
    contexto = {
        'comercial': comercial,
        'usuarios': usuarios,
        'clientes': clientes,
        'cliente_form': cliente_form,
        'parcelas_formulario': list(zip(request.POST.getlist('parcela_valor'), request.POST.getlist('parcela_vencimento'))),
    }
    if request.method != 'POST':
        return render(request, 'app/disparo_novo_cliente.html', contexto)

    def valor_decimal(nome, obrigatorio=False):
        texto = request.POST.get(nome, '').strip().replace('R$', '').replace(' ', '')
        if not texto:
            if obrigatorio:
                raise ValueError
            return None
        if ',' in texto:
            texto = texto.replace('.', '').replace(',', '.')
        valor = Decimal(texto)
        if valor < 0 or (obrigatorio and valor == 0):
            raise ValueError
        return valor

    novo_cliente = request.POST.get('novo_cliente') == '1'
    cliente = None
    if novo_cliente:
        cliente_form = ClienteForm(request.POST, prefix='cliente')
        contexto['cliente_form'] = cliente_form
        if cliente_form.is_valid():
            cliente = cliente_form.save(commit=False)
        else:
            messages.error(request, 'Confira os dados do novo cliente.')
            return render(request, 'app/disparo_novo_cliente.html', contexto)
    else:
        cliente_id = request.POST.get('cliente_id')
        cliente = Cliente.objects.filter(id=cliente_id, ativo=True).first()

    try:
        responsavel_tecnico = usuarios.get(id=request.POST.get('responsavel_tecnico'))
        responsavel_cobranca = usuarios.get(id=request.POST.get('responsavel_cobranca'))
        responsavel_fiscal = usuarios.get(id=request.POST.get('responsavel_fiscal'))
        mensalidade = valor_decimal('valor_mensalidade', obrigatorio=True)
        implantacao_valor = valor_decimal('valor_implantacao')
        parcelas = ler_parcelas_implantacao(request.POST)
        if parcelas:
            implantacao_valor = sum(Decimal(parcela['valor']) for parcela in parcelas)
        primeira_cobranca = date.fromisoformat(request.POST.get('data_primeira_cobranca', ''))
        previsao_implantacao = date.fromisoformat(request.POST.get('previsao_implantacao', ''))
        if not cliente:
            raise ValueError
    except (ValueError, InvalidOperation, User.DoesNotExist):
        messages.error(request, 'Preencha todos os campos obrigatórios com valores válidos.')
        return render(request, 'app/disparo_novo_cliente.html', contexto)

    detalhes = request.POST.get('detalhes_implantacao', '').strip()
    with transaction.atomic():
        if novo_cliente:
            cliente.save()
        implantacao = Task.objects.create(
            titulo=comercial.titulo,
            descricao=detalhes or comercial.descricao,
            modulo=comercial.modulo,
            area='tickets',
            fase='implantacao',
            status='pendente_netcamp',
            prioridade=comercial.prioridade,
            responsavel=responsavel_tecnico,
            cliente=cliente,
            prazo=previsao_implantacao,
            origem_comercial=comercial,
            origem_disparo=comercial,
            tipo_disparo='implantacao',
        )
        cobranca = Task.objects.create(
            titulo=f'Cobrança inicial — {cliente.nome_fantasia}',
            descricao=(
                f'Cobrança por boleto.\nMensalidade recorrente: R$ {mensalidade:.2f}.\n'
                + (f'Valor de implantação: R$ {implantacao_valor:.2f}.\n' if implantacao_valor is not None else 'Sem cobrança de implantação.\n')
                + ''.join(f'Parcela {i}: R$ {parcela["valor"]}, vencimento {date.fromisoformat(parcela["vencimento"]).strftime("%d/%m/%Y")}.\n' for i, parcela in enumerate(parcelas, 1))
                + f'Primeira cobrança: {primeira_cobranca.strftime("%d/%m/%Y")}.'
            ),
            area='comercial', fase='novas_cobrancas', status='pendente_netcamp',
            prioridade=comercial.prioridade, responsavel=responsavel_cobranca,
            cliente=cliente, prazo=min([primeira_cobranca] + [date.fromisoformat(parcela['vencimento']) for parcela in parcelas]), origem_disparo=comercial,
            tipo_disparo='cobranca', valor_mensalidade=mensalidade,
            valor_implantacao=implantacao_valor,
            parcelas_implantacao=parcelas,
            data_primeira_cobranca=primeira_cobranca,
            bloqueia_encerramento=True,
        )
        planilha = Task.objects.create(
            titulo=f'Planilha Fiscal — {cliente.nome_fantasia}',
            descricao='Enviar a planilha fiscal em branco ao cliente e acompanhar o preenchimento pelo contador até a configuração no PDV.',
            area='comercial', fase='planilha_fiscal', status='pendente_netcamp',
            prioridade=comercial.prioridade, responsavel=responsavel_fiscal,
            cliente=cliente, prazo=previsao_implantacao, origem_disparo=comercial,
            tipo_disparo='planilha_fiscal',
            bloqueia_encerramento=True,
        )
        vendedor = comercial.responsavel
        for tarefa_gerada in (implantacao, cobranca, planilha):
            if vendedor and vendedor != tarefa_gerada.responsavel:
                tarefa_gerada.participantes.add(vendedor)
            notificar_atribuicao(tarefa_gerada, tarefa_gerada.responsavel, request.user)

        checklist_implantacao = [
        'SQL/Concentrador/PDV/Terminais/SAT',
        'Configuração de Impressoras e fixação de IP das mesmas',
        'Checar se possui demais licenças e se possuir, instalar (E-commerce, Xbot, Marketing, QR Code Mesa)',
        'Criar grupo de suporte e colocar todos da NetCamp como ADM',
        'Inserir descrição de atendimento no grupo de suporte',
        'Instalar Anydesks e colocar nossa senha padrão',
        'Inserir acessos do Anydesk na planilha ACESSOS ONLINE',
        'Criar Usuário NetCamp 999 com senha 753951',
        'Entregar manual de procedimentos básicos do sistema',
        'Treinamento básico conforme itens do mesmo manual',
        ]
        checklist_cobranca = ['Gerar boleto da primeira mensalidade', 'Enviar boleto ao cliente']
        if parcelas:
            checklist_cobranca[:0] = [f'Gerar boleto de implantação — parcela {i}: R$ {parcela["valor"]} ({date.fromisoformat(parcela["vencimento"]).strftime("%d/%m/%Y")})' for i, parcela in enumerate(parcelas, 1)]
        elif implantacao_valor is not None:
            checklist_cobranca.insert(0, 'Gerar boleto do valor de implantação')
        checklist_planilha = [
            'Enviar planilha fiscal em branco ao cliente',
            'Aguardar preenchimento pelo contador',
            'Receber e anexar a planilha preenchida',
            'Inserir e conferir os dados fiscais no PDV',
        ]
        for tarefa_checklist, itens in (
            (implantacao, checklist_implantacao),
            (cobranca, checklist_cobranca),
            (planilha, checklist_planilha),
        ):
            for descricao in itens:
                ChecklistItem.objects.create(task=tarefa_checklist, descricao=descricao, criado_por=request.user)

        for comentario in comercial.comentarios.all():
            comentario_copiado = Comment.objects.create(
                task=implantacao, autor=comentario.autor, texto=comentario.texto,
            )
            Comment.objects.filter(pk=comentario_copiado.pk).update(criado_em=comentario.criado_em)

        for anexo in comercial.anexos.all():
            with anexo.arquivo.open('rb') as arquivo_origem:
                conteudo = ContentFile(arquivo_origem.read())
            anexo_copiado = AnexoTicket(
                tarefa=implantacao, nome_original=anexo.nome_original,
                tamanho=anexo.tamanho, enviado_por=anexo.enviado_por,
            )
            anexo_copiado.arquivo.save(anexo.nome_original, conteudo, save=False)
            anexo_copiado.save()
            AnexoTicket.objects.filter(pk=anexo_copiado.pk).update(criado_em=anexo.criado_em)

    messages.success(
        request,
        'Disparo concluído: implantação, cobrança e Planilha Fiscal foram criadas!',
    )
    return redirect('detalhes_tarefa', tarefa_id=implantacao.id)


def ler_parcelas_implantacao(dados):
    valores = dados.getlist('parcela_valor')
    vencimentos = dados.getlist('parcela_vencimento')
    if len(valores) != len(vencimentos) or len(valores) > 120:
        raise ValueError('Parcelas inválidas.')
    parcelas = []
    total = Decimal('0')
    for texto, vencimento in zip(valores, vencimentos):
        texto = texto.strip().replace('R$', '').replace(' ', '')
        if ',' in texto:
            texto = texto.replace('.', '').replace(',', '.')
        valor = Decimal(texto)
        if not valor.is_finite() or valor <= 0 or valor > Decimal('9999999999.99') or valor != valor.quantize(Decimal('0.01')):
            raise ValueError('Informe valores positivos com até duas casas decimais.')
        data_parcela = date.fromisoformat(vencimento)
        total += valor
        parcelas.append({'valor': f'{valor:.2f}', 'vencimento': data_parcela.isoformat()})
    if total > Decimal('9999999999.99'):
        raise ValueError('Total de implantação excede o limite permitido.')
    return parcelas


@login_required(login_url='/login/')
def criar_tarefa_relacionada(request, tarefa_id):
    tarefa_principal = get_object_or_404(Task, id=tarefa_id)
    pode_criar = (
        request.user.is_superuser
        or tarefa_principal.responsavel_id == request.user.id
        or tarefa_principal.participantes.filter(id=request.user.id).exists()
    )
    if not pode_criar:
        raise PermissionDenied

    usuarios = User.objects.filter(is_active=True).order_by('first_name', 'username')
    tipos = [
        escolha for escolha in Task._meta.get_field('tipo_disparo').choices
        if escolha[0] in ('cobranca', 'planilha_fiscal', 'tarefa_interna', 'retorno_cliente', 'outro')
    ]
    prioridades = [('baixa', 'Baixa'), ('media', 'Média'), ('alta', 'Alta'), ('urgente', 'Urgente')]
    contexto = {
        'tarefa_principal': tarefa_principal,
        'usuarios': usuarios,
        'tipos': tipos,
        'prioridades': prioridades,
        'parcelas_formulario': list(zip(request.POST.getlist('parcela_valor'), request.POST.getlist('parcela_vencimento'))),
    }
    if request.method != 'POST':
        return render(request, 'app/form_tarefa_relacionada.html', contexto)

    tipo = request.POST.get('tipo', '')
    titulo = request.POST.get('titulo', '').strip()
    descricao = request.POST.get('descricao', '').strip()
    prioridade = request.POST.get('prioridade', 'media')
    responsavel = usuarios.filter(id=request.POST.get('responsavel')).first()
    try:
        prazo = date.fromisoformat(request.POST.get('prazo', ''))
    except ValueError:
        prazo = None
    if tipo not in dict(tipos) or not titulo or not responsavel or not prazo or prioridade not in dict(prioridades):
        messages.error(request, 'Preencha todos os campos obrigatórios.')
        return render(request, 'app/form_tarefa_relacionada.html', contexto)

    def decimal_opcional(nome):
        texto = request.POST.get(nome, '').strip().replace('R$', '').replace(' ', '')
        if not texto:
            return None
        if ',' in texto:
            texto = texto.replace('.', '').replace(',', '.')
        valor = Decimal(texto)
        if valor < 0:
            raise InvalidOperation
        return valor

    valor_novo = valor_anterior = valor_adicional = primeira_cobranca = None
    parcelas = []
    motivo = ''
    if tipo == 'cobranca':
        try:
            valor_novo = decimal_opcional('valor_mensalidade')
            valor_anterior = decimal_opcional('valor_mensal_anterior')
            valor_adicional = decimal_opcional('valor_implantacao')
            parcelas = ler_parcelas_implantacao(request.POST)
            if parcelas:
                valor_adicional = sum(Decimal(parcela['valor']) for parcela in parcelas)
            primeira_cobranca = date.fromisoformat(request.POST.get('data_primeira_cobranca', ''))
            motivo = request.POST.get('motivo_alteracao', '').strip()
            if valor_novo is None or not motivo:
                raise ValueError
        except (ValueError, InvalidOperation):
            messages.error(request, 'Informe o novo valor mensal, a data da cobrança e o motivo da alteração.')
            return render(request, 'app/form_tarefa_relacionada.html', contexto)

    relacionada = Task.objects.create(
        titulo=titulo,
        descricao=descricao,
        area='relacionada',
        fase='tarefas_internas',
        status='pendente_netcamp',
        prioridade=prioridade,
        responsavel=responsavel,
        cliente=tarefa_principal.cliente,
        prazo=prazo,
        origem_disparo=tarefa_principal,
        tipo_disparo=tipo,
        bloqueia_encerramento=request.POST.get('bloqueia_encerramento') == '1',
        valor_mensalidade=valor_novo,
        valor_mensal_anterior=valor_anterior,
        valor_implantacao=valor_adicional,
        parcelas_implantacao=parcelas,
        data_primeira_cobranca=primeira_cobranca,
        motivo_alteracao=motivo,
    )
    if tarefa_principal.responsavel and tarefa_principal.responsavel != responsavel:
        relacionada.participantes.add(tarefa_principal.responsavel)
    notificar_atribuicao(relacionada, responsavel, request.user)
    messages.success(request, 'Tarefa relacionada criada e atribuída com sucesso!')
    return redirect('detalhes_tarefa', tarefa_id=tarefa_principal.id)

@login_required(login_url='/login/')
def atribuir_tarefa(request, tarefa_id):
    tarefa = get_object_or_404(Task, id=tarefa_id)
    if not request.user.is_superuser:
        messages.error(request, 'Apenas administradores podem atribuir responsáveis.')
        return redirect('tarefas')

    if request.method == 'POST':
        responsavel_anterior_id = tarefa.responsavel_id
        responsavel_id = request.POST.get('responsavel')
        if responsavel_id:
            tarefa.responsavel = get_object_or_404(User, id=responsavel_id)
        else:
            tarefa.responsavel = None
        tarefa.save()
        if tarefa.responsavel_id != responsavel_anterior_id:
            notificar_atribuicao(tarefa, tarefa.responsavel, request.user)
        messages.success(request, 'Responsável atualizado!')

    return redirect('tarefas')

@login_required(login_url='/login/')
def criar_tarefa(request):
    area = request.POST.get('area', request.GET.get('area', 'tickets'))
    if area not in dict(Task.AREAS):
        area = 'tickets'
    fases_disponiveis = Task.FASES_COMERCIAL if area == 'comercial' else Task.FASES_TICKETS
    users = User.objects.filter(is_active=True).order_by('username')
    simples = area == 'comercial' and request.POST.get('simples', request.GET.get('simples')) == '1'
    if simples:
        fases_disponiveis = [('tarefas_comerciais', 'Tarefas Comerciais'), ('cobrancas_avulsas', 'Cobranças avulsas de clientes')]
    contexto = {'users': users, 'status_choices': Task.STATUS_CHOICES, 'modulos': Task.MODULOS, 'fases': fases_disponiveis, 'area': area, 'clientes': Cliente.objects.filter(ativo=True), 'simples': simples}
    if request.method == 'POST':
        status = 'pendente_netcamp' if simples else request.POST.get('status')
        responsavel_informado = request.POST.get('responsavel', '')
        if simples and (not request.POST.get('titulo', '').strip() or not responsavel_informado.isdigit() or not users.filter(pk=responsavel_informado).exists() or request.POST.get('fase') not in dict(fases_disponiveis)):
            messages.error(request, 'Informe o título, responsável e coluna da tarefa.')
            return render(request, 'app/criar_tarefa.html', contexto)
        if status not in dict(Task.STATUS_CHOICES):
            messages.error(request, 'Selecione um status válido.')
            return render(request, 'app/criar_tarefa.html', {
                'users': users,
                'status_choices': Task.STATUS_CHOICES,
                'modulos': Task.MODULOS,
                'fases': fases_disponiveis,
                'area': area,
                'simples': simples,
                'clientes': Cliente.objects.filter(ativo=True),
            })

        modulo = request.POST.get('modulo', '')
        if modulo not in dict(Task.MODULOS):
            messages.error(request, 'Selecione um módulo válido.')
            return render(request, 'app/criar_tarefa.html', {
                'users': users,
                'status_choices': Task.STATUS_CHOICES,
                'modulos': Task.MODULOS,
                'fases': fases_disponiveis,
                'area': area,
                'simples': simples,
                'clientes': Cliente.objects.filter(ativo=True),
            })

        responsavel_id = request.POST.get('responsavel')
        if responsavel_id:
            responsavel = get_object_or_404(
                User, id=responsavel_id, is_active=True,
            )
        elif request.user.is_superuser:
            responsavel = None
        else:
            responsavel = request.user

        prazo = request.POST.get('prazo')
        if not prazo:
            prazo = date.today() + timedelta(days=3)

        cliente = None
        if request.POST.get('cliente'):
            cliente = get_object_or_404(Cliente, id=request.POST['cliente'], ativo=True)
        elif request.POST.get('cliente_busca', '').strip():
            busca_cliente = request.POST['cliente_busca'].strip()
            codigo_digitado = busca_cliente.split('·', 1)[0].strip()
            candidatos = Cliente.objects.filter(ativo=True).filter(
                Q(codigo__iexact=codigo_digitado)
                | Q(nome_fantasia__iexact=busca_cliente)
                | Q(razao_social__iexact=busca_cliente)
            )
            if not candidatos.exists():
                candidatos = Cliente.objects.filter(ativo=True).filter(
                    Q(codigo__icontains=busca_cliente)
                    | Q(nome_fantasia__icontains=busca_cliente)
                    | Q(razao_social__icontains=busca_cliente)
                )
            if candidatos.count() == 1:
                cliente = candidatos.first()
            else:
                messages.error(
                    request,
                    'Selecione um cliente da lista de sugestões.'
                    if candidatos.exists()
                    else 'Nenhum cliente foi encontrado com esse texto.',
                )
                return render(request, 'app/criar_tarefa.html', {
                    'users': users,
                    'status_choices': Task.STATUS_CHOICES,
                    'modulos': Task.MODULOS,
                    'fases': fases_disponiveis,
                    'area': area,
                    'simples': simples,
                    'clientes': Cliente.objects.filter(ativo=True),
                })

        tarefa = Task.objects.create(
            titulo=request.POST['titulo'],
            tarefa_comercial_simples=simples,
            descricao=request.POST.get('descricao', ''),
            modulo=modulo,
            area=area,
            fase=request.POST['fase'],
            status=status,
            prioridade=request.POST.get('prioridade', 'media'),
            responsavel=responsavel,
            cliente=cliente,
            prazo=prazo,
        )
        tarefa.participantes.set(
            User.objects.filter(is_active=True, id__in=request.POST.getlist('participantes')).exclude(id=tarefa.responsavel_id)
        )
        notificar_atribuicao(tarefa, tarefa.responsavel, request.user)

        checklists_padrao = {
            'comercial': [
                'Apresentar sistema',
                'Proposta',
                'Pedido Aprovado',
                'Criar Grupo de Suporte',
                'Cliente orientado',
                'Solicitação dos dados',
                'Cardápio',
                'Inserido Cardápio',
                'Contrato Enviado',
                'Contrato Assinado',
            ],
            'implantacao': [
                'SQL/Concentrador/PDV/Terminais/SAT',
                'Configuração de Impressoras e fixação de IP das mesmas',
                'Checar se possui demais licenças e se possuir, instalar (E-commerce, Xbot, Marketing, QR Code Mesa)',
                'Criar grupo de suporte e colocar todos da NetCamp como ADM',
                'Inserir descrição de atendimento no grupo de suporte',
                'Instalar Anydesks e colocar nossa senha padrão',
                'Inserir acessos do Anydesk na planilha ACESSOS ONLINE',
                'Criar Usuário NetCamp 999 com senha 753951',
                'Entregar manual de procedimentos básicos do sistema',
                'Treinamento básico conforme itens do mesmo manual',
                'Enviar Planilha Fiscal para Contador preencher',
                'Orientar cliente sobre obrigações e importância da Planilha Fiscal',
            ],
            'tickets_abertos': [
                'Chamado registrado e categorizado',
                'Diagnóstico inicial realizado',
                'Solução aplicada / testada',
                'Cliente notificado sobre resolução',
                'Chamado encerrado',
            ],
        }

        checklist_key = 'comercial' if tarefa.area == 'comercial' else tarefa.fase
        if not simples and checklist_key in checklists_padrao:
            for descricao in checklists_padrao[checklist_key]:
                ChecklistItem.objects.create(
                    task=tarefa,
                    descricao=descricao,
                    criado_por=request.user,
                )

        messages.success(request, 'Tarefa comercial criada!' if simples else 'Ticket criado com checklists automáticos!')
        return redirect('comercial' if area == 'comercial' else 'tarefas')
    return render(request, 'app/criar_tarefa.html', contexto)

@login_required(login_url='/login/')
def detalhes_tarefa(request, tarefa_id):
    tarefa = get_object_or_404(Task, id=tarefa_id)
    pode_editar = tarefa.responsavel_id == request.user.id
    fases_disponiveis = (
        Task.FASES_COMERCIAL if tarefa.area == 'comercial' else Task.FASES_TICKETS
    )
    prioridades = [
        ('baixa', 'Baixa'),
        ('media', 'Média'),
        ('alta', 'Alta'),
        ('urgente', 'Urgente'),
    ]
    if request.method == 'POST':
        if 'enviar_anexo' in request.POST:
            if not (pode_editar or request.user.is_superuser):
                messages.error(request, 'Somente o responsável atual ou um administrador pode anexar arquivos.')
                return redirect('detalhes_tarefa', tarefa_id=tarefa.id)

            arquivo = request.FILES.get('arquivo')
            extensoes_permitidas = {
                '.pdf', '.png', '.jpg', '.jpeg', '.gif', '.webp',
                '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx',
                '.txt', '.csv', '.zip', '.rar', '.7z',
            }
            if not arquivo:
                messages.error(request, 'Selecione um arquivo para anexar.')
            elif arquivo.size > 20 * 1024 * 1024:
                messages.error(request, 'O arquivo deve ter no máximo 20 MB.')
            elif Path(arquivo.name).suffix.lower() not in extensoes_permitidas:
                messages.error(request, 'Este tipo de arquivo não é permitido.')
            else:
                AnexoTicket.objects.create(
                    tarefa=tarefa,
                    arquivo=arquivo,
                    nome_original=Path(arquivo.name).name[:255],
                    tamanho=arquivo.size,
                    enviado_por=request.user,
                )
                messages.success(request, 'Anexo enviado com sucesso!')
        elif 'editar_ticket' in request.POST:
            if not pode_editar:
                messages.error(
                    request,
                    'Somente o responsável atual pode editar os dados deste ticket.',
                )
                return redirect('detalhes_tarefa', tarefa_id=tarefa.id)

            titulo = request.POST.get('titulo', '').strip()
            fase = request.POST.get('fase', '')
            status = request.POST.get('status', '')
            prioridade = request.POST.get('prioridade', '')
            modulo = request.POST.get('modulo', '')
            prazo_texto = request.POST.get('prazo', '').strip()
            if not titulo:
                messages.error(request, 'Informe o título do ticket.')
                return redirect('detalhes_tarefa', tarefa_id=tarefa.id)
            if fase not in dict(fases_disponiveis):
                messages.error(request, 'Selecione uma coluna válida.')
                return redirect('detalhes_tarefa', tarefa_id=tarefa.id)
            if status not in dict(Task.STATUS_CHOICES):
                messages.error(request, 'Selecione um status válido.')
                return redirect('detalhes_tarefa', tarefa_id=tarefa.id)
            if prioridade not in dict(prioridades):
                messages.error(request, 'Selecione uma prioridade válida.')
                return redirect('detalhes_tarefa', tarefa_id=tarefa.id)
            if modulo not in dict(Task.MODULOS):
                messages.error(request, 'Selecione um módulo válido.')
                return redirect('detalhes_tarefa', tarefa_id=tarefa.id)

            prazo = None
            if prazo_texto:
                try:
                    prazo = date.fromisoformat(prazo_texto)
                except ValueError:
                    messages.error(request, 'Informe um prazo válido.')
                    return redirect('detalhes_tarefa', tarefa_id=tarefa.id)

            cliente_id = request.POST.get('cliente')
            tarefa.cliente = (
                get_object_or_404(Cliente, id=cliente_id, ativo=True)
                if cliente_id else None
            )
            tarefa.titulo = titulo
            tarefa.descricao = request.POST.get('descricao', '').strip()
            tarefa.modulo = modulo
            tarefa.fase = fase
            tarefa.status = status
            tarefa.prioridade = prioridade
            tarefa.prazo = prazo
            tarefa.save()
            messages.success(request, 'Dados do ticket atualizados com sucesso!')
        elif 'responsavel' in request.POST and request.user.is_superuser:
            responsavel_anterior_id = tarefa.responsavel_id
            responsavel_id = request.POST.get('responsavel')
            if responsavel_id:
                tarefa.responsavel = get_object_or_404(User, id=responsavel_id)
            else:
                tarefa.responsavel = None
            tarefa.save()
            if tarefa.responsavel_id != responsavel_anterior_id:
                notificar_atribuicao(tarefa, tarefa.responsavel, request.user)
            messages.success(request, 'Responsável atualizado!')
        elif 'salvar_participantes' in request.POST and (request.user.is_superuser or pode_editar):
            participantes = User.objects.filter(
                is_active=True, id__in=request.POST.getlist('participantes'),
            ).exclude(id=tarefa.responsavel_id)
            tarefa.participantes.set(participantes)
            messages.success(request, 'Participantes atualizados!')
        elif 'checklist' in request.POST:
            ChecklistItem.objects.create(
                task=tarefa,
                descricao=request.POST['descricao'],
                criado_por=request.user,
            )
        elif 'comentario' in request.POST:
            Comment.objects.create(
                task=tarefa,
                autor=request.user,
                texto=request.POST['texto'],
            )
            notificar_comentario(tarefa, request.user)
            messages.success(request, 'Comentário adicionado!')
        elif 'concluir_check' in request.POST:
            item = get_object_or_404(ChecklistItem, id=request.POST['item_id'], task=tarefa)
            item.concluido = not item.concluido
            item.save()
        elif 'atualizar_status' in request.POST and pode_editar:
            novo_status = request.POST.get('novo_status')
            if novo_status in dict(Task.STATUS_CHOICES):
                tarefa.status = novo_status
                tarefa.save()
                messages.success(request, 'Status atualizado!')
            else:
                messages.error(request, 'Selecione um status válido.')
        return redirect('detalhes_tarefa', tarefa_id=tarefa.id)
    users = User.objects.filter(is_active=True).order_by('username')
    return render(request, 'app/detalhes_tarefa.html', {
        'tarefa': tarefa,
        'is_admin': request.user.is_superuser,
        'users': users,
        'status_choices': Task.STATUS_CHOICES,
        'modulos': Task.MODULOS,
        'fases': fases_disponiveis,
        'prioridades': prioridades,
        'pode_editar': pode_editar,
        'pode_anexar': pode_editar or request.user.is_superuser,
        'checklist_pendente': tarefa.checklists.filter(concluido=False),
        'relacionadas_pendentes': tarefa.tarefas_disparadas.filter(encerrada=False, bloqueia_encerramento=True),
        'clientes': Cliente.objects.filter(
            Q(ativo=True) | Q(id=tarefa.cliente_id)
        ).distinct(),
        'agora': timezone.now(),
        'sugestoes_erros': ErroConhecido.objects.filter(modulo=tarefa.modulo)[:5] if tarefa.modulo else ErroConhecido.objects.none(),
        'sugestoes_procedimentos': ProcedimentoInterno.objects.filter(Q(titulo__icontains=tarefa.get_modulo_display()) | Q(conteudo__icontains=tarefa.get_modulo_display()))[:5] if tarefa.modulo else ProcedimentoInterno.objects.none(),
    })


@login_required(login_url='/login/')
@require_POST
def editar_comentario_ticket(request, tarefa_id, comentario_id):
    comentario = get_object_or_404(
        Comment.objects.select_related('autor'),
        id=comentario_id,
        task_id=tarefa_id,
    )
    if not (request.user.is_superuser or comentario.autor_id == request.user.id):
        messages.error(request, 'Você não tem permissão para editar este comentário.')
        return redirect(f"{reverse('detalhes_tarefa', args=[tarefa_id])}#comentarios")

    texto = request.POST.get('texto', '').strip()
    if not texto:
        messages.error(request, 'O comentário não pode ficar vazio.')
    else:
        comentario.texto = texto
        comentario.save(update_fields=['texto'])
        messages.success(request, 'Comentário atualizado com sucesso!')
    return redirect(f"{reverse('detalhes_tarefa', args=[tarefa_id])}#comentarios")


@login_required(login_url='/login/')
@require_POST
def excluir_comentario_ticket(request, tarefa_id, comentario_id):
    comentario = get_object_or_404(
        Comment.objects.select_related('autor'),
        id=comentario_id,
        task_id=tarefa_id,
    )
    if not (request.user.is_superuser or comentario.autor_id == request.user.id):
        messages.error(request, 'Você não tem permissão para excluir este comentário.')
    else:
        comentario.delete()
        messages.success(request, 'Comentário excluído com sucesso!')
    return redirect(f"{reverse('detalhes_tarefa', args=[tarefa_id])}#comentarios")


@login_required(login_url='/login/')
def baixar_anexo_ticket(request, anexo_id):
    anexo = get_object_or_404(AnexoTicket, id=anexo_id)
    return FileResponse(
        anexo.arquivo.open('rb'),
        as_attachment=True,
        filename=anexo.nome_original,
    )


@require_POST
@login_required(login_url='/login/')
def remover_anexo_ticket(request, anexo_id):
    anexo = get_object_or_404(
        AnexoTicket.objects.select_related('tarefa'),
        id=anexo_id,
    )
    tarefa = anexo.tarefa
    if not (
        tarefa.responsavel_id == request.user.id
        or request.user.is_superuser
    ):
        messages.error(
            request,
            'Somente o responsável atual ou um administrador pode remover anexos.',
        )
        return redirect('detalhes_tarefa', tarefa_id=tarefa.id)

    nome = anexo.nome_original
    anexo.arquivo.delete(save=False)
    anexo.delete()
    messages.success(request, f'Anexo “{nome}” removido com sucesso!')
    return redirect('detalhes_tarefa', tarefa_id=tarefa.id)


@login_required(login_url='/login/')
def calendario(request):
    hoje = date.today()
    semana_inicio = hoje - timedelta(days=hoje.weekday())
    semana_fim = semana_inicio + timedelta(days=6)

    week_days = []
    for i in range(7):
        dia = semana_inicio + timedelta(days=i)
        week_days.append({
            'label': dia.strftime('%a'),
            'date': dia,
            'is_today': dia == hoje,
            'tasks': Task.objects.filter(encerrada=False, prazo=dia).order_by('titulo'),
        })

    month_start = hoje.replace(day=1)
    next_month = (month_start + timedelta(days=32)).replace(day=1)
    month_end = next_month - timedelta(days=1)

    month_weeks = []
    first_weekday = month_start.weekday()
    first_calendar_day = month_start - timedelta(days=first_weekday)
    day_cursor = first_calendar_day
    while day_cursor <= month_end or day_cursor.weekday() != 0:
        week = []
        for _ in range(7):
            week.append({
                'date': day_cursor,
                'is_current_month': day_cursor.month == month_start.month,
                'is_today': day_cursor == hoje,
                'tasks': Task.objects.filter(encerrada=False, prazo=day_cursor).order_by('titulo'),
            })
            day_cursor += timedelta(days=1)
        month_weeks.append(week)

    month_tasks = Task.objects.filter(encerrada=False, prazo__month=hoje.month, prazo__year=hoje.year)

    return render(request, 'app/calendario.html', {
        'week_days': week_days,
        'week_start': semana_inicio,
        'week_end': semana_fim,
        'month_weeks': month_weeks,
        'month_name': month_start.strftime('%B').capitalize(),
        'current_year': hoje.year,
        'month_tasks': month_tasks,
    })


def _data_vencimento_mensal(despesa, ano, mes):
    ultimo_dia = monthrange(ano, mes)[1]
    return date(ano, mes, min(despesa.dia_vencimento, ultimo_dia))


@login_required(login_url='/login/')
@permission_required('app.acessar_financeiro', raise_exception=True)
def financeiro(request):
    form = DespesaFinanceiraForm()
    credito_em_edicao = None
    credito_form = CreditoMatrizForm()
    protesto_form = ClienteProtestadoForm()

    if request.method == 'POST':
        if 'salvar_despesa' in request.POST:
            form = DespesaFinanceiraForm(request.POST)
            if form.is_valid():
                despesa = form.save(commit=False)
                despesa.criado_por = request.user
                despesa.save()
                messages.success(request, 'Despesa recorrente cadastrada com sucesso!')
                return redirect('financeiro')
        elif 'alternar_despesa' in request.POST:
            despesa = get_object_or_404(
                DespesaFinanceira,
                id=request.POST.get('despesa_id'),
            )
            despesa.ativa = not despesa.ativa
            despesa.save(update_fields=['ativa', 'atualizado_em'])
            messages.success(
                request,
                'Despesa ativada!' if despesa.ativa else 'Despesa pausada!',
            )
            return redirect('financeiro')
        elif 'remover_despesa' in request.POST:
            despesa = get_object_or_404(
                DespesaFinanceira,
                id=request.POST.get('despesa_id'),
            )
            despesa.delete()
            messages.success(request, 'Despesa removida com sucesso!')
            return redirect('financeiro')
        elif 'salvar_credito' in request.POST:
            credito_id = request.POST.get('credito_id')
            credito_em_edicao = (
                get_object_or_404(CreditoMatriz, id=credito_id)
                if credito_id else None
            )
            credito_form = CreditoMatrizForm(
                request.POST,
                instance=credito_em_edicao,
            )
            if credito_form.is_valid():
                credito = credito_form.save(commit=False)
                if not credito.criado_por_id:
                    credito.criado_por = request.user
                credito.save()
                messages.success(
                    request,
                    'Crédito atualizado com sucesso!'
                    if credito_em_edicao else 'Crédito cadastrado com sucesso!',
                )
                return redirect('financeiro')
            if credito_em_edicao:
                erros = ' '.join(
                    erro
                    for lista_erros in credito_form.errors.values()
                    for erro in lista_erros
                )
                messages.error(request, erros or 'Revise os dados do crédito.')
                return redirect('financeiro')
        elif 'remover_credito' in request.POST:
            credito = get_object_or_404(
                CreditoMatriz,
                id=request.POST.get('credito_id'),
            )
            credito.delete()
            messages.success(request, 'Crédito removido com sucesso!')
            return redirect('financeiro')
        elif 'salvar_protesto' in request.POST:
            protesto_id = request.POST.get('protesto_id')
            protesto_existente = (
                get_object_or_404(ClienteProtestado, id=protesto_id)
                if protesto_id else None
            )
            protesto_form = ClienteProtestadoForm(
                request.POST,
                instance=protesto_existente,
            )
            if protesto_form.is_valid():
                protesto = protesto_form.save(commit=False)
                if not protesto.criado_por_id:
                    protesto.criado_por = request.user
                protesto.save()
                messages.success(
                    request,
                    'Protesto atualizado com sucesso!'
                    if protesto_existente else 'Cliente protestado registrado com sucesso!',
                )
                return redirect('financeiro')
            if protesto_existente:
                erros = ' '.join(
                    erro
                    for lista_erros in protesto_form.errors.values()
                    for erro in lista_erros
                )
                messages.error(request, erros or 'Revise os dados do protesto.')
                return redirect('financeiro')
        elif 'remover_protesto' in request.POST:
            protesto = get_object_or_404(
                ClienteProtestado,
                id=request.POST.get('protesto_id'),
            )
            protesto.delete()
            messages.success(request, 'Registro de protesto removido com sucesso!')
            return redirect('financeiro')
        else:
            form = DespesaFinanceiraForm()
    else:
        form = DespesaFinanceiraForm()

    hoje = date.today()
    despesas_ativas = list(DespesaFinanceira.objects.filter(ativa=True))
    despesas = DespesaFinanceira.objects.select_related('criado_por').all()
    creditos = CreditoMatriz.objects.select_related('criado_por').all()
    protestos = ClienteProtestado.objects.select_related('cliente', 'criado_por').all()
    creditos_disponiveis = creditos.filter(utilizado=False)
    semana_inicio = hoje - timedelta(days=hoje.weekday())
    semana_fim = semana_inicio + timedelta(days=6)

    def despesas_na_data(dia):
        if dia.month != hoje.month or dia.year != hoje.year:
            return []
        return [
            despesa for despesa in despesas_ativas
            if _data_vencimento_mensal(despesa, dia.year, dia.month) == dia
        ]

    week_days = []
    for indice in range(7):
        dia = semana_inicio + timedelta(days=indice)
        week_days.append({
            'label': dia.strftime('%a'),
            'date': dia,
            'is_today': dia == hoje,
            'expenses': despesas_na_data(dia),
        })

    month_start = hoje.replace(day=1)
    next_month = (month_start + timedelta(days=32)).replace(day=1)
    month_end = next_month - timedelta(days=1)
    first_calendar_day = month_start - timedelta(days=month_start.weekday())
    month_weeks = []
    day_cursor = first_calendar_day
    while day_cursor <= month_end or day_cursor.weekday() != 0:
        week = []
        for _ in range(7):
            week.append({
                'date': day_cursor,
                'is_current_month': day_cursor.month == hoje.month,
                'is_today': day_cursor == hoje,
                'expenses': despesas_na_data(day_cursor),
            })
            day_cursor += timedelta(days=1)
        month_weeks.append(week)

    nomes_meses = [
        '', 'Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho',
        'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro',
    ]
    return render(request, 'app/financeiro.html', {
        'form': form,
        'despesas': despesas,
        'week_days': week_days,
        'week_start': semana_inicio,
        'week_end': semana_fim,
        'month_weeks': month_weeks,
        'month_name': nomes_meses[hoje.month],
        'current_year': hoje.year,
        'total_mensal': sum(despesa.valor for despesa in despesas_ativas),
        'credito_form': credito_form,
        'creditos': creditos,
        'protesto_form': protesto_form,
        'protestos': protestos,
        'clientes_financeiro': Cliente.objects.all().order_by('nome_fantasia'),
        'total_creditos_disponiveis': sum(
            credito.valor for credito in creditos_disponiveis
        ),
        'total_protestos_abertos': protestos.filter(pago=False).aggregate(total=Sum('valor'))['total'] or Decimal('0'),
        'quantidade_protestos_abertos': protestos.filter(pago=False).count(),
        'novas_cobrancas_abertas': Task.objects.filter(encerrada=False, fase='novas_cobrancas').count(),
        'alteracoes_cobranca_abertas': Task.objects.filter(encerrada=False, tipo_disparo='cobranca').count(),
    })


@login_required(login_url='/login/')
def rotina(request):
    pode_gerenciar = request.user.has_perm('app.gerenciar_rotinas')
    if request.method == 'POST':
        if not pode_gerenciar:
            messages.error(request, 'Você não possui permissão para gerenciar rotinas.')
            return redirect('rotina')
        if 'salvar_rotina' in request.POST:
            form = RotinaForm(request.POST)
            if form.is_valid():
                item = form.save(commit=False)
                item.criado_por = request.user
                item.save()
                messages.success(request, 'Rotina criada com sucesso!')
                return redirect('rotina')
        elif 'alternar_rotina' in request.POST:
            item = get_object_or_404(Rotina, id=request.POST.get('rotina_id'))
            item.ativa = not item.ativa
            item.save(update_fields=['ativa', 'atualizado_em'])
            messages.success(
                request,
                'Rotina ativada!' if item.ativa else 'Rotina pausada!',
            )
            return redirect('rotina')
        elif 'remover_rotina' in request.POST:
            item = get_object_or_404(Rotina, id=request.POST.get('rotina_id'))
            item.delete()
            messages.success(request, 'Rotina removida com sucesso!')
            return redirect('rotina')
        else:
            form = RotinaForm()
    else:
        form = RotinaForm()

    pendentes = rotinas_pendentes_usuario(request.user)
    historico = (
        RotinaConclusao.objects.filter(rotina__responsavel=request.user)
        .select_related('rotina', 'concluido_por')[:30]
    )
    todas_rotinas = (
        Rotina.objects.select_related('responsavel', 'criado_por').all()
        if pode_gerenciar else None
    )
    return render(request, 'app/rotina.html', {
        'form': form,
        'pendentes': pendentes,
        'historico': historico,
        'todas_rotinas': todas_rotinas,
        'pode_gerenciar': pode_gerenciar,
    })


@login_required(login_url='/login/')
@require_POST
def concluir_rotina(request, rotina_id):
    item = get_object_or_404(
        Rotina,
        id=rotina_id,
        responsavel=request.user,
        ativa=True,
    )
    referencia = periodo_referencia(item)
    if referencia is None:
        messages.error(request, 'Esta rotina ainda não está disponível para conclusão.')
    else:
        _, criada = RotinaConclusao.objects.get_or_create(
            rotina=item,
            periodo_referencia=referencia,
            defaults={'concluido_por': request.user},
        )
        if criada:
            messages.success(request, f'Rotina “{item.titulo}” concluída!')
        else:
            messages.info(request, 'Esta rotina já foi concluída neste período.')
    destino = request.POST.get('next')
    if destino and url_has_allowed_host_and_scheme(
        destino,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(destino)
    return redirect('rotina')


@login_required(login_url='/login/')
def encerrar_tarefa(request, tarefa_id):
    tarefa = get_object_or_404(Task, id=tarefa_id)
    if tarefa.area == 'relacionada' and tarefa.dependencias.filter(encerrada=False).exists():
        messages.error(request, 'Conclua primeiro as dependências deste ticket.')
        return redirect('detalhes_tarefa', tarefa_id=tarefa.id)
    pendencias_bloqueadoras = tarefa.tarefas_disparadas.filter(
        encerrada=False,
        bloqueia_encerramento=True,
    )
    if tarefa.area != 'comercial' and pendencias_bloqueadoras.exists():
        nomes = ', '.join(pendencias_bloqueadoras.values_list('titulo', flat=True)[:3])
        messages.error(
            request,
            f'Este ticket ainda possui tarefas relacionadas obrigatórias pendentes: {nomes}.',
        )
        return redirect('detalhes_tarefa', tarefa_id=tarefa.id)
    if tarefa.area == 'comercial':
        pendentes = list(tarefa.checklists.filter(concluido=False).values_list('descricao', flat=True))
        pendentes += [f'Tarefa relacionada: {titulo}' for titulo in pendencias_bloqueadoras.values_list('titulo', flat=True)]
        motivo = request.POST.get('motivo_encerramento', '').strip()
        if pendentes and (request.method != 'POST' or not motivo):
            messages.error(request, 'Conclua o checklist ou informe o motivo para encerrar com itens pendentes.')
            return redirect('detalhes_tarefa', tarefa_id=tarefa.id)
        if pendentes:
            Comment.objects.create(task=tarefa, autor=request.user, texto='Encerramento comercial com checklist pendente.\nMotivo: ' + motivo + '\nItens pendentes:\n- ' + '\n- '.join(pendentes))
    tarefa.encerrada = True
    tarefa.encerrado_em = timezone.now()
    tarefa.save()
    tarefa.notificacoes.filter(lida=False).update(lida=True)
    messages.success(
        request,
        'Tarefa relacionada concluída!' if tarefa.area == 'relacionada'
        else 'Ticket encerrado com sucesso!',
    )
    if tarefa.area == 'relacionada' and tarefa.origem_disparo_id:
        return redirect('detalhes_tarefa', tarefa_id=tarefa.origem_disparo_id)
    return redirect('tarefas_encerradas')


@login_required(login_url='/login/')
def meu_trabalho(request):
    hoje = date.today()
    tarefas = Task.objects.filter(encerrada=False).filter(
        Q(responsavel=request.user) | Q(participantes=request.user)
    ).select_related('cliente', 'responsavel').prefetch_related('dependencias').distinct()
    grupos = {
        'atrasadas': tarefas.filter(prazo__lt=hoje),
        'hoje': tarefas.filter(prazo=hoje),
        'proximas': tarefas.filter(prazo__gt=hoje).order_by('prazo'),
        'sem_prazo': tarefas.filter(prazo__isnull=True),
        'bloqueadas': tarefas.filter(area='relacionada', dependencias__encerrada=False).distinct(),
    }
    return render(request, 'app/meu_trabalho.html', {
        'grupos': grupos, 'total': tarefas.count(), 'hoje': hoje,
    })


@login_required(login_url='/login/')
@require_POST
def aplicar_modelo_processo(request, tarefa_id):
    principal = get_object_or_404(Task, id=tarefa_id, encerrada=False)
    if not (request.user.is_superuser or principal.responsavel_id == request.user.id):
        raise PermissionDenied
    modelo = get_object_or_404(ModeloProcesso, id=request.POST.get('modelo'), ativo=True)
    anterior = None
    criadas = []
    for etapa in modelo.etapas.all():
        relacionada = Task.objects.create(
            titulo=etapa.titulo,
            descricao=etapa.descricao,
            area='relacionada', fase='tarefas_internas', status='pendente_netcamp',
            prioridade=etapa.prioridade, responsavel=principal.responsavel,
            cliente=principal.cliente, origem_disparo=principal,
            tipo_disparo='tarefa_interna', prazo=date.today() + timedelta(days=etapa.prazo_dias),
            bloqueia_encerramento=True,
        )
        relacionada.participantes.set(principal.participantes.all())
        if anterior and etapa.bloqueia_proxima:
            relacionada.dependencias.add(anterior)
        anterior = relacionada
        criadas.append(relacionada)
    messages.success(request, f'Processo “{modelo.nome}” aplicado: {len(criadas)} tarefas criadas.')
    return redirect('detalhes_tarefa', tarefa_id=principal.id)


@login_required(login_url='/login/')
def modelos_processos(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    if request.method == 'POST':
        if 'criar_modelo' in request.POST:
            nome = request.POST.get('nome', '').strip()
            if nome:
                ModeloProcesso.objects.get_or_create(nome=nome, defaults={'descricao': request.POST.get('descricao', '').strip(), 'criado_por': request.user})
                messages.success(request, 'Modelo criado.')
        elif 'criar_etapa' in request.POST:
            modelo = get_object_or_404(ModeloProcesso, id=request.POST.get('modelo'))
            titulo = request.POST.get('titulo', '').strip()
            if titulo:
                EtapaModeloProcesso.objects.create(
                    modelo=modelo, titulo=titulo, descricao=request.POST.get('descricao', '').strip(),
                    ordem=request.POST.get('ordem') or modelo.etapas.count() + 1,
                    prazo_dias=request.POST.get('prazo_dias') or 1,
                    prioridade=request.POST.get('prioridade', 'media'),
                    bloqueia_proxima=bool(request.POST.get('bloqueia_proxima')),
                )
                messages.success(request, 'Etapa adicionada.')
        return redirect('modelos_processos')
    return render(request, 'app/modelos_processos.html', {'modelos': ModeloProcesso.objects.prefetch_related('etapas')})

@login_required(login_url='/login/')
def reabrir_tarefa(request, tarefa_id):
    tarefa = get_object_or_404(Task, id=tarefa_id)
    tarefa.encerrada = False
    tarefa.encerrado_em = None
    tarefa.save(update_fields=['encerrada', 'encerrado_em', 'atualizado_em'])
    messages.success(request, 'Ticket reaberto!')
    return redirect('tarefas')

@login_required(login_url='/login/')
def tarefas_encerradas(request):
    if request.user.is_superuser:
        tarefas = Task.objects.filter(encerrada=True).order_by('-atualizado_em')
    else:
        tarefas = Task.objects.filter(encerrada=True, responsavel=request.user).order_by('-atualizado_em')
    fases = dict(Task.FASES)
    return render(request, 'app/tarefas_encerradas.html', {
        'tarefas': tarefas,
        'fases': fases,
        'is_admin': request.user.is_superuser,
    })
