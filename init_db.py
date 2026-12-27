#!/usr/bin/env python3
"""
Inicializa um banco SQLite limpo (sem dados reais/pessoais) com todo o schema
OFICIJUS Moderno — Padrão TJSP 2026 (CDM + UFESP + SEEU/eproc/SAJPG5 + Infoeproc v2.1).
Útil ao clonar o repositório do GitHub pela primeira vez.
"""
import os
import sqlite3

from migrate import MODELOS_PADRAO, SCHEMA_SQL
from upgrade_infoeproc_v21 import upgrade as upgrade_v21
from upgrade_onboarding import upgrade as upgrade_onboarding
from upgrade_tjsp_2026 import upgrade as upgrade_2026

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "oficijus.db")


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    if os.path.exists(DB_PATH):
        print(f"Banco já existe em {DB_PATH}. Nada foi sobrescrito.")
        return

    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA_SQL)
    conn.execute(
        """
        INSERT INTO configuracoes_oficial
            (id, nome_oficial, comarca, rg, matricula, n_conta, preco_ato, preco_gasolina)
        VALUES (1, '', '', '', '', '', 0.0, 0.0)
        """
    )
    for codigo, titulo, categoria, corpo, padrao in MODELOS_PADRAO:
        conn.execute(
            "INSERT INTO modelos_documentos (codigo, titulo, categoria, corpo, padrao) VALUES (?, ?, ?, ?, ?)",
            (codigo, titulo, categoria, corpo, padrao),
        )
    conn.commit()
    conn.close()

    upgrade_2026(DB_PATH)
    upgrade_v21(DB_PATH)
    upgrade_onboarding(DB_PATH)
    print(f"Banco limpo inicializado em {DB_PATH}")


if __name__ == "__main__":
    main()
