import unicodedata
import re
import sqlite3
from datetime import date, datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = 'chave_secreta_clinica_ambulatorial'
DB_NAME = 'clinica.db'

def conectar_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def gerar_prontuario_lgpd(data_nascimento, cpf):
    partes_data = data_nascimento.split('-')
    ano = partes_data[0]
    dia = partes_data[2]
    seis_primeiros_cpf = re.sub(r'\D', '', cpf)[:6]
    return f"{ano}{dia}{seis_primeiros_cpf}"

def calcular_idade(data_nascimento_str):
    try:
        ano, mes, dia = map(int, data_nascimento_str.split('-'))
        hoje = date.today()
        return hoje.year - ano - ((hoje.month, hoje.day) < (mes, dia))
    except Exception:
        return 0
def normalizar_texto(texto):
    if not texto:
        return ''
    nfkd = unicodedata.normalize('NFKD', str(texto))
    sem_acento = ''.join(c for c in nfkd if not unicodedata.combining(c))
    return sem_acento.lower().strip()

def avaliar_regras_atendimento(modalidade, cond_a, cond_b, cond_c, cond_d):
    motivos_bloqueio = []

    if modalidade == 'Emergência':
        # Regra: C ∧ (B ∨ D)
        aprovado = cond_c and (cond_b or cond_d)
        expressao = "C ∧ (B ∨ D)"
        if not cond_c:
            motivos_bloqueio.append("Não há médico disponível no momento para emergência.")
        if not cond_b and not cond_d:
            motivos_bloqueio.append("É necessário apresentar documentos válidos (RG/CPF) ou estar com pagamentos em dia.")
    else:
        # Regra: (A ∧ B ∧ C) ∨ (B ∧ C ∧ D)
        aprovado = (cond_a and cond_b and cond_c) or (cond_b and cond_c and cond_d)
        expressao = "(A ∧ B ∧ C) ∨ (B ∧ C ∧ D)"
        if not cond_b:
            motivos_bloqueio.append("Documentos obrigatórios (RG/CPF) pendentes ou inválidos.")
        if not cond_c:
            motivos_bloqueio.append("Não há médico disponível no horário selecionado.")
        if not cond_a and not cond_d:
            motivos_bloqueio.append("Sem agendamento prévio e com pendência financeira anterior.")

    valores = f"A={'V' if cond_a else 'F'}, B={'V' if cond_b else 'F'}, C={'V' if cond_c else 'F'}, D={'V' if cond_d else 'F'}"
    status_texto = "LIBERADO" if aprovado else "BLOQUEADO"
    parecer_tecnico = f"[{status_texto}] Regra {modalidade}: {expressao} | {valores}"
    mensagem_usuario = " | ".join(motivos_bloqueio) if motivos_bloqueio else "Atendimento liberado com sucesso!"

    return aprovado, parecer_tecnico, mensagem_usuario

def inicializar_banco():
    conn = conectar_db()
    cursor = conn.cursor()

  


    cursor.execute("""
        CREATE TABLE IF NOT EXISTS perfis (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL UNIQUE,
            limite_usuarios INTEGER NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            login TEXT NOT NULL UNIQUE,
            senha_hash TEXT NOT NULL,
            perfil_id INTEGER NOT NULL,
            ativo INTEGER DEFAULT 1,
            FOREIGN KEY (perfil_id) REFERENCES perfis(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS pacientes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            prontuario TEXT UNIQUE,
            nome TEXT NOT NULL,
            cpf TEXT NOT NULL UNIQUE,
            data_nascimento TEXT NOT NULL,
            telefone TEXT,
            endereco TEXT,
            convenio TEXT DEFAULT 'Particular',
            criado_em DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS agendamentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            paciente_id INTEGER NOT NULL,
            tipo_atendimento TEXT NOT NULL,
            especialidade_exame TEXT NOT NULL,
            data_hora TEXT NOT NULL,
            status TEXT DEFAULT 'Agendado',
            observacoes TEXT,
            criado_em DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (paciente_id) REFERENCES pacientes(id)
        )
    """)

    cursor.execute("PRAGMA table_info(pacientes)")
    colunas = [col['name'] for col in cursor.fetchall()]
    if 'prontuario' not in colunas:
        cursor.execute("ALTER TABLE pacientes ADD COLUMN prontuario TEXT")
    if 'endereco' not in colunas:
        cursor.execute("ALTER TABLE pacientes ADD COLUMN endereco TEXT") 
    cursor.execute("PRAGMA table_info(agendamentos)")
    colunas_ag = [col['name'] for col in cursor.fetchall()]
    for col_nova in ['cond_a_agendado', 'cond_b_documentos', 'cond_c_medico', 'cond_d_pagamentos']:
        if col_nova not in colunas_ag:
            cursor.execute(f"ALTER TABLE agendamentos ADD COLUMN {col_nova} INTEGER DEFAULT 1")
    if 'parecer_logico' not in colunas_ag:
        cursor.execute("ALTER TABLE agendamentos ADD COLUMN parecer_logico TEXT")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS triagens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agendamento_id INTEGER NOT NULL UNIQUE,
            paciente_id INTEGER NOT NULL,
            pressao_arterial TEXT NOT NULL,
            temperatura REAL,
            frequencia_cardiaca INTEGER,
            saturacao_o2 INTEGER,
            peso REAL,
            altura REAL,
            classificacao_risco TEXT NOT NULL,
            queixa_principal TEXT NOT NULL,
            descricao_clinica TEXT,
            enfermeiro_responsavel TEXT NOT NULL,
            criado_em DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (agendamento_id) REFERENCES agendamentos(id),
            FOREIGN KEY (paciente_id) REFERENCES pacientes(id)
        )
    """)
    cursor.execute("PRAGMA table_info(triagens)")
    colunas_tri = [col['name'] for col in cursor.fetchall()]
    if 'medicacoes_em_uso' not in colunas_tri:
        cursor.execute("ALTER TABLE triagens ADD COLUMN medicacoes_em_uso TEXT DEFAULT 'Nenhuma'")
     
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS consultas_medicas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agendamento_id INTEGER NOT NULL UNIQUE,
            paciente_id INTEGER NOT NULL,
            triagem_id INTEGER NOT NULL,
            hipotese_diagnostica TEXT NOT NULL,
            evolucao_clinica TEXT NOT NULL,
            receituario_domiciliar TEXT,
            prescricao_enfermagem TEXT,
            atestado_dias INTEGER DEFAULT 0,
            atestado_observacoes TEXT,
            conduta_final TEXT NOT NULL,
            medico_responsavel TEXT NOT NULL,
            criado_em DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (agendamento_id) REFERENCES agendamentos(id),
            FOREIGN KEY (paciente_id) REFERENCES pacientes(id),
            FOREIGN KEY (triagem_id) REFERENCES triagens(id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS administracoes_enfermagem (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            consulta_id INTEGER NOT NULL,
            agendamento_id INTEGER NOT NULL,
            paciente_id INTEGER NOT NULL,
            observacoes_execucao TEXT NOT NULL,
            horario_administracao TEXT NOT NULL,
            profissional_responsavel TEXT NOT NULL,
            criado_em DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (consulta_id) REFERENCES consultas_medicas(id),
            FOREIGN KEY (agendamento_id) REFERENCES agendamentos(id),
            FOREIGN KEY (paciente_id) REFERENCES pacientes(id)
        )
    """)

    

    cursor.execute("PRAGMA table_info(administracoes_enfermagem)")
    colunas_adm = [col['name'] for col in cursor.fetchall()]
    colunas_pos_med = [
        ('pos_pressao_arterial', 'TEXT'),
        ('pos_frequencia_cardiaca', 'TEXT'),
        ('pos_frequencia_respiratoria', 'TEXT'),
        ('pos_temperatura', 'TEXT'),
        ('pos_saturacao', 'TEXT'),
        ('pos_escala_dor', 'TEXT')
    ]
    for col_nova, tipo_col in colunas_pos_med:
        if col_nova not in colunas_adm:
            cursor.execute(f"ALTER TABLE administracoes_enfermagem ADD COLUMN {col_nova} {tipo_col}")
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS exames_enfermagem (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agendamento_id INTEGER NOT NULL,
            paciente_id INTEGER NOT NULL,
            tipo_exame TEXT NOT NULL,
            descricao_exame TEXT NOT NULL,
            horario_inicio TEXT,
            horario_termino TEXT,
            status_exame TEXT DEFAULT 'Aguardando',
            observacoes TEXT,
            profissional_responsavel TEXT,
            criado_em DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (agendamento_id) REFERENCES agendamentos(id),
            FOREIGN KEY (paciente_id) REFERENCES pacientes(id)
        )
    """)

    cursor.execute("PRAGMA table_info(exames_enfermagem)")
    colunas_ex = [col['name'] for col in cursor.fetchall()]
    for col_nova in ['status_laboratorio', 'laudo_resultado', 'responsavel_laboratorio']:
        if col_nova not in colunas_ex:
            cursor.execute(f"ALTER TABLE exames_enfermagem ADD COLUMN {col_nova} TEXT")


    perfis_iniciais = [
        ('administrador', 1),
        ('recepcao', 5),
        ('enfermagem', 6),
        ('medicos', 10),
        ('laboratorio', 3)
    ]
    for nome_perfil, limite in perfis_iniciais:
        cursor.execute(
            "INSERT OR IGNORE INTO perfis (nome, limite_usuarios) VALUES (?, ?)",
            (nome_perfil, limite)
        )

    cursor.execute("SELECT COUNT(*) AS total FROM usuarios")
    if cursor.fetchone()['total'] == 0:
        usuarios_padrao = [('Administrador Geral', 'admin', 'Admin@123', 'administrador')]
        usuarios_padrao += [(f'Recepção {i:02d}', f'recepcao{i}', f'Rec@10{i}', 'recepcao') for i in range(1, 6)]
        usuarios_padrao += [(f'Enfermagem {i:02d}', f'enfermagem{i}', f'Enf@20{i}', 'enfermagem') for i in range(1, 7)]
        usuarios_padrao += [(f'Médico(a) {i:02d}', f'medico{i}', f'Med@30{i}', 'medicos') for i in range(1, 11)]
        usuarios_padrao += [(f'Laboratório {i:02d}', f'lab{i}', f'Lab@40{i}', 'laboratorio') for i in range(1, 4)]

        for nome, login_user, senha, perfil_nome in usuarios_padrao:
            cursor.execute("SELECT id FROM perfis WHERE nome = ?", (perfil_nome,))
            perfil_id = cursor.fetchone()['id']
            cursor.execute(
                "INSERT INTO usuarios (nome, login, senha_hash, perfil_id) VALUES (?, ?, ?, ?)",
                (nome, login_user, generate_password_hash(senha), perfil_id)
            )

    conn.commit()
    cursor.close()
    conn.close()

@app.route('/', methods=['GET'])
def index():
    return render_template('index.html')

@app.route('/login', methods=['POST'])
def login():
    usuario_form = request.form['usuario'].strip()
    senha_form = request.form['senha']

    conn = conectar_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT u.id, u.nome, u.senha_hash, p.nome AS perfil
        FROM usuarios u
        JOIN perfis p ON u.perfil_id = p.id
        WHERE u.login = ? AND u.ativo = 1
    """, (usuario_form,))
    usuario = cursor.fetchone()
    cursor.close()
    conn.close()

    if usuario and check_password_hash(usuario['senha_hash'], senha_form):
        session['usuario_id'] = usuario['id']
        session['usuario_nome'] = usuario['nome']
        session['perfil'] = usuario['perfil']
        return redirect(url_for('painel'))

    flash('Usuário ou senha inválidos.')
    return redirect(url_for('index'))

