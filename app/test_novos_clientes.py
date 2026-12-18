from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import ConfirmacaoNovoCliente, Task


class NovosClientesTests(TestCase):
    def test_aviso_global_e_confirmacao_individual(self):
        vendedor = User.objects.create_user('vendedor')
        tecnico = User.objects.create_user('tecnico')
        ticket = Task.objects.create(titulo='Novo restaurante', area='comercial', fase='lead_inicial', responsavel=vendedor)
        self.client.force_login(tecnico)
        status = reverse('status_notificacoes')
        self.assertEqual(self.client.get(status).json()['novos_clientes'], [])
        self.client.force_login(vendedor)
        self.client.post(reverse('mover_tarefa', args=[ticket.id]), {'fase': 'aprovado_aguardando_implantacao'})
        self.client.force_login(tecnico)
        dados = self.client.get(status).json()
        self.assertEqual(dados['total'], 1)
        self.assertEqual(dados['novos_clientes'][0]['titulo'], ticket.titulo)
        self.assertContains(self.client.get(reverse('dashboard')), 'Novos Clientes')
        self.assertEqual(self.client.get(reverse('detalhes_tarefa', args=[ticket.id])).status_code, 200)
        confirmar = reverse('confirmar_novo_cliente_popup', args=[ticket.id])
        self.assertEqual(self.client.get(confirmar).status_code, 405)
        self.assertEqual(self.client.post(confirmar).status_code, 200)
        self.client.post(confirmar)
        self.assertEqual(ConfirmacaoNovoCliente.objects.count(), 1)
        self.assertEqual(self.client.get(status).json()['novos_clientes'], [])
        self.client.force_login(vendedor)
        self.assertEqual(len(self.client.get(status).json()['novos_clientes']), 1)
        ticket.encerrada = True
        ticket.save()
        self.assertEqual(self.client.get(status).json()['novos_clientes'], [])

    def test_ticket_criado_na_coluna_e_tarefa_simples(self):
        usuario = User.objects.create_user('operador')
        self.client.force_login(usuario)
        fase = 'aprovado_aguardando_implantacao'
        ticket = Task.objects.create(titulo='Venda', area='comercial', fase=fase)
        Task.objects.create(titulo='Tarefa simples', area='comercial', fase=fase, tarefa_comercial_simples=True)
        status = reverse('status_notificacoes')
        self.assertEqual([item['id'] for item in self.client.get(status).json()['novos_clientes']], [ticket.id])
        ticket.fase = 'lead_inicial'
        ticket.save()
        self.assertEqual(self.client.get(status).json()['novos_clientes'], [])
