from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator, MinValueValidator


MODULOS_SISTEMA = [
    ('pdv', 'PDV'),
    ('pdv_pos', 'PDV/POS'),
    ('portal', 'Portal'),
    ('tablet_mesa', 'Tablet Mesa'),
    ('totem', 'Totem'),
    ('ecommerce', 'E-commerce'),
    ('nfce', 'NFCe'),
    ('xtag', 'Xtag'),
    ('concentrador', 'Concentrador'),
    ('nfe', 'NFe'),
    ('solicitacao_geral_cliente', 'Solicitação Geral de Cliente'),
    ('outros', 'Outros'),
]


class Cliente(models.Model):
    codigo = models.CharField('ID', max_length=5, unique=True, null=True, blank=True)
    nome_fantasia = models.CharField('Nome Fantasia', max_length=200)
    razao_social = models.CharField('Razão Social', max_length=200)
    cnpj = models.CharField('CNPJ', max_length=18)
    proprietario = models.CharField('Proprietário', max_length=150)
    telefone = models.CharField('Telefone', max_length=30)
    observacoes = models.TextField('Observações', blank=True)
    ativo = models.BooleanField('Ativo', default=True)
    motivo_inativacao = models.TextField('Motivo da inativação', blank=True)
    inativado_em = models.DateTimeField('Inativado em', null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['nome_fantasia']

    def __str__(self):
        return self.nome_fantasia


class VisitaComercial(models.Model):
    FORMAS_CONTATO = [
        ('mensagem', 'Mensagem'), ('ligacao', 'Ligação'),
        ('rede_social', 'Rede Social'), ('visita', 'Visita'), ('email', 'Email'),
    ]
    POTENCIAIS = [('', 'Sem classificação'), ('alto', 'Alto'), ('medio', 'Médio'), ('baixo', 'Baixo')]

    nome_cliente = models.CharField('Nome do cliente', max_length=200)
    endereco = models.CharField('Endereço', max_length=300, blank=True)
    nome_contato = models.CharField('Nome do contato', max_length=200, blank=True)
    formas_contato = models.JSONField(default=list, blank=True)
    sistema_atual = models.CharField(max_length=200, blank=True)
    potencial = models.CharField(max_length=10, choices=POTENCIAIS, blank=True, default='')
    ultima_visita = models.DateField(null=True, blank=True)
    historico = models.TextField(blank=True)
    criado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='visitas_comerciais_criadas')
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-criado_em']


class LoteClientes(models.Model):
    titulo = models.CharField(max_length=200)
    checagens = models.JSONField(default=list)
    observacao = models.TextField(blank=True)
    criado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-criado_em']

    def __str__(self):
        return self.titulo


class ItemLoteCliente(models.Model):
    lote = models.ForeignKey(LoteClientes, on_delete=models.CASCADE, related_name='itens')
    cliente = models.ForeignKey(Cliente, on_delete=models.PROTECT, related_name='itens_lotes')
    checagens = models.JSONField(default=list)
    observacao = models.TextField(blank=True)
    concluido_em = models.DateTimeField(null=True, blank=True)
    concluido_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['lote', 'cliente'], name='cliente_unico_por_lote')]


class ErroConhecido(models.Model):
    MODULOS = MODULOS_SISTEMA

    palavra_chave = models.CharField('Palavra-Chave', max_length=200)
    modulo = models.CharField('Módulo', max_length=30, choices=MODULOS)
    descricao = models.TextField('Descrição')
    corrigido = models.BooleanField('Corrigido?', default=False)
    medida_corretiva = models.TextField('Medida Corretiva', blank=True)
    versao_observada = models.CharField('Versão Observada', max_length=100)
    clientes = models.ManyToManyField(Cliente, related_name='erros_conhecidos')
    ticket_netcontroll = models.CharField('Ticket Netcontroll', max_length=100)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-atualizado_em']

    def __str__(self):
        return f'{self.palavra_chave} - {self.get_modulo_display()}'


