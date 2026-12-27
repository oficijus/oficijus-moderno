#!/usr/bin/env python3
"""
Atualização idempotente para Tela de Entrada (Primeiro Acesso / Onboarding).
Adiciona endereco_oficial, lotacao e setup_concluido em configuracoes_oficial.
Para instalações existentes com nome_oficial já preenchido, marca setup_concluido = 1.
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

    bkp = f"{db_path}.pre_onboarding_{datetime.now().strftime('%Y%m%d_%H%M%S')}.bak"
    shutil.copy2(db_path, bkp)

    conn = sqlite3.connect(db_path)
    added = []
    for col, cdef in [
        ("endereco_oficial", "TEXT NOT NULL DEFAULT ''"),
        ("lotacao", "TEXT NOT NULL DEFAULT ''"),
        ("setup_concluido", "INTEGER NOT NULL DEFAULT 0"),
    ]:
        if add_col_if_missing(conn, "configuracoes_oficial", col, cdef):
            added.append(f"configuracoes_oficial.{col}")

    # Se já existir nome_oficial preenchido, considera setup já concluído
    conn.execute(
        """
        UPDATE configuracoes_oficial
        SET setup_concluido = 1
        WHERE id = 1 AND TRIM(COALESCE(nome_oficial, '')) != ''
        """
    )
    conn.commit()
    st = conn.execute("SELECT setup_concluido FROM configuracoes_oficial WHERE id = 1").fetchone()
    conn.close()

    print("=== UPGRADE ONBOARDING CONCLUÍDO ===")
    print(f"Colunas adicionadas: {len(added)} -> {', '.join(added) if added else 'nenhuma'}")
    print(f"setup_concluido atual: {st[0] if st else 0}")


if __name__ == "__main__":
    upgrade()
