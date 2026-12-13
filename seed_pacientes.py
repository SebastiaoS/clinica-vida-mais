import random
import re
import sqlite3
from datetime import date, timedelta

DB_NAME = 'clinica.db'

NOMES = [
    "Ana", "Maria", "José", "João", "Antônio", "Francisco", "Carlos", "Paulo",
    "Pedro", "Lucas", "Luiz", "Marcos", "Gabriel", "Rafael", "Daniel", "Marcelo",
    "Bruno", "Eduardo", "Felipe", "Rodrigo", "Fernanda", "Juliana", "Camila",
    "Amanda", "Bruna", "Letícia", "Beatriz", "Larissa", "Mariana", "Patrícia",
    "Aline", "Sandra", "Márcia", "Adriana", "Luciana", "Vanessa", "Renata",
    "Simone", "Cláudia", "Sônia", "Helena", "Valentina", "Laura", "Manuela",
    "Geraldo", "Sebastião", "Raimundo", "Jorge", "Roberto", "Ricardo", "Sérgio"
]

SOBRENOMES = [
    "Silva", "Santos", "Oliveira", "Souza", "Rodrigues", "Ferreira", "Alves",
    "Pereira", "Lima", "Gomes", "Costa", "Ribeiro", "Martins", "Carvalho",
    "Almeida", "Lopes", "Soares", "Fernandes", "Vieira", "Barbosa", "Rocha",
    "Dias", "Nascimento", "Andrade", "Moreira", "Nunes", "Marques", "Machado"
]

ENDERECOS_BETIM = [
    ("Av. Amazonas", "Centro", "Betim - MG"),
    ("Rua do Rosário", "Angola", "Betim - MG"),
    ("Av. Edmeia Mattos Lazzarotti", "Ingá", "Betim - MG"),
    ("Rua Amin Fares Debian", "Centro", "Betim - MG"),
    ("Av. Juiz Marco Túlio Isaac", "Laranjeiras", "Betim - MG"),
    ("Rua Rio de Janeiro", "Espírito Santo", "Betim - MG"),
    ("Av. Bandeirantes", "Alterosas", "Betim - MG"),
    ("Rua São Paulo", "Brasileia", "Betim - MG"),
    ("Av. Tapajós", "São Caetano", "Betim - MG"),
    ("Rua Santa Cruz", "Guarujá", "Betim - MG"),
    ("Av. Belo Horizonte", "Teresópolis", "Betim - MG"),
    ("Rua das Acácias", "Jardim Cidade", "Betim - MG"),
    ("Av. Presidente Juscelino Kubitschek", "Industrial São Luiz", "Betim - MG"),
    ("Rua das Flores", "Citrolândia", "Betim - MG"),
    ("Av. Governador Valadares", "Centro", "Betim - MG")
]

ENDERECOS_CONTAGEM = [
    ("Av. João César de Oliveira", "Eldorado", "Contagem - MG"),
    ("Av. José Faria da Rocha", "Eldorado", "Contagem - MG"),
    ("Rua Tiradentes", "Industrial", "Contagem - MG"),
    ("Av. Babita Camargos", "Cidade Industrial", "Contagem - MG"),
    ("Av. General David Sarnoff", "Cidade Industrial", "Contagem - MG"),
    ("Rua Refinaria Duque de Caxias", "Petrolândia", "Contagem - MG"),
    ("Av. Olímpio Garcia", "Eldorado", "Contagem - MG"),
    ("Rua Bernardo Monteiro", "Centro", "Contagem - MG"),
    ("Av. Severino Ballesteros", "Ressaca", "Contagem - MG"),
    ("Rua Rio Comprido", "Riacho das Pedras", "Contagem - MG"),
    ("Av. das Américas", "Kennedy", "Contagem - MG"),
    ("Rua Bélgica", "Glória", "Contagem - MG"),
    ("Av. Nacional", "Nacional", "Contagem - MG"),
    ("Rua Osório de Morais", "Inconfidentes", "Contagem - MG"),
    ("Av. Água Branca", "Água Branca", "Contagem - MG")
]

CONVENIOS = ["Particular", "SUS", "Unimed", "Bradesco Saúde", "SulAmérica", "Amil"]

def gerar_cpf_valido():
    nove_digitos = [random.randint(0, 9) for _ in range(9)]
    if len(set(nove_digitos)) == 1:
        nove_digitos[0] = (nove_digitos[0] + 1) % 10

    soma1 = sum(d * peso for d, peso in zip(nove_digitos, range(10, 1, -1)))
    resto1 = (soma1 * 10) % 11
    dig1 = 0 if resto1 == 10 else resto1

    dez_digitos = nove_digitos + [dig1]
    soma2 = sum(d * peso for d, peso in zip(dez_digitos, range(11, 1, -1)))
    resto2 = (soma2 * 10) % 11
    dig2 = 0 if resto2 == 10 else resto2

    todos = dez_digitos + [dig2]
    s = "".join(map(str, todos))
    return f"{s[:3]}.{s[3:6]}.{s[6:9]}-{s[9:]}"

def gerar_data_nascimento(idade_min=16, idade_max=99):
    hoje = date.today()
    dias_min = idade_min * 365 + (idade_min // 4)
    dias_max = idade_max * 365 + (idade_max // 4)
    dias_aleatorios = random.randint(dias_min, dias_max)
    nasc = hoje - timedelta(days=dias_aleatorios)
    return nasc.strftime("%Y-%m-%d")

def gerar_prontuario_lgpd(data_nascimento, cpf):
    partes = data_nascimento.split('-')
    ano = partes[0]
    dia = partes[2]
    seis_cpf = re.sub(r'\D', '', cpf)[:6]
    return f"{ano}{dia}{seis_cpf}"

def popular_pacientes(quantidade=150):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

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

    cursor.execute("PRAGMA table_info(pacientes)")
    colunas = [col[1] for col in cursor.fetchall()]
    if 'endereco' not in colunas:
        cursor.execute("ALTER TABLE pacientes ADD COLUMN endereco TEXT")

    inseridos = 0
    tentativas = 0
    todos_enderecos = ENDERECOS_BETIM + ENDERECOS_CONTAGEM

    while inseridos < quantidade and tentativas < quantidade * 5:
        tentativas += 1
        nome_completo = f"{random.choice(NOMES)} {random.choice(SOBRENOMES)} {random.choice(SOBRENOMES)}"
        cpf = gerar_cpf_valido()
        data_nasc = gerar_data_nascimento(16, 99)
        prontuario = gerar_prontuario_lgpd(data_nasc, cpf)
        telefone = f"(31) 9{random.randint(8000, 9999)}-{random.randint(1000, 9999)}"

        rua, bairro, cidade = random.choice(todos_enderecos)
        numero = random.randint(15, 2450)
        endereco_completo = f"{rua}, {numero} - {bairro}, {cidade}"
        convenio = random.choice(CONVENIOS)

        try:
            cursor.execute("""
                INSERT INTO pacientes (prontuario, nome, cpf, data_nascimento, telefone, endereco, convenio)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (prontuario, nome_completo, cpf, data_nasc, telefone, endereco_completo, convenio))
            inseridos += 1
        except sqlite3.IntegrityError:
            continue

    conn.commit()
    cursor.close()
    conn.close()
    print(f"Sucesso! {inseridos} pacientes cadastrados com endereços de Betim e Contagem.")

if __name__ == '__main__':
    popular_pacientes(150)