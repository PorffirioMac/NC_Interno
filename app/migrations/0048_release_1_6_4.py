from django.db import migrations


NOVIDADES = """• Página exclusiva de Visitas Comerciais, entre Comercial e Financeiro no menu.
• Seção Novos Clientes na central de avisos, compartilhada com todos os usuários, com confirmação individual."""

CORRECOES = """• A planilha de visitas foi retirada da tela do Kanban comercial, preservando os registros existentes."""

MANUAL = """VISITAS COMERCIAIS
Acesse Visitas Comerciais no menu lateral para cadastrar, consultar e editar os contatos e históricos de visitas. A planilha funciona como antes, agora em uma página exclusiva.

NOVOS CLIENTES
Quando um ticket comercial estiver na coluna Aprovado, aguardando implantação, os usuários recebem um aviso na seção Novos Clientes do pop-up. Clique no nome para abrir o ticket ou em OK para confirmar ciência individualmente. A lista é atualizada automaticamente. O aviso sai quando o ticket é encerrado ou deixa essa coluna. A confirmação de um funcionário não remove os avisos dos demais."""


def registrar_release(apps, schema_editor):
    Release = apps.get_model('app', 'Release')
    Release.objects.using(schema_editor.connection.alias).get_or_create(
        versao='1.6.4',
        defaults={
            'titulo': 'Visitas comerciais e avisos de novos clientes',
            'novidades': NOVIDADES,
            'correcoes': CORRECOES,
            'manual_operacional': MANUAL,
            'conteudo': f'NOVIDADES\n{NOVIDADES}\n\nCORREÇÕES\n{CORRECOES}\n\nMANUAL OPERACIONAL\n{MANUAL}',
        },
    )


class Migration(migrations.Migration):
    dependencies = [('app', '0047_confirmacaonovocliente')]
    operations = [migrations.RunPython(registrar_release, migrations.RunPython.noop)]
