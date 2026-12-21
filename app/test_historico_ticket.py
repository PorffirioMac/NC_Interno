from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Task, Comment, ChecklistItem


class HistoricoTicketTests(TestCase):
    def test_acoes_e_autoria(self):
        usuario = User.objects.create_user('operador')
        self.client.force_login(usuario)
        tarefa = Task.objects.create(titulo='Teste', responsavel=usuario)
        url = reverse('detalhes_tarefa', args=[tarefa.id])
        self.client.post(url, {'comentario': '1', 'texto': 'Antes'})
        comentario = Comment.objects.get(task=tarefa)
        self.client.post(reverse('editar_comentario_ticket', args=[tarefa.id, comentario.id]), {'texto': 'Depois'})
        self.client.post(reverse('excluir_comentario_ticket', args=[tarefa.id, comentario.id]))
        item = ChecklistItem.objects.create(task=tarefa, descricao='Conferir', criado_por=usuario)
        self.client.post(url, {'concluir_check': '1', 'item_id': item.id})
        self.client.post(reverse('mover_tarefa', args=[tarefa.id]), {'fase': 'diversos'})
        self.client.get(reverse('encerrar_tarefa', args=[tarefa.id]))
        self.client.get(reverse('reabrir_tarefa', args=[tarefa.id]))
        eventos = tarefa.historico_acoes.filter(usuario=usuario)
        self.assertTrue(eventos.filter(acao='Comentário editado', detalhes__contains='Antes').exists())
        self.assertTrue(eventos.filter(acao='Comentário excluído', detalhes='Depois').exists())
        self.assertTrue(eventos.filter(acao='Checklist concluído').exists())
        self.assertTrue(eventos.filter(acao='Dados alterados', detalhes__contains='Diversos').exists())
        self.assertTrue(eventos.filter(acao='Ticket encerrado').exists())
        self.assertTrue(eventos.filter(acao='Ticket reaberto').exists())
        self.assertContains(self.client.get(url), 'Histórico de ações')
