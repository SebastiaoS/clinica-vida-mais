from fpdf import FPDF

class PDFClinica(FPDF):
    def header(self):
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(1, 87, 155)
        self.cell(0, 8, "Clínica Vida+ | Documentação Técnica do Sistema", border=0, new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(2, 119, 189)
        self.line(10, 18, 200, 18)
        self.ln(6)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(0, 10, f"Página {self.page_no()}", align="C")

def titulo_secao(pdf, texto):
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_fill_color(227, 242, 253)
    pdf.set_text_color(1, 87, 155)
    pdf.cell(0, 8, f"  {texto}", fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

def texto_bloco(pdf, texto):
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(30, 41, 59)
    pdf.multi_cell(0, 5.5, texto)
    pdf.ln(3)

pdf_bpmn = PDFClinica()
pdf_bpmn.add_page()
titulo_secao(pdf_bpmn, "1. MODELAGEM DE PROCESSOS DE NEGÓCIO (BPMN)")
texto_bloco(pdf_bpmn,
    "RAIA 1 - RECEPÇÃO:\n"
    "1. Paciente chega à unidade -> Busca/Cadastro com Prontuário LGPD.\n"
    "2. Validação Lógica (A=Agendado, B=Documentos, C=Médico, D=Pagamento).\n"
    "3. Check-in: Se Consulta -> 'Aguardando Triagem' | Se Exame -> 'Aguardando Coleta'.\n\n"
    "RAIA 2 - ENFERMAGEM:\n"
    "1. Triagem Clínica: Sinais vitais, queixa e Protocolo Manchester -> 'Aguardando Médico'.\n"
    "2. Controle de Exames: Laboratorial -> 'Amostra Coletada' (Amarelo) | Imagem/Cardio -> 'Em Andamento' (Amarelo) -> 'Exame Concluído' (Verde).\n"
    "3. Sala de Medicação: Executa prescrição interna + Sinais Vitais Pós-Medicação -> 'Reavaliar'.\n\n"
    "RAIA 3 - CORPO MÉDICO:\n"
    "1. Fila priorizada por gravidade (Reavaliar > Vermelho > Laranja > Amarelo > Verde > Azul).\n"
    "2. Consulta: Evolução, CID-10, Receituário, Atestado, Prescrição Interna ou Alta.\n"
    "3. Monitoramento de Exames: Leitura e impressão unificada do laudo laboratorial.\n\n"
    "RAIA 4 - LABORATÓRIO:\n"
    "1. Recebe amostra coletada ('Recebido') -> Processa ('Executado') -> Emite laudo ('Resultado Entregue' exclusivo ao médico)."
)
pdf_bpmn.output("BPMN_Clinica_Vida_Plus.pdf")

pdf_der = PDFClinica()
pdf_der.add_page()
titulo_secao(pdf_der, "2. DIAGRAMA ENTIDADE-RELACIONAMENTO (DER - SQLITE)")
texto_bloco(pdf_der,
    "TABELA: perfis (id PK, nome UNIQUE, limite_usuarios)\n"
    "TABELA: usuarios (id PK, nome, login UNIQUE, senha_hash, senha_visivel, perfil_id FK, ativo)\n"
    "TABELA: pacientes (id PK, prontuario UNIQUE, nome, cpf UNIQUE, data_nascimento, telefone, endereco, convenio)\n"
    "TABELA: agendamentos (id PK, paciente_id FK, tipo_atendimento, especialidade_exame, data_hora, status, parecer_logico)\n"
    "TABELA: triagens (id PK, agendamento_id FK UNIQUE, paciente_id FK, pressao_arterial, temperatura, frequencia_cardiaca, saturacao_o2, peso, altura, classificacao_risco, queixa_principal, medicacoes_em_uso, enfermeiro_responsavel)\n"
    "TABELA: consultas_medicas (id PK, agendamento_id FK UNIQUE, paciente_id FK, triagem_id FK, hipotese_diagnostica, evolucao_clinica, receituario_domiciliar, prescricao_enfermagem, atestado_dias, conduta_final, medico_responsavel)\n"
    "TABELA: administracoes_enfermagem (id PK, consulta_id FK, agendamento_id FK, paciente_id FK, observacoes_execucao, horario_administracao, pos_pressao_arterial, pos_frequencia_cardiaca, pos_frequencia_respiratoria, pos_temperatura, pos_saturacao, pos_escala_dor, profissional_responsavel)\n"
    "TABELA: exames_enfermagem (id PK, agendamento_id FK, paciente_id FK, tipo_exame, descricao_exame, horario_inicio, horario_termino, status_exame, status_laboratorio, laudo_resultado, profissional_responsavel, responsavel_laboratorio)"
)
pdf_der.output("DER_Banco_Dados_Clinica_Vida_Plus.pdf")

pdf_uc = PDFClinica()
pdf_uc.add_page()
titulo_secao(pdf_uc, "3. ESPECIFICAÇÃO DE CASOS DE USO POR ATOR")
texto_bloco(pdf_uc,
    "ATOR 1 - RECEPÇÃO:\n"
    "- UC01: Cadastrar e Buscar Pacientes (Prontuário LGPD).\n"
    "- UC02: Agendar Consultas/Exames e Validar Regras Lógicas.\n"
    "- UC03: Realizar Check-in e Emitir Comprovante.\n\n"
    "ATOR 2 - ENFERMAGEM:\n"
    "- UC04: Registrar Triagem e Classificação Manchester.\n"
    "- UC05: Checar Medicação Prescrita e Registrar Sinais Vitais Pós-Medicação.\n"
    "- UC06: Controlar Coleta e Execução de Exames.\n\n"
    "ATOR 3 - CORPO MÉDICO:\n"
    "- UC07: Atender Fila Priorizada e Reavaliar Pacientes Medicados.\n"
    "- UC08: Emitir e Imprimir Receituário, Atestado, Prescrição e Laudo.\n\n"
    "ATOR 4 - LABORATÓRIO:\n"
    "- UC09: Receber Amostras, Processar Exames e Entregar Laudo Exclusivo ao Médico.\n\n"
    "ATOR 5 - ADMINISTRADOR:\n"
    "- UC10: Gerenciar Acessos (25 Vagas) e Consultar/Redefinir Senhas.\n"
    "- UC11: Gerar Relatórios Gerenciais."
)
pdf_uc.output("Casos_de_Uso_Clinica_Vida_Plus.pdf")

print("Os 3 PDFs foram gerados com sucesso!")