@app.route('/painel')
def painel():
    if 'usuario_id' not in session:
        return redirect(url_for('index'))
    return render_template(
        'painel.html',
        usuario_nome=session['usuario_nome'],
        perfil=session['perfil']
    )

@app.route('/pacientes', methods=['GET'])
def pacientes():
    if 'usuario_id' not in session:
        return redirect(url_for('index'))
    if session['perfil'] not in ['recepcao', 'administrador']:
        flash('Acesso restrito ao setor de Recepção ou Administração.')
        return redirect(url_for('painel'))

    busca = request.args.get('busca', '').strip()
    ordem = request.args.get('ordem', 'recentes').strip()

    conn = conectar_db()
    cursor = conn.cursor()

    if ordem == 'mais_velho':
        clausula_ordem = "ORDER BY data_nascimento ASC"
    elif ordem == 'mais_novo':
        clausula_ordem = "ORDER BY data_nascimento DESC"
    else:
        clausula_ordem = "ORDER BY id DESC"

    cursor.execute(f"SELECT * FROM pacientes {clausula_ordem}")
    registros = cursor.fetchall()
    cursor.close()
    conn.close()

    total_cadastrados = len(registros)
    if total_cadastrados > 0:
        idades = [calcular_idade(r['data_nascimento']) for r in registros]
        idade_media = round(sum(idades) / total_cadastrados, 1)
        idade_maxima = max(idades)
        idade_minima = min(idades)
    else:
        idade_media = 0.0
        idade_maxima = 0
        idade_minima = 0

    termo_norm = normalizar_texto(busca)
    termo_digitos = re.sub(r'\D', '', busca)

    lista_pacientes = []
    for r in registros:
        item = dict(r)
        idade_atual = calcular_idade(r['data_nascimento'])
        item['idade'] = idade_atual

        if not busca:
            lista_pacientes.append(item)
        else:
            nome_norm = normalizar_texto(r['nome'])
            prontuario_norm = normalizar_texto(r['prontuario'])
            endereco_norm = normalizar_texto(r['endereco'])
            convenio_norm = normalizar_texto(r['convenio'])
            cpf_digitos = re.sub(r'\D', '', r['cpf'] or '')

            corresponde_texto = (
                termo_norm in nome_norm
                or termo_norm in prontuario_norm
                or termo_norm in endereco_norm
                or termo_norm in convenio_norm
                or (termo_norm.isdigit() and int(termo_norm) == idade_atual)
            )
            corresponde_cpf = bool(termo_digitos) and (termo_digitos in cpf_digitos)

            if corresponde_texto or corresponde_cpf:
                lista_pacientes.append(item)

    return render_template(
        'pacientes.html',
        pacientes=lista_pacientes,
        busca=busca,
        ordem=ordem,
        total_cadastrados=total_cadastrados,
        idade_media=idade_media,
        idade_maxima=idade_maxima,
        idade_minima=idade_minima,
        usuario_nome=session['usuario_nome'],
        perfil=session['perfil']
    )

