# clinica-vida-mais
Projeto criado para a disciplina de Projeto integrado do curso de ADS-Anhanguera
# 🏥 Clínica Vida+ — Sistema Ambulatorial Integrado

Sistema web desenvolvido em **Python (Flask)** e **SQLite** para gerenciamento completo do fluxo de atendimento clínico, integrando Recepção, Enfermagem, Corpo Médico, Laboratório e Administração.

---

## 🚀 Como Executar o Projeto

1. **Clone o repositório:**
   ```bash
   git clone https://github.com
   cd clinica-vida-plus
   ```

2. **Instale as dependências:**
   ```bash
   pip install flask werkzeug
   ```

3. **Inicie o servidor:**
   ```bash
   python app.py
   ```

4. **Acesse no navegador:**
   Abra `http://127.0.0.1:5000`

---

## 🔐 Credenciais de Acesso para Testes (25 Vagas)

Utilize qualquer um dos logins abaixo para testar os diferentes perfis e permissões do sistema:

| Setor / Perfil | Usuários Disponíveis | Senhas Correspondentes |
| :--- | :--- | :--- |
| **Administração (Geral)** | `admin` | `Admin@2026` |
| **Recepção (5 vagas)** | `recepcao1` a `recepcao5` | `Rec@101`, `Rec@102`, `Rec@103`, `Rec@104`, `Rec@105` |
| **Enfermagem / Triagem (6 vagas)** | `enfermagem1` a `enfermagem6` | `Enf@201`, `Enf@202`, `Enf@203`, `Enf@204`, `Enf@205`, `Enf@206` |
| **Corpo Médico (8 vagas)** | `medico1` a `medico8` | `Med@301`, `Med@302`, `Med@303`, `Med@304`, `Med@305`, `Med@306`, `Med@307`, `Med@308` |
| **Laboratório (5 vagas)** | `lab1` a `lab5` | `Lab@401`, `Lab@402`, `Lab@403`, `Lab@404`, `Lab@405` |

---

## 📋 Módulos Implementados
* **Recepção:** Cadastro de pacientes com prontuário LGPD, agendamento, validação de regras lógicas e check-in.
* **Enfermagem:** Triagem com Protocolo Manchester, administração de medicações prescritas, sinais vitais pós-medicação e controle de coleta/execução de exames.
* **Corpo Médico:** Fila ordenada por gravidade, prontuário clínico, emissão de receituário/atestado, alerta de reavaliação e leitura/impressão de laudos laboratoriais.
* **Laboratório:** Recebimento de amostras, processamento e envio de laudos técnicos exclusivos para o médico.
* **Administração:** Relatórios gerenciais e gestão de acessos das 25 vagas por setor.
