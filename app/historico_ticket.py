from contextvars import ContextVar

from django.db.models.signals import pre_save, post_save, post_delete, m2m_changed
from django.dispatch import receiver

from .models import Task, Comment, ChecklistItem, AnexoTicket, HistoricoTicket


usuario_atual = ContextVar('usuario_historico_ticket', default=None)


class HistoricoTicketMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = usuario_atual.set(request.user if request.user.is_authenticated else None)
        try:
            return self.get_response(request)
        finally:
            usuario_atual.reset(token)


def registrar(tarefa_id, acao, detalhes='', usuario=None):
    usuario = usuario_atual.get() or usuario
    HistoricoTicket.objects.create(
        tarefa_id=tarefa_id, acao=acao, detalhes=detalhes,
        usuario=usuario, nome_usuario=usuario.username if usuario else '',
    )


def apresentar(objeto, campo):
    valor = getattr(objeto, campo.name)
    if valor is None or valor == '':
        return '—'
    if campo.choices:
        return str(getattr(objeto, f'get_{campo.name}_display')())
    if isinstance(valor, bool):
        return 'Sim' if valor else 'Não'
    return str(valor)


@receiver(pre_save, sender=Task)
@receiver(pre_save, sender=Comment)
@receiver(pre_save, sender=ChecklistItem)
@receiver(pre_save, sender=AnexoTicket)
def capturar_anterior(sender, instance, raw=False, **kwargs):
    if not raw:
        instance._historico_anterior = sender.objects.filter(pk=instance.pk).first() if instance.pk else None


@receiver(post_save, sender=Task)
def historico_tarefa(sender, instance, created, raw=False, update_fields=None, **kwargs):
    if raw:
        return
    if created:
        registrar(instance.pk, 'Ticket criado', f'{instance.titulo}\nColuna: {instance.get_fase_display()}\nResponsável: {instance.responsavel or "—"}')
        if instance.origem_disparo_id:
            registrar(instance.origem_disparo_id, 'Tarefa vinculada criada', f'#{instance.pk} — {instance.titulo}')
            registrar(instance.pk, 'Origem da tarefa', f'Ticket #{instance.origem_disparo_id}')
        return
    anterior = getattr(instance, '_historico_anterior', None)
    if anterior is None:
        return
    alteracoes = []
    for campo in instance._meta.concrete_fields:
        if campo.primary_key or campo.name in ('criado_em', 'atualizado_em', 'encerrado_em'):
            continue
        if update_fields is not None and campo.name not in update_fields and campo.attname not in update_fields:
            continue
        if getattr(anterior, campo.attname) != getattr(instance, campo.attname):
            alteracoes.append(f'{campo.verbose_name.capitalize()}: {apresentar(anterior, campo)} → {apresentar(instance, campo)}')
    if alteracoes:
        acao = 'Ticket encerrado' if instance.encerrada and not anterior.encerrada else 'Ticket reaberto' if anterior.encerrada and not instance.encerrada else 'Dados alterados'
        registrar(instance.pk, acao, '\n'.join(alteracoes))


@receiver(post_save, sender=Comment)
@receiver(post_save, sender=ChecklistItem)
@receiver(post_save, sender=AnexoTicket)
def historico_item(sender, instance, created, raw=False, **kwargs):
    if raw:
        return
    anterior = getattr(instance, '_historico_anterior', None)
    if sender is Comment:
        if created:
            registrar(instance.task_id, 'Comentário adicionado', instance.texto, instance.autor)
        elif anterior and anterior.texto != instance.texto:
            registrar(instance.task_id, 'Comentário editado', f'Antes: {anterior.texto}\nDepois: {instance.texto}')
    elif sender is ChecklistItem:
        if created:
            registrar(instance.task_id, 'Item de checklist criado', instance.descricao, instance.criado_por)
        elif anterior and (anterior.concluido != instance.concluido or anterior.descricao != instance.descricao):
            acao = 'Checklist concluído' if instance.concluido else 'Checklist pendente'
            registrar(instance.task_id, acao, instance.descricao if anterior.descricao == instance.descricao else f'{anterior.descricao} → {instance.descricao}')
    elif created:
        registrar(instance.tarefa_id, 'Anexo enviado', instance.nome_original, instance.enviado_por)


@receiver(post_delete, sender=Comment)
@receiver(post_delete, sender=ChecklistItem)
@receiver(post_delete, sender=AnexoTicket)
def historico_exclusao(sender, instance, origin, **kwargs):
    # Evita criar eventos durante a exclusão em cascata do próprio ticket.
    if isinstance(origin, Task) or getattr(origin, 'model', None) is Task:
        return
    if sender is Comment:
        registrar(instance.task_id, 'Comentário excluído', instance.texto)
    elif sender is ChecklistItem:
        registrar(instance.task_id, 'Item de checklist excluído', instance.descricao)
    else:
        registrar(instance.tarefa_id, 'Anexo removido', instance.nome_original)


@receiver(m2m_changed, sender=Task.participantes.through)
@receiver(m2m_changed, sender=Task.dependencias.through)
def historico_relacoes(sender, instance, action, reverse, model, pk_set, **kwargs):
    if reverse or not isinstance(instance, Task):
        return
    campo = 'Participantes' if sender is Task.participantes.through else 'Dependências'
    if action in ('post_add', 'post_remove') and pk_set:
        nomes = ', '.join(str(item) for item in model.objects.filter(pk__in=pk_set))
        registrar(instance.pk, campo + (' adicionados' if action == 'post_add' else ' removidos'), nomes)
    elif action == 'pre_clear':
        itens = instance.participantes.all() if campo == 'Participantes' else instance.dependencias.all()
        nomes = ', '.join(str(item) for item in itens)
        if nomes:
            registrar(instance.pk, campo + ' removidos', nomes)
