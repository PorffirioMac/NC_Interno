from io import BytesIO
from xml.sax.saxutils import escape

from django.http import HttpResponse
from django.utils import timezone


def exportar_clientes(lista, formato, ativos):
    titulo = 'Clientes ativos' if ativos else 'Clientes desativados'
    arquivo = 'clientes_ativos' if ativos else 'clientes_desativados'
    colunas = ['ID', 'Nome fantasia', 'Razão social', 'CNPJ', 'Proprietário', 'Telefone']
    if not ativos:
        colunas += ['Data de cancelamento', 'Motivo']
    linhas = []
    for cliente in lista:
        linha = [cliente.codigo or '', cliente.nome_fantasia, cliente.razao_social, cliente.cnpj, cliente.proprietario, cliente.telefone]
        if not ativos:
            linha += [timezone.localtime(cliente.inativado_em).strftime('%d/%m/%Y %H:%M') if cliente.inativado_em else '', cliente.motivo_inativacao]
        linhas.append(linha)
    buffer = BytesIO()
    if formato == 'excel':
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment

        livro = Workbook()
        planilha = livro.active
        planilha.title = titulo
        planilha.append(colunas)
        for linha in linhas:
            planilha.append(linha)
            for celula in planilha[planilha.max_row]:
                celula.data_type = 's'
                celula.alignment = Alignment(vertical='top', wrap_text=True)
        for celula in planilha[1]:
            celula.font = Font(color='FFFFFF', bold=True)
            celula.fill = PatternFill('solid', fgColor='193B70')
        from openpyxl.utils import get_column_letter
        for indice, largura in enumerate([12, 32, 38, 22, 28, 22, 24, 55][:len(colunas)], 1):
            planilha.column_dimensions[get_column_letter(indice)].width = largura
        planilha.freeze_panes = 'A2'
        planilha.auto_filter.ref = planilha.dimensions
        livro.save(buffer)
        tipo = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        extensao = 'xlsx'
    else:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, LongTable, TableStyle

        estilos = getSampleStyleSheet()
        texto = ParagraphStyle('Celula', parent=estilos['Normal'], fontSize=8, leading=10, splitLongWords=True)
        cabecalho = ParagraphStyle('Cabecalho', parent=texto, textColor=colors.white, fontName='Helvetica-Bold')
        dados = [[Paragraph(escape(c), cabecalho) for c in colunas]]
        dados += [[Paragraph(escape(str(c or '')).replace('\n', '<br/>'), texto) for c in linha] for linha in linhas]
        pagina = landscape(A4)
        doc = SimpleDocTemplate(buffer, pagesize=pagina, leftMargin=25, rightMargin=25, topMargin=28, bottomMargin=28)
        pesos = [7, 20, 22, 14, 18, 14] if ativos else [6, 15, 15, 11, 12, 10, 11, 20]
        tabela = LongTable(dados, colWidths=[(pagina[0] - 50) * p / sum(pesos) for p in pesos], repeatRows=1, splitInRow=1)
        tabela.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#193B70')), ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#EDF2F7')]), ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('BOTTOMPADDING', (0, 0), (-1, -1), 7), ('TOPPADDING', (0, 0), (-1, -1), 7)]))
        doc.build([Paragraph(titulo, estilos['Title']), Paragraph(f'Total: {len(linhas)} clientes · {timezone.localdate():%d/%m/%Y}', estilos['Normal']), Spacer(1, 12), tabela])
        tipo, extensao = 'application/pdf', 'pdf'
    resposta = HttpResponse(buffer.getvalue(), content_type=tipo)
    resposta['Content-Disposition'] = f'attachment; filename="{arquivo}.{extensao}"'
    return resposta
