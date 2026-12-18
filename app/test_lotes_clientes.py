from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Cliente, LoteClientes


class LotesClientesTests(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user('operador')
        self.client.force_login(self.usuario)
        self.ativo = Cliente.objects.create(nome_fantasia='Ativo', codigo='00001')
        Cliente.objects.create(nome_fantasia='Inativo', codigo='00002', ativo=False)

    def test_lote_e_conclusao(self):
        resposta = self.client.post(reverse('lotes_clientes'), {
            'titulo': 'Atualização', 'checagem': ['Atualizado', 'Avisado'],
        })
        lote = LoteClientes.objects.get()
        self.assertRedirects(resposta, reverse('detalhes_lote_clientes', args=[lote.id]))
        item = lote.itens.get()
        self.assertEqual(item.cliente, self.ativo)
        Cliente.objects.create(nome_fantasia='Novo', codigo='00003')
        self.assertEqual(lote.itens.count(), 1)
        url = reverse('atualizar_item_lote', args=[lote.id, item.id])
        self.assertFalse(self.client.post(url, {'acao': 'checagem', 'indice': 0, 'marcado': '1'}).json()['concluido'])
        self.assertTrue(self.client.post(url, {'acao': 'checagem', 'indice': 1, 'marcado': '1'}).json()['concluido'])
        item.refresh_from_db()
        data = item.concluido_em
        self.assertEqual(item.concluido_por, self.usuario)
        self.client.post(url, {'acao': 'observacao', 'observacao': 'Conferido'})
        item.refresh_from_db()
        self.assertEqual(item.observacao, 'Conferido')
        self.assertEqual(item.concluido_em, data)
        self.assertFalse(self.client.post(url, {'acao': 'checagem', 'indice': 0, 'marcado': '0'}).json()['concluido'])
        item.refresh_from_db()
        self.assertIsNone(item.concluido_em)
        self.assertIsNone(item.concluido_por)
        self.assertEqual(self.client.post(url, {'acao': 'checagem', 'indice': 3, 'marcado': '1'}).status_code, 400)

    def test_limite_de_checagens(self):
        self.client.post(reverse('lotes_clientes'), {'titulo': 'Inválido', 'checagem': ['A', 'B', 'C', 'D']})
        self.assertFalse(LoteClientes.objects.exists())