@app.route('/pacientes/novo', methods=['POST'])
def novo_paciente():
    if 'usuario_id' not in session or session['perfil'] not in ['recepcao', 'administrador']:
        return redirect(url_for('index'))

    nome = request.form['nome'].strip()
    cpf = request.form['cpf'].strip()
    data_nascimento = request.form['data_nascimento']
    apenas_digitos = re.sub(r'\D', '', cpf)

    if len(apenas_digitos) != 11:
        flash('Erro: O CPF deve conter exatamente 11 dígitos numéricos.')
        return redirect(url_for('pacientes'))

    if not data_nascimento or len(data_nascimento.split('-')) != 3:
        flash('Erro: Informe uma data de nascimento válida.')
        return redirect(url_for('pacientes'))

    prontuario = gerar_prontuario_lgpd(data_nascimento, cpf)
    telefone = request.form['telefone'].strip()
    endereco = request.form['endereco'].strip()
    convenio = request.form['convenio'].strip() or 'Particular'

    conn = conectar_db()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """INSERT INTO pacientes (prontuario, nome, cpf, data_nascimento, telefone, endereco, convenio)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (prontuario, nome, cpf, data_nascimento, telefone, endereco, convenio)
        )
        conn.commit()
        flash(f'Paciente cadastrado com sucesso! Prontuário LGPD: {prontuario}')
    except sqlite3.IntegrityError:
        flash('Erro: Já existe um paciente cadastrado com este CPF / Prontuário.')
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for('pacientes'))



@app.route('/pacientes/excluir/<int:paciente_id>', methods=['POST'])
def excluir_paciente(paciente_id):
    if 'usuario_id' not in session:
        return redirect(url_for('index'))

    if session['perfil'] != 'administrador':
        flash('Ação não permitida: Apenas o Administrador pode excluir cadastros.')
        return redirect(url_for('pacientes'))

    conn = conectar_db()
    cursor = conn.cursor()
    cursor.execute("SELECT nome, prontuario FROM pacientes WHERE id = ?", (paciente_id,))
    paciente = cursor.fetchone()

    if paciente:
        cursor.execute("DELETE FROM pacientes WHERE id = ?", (paciente_id,))
        conn.commit()
        flash(f"Cadastro de {paciente['nome']} (Prontuário: {paciente['prontuario']}) excluído com sucesso.")
    else:
        flash('Paciente não encontrado.')

    cursor.close()
    conn.close()
    return redirect(url_for('pacientes'))


@app.route('/agenda', methods=['GET'])
def agenda():
    if 'usuario_id' not in session:
        return redirect(url_for('index'))
    if session['perfil'] not in ['recepcao', 'administrador']:
        flash('Acesso restrito ao setor de Recepção ou Administração.')
        return redirect(url_for('painel'))

    conn = conectar_db()
    cursor = conn.cursor()

    cursor.execute("SELECT id, prontuario, nome, cpf, convenio FROM pacientes ORDER BY nome ASC")
    lista_pacientes = cursor.fetchall()

    cursor.execute("""
        SELECT a.id, a.tipo_atendimento, a.especialidade_exame, a.data_hora, a.status, a.observacoes,
               a.cond_a_agendado, a.cond_b_documentos, a.cond_c_medico, a.cond_d_pagamentos, a.parecer_logico,
               p.prontuario, p.nome AS paciente_nome, p.cpf, p.convenio
        FROM agendamentos a
        JOIN pacientes p ON a.paciente_id = p.id
        ORDER BY a.id DESC
    """)
    lista_agendamentos = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        'agenda.html',
        pacientes=lista_pacientes,
        agendamentos=lista_agendamentos,
        usuario_nome=session['usuario_nome'],
        perfil=session['perfil']
    )

@app.route('/agenda/imprimir/<int:agendamento_id>', methods=['GET'])
def imprimir_comprovante(agendamento_id):
    if 'usuario_id' not in session:
        return redirect(url_for('index'))
    if session['perfil'] != 'administrador':
        flash('Acesso restrito: Apenas o Administrador pode imprimir a ficha de auditoria lógica.')
        return redirect(url_for('agenda'))

    conn = conectar_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT a.*, p.prontuario, p.nome AS paciente_nome, p.cpf, p.data_nascimento, p.telefone, p.endereco, p.convenio
        FROM agendamentos a
        JOIN pacientes p ON a.paciente_id = p.id
        WHERE a.id = ?
    """, (agendamento_id,))
    registro = cursor.fetchone()
    cursor.close()
    conn.close()

    if not registro:
        flash('Registro não encontrado para impressão.')
        return redirect(url_for('agenda'))

    return render_template('comprovante_atendimento.html', reg=registro, emissao_por=session['usuario_nome'])

@app.route('/agenda/novo', methods=['POST'])
def novo_agendamento():
    if 'usuario_id' not in session or session['perfil'] not in ['recepcao', 'administrador']:
        return redirect(url_for('index'))

    paciente_id = request.form['paciente_id']
    tipo_atendimento = request.form.get('tipo_atendimento', 'Consulta Agendada')
    especialidade_exame = request.form['especialidade_exame'].strip()
    data_hora = request.form['data_hora']
    if data_hora and 'T' in data_hora:
        hora_str = data_hora.split('T')[1]
        if hora_str < '06:00' or hora_str > '18:00':
            flash('Fora do expediente: O horário de funcionamento da Clínica Vida+ é das 06:00 às 18:00.')
            return redirect(url_for('agenda'))
    observacoes = request.form['observacoes'].strip()

    cond_a = 'cond_a' in request.form
    cond_b = 'cond_b' in request.form
    cond_c = 'cond_c' in request.form
    cond_d = 'cond_d' in request.form



    eh_exame = (tipo_atendimento == 'Exame') or ('exame' in especialidade_exame.lower())
    if eh_exame:
        tipo_atendimento = 'Exame'
    

    aprovado, parecer_logico, mensagem_usuario = avaliar_regras_atendimento(
        tipo_atendimento, cond_a, cond_b, cond_c, cond_d
    )

    if not aprovado:
        if session['perfil'] == 'administrador':
            flash(f"Bloqueado: {mensagem_usuario} — Detalhe Técnico: {parecer_logico}")
        else:
            flash(f"Não foi possível liberar o atendimento: {mensagem_usuario}")
        return redirect(url_for('agenda'))

    # Demanda Espontânea já chegou na clínica -> Aguardando Triagem
    # Agendamento e Exame ficam como Agendado até o Check-in na recepção
    if tipo_atendimento == 'Demanda Espontânea':
        status_inicial = 'Aguardando Triagem'
    else:
        status_inicial = 'Agendado'

    conn = conectar_db()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO agendamentos (
            paciente_id, tipo_atendimento, especialidade_exame, data_hora,
            status, observacoes, cond_a_agendado, cond_b_documentos,
            cond_c_medico, cond_d_pagamentos, parecer_logico
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        paciente_id, tipo_atendimento, especialidade_exame, data_hora,
        status_inicial, observacoes,
        1 if cond_a else 0, 1 if cond_b else 0,
        1 if cond_c else 0, 1 if cond_d else 0,
        parecer_logico
    ))
    conn.commit()
    cursor.close()
    conn.close()

    if session['perfil'] == 'administrador':
        flash(f"Atendimento registrado ({tipo_atendimento} -> {status_inicial})! {parecer_logico}")
    else:
        flash(f"Atendimento registrado com sucesso! Status: {status_inicial}.")
    return redirect(url_for('agenda'))


@app.route('/agenda/checkin/<int:agendamento_id>', methods=['POST'])
def realizar_checkin(agendamento_id):
    if 'usuario_id' not in session or session['perfil'] not in ['recepcao', 'administrador']:
        return redirect(url_for('index'))

    conn = conectar_db()
    cursor = conn.cursor()
    cursor.execute("SELECT tipo_atendimento FROM agendamentos WHERE id = ?", (agendamento_id,))
    reg = cursor.fetchone()



    if reg:
        proximo_status = 'Aguardando Coleta' if reg['tipo_atendimento'] == 'Exame' else 'Aguardando Triagem'
        cursor.execute("""
            UPDATE agendamentos
            SET status = ?
            WHERE id = ? AND status = 'Agendado'
        """, (proximo_status, agendamento_id))

        conn.commit()
        flash(f"Check-in realizado ({reg['tipo_atendimento']})! Status atualizado para: {proximo_status}.")

    if reg:
        # Exame vai para Coleta; qualquer Consulta vai obrigatoriamente para Triagem
        proximo_status = 'Aguardando Coleta' if reg['tipo_atendimento'] == 'Exame' else 'Aguardando Triagem'
        cursor.execute("""
            UPDATE agendamentos
            SET status = ?
            WHERE id = ? AND status = 'Agendado'
        """, (proximo_status, agendamento_id))
        conn.commit()
        flash(f"Check-in realizado ({reg['tipo_atendimento']})! Status atualizado para: {proximo_status}.")

    cursor.close()
    conn.close()
    return redirect(url_for('agenda'))



@app.route('/agenda/cancelar/<int:agendamento_id>', methods=['POST'])
def cancelar_agendamento(agendamento_id):
    if 'usuario_id' not in session or session['perfil'] not in ['recepcao', 'administrador']:
        return redirect(url_for('index'))

    conn = conectar_db()
    cursor = conn.cursor()
    cursor.execute("UPDATE agendamentos SET status = 'Cancelado' WHERE id = ?", (agendamento_id,))
    conn.commit()
    cursor.close()
    conn.close()

    flash('Agendamento cancelado.')
    return redirect(url_for('agenda'))


