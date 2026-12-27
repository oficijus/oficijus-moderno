#!/usr/bin/env python3
"""
Migração do banco antigo Access (maio 2021.mdb) para SQLite normalizado.
Pode ser executado com segurança várias vezes (recria o banco a partir dos JSONs locais).
Não exibe dados pessoais ou processuais no terminal — apenas estatísticas agregadas.
"""
import json
import os
import re
import sqlite3
from collections import Counter
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "oficijus.db")
RAW_CERT = os.path.join(DATA_DIR, "raw_certidoes.json")
RAW_RUA = os.path.join(DATA_DIR, "raw_rua.json")

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS configuracoes_oficial (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    nome_oficial TEXT NOT NULL DEFAULT '',
    comarca TEXT NOT NULL DEFAULT 'Itanhaém',
    rg TEXT NOT NULL DEFAULT '',
    matricula TEXT NOT NULL DEFAULT '',
    n_conta TEXT NOT NULL DEFAULT '',
    preco_ato REAL NOT NULL DEFAULT 0.0,
    preco_gasolina REAL NOT NULL DEFAULT 0.0,
    atualizado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS mandados (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    legacy_num INTEGER,
    mandado_num TEXT,
    processo TEXT,
    processo_saj TEXT,
    processo_meio TEXT,
    autor TEXT,
    reu TEXT,
    cpf TEXT,
    telefone_reu TEXT,
    acao TEXT,
    tipo_acao TEXT,
    competencia TEXT,
    vara TEXT,
    zona TEXT,
    juiz TEXT,
    carga_data TEXT,
    vencimento_data TEXT,
    audiencia_data TEXT,
    mes_ref TEXT,
    finalidade TEXT,
    classificacao TEXT,
    forma_pagamento TEXT,
    justica_gratuita INTEGER NOT NULL DEFAULT 0,
    fazenda INTEGER NOT NULL DEFAULT 0,
    endereco TEXT,
    bairro TEXT,
    km REAL,
    local_atribuido TEXT,
    escritorio_adv TEXT,
    advogado TEXT,
    fone_adv TEXT,
    email_adv TEXT,
    bem TEXT,
    depositario TEXT,
    data_penhora TEXT,
    situacao TEXT NOT NULL DEFAULT 'Aguardando Cumprimento',
    devolvido INTEGER NOT NULL DEFAULT 0,
    devolvido_hoje INTEGER NOT NULL DEFAULT 0,
    arquivado_mapa INTEGER NOT NULL DEFAULT 0,
    criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    atualizado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS certidoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mandado_id INTEGER NOT NULL UNIQUE,
    diligencia_valor REAL NOT NULL DEFAULT 0.0,
    devolucao_data TEXT,
    procedimento TEXT,
    justificativa TEXT,
    resultado TEXT NOT NULL DEFAULT 'pendente' CHECK (resultado IN ('pendente', 'positiva', 'negativa')),
    ninguem_residencia INTEGER NOT NULL DEFAULT 0,
    num_atos INTEGER NOT NULL DEFAULT 1,
    litros_gasolina REAL NOT NULL DEFAULT 0.0,
    preco_ato REAL NOT NULL DEFAULT 0.0,
    preco_gasolina REAL NOT NULL DEFAULT 0.0,
    atualizado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (mandado_id) REFERENCES mandados(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS guias_pagamentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mandado_id INTEGER NOT NULL UNIQUE,
    num_guia TEXT,
    valor_guia REAL NOT NULL DEFAULT 0.0,
    valor_banespa REAL NOT NULL DEFAULT 0.0,
    valor_caixa REAL NOT NULL DEFAULT 0.0,
    valor_pago_extra REAL NOT NULL DEFAULT 0.0,
    banespa INTEGER NOT NULL DEFAULT 0,
    caixa INTEGER NOT NULL DEFAULT 0,
    guia_paga INTEGER NOT NULL DEFAULT 0,
    guia_paga_banespa INTEGER NOT NULL DEFAULT 0,
    guia_paga_caixa INTEGER NOT NULL DEFAULT 0,
    pagto_parcial INTEGER NOT NULL DEFAULT 0,
    pagto_correto INTEGER NOT NULL DEFAULT 0,
    margeado INTEGER NOT NULL DEFAULT 0,
    margeado_pago INTEGER NOT NULL DEFAULT 0,
    diligencia_completa INTEGER NOT NULL DEFAULT 0,
    valor_a_receber REAL NOT NULL DEFAULT 0.0,
    falta REAL NOT NULL DEFAULT 0.0,
    resta REAL NOT NULL DEFAULT 0.0,
    atualizado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (mandado_id) REFERENCES mandados(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS rotas_ruas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rua TEXT NOT NULL,
    parte TEXT,
    certidao TEXT,
    criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS modelos_documentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL UNIQUE,
    titulo TEXT NOT NULL,
    categoria TEXT NOT NULL,
    corpo TEXT NOT NULL,
    padrao INTEGER NOT NULL DEFAULT 0,
    atualizado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS importacoes_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    data_hora TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    origem TEXT,
    total_linhas INTEGER NOT NULL DEFAULT 0,
    inseridos INTEGER NOT NULL DEFAULT 0,
    duplicados INTEGER NOT NULL DEFAULT 0,
    observacoes TEXT
);

CREATE INDEX IF NOT EXISTS idx_mandados_processo ON mandados(processo);
CREATE INDEX IF NOT EXISTS idx_mandados_situacao ON mandados(situacao);
CREATE INDEX IF NOT EXISTS idx_mandados_devolvido ON mandados(devolvido);
CREATE INDEX IF NOT EXISTS idx_mandados_devolvido_hoje ON mandados(devolvido_hoje);
CREATE INDEX IF NOT EXISTS idx_mandados_vencimento ON mandados(vencimento_data);
CREATE INDEX IF NOT EXISTS idx_mandados_audiencia ON mandados(audiencia_data);
CREATE INDEX IF NOT EXISTS idx_mandados_jg ON mandados(justica_gratuita, fazenda, arquivado_mapa);
CREATE INDEX IF NOT EXISTS idx_certidoes_resultado ON certidoes(resultado);
"""

MODELOS_PADRAO = [
    (
        "CERT_POSITIVA",
        "Certidão Positiva (Geral)",
        "Certidão",
        """CERTIDÃO

Certifico eu, {{NOME_OFICIAL}}, Oficial de Justiça da Comarca de {{COMARCA}} (Matrícula {{MATRICULA}}), que em cumprimento ao r. mandado extraído dos autos do Processo nº {{PROCESSO}} ({{ACAO}}), em que figuram como Autor: {{AUTOR}} e Réu: {{REU}}, dirigi-me ao endereço indicado ({{ENDERECO}}), e ali sendo:

{{PROCEDIMENTO}}

O referido é verdade e dou fé.

{{COMARCA}}, {{DATA_HOJE}}.

_______________________________________
{{NOME_OFICIAL}}
Oficial de Justiça - Matrícula {{MATRICULA}}
Nº de atos: {{NUM_ATOS}} | Guia: {{NUM_GUIA}}""",
        1,
    ),
    (
        "CERT_NEGATIVA",
        "Certidão Negativa (Geral)",
        "Certidão",
        """CERTIDÃO NEGATIVA

Certifico eu, {{NOME_OFICIAL}}, Oficial de Justiça da Comarca de {{COMARCA}} (Matrícula {{MATRICULA}}), que em cumprimento ao r. mandado extraído dos autos do Processo nº {{PROCESSO}} ({{ACAO}}), em que figuram como Autor: {{AUTOR}} e Réu: {{REU}}, dirigi-me ao endereço indicado ({{ENDERECO}}), deixando de proceder ao cumprimento do ato em razão do seguinte fato:

{{PROCEDIMENTO}}

Diante do exposto, devolvo o presente mandado a Cartório para os devidos fins. O referido é verdade e dou fé.

{{COMARCA}}, {{DATA_HOJE}}.

_______________________________________
{{NOME_OFICIAL}}
Oficial de Justiça - Matrícula {{MATRICULA}}
Nº de atos: {{NUM_ATOS}}""",
        1,
    ),
    (
        "CERT_PRESIDIO",
        "Certidão - Unidade Prisional / CDP",
        "Certidão",
        """CERTIDÃO

Certifico eu, {{NOME_OFICIAL}}, Oficial de Justiça da Comarca de {{COMARCA}} (Matrícula {{MATRICULA}}), que em cumprimento ao r. mandado extraído dos autos do Processo nº {{PROCESSO}} ({{TIPO_ACAO}}), Autor: {{AUTOR}} / Réu: {{REU}}, compareci à unidade prisional ({{ENDERECO}}), onde, devidamente identificado(a) pela Administração local, procedi à citação/intimação do(a) destinatário(a), que ficou ciente de todo o conteúdo do mandado, recebeu a contrafé e exarou sua assinatura (ou recusou-se a assinar).

{{PROCEDIMENTO}}

O referido é verdade e dou fé.

{{COMARCA}}, {{DATA_HOJE}}.

_______________________________________
{{NOME_OFICIAL}}
Oficial de Justiça - Matrícula {{MATRICULA}}
Nº de atos: {{NUM_ATOS}}""",
        1,
    ),
    (
        "CERT_HORA_CERTA",
        "Certidão - Citação por Hora Certa",
        "Certidão",
        """CERTIDÃO DE CITAÇÃO POR HORA CERTA

Certifico eu, {{NOME_OFICIAL}}, Oficial de Justiça da Comarca de {{COMARCA}} (Matrícula {{MATRICULA}}), que nos autos do Processo nº {{PROCESSO}}, Autor: {{AUTOR}} / Réu: {{REU}}, compareci por duas vezes ao endereço {{ENDERECO}} em dias e horários distintos sem encontrar o(a) citando(a), havendo suspeita de ocultação. Intimei pessoa da família/vizinho(a) de que retornaria no dia seguinte em hora certa e, retornando no horário designado, dei por feita a citação na forma da lei.

{{PROCEDIMENTO}}

O referido é verdade e dou fé.

{{COMARCA}}, {{DATA_HOJE}}.

_______________________________________
{{NOME_OFICIAL}}
Oficial de Justiça - Matrícula {{MATRICULA}}""",
        0,
    ),
    (
        "PEDIDO_PRAZO",
        "Pedido de Dilação de Prazo",
        "Ofício",
        """EXMO(A). SR(A). DR(A). JUIZ(A) DE DIREITO DA {{VARA}} DA COMARCA DE {{COMARCA}}

Processo nº: {{PROCESSO}}
Autor: {{AUTOR}}
Réu: {{REU}}
Vencimento atual: {{VENCIMENTO}}

Eu, {{NOME_OFICIAL}}, Oficial de Justiça da Comarca de {{COMARCA}} (Matrícula {{MATRICULA}}), venho respeitosamente requerer dilação de prazo para o fiel cumprimento do mandado acima identificado, em razão de:

{{JUSTIFICATIVA}}

Termos em que pede deferimento.

{{COMARCA}}, {{DATA_HOJE}}.

_______________________________________
{{NOME_OFICIAL}}
Oficial de Justiça - Matrícula {{MATRICULA}}""",
        0,
    ),
    (
        "AUTO_PENHORA",
        "Auto de Penhora e Avaliação",
        "Auto",
        """AUTO DE PENHORA, AVALIAÇÃO E DEPÓSITO

Aos {{DATA_HOJE}}, nesta Comarca de {{COMARCA}}, em cumprimento ao r. mandado extraído dos autos do Processo nº {{PROCESSO}} ({{ACAO}}), Autor: {{AUTOR}} / Réu: {{REU}}, eu, {{NOME_OFICIAL}}, Oficial de Justiça, dirigi-me ao endereço {{ENDERECO}} e procedi à PENHORA E AVALIAÇÃO do(s) seguinte(s) bem(ns):

{{BEM}}

Foi nomeado(a) fiel depositário(a): {{DEPOSITARIO}}.

Nada mais havendo, lavro o presente auto que segue assinado.

{{COMARCA}}, {{DATA_HOJE}}.

_______________________________________
{{NOME_OFICIAL}} - Oficial de Justiça
Depositário(a): {{DEPOSITARIO}}""",
        0,
    ),
    (
        "AUTO_BUSCA_APREENSAO",
        "Auto de Busca e Apreensão",
        "Auto",
        """AUTO DE BUSCA E APREENSÃO

Aos {{DATA_HOJE}}, nesta Comarca de {{COMARCA}}, em cumprimento ao r. mandado extraído dos autos do Processo nº {{PROCESSO}}, Autor: {{AUTOR}} / Réu: {{REU}}, eu, {{NOME_OFICIAL}}, Oficial de Justiça, dirigi-me ao endereço {{ENDERECO}} e procedi à busca e apreensão do bem abaixo descrito:

{{BEM}}

O bem foi entregue ao(à) depositário(a) indicado(a): {{DEPOSITARIO}}.

{{PROCEDIMENTO}}

{{COMARCA}}, {{DATA_HOJE}}.

_______________________________________
{{NOME_OFICIAL}} - Oficial de Justiça
Depositário(a): {{DEPOSITARIO}}""",
        0,
    ),
    (
        "AUTO_CONSTATACAO",
        "Auto de Constatação",
        "Auto",
        """AUTO DE CONSTATAÇÃO

Aos {{DATA_HOJE}}, nesta Comarca de {{COMARCA}}, em cumprimento ao r. mandado extraído dos autos do Processo nº {{PROCESSO}}, Autor: {{AUTOR}} / Réu: {{REU}}, eu, {{NOME_OFICIAL}}, Oficial de Justiça, compareci ao endereço {{ENDERECO}} e constatei o seguinte:

{{PROCEDIMENTO}}

O referido é verdade e dou fé.

{{COMARCA}}, {{DATA_HOJE}}.

_______________________________________
{{NOME_OFICIAL}} - Oficial de Justiça""",
        0,
    ),
]


def clean_str(val):
    if val is None:
        return ""
    s = str(val).strip()
    return s


def to_bool(val):
    if isinstance(val, bool):
        return 1 if val else 0
    if isinstance(val, (int, float)):
        return 1 if val != 0 else 0
    if isinstance(val, str):
        return 1 if val.strip().lower() in ("true", "yes", "sim", "1", "-1") else 0
    return 0


def to_float(val, default=0.0):
    if val is None or val == "":
        return default
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    s = s.replace("R$", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    s = re.sub(r"[^0-9.\-]", "", s)
    if not s or s in ("-", ".", "-."):
        return default
    try:
        return float(s)
    except ValueError:
        return default


def to_int(val, default=0):
    return int(round(to_float(val, default)))


def clean_date(val):
    if val is None or val == "":
        return None
    s = str(val).strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}", s):
        return s[:10]
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", s)
    if m:
        d, mo, y = m.groups()
        return f"{y}-{int(mo):02d}-{int(d):02d}"
    return None


def most_common_non_empty(rows, key, default=""):
    vals = [clean_str(r.get(key)) for r in rows if clean_str(r.get(key))]
    if not vals:
        return default
    return Counter(vals).most_common(1)[0][0]


def most_common_positive_float(rows, key, default=0.0):
    vals = [round(to_float(r.get(key)), 4) for r in rows if to_float(r.get(key)) > 0]
    if not vals:
        return default
    return Counter(vals).most_common(1)[0][0]


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(RAW_CERT):
        raise FileNotFoundError(f"Arquivo não encontrado: {RAW_CERT}")

    with open(RAW_CERT, "r", encoding="utf-8-sig") as f:
        raw_cert = json.load(f)
    if isinstance(raw_cert, dict):
        raw_cert = [raw_cert]

    raw_rua = []
    if os.path.exists(RAW_RUA):
        with open(RAW_RUA, "r", encoding="utf-8-sig") as f:
            raw_rua = json.load(f)
        if isinstance(raw_rua, dict):
            raw_rua = [raw_rua]

    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA_SQL)

    # 1. Configuracoes do Oficial (extraído uma única vez em vez de repetido em 288 linhas)
    nome_oficial = most_common_non_empty(raw_cert, "Nome do Oficial", "Oficial de Justiça")
    comarca = most_common_non_empty(raw_cert, "Comarca", "Itanhaém")
    rg = most_common_non_empty(raw_cert, "RG", "")
    matricula = most_common_non_empty(raw_cert, "Matricula", "")
    n_conta = most_common_non_empty(raw_cert, "NConta", "")
    preco_ato = most_common_positive_float(raw_cert, "Preço do Ato", 0.0)
    preco_gasolina = most_common_positive_float(raw_cert, "Preço do Litro de Gasolina", 0.0)

    conn.execute(
        """
        INSERT INTO configuracoes_oficial
            (id, nome_oficial, comarca, rg, matricula, n_conta, preco_ato, preco_gasolina)
        VALUES (1, ?, ?, ?, ?, ?, ?, ?)
        """,
        (nome_oficial, comarca, rg, matricula, n_conta, preco_ato, preco_gasolina),
    )

    # 2. Seed modelos de documentos
    for codigo, titulo, categoria, corpo, padrao in MODELOS_PADRAO:
        conn.execute(
            """
            INSERT INTO modelos_documentos (codigo, titulo, categoria, corpo, padrao)
            VALUES (?, ?, ?, ?, ?)
            """,
            (codigo, titulo, categoria, corpo, padrao),
        )

    # 3. Migrar Certidões -> mandados + certidoes + guias_pagamentos
    stats = {
        "total_lido": len(raw_cert),
        "inseridos": 0,
        "linhas_vazias_ignoradas": 0,
        "devolvidos_reconciliados": 0,
        "resultado_reconciliado": 0,
        "com_data_devolucao": 0,
        "positivas": 0,
        "negativas": 0,
        "pendentes": 0,
        "jg": 0,
        "fazenda": 0,
        "pagas": 0,
        "reu_preso": 0,
        "arquivados": 0,
    }

    for r in raw_cert:
        processo = clean_str(r.get("PROCESSO"))
        processo_saj = clean_str(r.get("PROCESSO_SAJ"))
        autor = clean_str(r.get("AUTOR"))
        reu = clean_str(r.get("RÉU"))
        endereco = clean_str(r.get("ENDEREÇO"))
        mandado_num = clean_str(r.get("Mandado"))

        # Ignorar linha completamente vazia
        if not any([processo, processo_saj, autor, reu, endereco, mandado_num]):
            stats["linhas_vazias_ignoradas"] += 1
            continue

        # Reconciliar devolvido x devolucao_data x situacao
        devolucao_data = clean_date(r.get("DEVOLUÇÃO"))
        situacao = clean_str(r.get("Situação")) or "Aguardando Cumprimento"
        devolvido_flag = to_bool(r.get("devolvido"))
        if devolucao_data and not devolvido_flag:
            devolvido_flag = 1
            stats["devolvidos_reconciliados"] += 1
        elif "cumprido" in situacao.lower() and not devolvido_flag:
            devolvido_flag = 1
            stats["devolvidos_reconciliados"] += 1

        if devolucao_data:
            stats["com_data_devolucao"] += 1

        # Reconciliar Positiva/Negativa duplicados
        pos = to_bool(r.get("Positiva")) or to_bool(r.get("certpositiva"))
        neg = to_bool(r.get("Negativa")) or to_bool(r.get("certnegativa"))
        if "negativo" in situacao.lower() and not pos:
            neg = 1
        elif "positivo" in situacao.lower() and not neg:
            pos = 1

        if pos and not neg:
            resultado = "positiva"
            stats["positivas"] += 1
        elif neg and not pos:
            resultado = "negativa"
            stats["negativas"] += 1
        elif pos and neg:
            resultado = "positiva" if "positivo" in situacao.lower() else "negativa"
            stats["resultado_reconciliado"] += 1
            stats["positivas" if resultado == "positiva" else "negativas"] += 1
        else:
            resultado = "pendente"
            stats["pendentes"] += 1

        # Classificação & pagamento
        forma_pag = clean_str(r.get("Forma de Pagamento"))
        jg = to_bool(r.get("Justiça Gratuíta")) or (1 if "gratu" in forma_pag.lower() else 0)
        fazenda = to_bool(r.get("Fazenda"))
        if jg:
            stats["jg"] += 1
        elif fazenda:
            stats["fazenda"] += 1
        else:
            stats["pagas"] += 1

        classificacao = clean_str(r.get("Classificação"))
        if "preso" in classificacao.lower():
            stats["reu_preso"] += 1

        arquivado_mapa = to_bool(r.get("Guardar"))
        if arquivado_mapa:
            stats["arquivados"] += 1

        # No banco legado, Foneadv guardava Vara na importação da Central; mantemos em ambos apenas quando apropriado
        fone_adv = clean_str(r.get("Foneadv"))
        vara = fone_adv if fone_adv and not re.match(r"^[\d\s\-\(\)]+$", fone_adv) else ""

        cur = conn.execute(
            """
            INSERT INTO mandados (
                legacy_num, mandado_num, processo, processo_saj, processo_meio,
                autor, reu, cpf, telefone_reu, acao, tipo_acao, competencia,
                vara, zona, carga_data, vencimento_data, audiencia_data, mes_ref,
                finalidade, classificacao, forma_pagamento, justica_gratuita, fazenda,
                endereco, bairro, km, local_atribuido, escritorio_adv, advogado,
                fone_adv, email_adv, bem, depositario, data_penhora,
                situacao, devolvido, devolvido_hoje, arquivado_mapa
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                to_int(r.get("Num")) or None,
                mandado_num,
                processo,
                processo_saj,
                clean_str(r.get("PROCESSO 2")),
                autor,
                reu,
                clean_str(r.get("CPF")),
                clean_str(r.get("telefoneReu")),
                clean_str(r.get("AÇÃO")),
                clean_str(r.get("Tipo de Ação")),
                clean_str(r.get("Competencia")),
                vara,
                clean_str(r.get("CARGA Nº")),
                clean_date(r.get("CARGA")),
                clean_date(r.get("Vencimento")),
                clean_date(r.get("AUDIÊNCIA")),
                clean_date(r.get("Mes")),
                clean_str(r.get("FINALIDADE")),
                classificacao,
                forma_pag,
                jg,
                fazenda,
                endereco,
                clean_str(r.get("Bairro")),
                to_float(r.get("Km"), 0.0) if clean_str(r.get("Km")) else None,
                clean_str(r.get("Local")),
                clean_str(r.get("Escritório de Advocacia")),
                clean_str(r.get("Advogado")),
                fone_adv,
                clean_str(r.get("e-mail adv")),
                clean_str(r.get("BEM")),
                clean_str(r.get("DEPOSITARIO")),
                clean_date(r.get("DatadaPenhora")),
                situacao,
                devolvido_flag,
                to_bool(r.get("devolvidosHoje")),
                arquivado_mapa,
            ),
        )
        mandado_id = cur.lastrowid

        num_atos = max(0, to_int(r.get("Nº de Atos"), 1))
        litros = max(0.0, to_float(r.get("Litros de Gasolina"), 0.0))
        p_ato = to_float(r.get("Preço do Ato"), preco_ato) or preco_ato
        p_gas = to_float(r.get("Preço do Litro de Gasolina"), preco_gasolina) or preco_gasolina

        conn.execute(
            """
            INSERT INTO certidoes (
                mandado_id, diligencia_valor, devolucao_data, procedimento,
                justificativa, resultado, ninguem_residencia,
                num_atos, litros_gasolina, preco_ato, preco_gasolina
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                mandado_id,
                to_float(r.get("DILIGÊNCIA"), 0.0),
                devolucao_data,
                clean_str(r.get("PROCEDIMENTO")),
                clean_str(r.get("Justificativa")),
                resultado,
                to_bool(r.get("ningnaresid")),
                num_atos,
                litros,
                p_ato,
                p_gas,
            ),
        )

        val_banespa = to_float(r.get("ValorBanespa"), 0.0)
        val_caixa = to_float(r.get("ValorCaixa"), 0.0)
        val_guia = to_float(r.get("Valor da Guia"), 0.0)
        val_correto = round(num_atos * p_ato + litros * p_gas, 2)
        val_depositado = round(val_banespa + val_caixa, 2)
        diff = round(val_correto - val_depositado, 2)
        falta = diff if (not jg and diff > 0) else 0.0
        resta = abs(diff) if (not jg and diff < 0) else 0.0

        conn.execute(
            """
            INSERT INTO guias_pagamentos (
                mandado_id, num_guia, valor_guia, valor_banespa, valor_caixa,
                valor_pago_extra, banespa, caixa, guia_paga, guia_paga_banespa,
                guia_paga_caixa, pagto_parcial, pagto_correto, margeado,
                margeado_pago, diligencia_completa, valor_a_receber, falta, resta
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                mandado_id,
                clean_str(r.get("Nº Guia")),
                val_guia,
                val_banespa,
                val_caixa,
                to_float(r.get("Valor"), 0.0),
                to_bool(r.get("Banespa")),
                to_bool(r.get("Caixa")),
                to_bool(r.get("guia paga")),
                to_bool(r.get("GuiaPagaBanespa")),
                to_bool(r.get("GuiaPagaCaixa")),
                to_bool(r.get("pagto parcial")),
                to_bool(r.get("pagto correto")),
                to_bool(r.get("margeado")),
                to_bool(r.get("margeado pago")),
                to_bool(r.get("diligen complet")),
                val_correto,
                falta,
                resta,
            ),
        )
        stats["inseridos"] += 1

    # 4. Migrar tabela Rua
    ruas_migradas = 0
    for r in raw_rua:
        rua = clean_str(r.get("Rua"))
        parte = clean_str(r.get("Parte"))
        cert = clean_str(r.get("Cert"))
        if any([rua, parte, cert]):
            conn.execute(
                "INSERT INTO rotas_ruas (rua, parte, certidao) VALUES (?, ?, ?)",
                (rua, parte, cert),
            )
            ruas_migradas += 1

    conn.execute(
        """
        INSERT INTO importacoes_log (origem, total_linhas, inseridos, duplicados, observacoes)
        VALUES (?, ?, ?, 0, ?)
        """,
        (
            "maio 2021.mdb",
            stats["total_lido"],
            stats["inseridos"],
            f"Migração inicial. Linhas vazias ignoradas: {stats['linhas_vazias_ignoradas']}. Ruas migradas: {ruas_migradas}.",
        ),
    )

    conn.commit()
    conn.close()

    print("=== MIGRAÇÃO CONCLUÍDA ===")
    print(f"Banco gerado: {DB_PATH}")
    print(f"Registros lidos (Certidões): {stats['total_lido']}")
    print(f"Mandados migrados: {stats['inseridos']}")
    print(f"Linhas vazias ignoradas: {stats['linhas_vazias_ignoradas']}")
    print(f"Devoluções reconciliadas: {stats['devolvidos_reconciliados']}")
    print(f"Com data de devolução: {stats['com_data_devolucao']}")
    print(f"Resultados -> Positivas: {stats['positivas']} | Negativas: {stats['negativas']} | Pendentes: {stats['pendentes']}")
    print(f"Conflitos Pos/Neg corrigidos: {stats['resultado_reconciliado']}")
    print(f"Modalidade -> JG: {stats['jg']} | Fazenda: {stats['fazenda']} | Pagas: {stats['pagas']}")
    print(f"Réu Preso: {stats['reu_preso']} | Arquivados em mapa: {stats['arquivados']}")
    print(f"Rotas/Ruas migradas: {ruas_migradas}")
    print(f"Modelos de documentos criados: {len(MODELOS_PADRAO)}")


if __name__ == "__main__":
    main()
