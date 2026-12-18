from django.db import migrations


NOVIDADES = """• Lote de Clientes: checklists coletivos de clientes ativos, com até três checagens personalizadas, observações, progresso e registro de conclusão.
• Controle de visitas comerciais: planilha editável com contato, endereço, canais de contato, sistema atual, potencial, data e histórico.
• Tarefas comerciais simples, com responsável e coluna própria.
• Parcelamento de implantação com valores e vencimentos individuais, separado da mensalidade recorrente."""

CORRECOES = """• Remoção do painel de SLA, pausas e configuração manual de dependências dos tickets.
• Remoção dos modelos de processo e do disparo de suas etapas.
• Acesso direto à desativação de clientes e ao arquivo de desativados.
• Correção da busca digitável de clientes na criação de tickets.
• Encerramento comercial com pendências exige justificativa registrada no histórico.
• Renomeado o botão de abertura para Criar Ticket Comercial."""

MANUAL = """LOTE DE CLIENTES
Abra Lote de Clientes e clique em Novo Lote. Defina o título e de uma a três checagens. A lista contém os clientes ativos na criação. Marque as checagens conforme executar o trabalho e salve observações por cliente. A linha fica verde quando todas estiverem concluídas, registrando data e responsável.

COMERCIAL
Use Criar Ticket Comercial para negociações e novos clientes. Use Criar Tarefa para solicitações pontuais, como licenças adicionais ou cobranças avulsas. Selecione o responsável e informe os detalhes necessários. Na planilha de visitas, adicione clientes ou prospectos, preencha os campos e salve cada linha.

ENCERRAMENTO COMERCIAL
Conclua o checklist antes de encerrar. Quando houver itens transferidos para outra tarefa, use o encerramento com pendências e registre a justificativa. Os itens pendentes e o motivo ficam nos comentários.

COBRANÇAS
Informe a mensalidade recorrente e seu primeiro vencimento. Se houver implantação ou serviço adicional, adicione uma linha por parcela, informando seu valor e vencimento. A tarefa de cobrança recebe os dados para emissão dos boletos.

CLIENTES
Use Desativar para arquivar um cliente cancelado, registrando o motivo. O arquivo permite consultar e reativar o cadastro, preservando seu histórico."""


def registrar_release(apps, schema_editor):
    Release = apps.get_model('app', 'Release')
    Release.objects.using(schema_editor.connection.alias).get_or_create(
        versao='1.6.3',
        defaults={
            'titulo': 'Operação comercial e controle de clientes',
            'novidades': NOVIDADES,
            'correcoes': CORRECOES,
            'manual_operacional': MANUAL,
            'conteudo': f'NOVIDADES\n{NOVIDADES}\n\nCORREÇÕES\n{CORRECOES}\n\nMANUAL OPERACIONAL\n{MANUAL}',
        },
    )


class Migration(migrations.Migration):
    dependencies = [('app', '0045_task_parcelas_implantacao')]
    operations = [migrations.RunPython(registrar_release, migrations.RunPython.noop)]
