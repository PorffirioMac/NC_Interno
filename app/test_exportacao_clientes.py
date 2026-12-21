from io import BytesIO

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from .models import Cliente


class ExportacaoClientesTests(TestCase):
    def test_exportacao_filtrada(self):
        self.client.force_login(User.objects.create_user('operador'))
        Cliente.objects.create(codigo='00001', nome_fantasia='Restaurante Azul', razao_social='=1+1')
        Cliente.objects.create(codigo='00002', nome_fantasia='Outro restaurante')
        Cliente.objects.create(codigo='00003', nome_fantasia='Restaurante Azul inativo', ativo=False, motivo_inativacao='Cancelamento')
        resposta = self.client.get(reverse('clientes'), {'exportar': 'excel', 'busca': 'Azul'})
        self.assertEqual(resposta.status_code, 200)
        planilha = load_workbook(BytesIO(resposta.content)).active
        self.assertEqual(planilha.max_row, 2)
        self.assertEqual(planilha['A2'].value, '00001')
        self.assertEqual(planilha['C2'].data_type, 's')
        resposta = self.client.get(reverse('clientes_inativos'), {'exportar': 'excel'})
        self.assertEqual(load_workbook(BytesIO(resposta.content)).active['H2'].value, 'Cancelamento')
        for rota in ('clientes', 'clientes_inativos'):
            resposta = self.client.get(reverse(rota), {'exportar': 'pdf'})
            self.assertEqual(resposta.status_code, 200)
            self.assertTrue(resposta.content.startswith(b'%PDF-'))
