from django.db import migrations


NOVIDADES = """• Histórico de ações nos tickets, com usuário, data e alterações de dados, comentários, checklist e anexos.
• Avisos de clientes cancelados no pop-up, com motivo e confirmação individual.
• Exportação das listas de clientes ativos e desativados em Excel e PDF, respeitando a busca.
• Notificações opcionais do Windows para novas atribuições, comentários e comunicados em segundo plano."""

CORRECOES = """• Kanbans técnico e comercial com rolagem vertical independente em cada coluna e barra horizontal no topo.
• Consulta de novas notificações mantida quando a aba está em segundo plano."""

MANUAL = """HISTÓRICO DE TICKETS
Abra Histórico de ações dentro do ticket para consultar os registros mais recentes. As alterações passam a ser registradas a partir desta versão.

CLIENTES
Ao desativar um cliente, informe o motivo. Os funcionários receberão um aviso na seção Clientes Cancelados e poderão confirmar individualmente com OK. Na lista de ativos ou desativados, use Exportar Excel ou Exportar PDF para baixar os registros da busca atual.

KANBAN
Use a barra horizontal superior para navegar entre as colunas. Cada coluna possui rolagem vertical própria.

NOTIFICAÇÕES
Na central de avisos, clique em Ativar notificações do Windows e autorize o Chrome. Novas atribuições, comentários e comunicados podem gerar um aviso enquanto o sistema estiver em uma aba em segundo plano. Os avisos existentes na abertura não são reenviados ao Windows. É necessário manter a aba em execução e permitir as notificações no navegador e no Windows. O aviso sonoro continua sujeito às permissões de áudio e ao funcionamento da aba."""


def registrar_release(apps, schema_editor):
    Release = apps.get_model('app', 'Release')
    Release.objects.using(schema_editor.connection.alias).get_or_create(
        versao='1.6.5',
        defaults={
            'titulo': 'Histórico, clientes e notificações',
            'novidades': NOVIDADES,
            'correcoes': CORRECOES,
            'manual_operacional': MANUAL,
            'conteudo': f'NOVIDADES\n{NOVIDADES}\n\nCORREÇÕES\n{CORRECOES}\n\nMANUAL OPERACIONAL\n{MANUAL}',
        },
    )


class Migration(migrations.Migration):
    dependencies = [('app', '0050_avisoclientecancelado')]
    operations = [migrations.RunPython(registrar_release, migrations.RunPython.noop)]