class Release(models.Model):
    versao = models.CharField('Versão', max_length=30)
    titulo = models.CharField('Título', max_length=200)
    conteudo = models.TextField('Releases e correções')
    novidades = models.TextField('Novidades', blank=True)
    correcoes = models.TextField('Correções', blank=True)
    manual_operacional = models.TextField('Manual operacional', blank=True)
    publicado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='releases_publicados')
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-criado_em']

    def __str__(self):
        return f'Versão {self.versao} - {self.titulo}'


class SolicitacaoRelease(models.Model):
    TIPOS = [('feature', 'Nova feature'), ('correcao', 'Correção')]
    STATUS = [('pendente', 'Pendente'), ('feito', 'Feito')]

    tipo = models.CharField(max_length=20, choices=TIPOS)
    titulo = models.CharField(max_length=200)
    descricao = models.TextField('Descrição')
    solicitante = models.ForeignKey(User, on_delete=models.CASCADE, related_name='solicitacoes_release')
    status = models.CharField(max_length=20, choices=STATUS, default='pendente')
    criado_em = models.DateTimeField(auto_now_add=True)
    concluido_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-status', '-criado_em']

    def __str__(self):
        return self.titulo


class ComentarioSolicitacao(models.Model):
    solicitacao = models.ForeignKey(SolicitacaoRelease, on_delete=models.CASCADE, related_name='comentarios')
    autor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    texto = models.TextField()
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['criado_em']

# ========== COMERCIAL ==========

class Lead(models.Model):
    STATUS_CHOICES = [
        ('contato_inicial', 'Contato Inicial'),
        ('proposta_enviada', 'Proposta Enviada'),
        ('negociacao', 'Negociação'),
        ('aprovado', 'Aprovado'),
        ('perdido', 'Perdido'),
    ]

    empresa = models.CharField(max_length=200)
    contato_nome = models.CharField(max_length=100)
    contato_telefone = models.CharField(max_length=20, blank=True)
    contato_email = models.EmailField(blank=True)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='contato_inicial')
    responsavel = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='leads_responsavel')
    observacoes = models.TextField(blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.empresa} - {self.get_status_display()}"

# ========== TAREFAS (Cards do Kanban) ==========

