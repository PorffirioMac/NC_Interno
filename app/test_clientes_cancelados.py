from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Cliente, AvisoClienteCancelado


class ClientesCanceladosTests(TestCase):
    def test_motivo_obrigatorio_e_confirmacao_individual(self):
        usuario = User.objects.create_user('comercial')
        tecnico = User.objects.create_user('tecnico')
        cliente = Cliente.objects.create(nome_fantasia='Restaurante Exemplo')
        self.client.force_login(usuario)
        cancelar = reverse('inativar_cliente', args=[cliente.id])
        self.client.post(cancelar, {'motivo_inativacao': '  '})
        cliente.refresh_from_db()
        self.assertTrue(cliente.ativo)
        self.assertFalse(AvisoClienteCancelado.objects.exists())
        self.client.post(cancelar, {'motivo_inativacao': 'Encerrou atividades'})
        aviso = AvisoClienteCancelado.objects.get()
        self.client.force_login(tecnico)
        status = reverse('status_notificacoes')
        self.assertEqual(self.client.get(status).json()['clientes_cancelados'][0]['subtitulo'], 'Encerrou atividades')
        self.assertContains(self.client.get(reverse('dashboard')), 'Clientes Cancelados')
        confirmar = reverse('confirmar_cliente_cancelado_popup', args=[aviso.id])
        self.assertEqual(self.client.post(confirmar).status_code, 200)
        self.assertEqual(self.client.get(status).json()['clientes_cancelados'], [])
        self.client.force_login(usuario)
        self.assertEqual(len(self.client.get(status).json()['clientes_cancelados']), 1)
        self.client.post(reverse('reativar_cliente', args=[cliente.id]))
        self.assertEqual(self.client.get(status).json()['clientes_cancelados'], [])
        self.client.post(cancelar, {'motivo_inativacao': 'Novo cancelamento'})
        self.client.force_login(tecnico)
        self.assertEqual(len(self.client.get(status).json()['clientes_cancelados']), 1)