@app.route('/triagem', methods=['GET'])
def triagem():
    if 'usuario_id' not in session:
        return redirect(url_for('index'))
    if session['perfil'] not in ['enfermagem', 'administrador']:
        flash('Acesso restrito à equipe de Enfermagem ou Administração.')
        return redirect(url_for('painel'))

    conn = conectar_db()
    cursor = conn.cursor()

    # Garante que a tabela de exames exista no banco ativo
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS exames_enfermagem (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agendamento_id INTEGER NOT NULL,
            paciente_id INTEGER NOT NULL,
            tipo_exame TEXT NOT NULL,
            descricao_exame TEXT NOT NULL,
            horario_inicio TEXT,
            horario_termino TEXT,
            status_exame TEXT DEFAULT 'Aguardando',
            observacoes TEXT,
            profissional_responsavel TEXT,
            criado_em DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (agendamento_id) REFERENCES agendamentos(id),
            FOREIGN KEY (paciente_id) REFERENCES pacientes(id)
        )
    """)

    cursor.execute("""
        SELECT a.id AS agendamento_id, a.tipo_atendimento, a.especialidade_exame, a.data_hora, a.observacoes,
               p.id AS paciente_id, p.prontuario, p.nome AS paciente_nome, p.data_nascimento, p.convenio
        FROM agendamentos a
        JOIN pacientes p ON a.paciente_id = p.id
        WHERE a.status = 'Aguardando Triagem'
        ORDER BY
            CASE WHEN a.tipo_atendimento = 'Demanda Espontânea' THEN 0 ELSE 1 END,
            a.data_hora ASC
    """)
    fila_espera = []
    for r in cursor.fetchall():
        item = dict(r)
        item['idade'] = calcular_idade(r['data_nascimento'])
        fila_espera.append(item)

    cursor.execute("""
        SELECT t.*, p.prontuario, p.nome AS paciente_nome, a.especialidade_exame, a.status AS status_atual
        FROM triagens t
        JOIN pacientes p ON t.paciente_id = p.id
        JOIN agendamentos a ON t.agendamento_id = a.id
        ORDER BY t.id DESC
        LIMIT 30
    """)
    triagens_realizadas = cursor.fetchall()

    cursor.execute("""
        SELECT c.id AS consulta_id, c.agendamento_id, c.paciente_id, c.hipotese_diagnostica,
               c.prescricao_enfermagem, c.medico_responsavel, c.criado_em,
               p.prontuario, p.nome AS paciente_nome, p.data_nascimento,
               t.classificacao_risco, t.pressao_arterial
        FROM consultas_medicas c
        JOIN agendamentos a ON c.agendamento_id = a.id
        JOIN pacientes p ON c.paciente_id = p.id
        JOIN triagens t ON c.triagem_id = t.id
        WHERE a.status = 'Em Medicação (Enfermagem)'
        ORDER BY c.id ASC
    """)
    fila_prescricoes = []
    for r in cursor.fetchall():
        item = dict(r)
        item['idade'] = calcular_idade(r['data_nascimento'])
        fila_prescricoes.append(item)

    cursor.execute("""
        SELECT adm.*, p.prontuario, p.nome AS paciente_nome, c.prescricao_enfermagem
        FROM administracoes_enfermagem adm
        JOIN pacientes p ON adm.paciente_id = p.id
        JOIN consultas_medicas c ON adm.consulta_id = c.id
        ORDER BY adm.id DESC
        LIMIT 20
    """)
    historico_medicacoes = cursor.fetchall()

    # Busca exames aguardando coleta, em andamento ou concluídos hoje
    cursor.execute("""
        SELECT a.id AS agendamento_id, a.paciente_id, a.especialidade_exame, a.status, a.data_hora,
               p.nome AS paciente_nome, p.prontuario, p.data_nascimento,
               e.tipo_exame, e.horario_inicio, e.horario_termino, e.status_exame
        FROM agendamentos a
        JOIN pacientes p ON a.paciente_id = p.id
        LEFT JOIN exames_enfermagem e ON a.id = e.agendamento_id
        WHERE a.status IN ('Aguardando Coleta', 'Amostra Coletada', 'Em Andamento', 'Exame Concluído')
         
        ORDER BY a.data_hora ASC
    """)
    exames_fila = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        'triagem.html',
        fila=fila_espera,
        triagens=triagens_realizadas,
        prescricoes=fila_prescricoes,
        historico_medicacoes=historico_medicacoes,
        exames_fila=exames_fila,
        usuario_nome=session['usuario_nome'],
        perfil=session['perfil']
    )


@app.route('/triagem/registrar', methods=['POST'])
def registrar_triagem():
    if 'usuario_id' not in session or session['perfil'] not in ['enfermagem', 'administrador']:
        return redirect(url_for('index'))

    agendamento_id = request.form['agendamento_id']
    paciente_id = request.form['paciente_id']
    pressao_arterial = request.form['pressao_arterial'].strip()
    temperatura = request.form.get('temperatura', '').strip()
    frequencia_cardiaca = request.form.get('frequencia_cardiaca', '').strip()
    saturacao_o2 = request.form.get('saturacao_o2', '').strip()
    peso = request.form.get('peso', '').strip()
    altura = request.form.get('altura', '').strip()
    classificacao_risco = request.form['classificacao_risco']
    queixa_principal = request.form['queixa_principal'].strip()
    descricao_clinica = request.form.get('descricao_clinica', '').strip()
    medicacoes_em_uso = request.form.get('medicacoes_em_uso', '').strip()

    conn = conectar_db()
    cursor = conn.cursor()

    cursor.execute("SELECT tipo_atendimento, especialidade_exame FROM agendamentos WHERE id = ?", (agendamento_id,))
    ag = cursor.fetchone()

    cursor.execute("""
        INSERT INTO triagens (
            agendamento_id, paciente_id, pressao_arterial, temperatura,
            frequencia_cardiaca, saturacao_o2, peso, altura,
            classificacao_risco, queixa_principal, descricao_clinica,
            medicacoes_em_uso, enfermeiro_responsavel
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        agendamento_id, paciente_id, pressao_arterial, temperatura,
        frequencia_cardiaca, saturacao_o2, peso, altura,
        classificacao_risco, queixa_principal, descricao_clinica,
        medicacoes_em_uso, session['usuario_nome']
    ))

    eh_exame = ag and (ag['tipo_atendimento'] == 'Exame' or 'exame' in ag['especialidade_exame'].lower())
    proximo_status = 'Aguardando Coleta' if eh_exame else 'Aguardando Médico'

    cursor.execute("UPDATE agendamentos SET status = ? WHERE id = ?", (proximo_status, agendamento_id))
    conn.commit()
    cursor.close()
    conn.close()

    flash(f"Triagem concluída com sucesso! Paciente encaminhado para: {proximo_status}.")
    return redirect(url_for('triagem'))