class Task(models.Model):
    AREAS = [
        ('tickets', 'Tickets'),
        ('comercial', 'Comercial'),
        ('relacionada', 'Tarefa Relacionada'),
    ]

    MODULOS = [('', 'Sem Módulo Definido'), *MODULOS_SISTEMA]

    STATUS_CHOICES = [
        ('pendente_cliente', 'Pendente Cliente'),
        ('pendente_netcamp', 'Pendente NetCamp'),
        ('pendente_netcontroll', 'Pendente Netcontroll'),
    ]

    FASES_TICKETS = [
        ('implantacao', 'Implantação'),
        ('pendencias_pos_venda', 'Pendências Pós-Venda'),
        ('tickets_abertos', 'Tickets Abertos'),
        ('pendencias_plantao', 'Pendências Plantão'),
        ('tarefas_internas', 'Tarefas Internas'),
        ('diversos', 'Diversos'),
    ]

    FASES_COMERCIAL = [
        ('aprovado_aguardando_implantacao', 'Aprovado, aguardando implantação'),
        ('lead_inicial', 'Lead inicial'),
        ('apresentacao', 'Apresentação'),
        ('enviar_proposta', 'Enviar proposta'),
        ('aguardando_retorno', 'Aguardando retorno'),
        ('cobrancas_avulsas', 'Cobranças avulsas de clientes'),
        ('novas_cobrancas', 'Novas Cobranças'),
        ('planilha_fiscal', 'Planilha Fiscal'),
        ('tarefas_comerciais', 'Tarefas Comerciais'),
    ]

    FASES = FASES_TICKETS + FASES_COMERCIAL

    STATUS_COMERCIAL = [
        ('contato_inicial', 'Contato Inicial'),
        ('proposta_enviada', 'Proposta Enviada'),
        ('negociacao', 'Negociação'),
        ('aprovado', 'Aprovado'),
    ]

    STATUS_IMPLANTACAO = [
        ('pendente', 'Pendente'),
        ('em_andamento', 'Em Andamento'),
        ('concluido', 'Concluído'),
    ]

    STATUS_SUPORTE = [
        ('aberto', 'Aberto'),
        ('em_andamento', 'Em Andamento'),
        ('aguardando', 'Aguardando Cliente'),
        ('resolvido', 'Resolvido'),
        ('fechado', 'Fechado'),
    ]

    titulo = models.CharField(max_length=300)
    descricao = models.TextField(blank=True)
    modulo = models.CharField(
        'Módulo',
        max_length=30,
        choices=MODULOS,
        blank=True,
        default='',
    )
    area = models.CharField(max_length=20, choices=AREAS, default='tickets')
    fase = models.CharField(max_length=40, choices=FASES, default='tickets_abertos')
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='pendente_cliente')
    prioridade = models.CharField(max_length=20, choices=[
        ('baixa', 'Baixa'),
        ('media', 'Média'),
        ('alta', 'Alta'),
        ('urgente', 'Urgente'),
    ], default='media')
    encerrada = models.BooleanField('Encerrada', default=False)
    tarefa_comercial_simples = models.BooleanField(default=False)
    encerrado_em = models.DateTimeField('Encerrado em', null=True, blank=True)
    responsavel = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='tarefas')
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, null=True, blank=True, related_name='tarefas')
    cliente = models.ForeignKey(
        Cliente,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tarefas',
    )
    origem_comercial = models.OneToOneField(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='ticket_implantacao',
    )
    origem_disparo = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tarefas_disparadas',
    )
    tipo_disparo = models.CharField(
        max_length=30,
        choices=[
            ('', 'Não se aplica'),
            ('implantacao', 'Implantação'),
            ('cobranca', 'Cobrança'),
            ('planilha_fiscal', 'Planilha Fiscal'),
            ('tarefa_interna', 'Tarefa Interna'),
            ('retorno_cliente', 'Retorno ao Cliente'),
            ('outro', 'Outro'),
        ],
        blank=True,
        default='',
    )
    participantes = models.ManyToManyField(
        User,
        blank=True,
        related_name='tarefas_acompanhadas',
    )
    dependencias = models.ManyToManyField(
        'self',
        symmetrical=False,
        blank=True,
        related_name='tarefas_dependentes',
    )
    prazo_primeira_resposta = models.DateTimeField(null=True, blank=True)
    primeira_resposta_em = models.DateTimeField(null=True, blank=True)
    prazo_solucao = models.DateTimeField(null=True, blank=True)
    pausado_desde = models.DateTimeField(null=True, blank=True)
    motivo_pausa = models.CharField(
        max_length=20,
        choices=[
            ('', 'Em andamento'),
            ('cliente', 'Aguardando cliente'),
            ('netcamp', 'Aguardando NetCamp'),
            ('netcontroll', 'Aguardando Netcontroll'),
        ],
        blank=True,
        default='',
    )
    tempo_pausado_segundos = models.PositiveBigIntegerField(default=0)
    solucao_aplicada = models.TextField(blank=True)
    resultado_final = models.TextField(blank=True)
    causa_raiz = models.TextField(blank=True)
    cliente_notificado = models.BooleanField(default=False)
    sugerir_base_conhecimento = models.BooleanField(default=False)
    valor_mensalidade = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
    )
    valor_mensal_anterior = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
    )
    valor_implantacao = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
    )
    parcelas_implantacao = models.JSONField(default=list, blank=True)
    data_primeira_cobranca = models.DateField(null=True, blank=True)
    motivo_alteracao = models.TextField(blank=True)
    bloqueia_encerramento = models.BooleanField(default=False)
    prazo = models.DateField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"[{self.get_fase_display()}] {self.titulo}"

    @property
    def bloqueada_por_dependencia(self):
        return self.dependencias.filter(encerrada=False).exists()


class HistoricoTicket(models.Model):
    tarefa = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='historico_acoes')
    usuario = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    nome_usuario = models.CharField(max_length=150, blank=True)
    acao = models.CharField(max_length=100)
    detalhes = models.TextField(blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-criado_em', '-id']


class AvisoClienteCancelado(models.Model):
    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE)
    motivo = models.TextField()
    criado_em = models.DateTimeField(auto_now_add=True)
    confirmados = models.ManyToManyField(User, blank=True)


