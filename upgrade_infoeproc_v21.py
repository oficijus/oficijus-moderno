#!/usr/bin/env python3
"""
Atualização idempotente v2.1 (Infoeproc 78 / 166 / 177 + NotebookLM)
Adiciona campos de Data de Cumprimento, Devolução sem Cumprimento,
Níveis de Sigilo (0-5), Testemunha Protegida e Status de Endereço.
"""
import os
import shutil
import sqlite3
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "oficijus.db")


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

    bkp = f"{db_path}.pre_v21_{datetime.now().strftime('%Y%m%d_%H%M%S')}.bak"
    shutil.copy2(db_path, bkp)

    conn = sqlite3.connect(db_path)
    added = []

    for col, cdef in [
        ("data_cumprimento", "TEXT"),
        ("sem_cumprimento", "INTEGER NOT NULL DEFAULT 0"),
        ("motivo_sem_cumprimento", "TEXT"),
    ]:
        if add_col_if_missing(conn, "certidoes", col, cdef):
            added.append(f"certidoes.{col}")

    for col, cdef in [
        ("nivel_sigilo", "INTEGER NOT NULL DEFAULT 0"),
        ("testemunha_protegida", "INTEGER NOT NULL DEFAULT 0"),
        ("endereco_status", "TEXT NOT NULL DEFAULT 'ativo'"),
    ]:
        if add_col_if_missing(conn, "mandados", col, cdef):
            added.append(f"mandados.{col}")

    # Para registros antigos já arquivados sem data_cumprimento, preserva como referência a data de devolução existente
    conn.execute(
        """
        UPDATE certidoes
        SET data_cumprimento = devolucao_data
        WHERE data_cumprimento IS NULL
          AND devolucao_data IS NOT NULL
          AND devolucao_data != ''
          AND mandado_id IN (SELECT id FROM mandados WHERE arquivado_mapa = 1)
        """
    )

    conn.commit()
    total = conn.execute("SELECT COUNT(*) FROM mandados").fetchone()[0]
    conn.close()

    print("=== UPGRADE v2.1 (INFOEPROC) CONCLUÍDO ===")
    print(f"Backup de segurança: {bkp}")
    print(f"Colunas adicionadas: {len(added)} -> {', '.join(added) if added else 'nenhuma (já atualizado)'}")
    print(f"Mandados preservados: {total}")


if __name__ == "__main__":
    upgrade()