@app.route('/enfermagem/checar-medicacao', methods=['POST'])
def checar_medicacao_enfermagem():
    if 'usuario_id' not in session or session['perfil'] not in ['enfermagem', 'administrador']:
        return redirect(url_for('index'))

    consulta_id = request.form['consulta_id']
    agendamento_id = request.form['agendamento_id']
    paciente_id = request.form['paciente_id']
    horario_administracao = request.form['horario_administracao'].strip()
    observacoes_execucao = request.form['observacoes_execucao'].strip()
    destino_pos_medicacao = request.form.get('destino_pos_medicacao', 'Reavaliar')

    pos_pa = request.form.get('pos_pressao_arterial', '').strip() or '-'
    pos_fc = request.form.get('pos_frequencia_cardiaca', '').strip() or '-'
    pos_fr = request.form.get('pos_frequencia_respiratoria', '').strip() or '-'
    pos_temp = request.form.get('pos_temperatura', '').strip() or '-'
    pos_spo2 = request.form.get('pos_saturacao', '').strip() or '-'
    pos_dor = request.form.get('pos_escala_dor', '').strip() or '-'

    resumo_sinais = f"\n[Sinais Pós-Medicação: PA {pos_pa} | FC {pos_fc} bpm | FR {pos_fr} irpm | Temp {pos_temp}°C | SpO2 {pos_spo2}% | Dor {pos_dor}/10]"
    anotacao_completa = f"{observacoes_execucao}{resumo_sinais}"

    conn = conectar_db()
    cursor = conn.cursor()

    cursor.execute("PRAGMA table_info(administracoes_enfermagem)")
    colunas_adm = [col['name'] for col in cursor.fetchall()]
    for col_nova in ['pos_pressao_arterial', 'pos_frequencia_cardiaca', 'pos_frequencia_respiratoria', 'pos_temperatura', 'pos_saturacao', 'pos_escala_dor']:
        if col_nova not in colunas_adm:
            cursor.execute(f"ALTER TABLE administracoes_enfermagem ADD COLUMN {col_nova} TEXT")

    cursor.execute("""
        INSERT INTO administracoes_enfermagem (
            consulta_id, agendamento_id, paciente_id,
            observacoes_execucao, horario_administracao, profissional_responsavel,
            pos_pressao_arterial, pos_frequencia_cardiaca, pos_frequencia_respiratoria,
            pos_temperatura, pos_saturacao, pos_escala_dor
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        consulta_id, agendamento_id, paciente_id,
        anotacao_completa, horario_administracao, session['usuario_nome'],
        pos_pa, pos_fc, pos_fr, pos_temp, pos_spo2, pos_dor
    ))

    cursor.execute("UPDATE agendamentos SET status = ? WHERE id = ?", (destino_pos_medicacao, agendamento_id))
    conn.commit()
    cursor.close()
    conn.close()

    flash(f"Medicação checada e sinais pós-medicação registrados! Paciente sinalizado como: {destino_pos_medicacao}.")
    return redirect(url_for('triagem'))



@app.route('/enfermagem/exame/iniciar', methods=['POST'])
def iniciar_exame_enfermagem():
    if 'usuario_id' not in session or session['perfil'] not in ['enfermagem', 'administrador']:
        return redirect(url_for('index'))

    agendamento_id = request.form['agendamento_id']
    paciente_id = request.form['paciente_id']
    tipo_exame = request.form['tipo_exame']
    descricao_exame = request.form['descricao_exame']
    horario_inicio = request.form['horario_inicio']

    if tipo_exame == 'Laboratorial':
        novo_status = 'Amostra Coletada'
    else:
        novo_status = 'Em Andamento'

    conn = conectar_db()
    cursor = conn.cursor()

    cursor.execute("SELECT id FROM exames_enfermagem WHERE agendamento_id = ?", (agendamento_id,))
    exame_existente = cursor.fetchone()

    if exame_existente:
        cursor.execute("""
            UPDATE exames_enfermagem
            SET tipo_exame = ?, horario_inicio = ?, status_exame = ?, profissional_responsavel = ?
            WHERE agendamento_id = ?
        """, (tipo_exame, horario_inicio, novo_status, session['usuario_nome'], agendamento_id))
    else:
        cursor.execute("""
            INSERT INTO exames_enfermagem (
                agendamento_id, paciente_id, tipo_exame, descricao_exame,
                horario_inicio, status_exame, profissional_responsavel
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            agendamento_id, paciente_id, tipo_exame, descricao_exame,
            horario_inicio, novo_status, session['usuario_nome']
        ))

    cursor.execute("UPDATE agendamentos SET status = ? WHERE id = ?", (novo_status, agendamento_id))
    conn.commit()
    cursor.close()
    conn.close()

    flash(f"Horário registrado ({horario_inicio})! Status atualizado para: {novo_status}.")
    return redirect(url_for('triagem'))

@app.route('/enfermagem/exame/concluir', methods=['POST'])
def concluir_exame_enfermagem():
    if 'usuario_id' not in session or session['perfil'] not in ['enfermagem', 'administrador']:
        return redirect(url_for('index'))

    agendamento_id = request.form['agendamento_id']
    horario_termino = request.form['horario_termino']
    observacoes = request.form.get('observacoes', '').strip()

    conn = conectar_db()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE exames_enfermagem
        SET horario_termino = ?, status_exame = 'Concluído', observacoes = ?, profissional_responsavel = ?
        WHERE agendamento_id = ?
    """, (horario_termino, observacoes, session['usuario_nome'], agendamento_id))

    cursor.execute("UPDATE agendamentos SET status = 'Exame Concluído' WHERE id = ?", (agendamento_id,))
    conn.commit()
    cursor.close()
    conn.close()

    flash(f"Exame concluído às {horario_termino}! Sinalizado em verde no painel médico.")
    return redirect(url_for('triagem'))



@app.route('/medico', methods=['GET'])
def medico():
    if 'usuario_id' not in session:
        return redirect(url_for('index'))
    if session['perfil'] not in ['medicos', 'medico', 'administrador']:
        flash('Acesso restrito ao Corpo Médico ou Administração.')
        return redirect(url_for('painel'))

    conn = conectar_db()
    cursor = conn.cursor()

    # Garante que a tabela de exames exista no banco ativo
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS exames_enfermagem (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agendamento_id INTEGER NOT NULL,
            paciente_id INTEGER NOT NULL,
            tipo_exame TEXT NOT NULL,
            descricao_exame TEXT NOT NULL,
            horario_inicio TEXT,
            horario_termino TEXT,
            status_exame TEXT DEFAULT 'Aguardando',
            observacoes TEXT,
            profissional_responsavel TEXT,
            criado_em DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (agendamento_id) REFERENCES agendamentos(id),
            FOREIGN KEY (paciente_id) REFERENCES pacientes(id)
        )
    """)

    cursor.execute("""
        SELECT a.id AS agendamento_id, a.tipo_atendimento, a.especialidade_exame, a.data_hora, a.status AS status_fila,
               p.id AS paciente_id, p.prontuario, p.nome AS paciente_nome, p.data_nascimento, p.convenio,
               t.id AS triagem_id, t.pressao_arterial, t.temperatura, t.frequencia_cardiaca,
               t.saturacao_o2, t.peso, t.altura, t.classificacao_risco, t.queixa_principal,
               t.descricao_clinica, t.medicacoes_em_uso, t.enfermeiro_responsavel,
               c.hipotese_diagnostica AS diag_anterior, c.evolucao_clinica AS evolucao_anterior,
               c.prescricao_enfermagem AS prescricao_anterior,
               adm.horario_administracao, adm.observacoes_execucao, adm.profissional_responsavel AS enf_medicacao
        FROM agendamentos a
        JOIN pacientes p ON a.paciente_id = p.id
        INNER JOIN triagens t ON t.agendamento_id = a.id
        LEFT JOIN consultas_medicas c ON c.agendamento_id = a.id
        LEFT JOIN administracoes_enfermagem adm ON adm.agendamento_id = a.id
        WHERE LOWER(TRIM(a.status)) IN ('aguardando médico', 'reavaliar')
        ORDER BY
            CASE WHEN LOWER(TRIM(a.status)) = 'reavaliar' THEN 0 ELSE 1 END,
            CASE
                WHEN t.classificacao_risco LIKE 'Vermelho%' THEN 1
                WHEN t.classificacao_risco LIKE 'Laranja%' THEN 2
                WHEN t.classificacao_risco LIKE 'Amarelo%' THEN 3
                WHEN t.classificacao_risco LIKE 'Verde%' THEN 4
                ELSE 5
            END,
            a.data_hora ASC
    """)
    fila_medica = []
    for r in cursor.fetchall():
        item = dict(r)
        item['idade'] = calcular_idade(r['data_nascimento'])
        fila_medica.append(item)

       # Busca exames para exibir os status em Amarelo, Verde e o Laudo no painel médico
    cursor.execute("""
        SELECT a.id AS agendamento_id, a.paciente_id, a.especialidade_exame, a.status, a.data_hora,
               p.nome AS paciente_nome, p.prontuario, p.data_nascimento,
               e.tipo_exame, e.horario_inicio, e.horario_termino, e.status_exame,
               e.status_laboratorio, e.laudo_resultado, e.responsavel_laboratorio
        FROM agendamentos a
        JOIN pacientes p ON a.paciente_id = p.id
        LEFT JOIN exames_enfermagem e ON a.id = e.agendamento_id
        WHERE a.status IN ('Aguardando Coleta', 'Amostra Coletada', 'Em Andamento', 'Exame Concluído', 'Resultado Entregue')
        ORDER BY a.data_hora ASC
    """)
    exames_painel = cursor.fetchall()


    cursor.execute("""
        SELECT c.*, p.prontuario, p.nome AS paciente_nome, a.especialidade_exame, a.status AS status_atual
        FROM consultas_medicas c
        JOIN pacientes p ON c.paciente_id = p.id
        JOIN agendamentos a ON c.agendamento_id = a.id
        ORDER BY c.id DESC
        LIMIT 30
    """)
    historico_consultas = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        'medico.html',
        fila=fila_medica,
        historico=historico_consultas,
        exames_painel=exames_painel,
        usuario_nome=session['usuario_nome'],
        perfil=session['perfil']
    )