def clientes_cancelados_pendentes(usuario):
    return AvisoClienteCancelado.objects.filter(cliente__ativo=False, criado_em__gte=models.F('cliente__inativado_em')).exclude(confirmados=usuario).select_related('cliente').order_by('-id')


class ConfirmacaoNovoCliente(models.Model):
    tarefa = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='confirmacoes_novo_cliente')
    usuario = models.ForeignKey(User, on_delete=models.CASCADE)
    confirmado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['tarefa', 'usuario'], name='confirmacao_novo_cliente_unica')]


def novos_clientes_pendentes(usuario):
    return Task.objects.filter(
        area='comercial', fase='aprovado_aguardando_implantacao',
        encerrada=False, tarefa_comercial_simples=False,
    ).exclude(pk__in=ConfirmacaoNovoCliente.objects.filter(usuario=usuario).values('tarefa_id')).order_by('-id')


class ModeloProcesso(models.Model):
    nome = models.CharField(max_length=180, unique=True)
    descricao = models.TextField(blank=True)
    ativo = models.BooleanField(default=True)
    criado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['nome']

    def __str__(self):
        return self.nome


class EtapaModeloProcesso(models.Model):
    modelo = models.ForeignKey(ModeloProcesso, on_delete=models.CASCADE, related_name='etapas')
    titulo = models.CharField(max_length=250)
    descricao = models.TextField(blank=True)
    ordem = models.PositiveSmallIntegerField(default=1)
    prazo_dias = models.PositiveSmallIntegerField(default=1)
    prioridade = models.CharField(
        max_length=20,
        choices=[('baixa', 'Baixa'), ('media', 'Média'), ('alta', 'Alta'), ('urgente', 'Urgente')],
        default='media',
    )
    bloqueia_proxima = models.BooleanField(default=True)

    class Meta:
        ordering = ['ordem', 'id']

    def __str__(self):
        return f'{self.modelo}: {self.titulo}'

class ChecklistItem(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='checklists')
    descricao = models.CharField(max_length=500)
    concluido = models.BooleanField(default=False)
    criado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{'✅' if self.concluido else '⬜'} {self.descricao}"

class DeadlineHistory(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='prazo_historico')
    anterior = models.DateField(null=True, blank=True)
    novo = models.DateField(null=True, blank=True)
    motivo = models.TextField()
    autor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-criado_em']


class Notificacao(models.Model):
    TIPOS = [
        ('comentario', 'Comentário'),
        ('atribuicao', 'Atribuição'),
    ]

    destinatario = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notificacoes')
    ator = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='notificacoes_geradas',
    )
    tarefa = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='notificacoes')
    tipo = models.CharField(max_length=20, choices=TIPOS)
    mensagem = models.CharField(max_length=500)
    lida = models.BooleanField(default=False)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-criado_em']
        indexes = [models.Index(fields=['destinatario', 'lida', '-criado_em'])]

    def __str__(self):
        return self.mensagem


class Comunicacao(models.Model):
    CATEGORIAS = [
        ('aviso', 'Aviso'),
        ('release', 'Release'),
        ('sistema', 'Sistema'),
    ]

    categoria = models.CharField(max_length=20, choices=CATEGORIAS, default='aviso')
    titulo = models.CharField(max_length=200)
    conteudo = models.TextField()
    autor = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='comunicacoes_publicadas',
    )
    release = models.OneToOneField(
        Release,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='comunicacao',
    )
    destinatarios = models.ManyToManyField(
        User,
        through='ComunicacaoDestinatario',
        related_name='comunicacoes_recebidas',
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-criado_em']

    def __str__(self):
        return self.titulo


class ComunicacaoDestinatario(models.Model):
    comunicacao = models.ForeignKey(
        Comunicacao,
        on_delete=models.CASCADE,
        related_name='entregas',
    )
    destinatario = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='entregas_comunicacao',
    )
    lida = models.BooleanField(default=False)
    lida_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-comunicacao__criado_em']
        constraints = [
            models.UniqueConstraint(
                fields=['comunicacao', 'destinatario'],
                name='comunicacao_destinatario_unico',
            ),
        ]
        indexes = [
            models.Index(fields=['destinatario', 'lida']),
        ]


