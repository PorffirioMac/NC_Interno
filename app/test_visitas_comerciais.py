from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import VisitaComercial


class VisitasComerciaisTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user('comercial'))

    def test_criacao_e_edicao_na_planilha(self):
        resposta = self.client.post(reverse('criar_visita_comercial'), {'nome_cliente': 'Restaurante Teste'})
        self.assertEqual(resposta.status_code, 200)
        registro = VisitaComercial.objects.get()
        self.assertEqual(registro.formas_contato, [])
        resposta = self.client.post(reverse('editar_visita_comercial', args=[registro.id]), {
            'nome_cliente': 'Restaurante Teste', 'endereco': 'Rua A', 'nome_contato': 'Maria',
            'formas_contato': ['mensagem', 'visita'], 'sistema_atual': 'Sistema A',
            'potencial': 'alto', 'ultima_visita': '2026-12-17', 'historico': 'Contato realizado.',
        })
        self.assertEqual(resposta.status_code, 200)
        registro.refresh_from_db()
        self.assertEqual(registro.formas_contato, ['mensagem', 'visita'])
        self.assertEqual(registro.potencial, 'alto')
        self.assertEqual(registro.historico, 'Contato realizado.')
        pagina = self.client.get(reverse('visitas_comerciais'))
        self.assertContains(pagina, 'Controle de visitas de clientes')
        self.assertContains(pagina, 'Restaurante Teste')
        for modo in ('kanban', 'lista'):
            pagina = self.client.get(reverse('comercial'), {'view': modo})
            self.assertNotContains(pagina, 'Controle de visitas de clientes')
            self.assertContains(pagina, reverse('visitas_comerciais'))

    def test_validacao(self):
        for dados in ({'nome_cliente': ''}, {'nome_cliente': 'Cliente', 'potencial': 'invalido'}, {'nome_cliente': 'Cliente', 'formas_contato': ['invalido']}):
            self.assertEqual(self.client.post(reverse('criar_visita_comercial'), dados).status_code, 400)
        self.assertFalse(VisitaComercial.objects.exists())
