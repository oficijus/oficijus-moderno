#!/usr/bin/env python3
"""
Atualização idempotente do banco SQLite do OFICIJUS Moderno para o
Padrão TJSP 2026 (CDM + UFESP + SEEU/eproc/SAJPG5 + Anti-Devolução).
Não apaga nem sobrescreve nenhum mandado existente.
"""
import os
import shutil
import sqlite3
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "oficijus.db")

NOVOS_MODELOS = [
    (
        "CERT_REMOTA_WHATSAPP",
        "Certidão — Diligência Remota (WhatsApp / E-mail)",
        "Certidão",
        """CERTIDÃO DE CUMPRIMENTO REMOTO (WHATSAPP / E-MAIL)

Certifico eu, {{NOME_OFICIAL}}, Oficial de Justiça da Comarca de {{COMARCA}} (Matrícula {{MATRICULA}}), que em cumprimento ao r. mandado nº {{MANDADO}}, extraído dos autos do Processo nº {{PROCESSO}} ({{SISTEMA_ORIGEM}} — {{ACAO}}), em que figuram como Autor: {{AUTOR}} e Réu: {{REU}}, procedi à diligência por meio eletrônico/remoto nos termos das normas vigentes do TJSP e do CPC:

• Canal utilizado: [WhatsApp / E-mail institucional] — Contato: [informar número ou e-mail]
• Confirmação de identidade: [como foi confirmado que o contato pertence ao destinatário]
• Envio da contrafé / teor do mandado: [data, hora e comprovante de entrega/leitura]
• Ciência inequívoca do destinatário: [resposta recebida ou registro de ligação/vídeo]
• Observações / procedimento:
{{PROCEDIMENTO}}

Anexos comprobatórios (prints/registro do envio) seguem vinculados à certidão. Nenhum dado bancário, senha ou pagamento foi solicitado por aplicativo de mensagens.

O referido é verdade e dou fé.

{{COMARCA}}, {{DATA_HOJE}}.

_______________________________________
{{NOME_OFICIAL}}
Oficial de Justiça - Matrícula {{MATRICULA}}
Modalidade: {{CUMPRIMENTO_MODALIDADE}} | UFESP: {{UFESP_QTD}}""",
        1,
    ),
    (
        "CERT_SEEU",
        "Certidão — Execução Penal / SEEU",
        "Certidão",
        """CERTIDÃO (SEEU — EXECUÇÃO PENAL)

Certifico eu, {{NOME_OFICIAL}}, Oficial de Justiça da Comarca de {{COMARCA}} (Matrícula {{MATRICULA}}), que em cumprimento ao mandado expedido no sistema SEEU sob o número próprio ($cumprimentoNumero) {{MANDADO}}, vinculado aos autos de Execução Penal nº {{PROCESSO}} (padrão CNJ), em que figura como apenado(a)/destinatário(a): {{REU}}, compareci ao endereço/unidade {{ENDERECO}} e procedi ao seguinte ato:

{{PROCEDIMENTO}}

O referido é verdade e dou fé.

{{COMARCA}}, {{DATA_HOJE}}.

_______________________________________
{{NOME_OFICIAL}}
Oficial de Justiça - Matrícula {{MATRICULA}}
Nº do mandado (SEEU): {{MANDADO}} | Nº de atos: {{NUM_ATOS}}""",
        1,
    ),
]


def existing_cols(conn, table):
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def add_col_if_missing(conn, table, col_name, col_def):
    if col_name not in existing_cols(conn, table):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")
        return True
    return False


def upgrade(db_path=DB_PATH):
    if not os.path.isfile(db_path):
        raise FileNotFoundError(f"Banco não encontrado: {db_path}")

    # Backup automático antes de migrar
    bkp = f"{db_path}.pre_tjsp2026_{datetime.now().strftime('%Y%m%d_%H%M%S')}.bak"
    shutil.copy2(db_path, bkp)

    conn = sqlite3.connect(db_path)
    added = []

    # configuracoes_oficial
    for col, cdef in [
        ("ufesp_valor", "REAL NOT NULL DEFAULT 38.42"),
        ("modo_calculo", "TEXT NOT NULL DEFAULT 'ufesp'"),
    ]:
        if add_col_if_missing(conn, "configuracoes_oficial", col, cdef):
            added.append(f"configuracoes_oficial.{col}")

    # mandados
    for col, cdef in [
        ("sistema_origem", "TEXT NOT NULL DEFAULT 'SAJPG5'"),
        ("cdm_status", "TEXT NOT NULL DEFAULT 'rascunho'"),
        ("cdm_enviado_em", "TEXT"),
        ("cdm_motivo_devolucao", "TEXT"),
        ("cdm_seq_id", "INTEGER"),
        ("cumprimento_modalidade", "TEXT NOT NULL DEFAULT 'deslocamento'"),
        ("ufesp_qtd", "REAL NOT NULL DEFAULT 3.0"),
    ]:
        if add_col_if_missing(conn, "mandados", col, cdef):
            added.append(f"mandados.{col}")

    # Índices úteis
    conn.execute("CREATE INDEX IF NOT EXISTS idx_mandados_origem ON mandados(sistema_origem)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_mandados_cdm_status ON mandados(cdm_status)")

    # Atualiza status CDM inicial de registros já arquivados em mapa
    conn.execute(
        """
        UPDATE mandados
        SET cdm_status = 'aprovado'
        WHERE arquivado_mapa = 1 AND cdm_status = 'rascunho'
        """
    )

    # Atribui numeração sequencial aos registros existentes que ainda não possuem
    rows_no_seq = conn.execute(
        "SELECT id FROM mandados WHERE cdm_seq_id IS NULL ORDER BY id ASC"
    ).fetchall()
    if rows_no_seq:
        max_seq = conn.execute("SELECT COALESCE(MAX(cdm_seq_id), 0) FROM mandados").fetchone()[0]
        for idx, (mid,) in enumerate(rows_no_seq, start=max_seq + 1):
            conn.execute("UPDATE mandados SET cdm_seq_id = ? WHERE id = ?", (idx, mid))

    # Garante modelos TJSP 2026
    modelos_add = 0
    for codigo, titulo, categoria, corpo, padrao in NOVOS_MODELOS:
        exists = conn.execute("SELECT id FROM modelos_documentos WHERE codigo = ?", (codigo,)).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO modelos_documentos (codigo, titulo, categoria, corpo, padrao) VALUES (?, ?, ?, ?, ?)",
                (codigo, titulo, categoria, corpo, padrao),
            )
            modelos_add += 1

    conn.commit()
    total = conn.execute("SELECT COUNT(*) FROM mandados").fetchone()[0]
    conn.close()

    print("=== UPGRADE TJSP 2026 CONCLUÍDO ===")
    print(f"Backup de segurança: {bkp}")
    print(f"Colunas adicionadas: {len(added)} -> {', '.join(added) if added else 'nenhuma (já atualizado)'}")
    print(f"Novos modelos inseridos: {modelos_add}")
    print(f"Mandados preservados: {total}")


if __name__ == "__main__":
    upgrade()