class Comment(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='comentarios')
    autor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    texto = models.TextField()
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['criado_em']

    def __str__(self):
        return f"Comentário de {self.autor} em {self.criado_em.strftime('%d/%m/%Y %H:%M')}"


class TarefaPessoal(models.Model):
    AREAS = [
        ('netcamp', 'NetCamp'),
        ('casa_yakisoba', 'Casa do Yakisoba'),
        ('gabriel', 'Gabriel'),
    ]
    PRIORIDADES = [
        ('alta', 'Alta'),
        ('media', 'Média'),
        ('baixa', 'Baixa'),
    ]

    titulo = models.CharField('Tarefa', max_length=300)
    area = models.CharField('Área', max_length=30, choices=AREAS)
    data_conclusao = models.DateField('Data de conclusão')
    prioridade = models.CharField(
        max_length=10,
        choices=PRIORIDADES,
        default='media',
    )
    concluida = models.BooleanField(default=False)
    concluida_em = models.DateTimeField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['concluida', 'data_conclusao', 'titulo']
        permissions = [
            ('acessar_area_gabriel', 'Pode acessar a área privada Gabriel'),
        ]

    def __str__(self):
        return self.titulo


class ComentarioTarefaPessoal(models.Model):
    tarefa = models.ForeignKey(
        TarefaPessoal,
        on_delete=models.CASCADE,
        related_name='comentarios',
    )
    texto = models.TextField('Comentário')
    criado_em = models.DateTimeField(auto_now_add=True)
    editado_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-criado_em']

    def __str__(self):
        return f'Comentário em {self.tarefa}'


class AcessoAreaGabriel(models.Model):
    usuario = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='acesso_area_gabriel',
    )
    pin_hash = models.CharField(max_length=128)
    atualizado_em = models.DateTimeField(auto_now=True)


class AnexoTicket(models.Model):
    tarefa = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='anexos')
    arquivo = models.FileField(upload_to='tickets/anexos/%Y/%m/')
    nome_original = models.CharField(max_length=255)
    tamanho = models.PositiveBigIntegerField(default=0)
    enviado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='anexos_enviados',
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-criado_em']

    def __str__(self):
        return self.nome_original


class ProcedimentoInterno(models.Model):
    titulo = models.CharField('Título', max_length=200)
    conteudo = models.TextField('Procedimento')
    criado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='procedimentos_criados',
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['titulo']

    def __str__(self):
        return self.titulo


class AnexoProcedimento(models.Model):
    procedimento = models.ForeignKey(
        ProcedimentoInterno,
        on_delete=models.CASCADE,
        related_name='anexos',
    )
    arquivo = models.FileField(upload_to='procedimentos/anexos/%Y/%m/')
    nome_original = models.CharField(max_length=255)
    tamanho = models.PositiveBigIntegerField(default=0)
    enviado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='anexos_procedimentos_enviados',
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-criado_em']

    def __str__(self):
        return self.nome_original


class AnexoErroConhecido(models.Model):
    erro = models.ForeignKey(
        ErroConhecido,
        on_delete=models.CASCADE,
        related_name='anexos',
    )
    arquivo = models.FileField(upload_to='erros-conhecidos/anexos/%Y/%m/')
    nome_original = models.CharField(max_length=255)
    tamanho = models.PositiveBigIntegerField(default=0)
    enviado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='anexos_erros_conhecidos_enviados',
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-criado_em']

    def __str__(self):
        return self.nome_original


class SugestaoDesenvolvimento(models.Model):
    titulo = models.CharField('Título', max_length=200)
    modulo = models.CharField(
        'Módulo',
        max_length=30,
        choices=MODULOS_SISTEMA,
    )
    cliente = models.ForeignKey(
        Cliente,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sugestoes_desenvolvimento',
    )
    descricao = models.TextField('Descrição completa')
    criado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='sugestoes_desenvolvimento_criadas',
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-atualizado_em']

    def __str__(self):
        return self.titulo