@app.route('/laboratorio', methods=['GET'])
def laboratorio():
    if 'usuario_id' not in session:
        return redirect(url_for('index'))
    if session['perfil'] not in ['laboratorio', 'administrador']:
        flash('Acesso restrito à equipe de Laboratório ou Administração.')
        return redirect(url_for('painel'))

    conn = conectar_db()
    cursor = conn.cursor()

    cursor.execute("PRAGMA table_info(exames_enfermagem)")
    colunas_ex = [col['name'] for col in cursor.fetchall()]
    for col_nova in ['status_laboratorio', 'laudo_resultado', 'responsavel_laboratorio']:
        if col_nova not in colunas_ex:
            cursor.execute(f"ALTER TABLE exames_enfermagem ADD COLUMN {col_nova} TEXT")

    cursor.execute("""
        SELECT e.id AS exame_id, e.agendamento_id, e.paciente_id, e.tipo_exame,
               e.descricao_exame, e.horario_inicio, e.horario_termino,
               e.status_laboratorio, e.laudo_resultado, e.responsavel_laboratorio,
               a.status AS status_geral, a.data_hora,
               p.prontuario, p.nome AS paciente_nome, p.data_nascimento
        FROM exames_enfermagem e
        JOIN agendamentos a ON e.agendamento_id = a.id
        JOIN pacientes p ON e.paciente_id = p.id
        WHERE e.tipo_exame = 'Laboratorial' OR a.status IN ('Amostra Coletada', 'Exame Concluído', 'Resultado Entregue')
        ORDER BY e.id DESC
    """)
    exames_lab = []
    for r in cursor.fetchall():
        item = dict(r)
        item['idade'] = calcular_idade(r['data_nascimento'])
        exames_lab.append(item)

    cursor.close()
    conn.close()

    return render_template(
        'laboratorio.html',
        exames=exames_lab,
        usuario_nome=session['usuario_nome'],
        perfil=session['perfil']
    )

@app.route('/laboratorio/atualizar-status', methods=['POST'])
def atualizar_status_laboratorio():
    if 'usuario_id' not in session or session['perfil'] not in ['laboratorio', 'administrador']:
        return redirect(url_for('index'))

    exame_id = request.form['exame_id']
    agendamento_id = request.form['agendamento_id']
    etapa = request.form['etapa']

    conn = conectar_db()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE exames_enfermagem
        SET status_laboratorio = ?, responsavel_laboratorio = ?
        WHERE id = ?
    """, (etapa, session['usuario_nome'], exame_id))

    if etapa == 'Executado':
        cursor.execute("UPDATE agendamentos SET status = 'Exame Concluído' WHERE id = ?", (agendamento_id,))

    conn.commit()
    cursor.close()
    conn.close()

    flash(f"Status laboratorial atualizado para: {etapa}!")
    return redirect(url_for('laboratorio'))

@app.route('/laboratorio/entregar-resultado', methods=['POST'])
def entregar_resultado_laboratorio():
    if 'usuario_id' not in session or session['perfil'] not in ['laboratorio', 'administrador']:
        return redirect(url_for('index'))

    exame_id = request.form['exame_id']
    agendamento_id = request.form['agendamento_id']
    laudo_resultado = request.form['laudo_resultado'].strip()

    conn = conectar_db()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE exames_enfermagem
        SET status_laboratorio = 'Resultado Entregue',
            status_exame = 'Resultado Entregue',
            laudo_resultado = ?,
            responsavel_laboratorio = ?
        WHERE id = ?
    """, (laudo_resultado, session['usuario_nome'], exame_id))

    cursor.execute("UPDATE agendamentos SET status = 'Resultado Entregue' WHERE id = ?", (agendamento_id,))
    conn.commit()
    cursor.close()
    conn.close()

    flash("Resultado registrado e encaminhado exclusivamente para o painel médico!")
    return redirect(url_for('laboratorio'))

@app.route('/medico/registrar', methods=['POST'])
def registrar_consulta_medica():
    if 'usuario_id' not in session or session['perfil'] not in ['medicos', 'medico', 'administrador']:
        return redirect(url_for('index'))

    agendamento_id = request.form['agendamento_id']
    paciente_id = request.form['paciente_id']
    triagem_id = request.form['triagem_id']
    hipotese_diagnostica = request.form['hipotese_diagnostica'].strip()
    evolucao_clinica = request.form['evolucao_clinica'].strip()
    receituario_domiciliar = request.form.get('receituario_domiciliar', '').strip()
    prescricao_enfermagem = request.form.get('prescricao_enfermagem', '').strip()
    atestado_dias_raw = request.form.get('atestado_dias', '').strip()
    atestado_dias = int(atestado_dias_raw) if atestado_dias_raw.isdigit() else 0
    atestado_observacoes = request.form.get('atestado_observacoes', '').strip()
    conduta_final = request.form['conduta_final']

    conn = conectar_db()
    cursor = conn.cursor()

    cursor.execute("SELECT id FROM consultas_medicas WHERE agendamento_id = ?", (agendamento_id,))
    consulta_existente = cursor.fetchone()

    if consulta_existente:
        cursor.execute("""
            UPDATE consultas_medicas
            SET hipotese_diagnostica = ?,
                evolucao_clinica = ?,
                receituario_domiciliar = CASE WHEN ? != '' THEN ? ELSE receituario_domiciliar END,
                prescricao_enfermagem = CASE WHEN ? != '' THEN ? ELSE prescricao_enfermagem END,
                atestado_dias = CASE WHEN ? > 0 THEN ? ELSE atestado_dias END,
                atestado_observacoes = CASE WHEN ? != '' THEN ? ELSE atestado_observacoes END,
                conduta_final = ?,
                medico_responsavel = ?
            WHERE agendamento_id = ?
        """, (
            hipotese_diagnostica, evolucao_clinica,
            receituario_domiciliar, receituario_domiciliar,
            prescricao_enfermagem, prescricao_enfermagem,
            atestado_dias, atestado_dias,
            atestado_observacoes, atestado_observacoes,
            conduta_final, session['usuario_nome'], agendamento_id
        ))
    else:
        cursor.execute("""
            INSERT INTO consultas_medicas (
                agendamento_id, paciente_id, triagem_id, hipotese_diagnostica,
                evolucao_clinica, receituario_domiciliar, prescricao_enfermagem,
                atestado_dias, atestado_observacoes, conduta_final, medico_responsavel
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            agendamento_id, paciente_id, triagem_id, hipotese_diagnostica,
            evolucao_clinica, receituario_domiciliar, prescricao_enfermagem,
            atestado_dias, atestado_observacoes, conduta_final, session['usuario_nome']
        ))

    if conduta_final == 'Encaminhar para Exame Laboratorial':
        novo_status = 'Aguardando Coleta'
    elif conduta_final == 'Medicação / Procedimento na Enfermagem':
        novo_status = 'Em Medicação (Enfermagem)'
    else:
        novo_status = 'Atendimento Concluído'

    cursor.execute("UPDATE agendamentos SET status = ? WHERE id = ?", (novo_status, agendamento_id))
    conn.commit()
    cursor.close()
    conn.close()

    flash(f"Prontuário salvo com sucesso! Status atualizado para: {novo_status}.")
    return redirect(url_for('medico'))

@app.route('/medico/cancelar/<int:agendamento_id>', methods=['POST'])
def cancelar_consulta_medico(agendamento_id):
    if 'usuario_id' not in session or session['perfil'] not in ['medico','medicos', 'administrador']:
        return redirect(url_for('index'))

    motivo = request.form.get('motivo_cancelamento', 'Indisponibilidade médica').strip()
    conn = conectar_db()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE agendamentos
        SET status = 'Cancelado pelo Médico',
            observacoes = COALESCE(observacoes, '') || ' | Cancelado por ' || ? || ': ' || ?
        WHERE id = ?
    """, (session['usuario_nome'], motivo, agendamento_id))
    conn.commit()
    cursor.close()
    conn.close()

    flash("Consulta cancelada pela equipe médica. A recepção poderá reagendar o paciente.")
    return redirect(url_for('medico'))