class AnexoSugestaoDesenvolvimento(models.Model):
    sugestao = models.ForeignKey(
        SugestaoDesenvolvimento,
        on_delete=models.CASCADE,
        related_name='anexos',
    )
    arquivo = models.FileField(upload_to='sugestoes-desenvolvimento/anexos/%Y/%m/')
    nome_original = models.CharField(max_length=255)
    tamanho = models.PositiveBigIntegerField(default=0)
    enviado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='anexos_sugestoes_desenvolvimento_enviados',
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-criado_em']

    def __str__(self):
        return self.nome_original


class DespesaFinanceira(models.Model):
    titulo = models.CharField('Despesa', max_length=150)
    descricao = models.TextField('Descrição', blank=True)
    valor = models.DecimalField(
        'Valor mensal',
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    dia_vencimento = models.PositiveSmallIntegerField(
        'Dia do vencimento',
        validators=[MinValueValidator(1), MaxValueValidator(31)],
    )
    ativa = models.BooleanField(default=True)
    criado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='despesas_financeiras_criadas',
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['dia_vencimento', 'titulo']
        permissions = [
            ('acessar_financeiro', 'Pode acessar o Financeiro'),
        ]

    def __str__(self):
        return f'{self.titulo} - dia {self.dia_vencimento}'


class ConfirmacaoDespesaFinanceira(models.Model):
    despesa = models.ForeignKey(
        DespesaFinanceira,
        on_delete=models.CASCADE,
        related_name='confirmacoes',
    )
    usuario = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='confirmacoes_despesas_financeiras',
    )
    competencia = models.DateField()
    confirmada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['despesa', 'usuario', 'competencia'],
                name='confirmacao_despesa_usuario_competencia_unica',
            ),
        ]

    def __str__(self):
        return f'{self.despesa} confirmado por {self.usuario} em {self.competencia:%m/%Y}'


class CreditoMatriz(models.Model):
    valor = models.DecimalField(
        'Valor do crédito',
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    origem = models.CharField('Origem do crédito', max_length=250)
    utilizado = models.BooleanField('Crédito utilizado?', default=False)
    boleto_utilizado = models.CharField(
        'Boleto em que foi utilizado',
        max_length=250,
        blank=True,
    )
    criado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='creditos_matriz_criados',
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['utilizado', '-criado_em']

    def __str__(self):
        return f'{self.origem} - R$ {self.valor}'


class ClienteProtestado(models.Model):
    cliente = models.ForeignKey(
        Cliente,
        on_delete=models.PROTECT,
        related_name='protestos',
    )
    data_boleto = models.DateField('Data do boleto')
    valor = models.DecimalField(
        'Valor',
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    pago = models.BooleanField('Pago?', default=False)
    data_pagamento = models.DateField('Data do pagamento', null=True, blank=True)
    criado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='protestos_cadastrados',
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['pago', 'data_boleto', 'cliente__nome_fantasia']

    def __str__(self):
        return f'{self.cliente} - {self.data_boleto:%d/%m/%Y}'


class Rotina(models.Model):
    PERIODICIDADES = [
        ('diaria', 'Diária'),
        ('semanal', 'Semanal'),
        ('mensal', 'Mensal'),
    ]

    titulo = models.CharField(max_length=180)
    descricao = models.TextField(blank=True)
    responsavel = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='rotinas',
    )
    periodicidade = models.CharField(max_length=10, choices=PERIODICIDADES)
    dia_mes = models.PositiveSmallIntegerField(
        'Dia do mês',
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(31)],
    )
    ativa = models.BooleanField(default=True)
    criado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='rotinas_criadas',
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['responsavel__username', 'periodicidade', 'titulo']
        permissions = [
            ('gerenciar_rotinas', 'Pode gerenciar rotinas'),
        ]

    def __str__(self):
        return f'{self.titulo} ({self.get_periodicidade_display()})'


class RotinaConclusao(models.Model):
    rotina = models.ForeignKey(
        Rotina,
        on_delete=models.CASCADE,
        related_name='conclusoes',
    )
    concluido_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='rotinas_concluidas',
    )
    periodo_referencia = models.DateField()
    concluido_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-concluido_em']
        constraints = [
            models.UniqueConstraint(
                fields=['rotina', 'periodo_referencia'],
                name='rotina_conclusao_periodo_unico',
            ),
        ]

    def __str__(self):
        return f'{self.rotina} - {self.periodo_referencia:%d/%m/%Y}'
    