@app.route('/medico/imprimir/<int:consulta_id>/<string:tipo_doc>', methods=['GET'])
def imprimir_documento_medico(consulta_id, tipo_doc):
    if 'usuario_id' not in session or session['perfil'] not in ['medicos', 'medico', 'enfermagem', 'administrador']:
        return redirect(url_for('index'))

    conn = conectar_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT c.*, p.prontuario, p.nome AS paciente_nome, p.cpf, p.data_nascimento, p.convenio,
               t.pressao_arterial, t.temperatura, t.classificacao_risco, a.especialidade_exame
        FROM consultas_medicas c
        JOIN pacientes p ON c.paciente_id = p.id
        JOIN triagens t ON c.triagem_id = t.id
        JOIN agendamentos a ON c.agendamento_id = a.id
        WHERE c.id = ?
    """, (consulta_id,))
    row = cursor.fetchone()

    if not row:
        cursor.close()
        conn.close()
        flash('Documento médico não encontrado.')
        return redirect(url_for('medico'))

    doc = dict(row)

    # Busca o laudo laboratorial mais recente do paciente para imprimir junto (em 'todos' ou 'laudo')
    cursor.execute("""
        SELECT descricao_exame, laudo_resultado, responsavel_laboratorio
        FROM exames_enfermagem
        WHERE paciente_id = ? AND laudo_resultado IS NOT NULL AND laudo_resultado != ''
        ORDER BY id DESC
        LIMIT 1
    """, (doc['paciente_id'],))
    exame_laudo = cursor.fetchone()

    doc['descricao_exame'] = exame_laudo['descricao_exame'] if exame_laudo else ''
    doc['laudo_resultado'] = exame_laudo['laudo_resultado'] if exame_laudo else ''
    doc['responsavel_laboratorio'] = exame_laudo['responsavel_laboratorio'] if exame_laudo else ''

    cursor.close()
    conn.close()

    return render_template('documento_medico.html', doc=doc, tipo_doc=tipo_doc, idade=calcular_idade(doc['data_nascimento']))

@app.route('/medico/imprimir-laudo/<int:agendamento_id>', methods=['GET'])
def imprimir_laudo_exame(agendamento_id):
    if 'usuario_id' not in session or session['perfil'] not in ['medicos', 'medico', 'administrador']:
        return redirect(url_for('index'))

    conn = conectar_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT e.descricao_exame, e.laudo_resultado, e.responsavel_laboratorio, e.criado_em,
               p.prontuario, p.nome AS paciente_nome, p.cpf, p.data_nascimento, p.convenio,
               a.especialidade_exame
        FROM exames_enfermagem e
        JOIN pacientes p ON e.paciente_id = p.id
        JOIN agendamentos a ON e.agendamento_id = a.id
        WHERE e.agendamento_id = ?
    """, (agendamento_id,))
    row = cursor.fetchone()
    cursor.close()
    conn.close()

    if not row or not row['laudo_resultado']:
        flash('Laudo ainda não disponível para impressão.')
        return redirect(url_for('medico'))

    doc = dict(row)
    doc['medico_responsavel'] = session.get('usuario_nome', 'Médico Assistente')
    doc['receituario_domiciliar'] = None
    doc['atestado_dias'] = 0

    return render_template('documento_medico.html', doc=doc, tipo_doc='laudo', idade=calcular_idade(doc['data_nascimento']))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/relatorios', methods=['GET'])
def relatorios():
    if 'usuario_id' not in session:
        return redirect(url_for('index'))
    if session['perfil'] != 'administrador':
        flash('Acesso restrito ao perfil Administrador.')
        return redirect(url_for('painel'))

    periodo = request.args.get('periodo', 'todos')
    data_ref = request.args.get('data_ref', datetime.now().strftime('%Y-%m-%d'))
    filtro_medico = request.args.get('medico', '').strip()
    filtro_paciente = request.args.get('paciente', '').strip()
    filtro_convenio = request.args.get('convenio', '').strip()

    conn = conectar_db()
    cursor = conn.cursor()

    query = """
        SELECT a.id, a.tipo_atendimento, a.especialidade_exame, a.data_hora, a.status, a.observacoes,
               p.prontuario, p.nome AS paciente_nome, p.cpf, p.convenio,
               t.classificacao_risco, t.enfermeiro_responsavel,
               c.hipotese_diagnostica, c.medico_responsavel, c.conduta_final, c.atestado_dias
        FROM agendamentos a
        JOIN pacientes p ON a.paciente_id = p.id
        LEFT JOIN triagens t ON t.agendamento_id = a.id
        LEFT JOIN consultas_medicas c ON c.agendamento_id = a.id
        WHERE 1=1
    """
    params = []

    if periodo == 'dia' and data_ref:
        query += " AND DATE(a.data_hora) = DATE(?)"
        params.append(data_ref)
    elif periodo == 'semana' and data_ref:
        query += " AND DATE(a.data_hora) BETWEEN DATE(?, '-6 days') AND DATE(?)"
        params.extend([data_ref, data_ref])
    elif periodo == 'mes' and data_ref:
        query += " AND strftime('%Y-%m', a.data_hora) = strftime('%Y-%m', ?)"
        params.append(data_ref)

    if filtro_medico:
        query += " AND c.medico_responsavel = ?"
        params.append(filtro_medico)

    if filtro_paciente:
        query += " AND (p.nome LIKE ? OR p.prontuario LIKE ? OR p.cpf LIKE ?)"
        termo = f"%{filtro_paciente}%"
        params.extend([termo, termo, termo])

    if filtro_convenio:
        query += " AND p.convenio = ?"
        params.append(filtro_convenio)

    query += " ORDER BY a.data_hora DESC"
    cursor.execute(query, params)
    registros = cursor.fetchall()

    cursor.execute("""
    SELECT DISTINCT u.nome
    FROM usuarios u
    JOIN perfis pf ON u.perfil_id = pf.id
    WHERE pf.nome IN ('medicos', 'medico')
    ORDER BY u.nome
""")
    lista_medicos = [r['nome'] for r in cursor.fetchall()]

    cursor.execute("SELECT DISTINCT convenio FROM pacientes WHERE convenio IS NOT NULL AND convenio != '' ORDER BY convenio")
    lista_convenios = [r['convenio'] for r in cursor.fetchall()]

    total = len(registros)
    concluidos = sum(1 for r in registros if r['status'] == 'Atendimento Concluído')
    cancelados = sum(1 for r in registros if 'Cancelado' in (r['status'] or ''))
    em_andamento = total - concluidos - cancelados

    cursor.close()
    conn.close()

    return render_template(
        'relatorios.html',
        registros=registros,
        lista_medicos=lista_medicos,
        lista_convenios=lista_convenios,
        periodo=periodo,
        data_ref=data_ref,
        filtro_medico=filtro_medico,
        filtro_paciente=filtro_paciente,
        filtro_convenio=filtro_convenio,
        resumo={'total': total, 'concluidos': concluidos, 'em_andamento': em_andamento, 'cancelados': cancelados},
        usuario_nome=session['usuario_nome'],
        perfil=session['perfil']
    )

@app.route('/admin/acessos', methods=['GET'])
def gestao_acessos():
    if 'usuario_id' not in session or session['perfil'] != 'administrador':
        flash('Acesso exclusivo da Administração.')
        return redirect(url_for('painel'))

    conn = conectar_db()
    cursor = conn.cursor()

    # Garante a coluna para exibir a senha atual ao administrador
    cursor.execute("PRAGMA table_info(usuarios)")
    colunas_u = [col['name'] for col in cursor.fetchall()]
    if 'senha_visivel' not in colunas_u:
        cursor.execute("ALTER TABLE usuarios ADD COLUMN senha_visivel TEXT")

    # Preenche automaticamente as senhas padrão nos registros que ainda estão sem senha_visivel
    senhas_padrao = {
        'admin': 'Admin@2026',
        'recepcao1': 'Rec@101', 'recepcao2': 'Rec@102', 'recepcao3': 'Rec@103', 'recepcao4': 'Rec@104', 'recepcao5': 'Rec@105',
        'enfermagem1': 'Enf@201', 'enfermagem2': 'Enf@202', 'enfermagem3': 'Enf@203', 'enfermagem4': 'Enf@204', 'enfermagem5': 'Enf@205', 'enfermagem6': 'Enf@206',
        'medico1': 'Med@301', 'medico2': 'Med@302', 'medico3': 'Med@303', 'medico4': 'Med@304',
        'medico5': 'Med@305', 'medico6': 'Med@306', 'medico7': 'Med@307', 'medico8': 'Med@308',
        'lab1': 'Lab@401', 'lab2': 'Lab@402', 'lab3': 'Lab@403', 'lab4': 'Lab@404', 'lab5': 'Lab@405'
    }
    for login_usuario, senha_inicial in senhas_padrao.items():
        cursor.execute(
            "UPDATE usuarios SET senha_visivel = ? WHERE login = ? AND (senha_visivel IS NULL OR senha_visivel = '')",
            (senha_inicial, login_usuario)
        )
    conn.commit()

    # Busca os perfis e conta quantos usuários ativos existem em cada setor
    cursor.execute("""
        SELECT p.id, p.nome, p.limite_usuarios,
               COUNT(CASE WHEN u.ativo = 1 THEN 1 END) AS usados
        FROM perfis p
        LEFT JOIN usuarios u ON p.id = u.perfil_id
        GROUP BY p.id, p.nome, p.limite_usuarios
        ORDER BY p.id ASC
    """)
    resumo_vagas = cursor.fetchall()

    # Busca todos os usuários cadastrados com a senha atual
    cursor.execute("""
        SELECT u.id, u.nome, u.login, u.ativo, u.senha_visivel, p.nome AS perfil_nome
        FROM usuarios u
        JOIN perfis p ON u.perfil_id = p.id
        ORDER BY p.id ASC, u.nome ASC
    """)
    usuarios = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        'acessos.html',
        resumo_vagas=resumo_vagas,
        usuarios=usuarios,
        usuario_nome=session['usuario_nome'],
        perfil=session['perfil']
    )
    
@app.route('/admin/acessos/criar', methods=['POST'])
def criar_usuario_acesso():
    if 'usuario_id' not in session or session['perfil'] != 'administrador':
        return redirect(url_for('index'))

    nome = request.form['nome'].strip()
    login = request.form['login'].strip().lower()
    senha = request.form['senha'].strip()
    perfil_id = int(request.form['perfil_id'])

    conn = conectar_db()
    cursor = conn.cursor()

    cursor.execute("SELECT nome, limite_usuarios FROM perfis WHERE id = ?", (perfil_id,))
    perfil_info = cursor.fetchone()

    cursor.execute("SELECT COUNT(*) AS total FROM usuarios WHERE perfil_id = ? AND ativo = 1", (perfil_id,))
    ativos_no_setor = cursor.fetchone()['total']

    if perfil_info and ativos_no_setor >= perfil_info['limite_usuarios']:
        cursor.close()
        conn.close()
        flash(f"Limite atingido! O setor '{perfil_info['nome'].upper()}' já ocupa todas as {perfil_info['limite_usuarios']} vagas disponíveis.")
        return redirect(url_for('gestao_acessos'))

    cursor.execute("SELECT id FROM usuarios WHERE login = ?", (login,))
    if cursor.fetchone():
        cursor.close()
        conn.close()
        flash(f"O login '{login}' já está em uso por outro colaborador.")
        return redirect(url_for('gestao_acessos'))

    senha_hash = generate_password_hash(senha)
    cursor.execute("""
        INSERT INTO usuarios (nome, login, senha_hash, senha_visivel, perfil_id, ativo)
        VALUES (?, ?, ?, ?, ?, 1)
    """, (nome, login, senha_hash, senha, perfil_id))

    conn.commit()
    cursor.close()
    conn.close()

    flash(f"Usuário '{nome}' ({login}) cadastrado com sucesso!")
    return redirect(url_for('gestao_acessos'))

@app.route('/admin/acessos/alternar-status/<int:usuario_id>', methods=['POST'])
def alternar_status_usuario(usuario_id):
    if 'usuario_id' not in session or session['perfil'] != 'administrador':
        return redirect(url_for('index'))

    if usuario_id == session['usuario_id']:
        flash('Você não pode desativar o seu próprio acesso de administrador.')
        return redirect(url_for('gestao_acessos'))

    conn = conectar_db()
    cursor = conn.cursor()
    cursor.execute("SELECT ativo, perfil_id FROM usuarios WHERE id = ?", (usuario_id,))
    user = cursor.fetchone()

    if user:
        novo_status = 0 if user['ativo'] == 1 else 1
        if novo_status == 1:
            cursor.execute("SELECT limite_usuarios FROM perfis WHERE id = ?", (user['perfil_id'],))
            limite = cursor.fetchone()['limite_usuarios']
            cursor.execute("SELECT COUNT(*) AS total FROM usuarios WHERE perfil_id = ? AND ativo = 1", (user['perfil_id'],))
            if cursor.fetchone()['total'] >= limite:
                cursor.close()
                conn.close()
                flash('Não é possível reativar: todas as vagas deste setor já estão ocupadas.')
                return redirect(url_for('gestao_acessos'))

        cursor.execute("UPDATE usuarios SET ativo = ? WHERE id = ?", (novo_status, usuario_id))
        conn.commit()
        flash('Status de acesso atualizado com sucesso!')

    cursor.close()
    conn.close()
    return redirect(url_for('gestao_acessos'))

@app.route('/admin/acessos/redefinir-senha', methods=['POST'])
def redefinir_senha_usuario():
    if 'usuario_id' not in session or session['perfil'] != 'administrador':
        return redirect(url_for('index'))

    usuario_id = request.form['usuario_id']
    nova_senha = request.form['nova_senha'].strip()

    if len(nova_senha) < 4:
        flash('A nova senha deve ter pelo menos 4 caracteres.')
        return redirect(url_for('gestao_acessos'))

    conn = conectar_db()
    cursor = conn.cursor()
    senha_hash = generate_password_hash(nova_senha)

    cursor.execute(
        "UPDATE usuarios SET senha_hash = ?, senha_visivel = ? WHERE id = ?",
        (senha_hash, nova_senha, usuario_id)
    )
    conn.commit()
    cursor.close()
    conn.close()

    flash('Senha atualizada e fixada com sucesso!')
    return redirect(url_for('gestao_acessos'))


if __name__ == '__main__':
    app.run(debug=True)
    