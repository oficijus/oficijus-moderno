#!/usr/bin/env python3
"""
Servidor web local 100% offline para o OFICIJUS Moderno — Padrão TJSP 2026.
Recursos: CDM (Controladoria Digital de Mandados), UFESP, SAJPG5/eproc/SEEU
e validador Anti-Devolução da Central.
Escuta exclusivamente em 127.0.0.1 para privacidade dos dados.
"""
import csv
import io
import json
import mimetypes
import os
import re
import sqlite3
import sys
import webbrowser
from datetime import date, datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "oficijus.db")
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
HOST = "127.0.0.1"
PORT = int(os.environ.get("OFICIJUS_PORT", "8765"))

UFESP_MODALIDADES = {
    "deslocamento": 3.0,
    "remoto": 1.0,
    "complementar": 2.0,
}

SISTEMAS_VALIDOS = {"SAJPG5", "eproc", "SEEU"}
CDM_STATUS_VALIDOS = {"rascunho", "pronto", "enviado", "devolvido_central", "retificado", "aprovado"}
CDM_STATUS_LABELS = {
    "rascunho": "Em posse / Rascunho",
    "pronto": "Pronto p/ envio",
    "enviado": "Enviado à CDM",
    "devolvido_central": "Devolvido pela Central",
    "retificado": "Retificado",
    "aprovado": "Aprovado / Arquivado",
}


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def row_to_dict(row):
    return dict(row) if row is not None else None


def to_bool_int(v):
    if isinstance(v, bool):
        return 1 if v else 0
    if isinstance(v, (int, float)):
        return 1 if v != 0 else 0
    if isinstance(v, str):
        return 1 if v.strip().lower() in ("1", "true", "sim", "yes") else 0
    return 0


def to_float(v, default=0.0):
    if v is None or v == "":
        return default
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace("R$", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return default


def to_int(v, default=0):
    return int(round(to_float(v, default)))


def ufesp_qtd_for(modalidade):
    return UFESP_MODALIDADES.get(str(modalidade or "deslocamento").strip().lower(), 3.0)


def recalc_valores(num_atos, litros, preco_ato, preco_gas, val_banespa, val_caixa, jg, modo_calculo="ufesp", ufesp_valor=38.42, ufesp_qtd=3.0):
    if modo_calculo == "ufesp":
        val_correto = round(max(0.0, float(ufesp_qtd)) * max(0.0, float(ufesp_valor)), 2)
    else:
        val_correto = round(max(0, num_atos) * max(0.0, preco_ato) + max(0.0, litros) * max(0.0, preco_gas), 2)
    val_depositado = round(max(0.0, val_banespa) + max(0.0, val_caixa), 2)
    diff = round(val_correto - val_depositado, 2)
    falta = diff if (not jg and diff > 0) else 0.0
    resta = abs(diff) if (not jg and diff < 0) else 0.0
    return val_correto, falta, resta


def proxima_janela_cdm():
    """eproc -> CDM sincroniza em duas janelas fixas diárias: 07h00 e 19h00 (Infoeproc 78)."""
    now = datetime.now()
    if now.hour < 7:
        return now.strftime("%d/%m/%Y") + " às 07:00"
    if now.hour < 19:
        return now.strftime("%d/%m/%Y") + " às 19:00"
    amanha = now + timedelta(days=1)
    return amanha.strftime("%d/%m/%Y") + " às 07:00"


def validar_mandado(row, cfg=None):
    """
    Regras Anti-Devolução da Central (CDM / Comunicado Conjunto nº 928/2026
    + Infoeproc nº 78, nº 166 e nº 177).
    """
    alertas = []
    origem = (row.get("sistema_origem") or "SAJPG5").strip()
    carga = (row.get("carga_data") or "").strip()
    dev_data = (row.get("devolucao_data") or "").strip()
    data_cump = (row.get("data_cumprimento") or "").strip()
    sem_cump = bool(row.get("sem_cumprimento"))
    motivo_sc = (row.get("motivo_sem_cumprimento") or "").strip()
    devolvido = bool(row.get("devolvido"))
    jg = bool(row.get("justica_gratuita"))
    fazenda = bool(row.get("fazenda"))
    num_atos = int(row.get("num_atos") or 0)
    justif = (row.get("justificativa") or "").strip()
    mandado_num = (row.get("mandado_num") or "").strip()
    num_guia = (row.get("num_guia") or "").strip()
    cdm_status = (row.get("cdm_status") or "rascunho").strip()
    cdm_motivo = (row.get("cdm_motivo_devolucao") or "").strip()
    falta = float(row.get("falta") or 0.0)
    valor_esperado = float(row.get("valor_a_receber") or 0.0)
    depositado = float(row.get("valor_banespa") or 0.0) + float(row.get("valor_caixa") or 0.0)
    end_status = (row.get("endereco_status") or "ativo").strip().lower()
    test_prot = bool(row.get("testemunha_protegida"))
    resultado = (row.get("resultado") or "pendente").strip().lower()

    if sem_cump:
        if not motivo_sc:
            alertas.append({
                "nivel": "erro",
                "codigo": "SC_SEM_MOTIVO",
                "msg": "Devolução sem cumprimento exige motivo (máx. 255 caracteres).",
            })
        elif len(motivo_sc) > 255:
            alertas.append({
                "nivel": "erro",
                "codigo": "SC_MOTIVO_LONGO",
                "msg": f"Motivo da devolução sem cumprimento excede 255 caracteres ({len(motivo_sc)}).",
            })
        alertas.append({
            "nivel": "aviso",
            "codigo": "MAND_SEM_CUMPRIMENTO",
            "msg": "Infoeproc 177: usar exclusivamente 'Devolver sem cumprimento' (gera localizador MAND SEM CUMPRIMENTO e libera item de condução).",
        })
        return alertas

    if devolvido and not data_cump:
        alertas.append({
            "nivel": "erro",
            "codigo": "SEM_DATA_CUMPRIMENTO",
            "msg": "Falta Data do Cumprimento efetivo em campo (a CDM usa esta data, nunca a de devolução/juntada).",
        })
    if data_cump and carga and data_cump < carga:
        alertas.append({
            "nivel": "erro",
            "codigo": "CUMPRIMENTO_ANTERIOR_CARGA",
            "msg": f"Data do cumprimento ({data_cump}) é anterior à carga/expedição ({carga}).",
        })
    if dev_data and carga and dev_data < carga:
        alertas.append({
            "nivel": "erro",
            "codigo": "DATA_INCONSISTENTE",
            "msg": f"Data de devolução ({dev_data}) é anterior à data de carga ({carga}).",
        })
    if origem == "SEEU" and not mandado_num:
        alertas.append({
            "nivel": "erro",
            "codigo": "SEEU_SEM_NUMERO",
            "msg": "Processo do SEEU exige o número próprio do mandado ($cumprimentoNumero).",
        })
    if num_atos > 1 and not justif:
        alertas.append({
            "nivel": "aviso",
            "codigo": "ATOS_SEM_JUSTIFICATIVA",
            "msg": f"Constam {num_atos} atos sem justificativa preenchida.",
        })
    if not jg and not fazenda:
        if not num_guia:
            alertas.append({
                "nivel": "erro",
                "codigo": "PAGO_SEM_GRD",
                "msg": "Mandado pago (SGF) sem número da guia / GRD.",
            })
        if falta > 0.01:
            alertas.append({
                "nivel": "erro",
                "codigo": "DIVERGENCIA_UFESP",
                "msg": f"Valor depositado (R$ {depositado:.2f}) abaixo do esperado (R$ {valor_esperado:.2f}). Falta R$ {falta:.2f}.",
            })
    if cdm_status == "devolvido_central" and not cdm_motivo:
        alertas.append({
            "nivel": "aviso",
            "codigo": "CDM_SEM_MOTIVO",
            "msg": "Devolvido pela Central sem registro do motivo para retificação.",
        })
    if origem == "SAJPG5" and devolvido and cdm_status in ("rascunho", "pronto"):
        alertas.append({
            "nivel": "aviso",
            "codigo": "SAJPG5_MANUAL",
            "msg": "SAJPG5 não integra automaticamente: lembre-se de lançar na CDM.",
        })
    if resultado == "negativa" and end_status == "inativo":
        alertas.append({
            "nivel": "aviso",
            "codigo": "ENDERECO_INATIVO",
            "msg": "Endereço marcado como Inativo — confirme que houve mudança definitiva (ausência temporária mantém Ativo).",
        })
    if test_prot:
        alertas.append({
            "nivel": "aviso",
            "codigo": "TESTEMUNHA_PROTEGIDA",
            "msg": "Testemunha Protegida: mantenha sigilo e NÃO cite o nome ou endereço do destinatário na certidão.",
        })

    return alertas


def enrich_row(row, cfg=None):
    d = row_to_dict(row)
    if d is None:
        return None
    d["cdm_status_label"] = CDM_STATUS_LABELS.get(d.get("cdm_status") or "rascunho", d.get("cdm_status") or "rascunho")
    d["alertas"] = validar_mandado(d, cfg)
    d["qtd_erros"] = sum(1 for a in d["alertas"] if a["nivel"] == "erro")
    d["qtd_avisos"] = sum(1 for a in d["alertas"] if a["nivel"] == "aviso")
    return d


SELECT_MANDADO_BASE = """
SELECT
    m.*,
    c.diligencia_valor, c.devolucao_data, c.data_cumprimento,
    c.sem_cumprimento, c.motivo_sem_cumprimento,
    c.procedimento, c.justificativa,
    c.resultado, c.ninguem_residencia, c.num_atos, c.litros_gasolina,
    c.preco_ato, c.preco_gasolina,
    g.num_guia, g.valor_guia, g.valor_banespa, g.valor_caixa, g.valor_pago_extra,
    g.banespa, g.caixa, g.guia_paga, g.guia_paga_banespa, g.guia_paga_caixa,
    g.pagto_parcial, g.pagto_correto, g.margeado, g.margeado_pago,
    g.diligencia_completa, g.valor_a_receber, g.falta, g.resta
FROM mandados m
LEFT JOIN certidoes c ON c.mandado_id = m.id
LEFT JOIN guias_pagamentos g ON g.mandado_id = m.id
"""


def build_mapa_query(tipo, incluir_arquivados=False, mes=None, origem=None):
    where = []
    params = []
    if not incluir_arquivados and tipo != "devolvidos_hoje":
        where.append("m.arquivado_mapa = 0")

    if mes and re.match(r"^\d{4}-\d{2}$", mes):
        where.append("substr(COALESCE(c.devolucao_data, m.carga_data, ''), 1, 7) = ?")
        params.append(mes)

    if origem in SISTEMAS_VALIDOS:
        where.append("m.sistema_origem = ?")
        params.append(origem)

    if tipo == "jg":
        where.append("m.justica_gratuita = 1")
        where.append("m.devolvido = 1")
    elif tipo == "fazenda":
        where.append("m.justica_gratuita = 0")
        where.append("m.fazenda = 1")
        where.append("m.devolvido = 1")
    elif tipo == "guias":
        where.append("m.justica_gratuita = 0")
        where.append("m.fazenda = 0")
        where.append("m.devolvido = 1")
    elif tipo == "justificativa":
        where.append("m.devolvido = 1")
        where.append("COALESCE(c.num_atos, 0) > 1")
    elif tipo == "margeados":
        where.append("m.justica_gratuita = 0")
        where.append("m.fazenda = 0")
        where.append("(g.margeado = 1 OR COALESCE(g.falta, 0) > 0)")
    elif tipo == "devolvidos_hoje":
        where.append("m.devolvido_hoje = 1")
    elif tipo == "devolvidos_central":
        where.append("m.cdm_status = 'devolvido_central'")
    else:
        return None, None

    sql = SELECT_MANDADO_BASE + " WHERE " + " AND ".join(where) + " ORDER BY COALESCE(m.cdm_seq_id, m.id) ASC"
    return sql, params


def get_cfg(conn):
    row = conn.execute("SELECT * FROM configuracoes_oficial WHERE id = 1").fetchone()
    if row:
        d = dict(row)
        d.setdefault("endereco_oficial", "")
        d.setdefault("lotacao", "")
        d.setdefault("setup_concluido", 1 if (d.get("nome_oficial") or "").strip() else 0)
        return d
    return {
        "nome_oficial": "",
        "comarca": "",
        "rg": "",
        "matricula": "",
        "n_conta": "",
        "endereco_oficial": "",
        "lotacao": "",
        "setup_concluido": 0,
        "ufesp_valor": 38.42,
        "modo_calculo": "ufesp",
        "preco_ato": 0.0,
        "preco_gasolina": 0.0,
    }


def next_seq_id(conn):
    return conn.execute("SELECT COALESCE(MAX(cdm_seq_id), 0) + 1 FROM mandados").fetchone()[0]


class OficijusHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        if args and str(args[1]).startswith(("4", "5")):
            super().log_message(format, *args)

    def send_json(self, payload, status=HTTPStatus.OK):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw)

    def serve_static(self, path):
        if path in ("/", ""):
            path = "/index.html"
        rel = os.path.normpath(path.lstrip("/"))
        if rel.startswith(".."):
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        full_path = os.path.join(PUBLIC_DIR, rel)
        if not os.path.isfile(full_path):
            full_path = os.path.join(PUBLIC_DIR, "index.html")
            if not os.path.isfile(full_path):
                self.send_error(HTTPStatus.NOT_FOUND)
                return
        ctype, _ = mimetypes.guess_type(full_path)
        if full_path.endswith(".js"):
            ctype = "application/javascript; charset=utf-8"
        elif full_path.endswith(".css"):
            ctype = "text/css; charset=utf-8"
        elif full_path.endswith(".html"):
            ctype = "text/html; charset=utf-8"
        elif not ctype:
            ctype = "application/octet-stream"
        with open(full_path, "rb") as f:
            data = f.read()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        try:
            if path == "/api/dashboard":
                self.handle_dashboard()
            elif path == "/api/mandados":
                self.handle_list_mandados(qs)
            elif re.match(r"^/api/mandados/\d+$", path):
                self.handle_get_mandado(int(path.split("/")[-1]))
            elif re.match(r"^/api/mapas/[a-z_]+/csv$", path):
                self.handle_mapa_csv(path.split("/")[-2], qs)
            elif re.match(r"^/api/mapas/[a-z_]+$", path):
                self.handle_mapa(path.split("/")[-1], qs)
            elif path == "/api/cdm/auditoria":
                self.handle_cdm_auditoria(qs)
            elif path == "/api/modelos":
                self.handle_list_modelos()
            elif path == "/api/ruas":
                self.handle_list_ruas()
            elif path == "/api/config":
                self.handle_get_config()
            elif path == "/api/importacoes":
                self.handle_list_importacoes()
            elif path == "/api/backup":
                self.handle_backup()
            elif path.startswith("/api/"):
                self.send_json({"erro": "Endpoint não encontrado"}, HTTPStatus.NOT_FOUND)
            else:
                self.serve_static(path)
        except Exception as e:
            self.send_json({"erro": str(e)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self.read_json()
            if path == "/api/mandados":
                self.handle_create_mandado(body)
            elif path == "/api/mandados/lote":
                self.handle_lote(body)
            elif path == "/api/mandados/limpar-devolvidos-hoje":
                self.handle_limpar_devolvidos_hoje()
            elif path == "/api/cdm/status":
                self.handle_cdm_status(body)
            elif re.match(r"^/api/mandados/\d+/devolver-sem-cumprimento$", path):
                self.handle_devolver_sem_cumprimento(int(path.split("/")[-2]), body)
            elif re.match(r"^/api/mapas/[a-z_]+/arquivar$", path):
                self.handle_arquivar_mapa(path.split("/")[-2], body)
            elif path == "/api/mapas/desarquivar":
                self.handle_desarquivar_mapa(body)
            elif path == "/api/modelos":
                self.handle_create_modelo(body)
            elif path == "/api/ruas":
                self.handle_create_rua(body)
            elif path == "/api/importar":
                self.handle_importar(body)
            elif path == "/api/setup":
                self.handle_setup(body)
            else:
                self.send_json({"erro": "Endpoint não encontrado"}, HTTPStatus.NOT_FOUND)
        except Exception as e:
            self.send_json({"erro": str(e)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_PUT(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self.read_json()
            if re.match(r"^/api/mandados/\d+$", path):
                self.handle_update_mandado(int(path.split("/")[-1]), body)
            elif re.match(r"^/api/modelos/\d+$", path):
                self.handle_update_modelo(int(path.split("/")[-1]), body)
            elif re.match(r"^/api/ruas/\d+$", path):
                self.handle_update_rua(int(path.split("/")[-1]), body)
            elif path == "/api/config":
                self.handle_update_config(body)
            elif path == "/api/setup":
                self.handle_setup(body)
            else:
                self.send_json({"erro": "Endpoint não encontrado"}, HTTPStatus.NOT_FOUND)
        except Exception as e:
            self.send_json({"erro": str(e)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_DELETE(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if re.match(r"^/api/mandados/\d+$", path):
                self.handle_delete_mandado(int(path.split("/")[-1]))
            elif re.match(r"^/api/modelos/\d+$", path):
                self.handle_delete_modelo(int(path.split("/")[-1]))
            elif re.match(r"^/api/ruas/\d+$", path):
                self.handle_delete_rua(int(path.split("/")[-1]))
            else:
                self.send_json({"erro": "Endpoint não encontrado"}, HTTPStatus.NOT_FOUND)
        except Exception as e:
            self.send_json({"erro": str(e)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    # --- Handlers ---

    def handle_dashboard(self):
        hoje = date.today().isoformat()
        em_15 = (date.today() + timedelta(days=15)).isoformat()
        conn = get_conn()
        try:
            cfg = get_cfg(conn)
            kpis = dict(conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN m.devolvido = 0 THEN 1 ELSE 0 END) AS em_posse,
                    SUM(CASE WHEN m.devolvido = 1 THEN 1 ELSE 0 END) AS devolvidos,
                    SUM(CASE WHEN m.devolvido_hoje = 1 THEN 1 ELSE 0 END) AS devolvidos_hoje,
                    SUM(CASE WHEN m.devolvido = 0 AND m.vencimento_data IS NOT NULL AND m.vencimento_data != '' AND m.vencimento_data < ? THEN 1 ELSE 0 END) AS atrasados,
                    SUM(CASE WHEN m.devolvido = 0 AND m.audiencia_data IS NOT NULL AND m.audiencia_data != '' AND m.audiencia_data <= ? THEN 1 ELSE 0 END) AS audiencias_proximas,
                    SUM(CASE WHEN m.devolvido = 0 AND LOWER(COALESCE(m.classificacao, '')) LIKE '%preso%' THEN 1 ELSE 0 END) AS reu_preso_abertos,
                    SUM(CASE WHEN m.justica_gratuita = 1 AND m.devolvido = 1 AND m.arquivado_mapa = 0 THEN 1 ELSE 0 END) AS mapa_jg_pendente,
                    SUM(CASE WHEN m.justica_gratuita = 0 AND m.fazenda = 1 AND m.devolvido = 1 AND m.arquivado_mapa = 0 THEN 1 ELSE 0 END) AS mapa_fazenda_pendente,
                    SUM(CASE WHEN m.justica_gratuita = 0 AND m.fazenda = 0 AND m.devolvido = 1 AND m.arquivado_mapa = 0 THEN 1 ELSE 0 END) AS mapa_guias_pendente,
                    SUM(CASE WHEN m.cdm_status = 'devolvido_central' THEN 1 ELSE 0 END) AS devolvidos_central,
                    SUM(CASE WHEN m.sistema_origem = 'SAJPG5' AND m.devolvido = 1 AND m.cdm_status IN ('rascunho', 'pronto') THEN 1 ELSE 0 END) AS sajpg5_pendente_cdm,
                    SUM(CASE WHEN m.justica_gratuita = 0 AND m.fazenda = 0 AND (g.margeado = 1 OR COALESCE(g.falta, 0) > 0) THEN 1 ELSE 0 END) AS margeados,
                    ROUND(SUM(CASE WHEN m.justica_gratuita = 0 THEN COALESCE(g.falta, 0) ELSE 0 END), 2) AS total_falta,
                    SUM(CASE WHEN c.resultado = 'positiva' THEN 1 ELSE 0 END) AS positivas,
                    SUM(CASE WHEN c.resultado = 'negativa' THEN 1 ELSE 0 END) AS negativas,
                    SUM(CASE WHEN m.arquivado_mapa = 1 THEN 1 ELSE 0 END) AS arquivados,
                    SUM(COALESCE(c.num_atos, 0)) AS total_atos
                FROM mandados m
                LEFT JOIN certidoes c ON c.mandado_id = m.id
                LEFT JOIN guias_pagamentos g ON g.mandado_id = m.id
                """,
                (hoje, em_15),
            ).fetchone())

            # Conta alertas Anti-Devolução nos registros ativos (não arquivados)
            ativos = conn.execute(SELECT_MANDADO_BASE + " WHERE m.arquivado_mapa = 0").fetchall()
            com_erro = 0
            com_aviso = 0
            for r in ativos:
                al = validar_mandado(dict(r), cfg)
                if any(a["nivel"] == "erro" for a in al):
                    com_erro += 1
                elif al:
                    com_aviso += 1
            kpis["alertas_erro"] = com_erro
            kpis["alertas_aviso"] = com_aviso
            kpis["ufesp_valor"] = float(cfg.get("ufesp_valor") or 38.42)
            kpis["modo_calculo"] = cfg.get("modo_calculo") or "ufesp"
            kpis["proxima_janela_cdm"] = proxima_janela_cdm()

            por_situacao = [
                row_to_dict(r)
                for r in conn.execute(
                    "SELECT COALESCE(NULLIF(situacao,''), 'Sem situação') AS label, COUNT(*) AS qtd FROM mandados GROUP BY label ORDER BY qtd DESC"
                ).fetchall()
            ]
            por_origem = [
                row_to_dict(r)
                for r in conn.execute(
                    "SELECT COALESCE(NULLIF(sistema_origem,''), 'SAJPG5') AS label, COUNT(*) AS qtd FROM mandados GROUP BY label ORDER BY qtd DESC"
                ).fetchall()
            ]
            recentes = [
                enrich_row(r, cfg)
                for r in conn.execute(SELECT_MANDADO_BASE + " ORDER BY m.id DESC LIMIT 8").fetchall()
            ]
            self.send_json({
                "kpis": kpis,
                "por_situacao": por_situacao,
                "por_origem": por_origem,
                "recentes": recentes,
                "hoje": hoje,
                "config": cfg,
            })
        finally:
            conn.close()

    def handle_list_mandados(self, qs):
        def first(key, default=""):
            vals = qs.get(key)
            return vals[0] if vals else default

        q = first("q").strip()
        status = first("status").strip()
        modalidade = first("modalidade").strip()
        origem = first("origem").strip()
        cdm_status = first("cdm_status").strip()
        classificacao = first("classificacao").strip()
        resultado = first("resultado").strip()
        filtro = first("filtro").strip()
        arquivado = first("arquivado").strip()
        limit = min(500, max(10, to_int(first("limit", "50"), 50)))
        offset = max(0, to_int(first("offset", "0"), 0))
        hoje = date.today().isoformat()

        where = []
        params = []
        if q:
            like = f"%{q}%"
            where.append(
                "(m.processo LIKE ? OR m.processo_saj LIKE ? OR m.autor LIKE ? OR m.reu LIKE ? OR m.endereco LIKE ? OR m.bairro LIKE ? OR m.mandado_num LIKE ? OR c.procedimento LIKE ?)"
            )
            params.extend([like] * 8)

        if status == "abertos":
            where.append("m.devolvido = 0")
        elif status == "devolvidos":
            where.append("m.devolvido = 1")

        if modalidade == "jg":
            where.append("m.justica_gratuita = 1")
        elif modalidade == "fazenda":
            where.append("m.justica_gratuita = 0 AND m.fazenda = 1")
        elif modalidade == "paga":
            where.append("m.justica_gratuita = 0 AND m.fazenda = 0")

        if origem in SISTEMAS_VALIDOS:
            where.append("m.sistema_origem = ?")
            params.append(origem)

        if cdm_status in CDM_STATUS_VALIDOS:
            where.append("m.cdm_status = ?")
            params.append(cdm_status)

        if classificacao:
            where.append("LOWER(COALESCE(m.classificacao, '')) LIKE ?")
            params.append(f"%{classificacao.lower()}%")

        if resultado in ("positiva", "negativa", "pendente"):
            where.append("c.resultado = ?")
            params.append(resultado)

        if arquivado == "sim":
            where.append("m.arquivado_mapa = 1")
        elif arquivado == "nao":
            where.append("m.arquivado_mapa = 0")

        if filtro == "atrasados":
            where.append("m.devolvido = 0 AND m.vencimento_data IS NOT NULL AND m.vencimento_data != '' AND m.vencimento_data < ?")
            params.append(hoje)
        elif filtro == "audiencias":
            where.append("m.devolvido = 0 AND m.audiencia_data IS NOT NULL AND m.audiencia_data != ''")
        elif filtro == "devolvidos_hoje":
            where.append("m.devolvido_hoje = 1")
        elif filtro == "margeados":
            where.append("m.justica_gratuita = 0 AND m.fazenda = 0 AND (g.margeado = 1 OR COALESCE(g.falta, 0) > 0)")
        elif filtro == "devolvidos_central":
            where.append("m.cdm_status = 'devolvido_central'")
        elif filtro == "sajpg5_cdm":
            where.append("m.sistema_origem = 'SAJPG5' AND m.devolvido = 1 AND m.cdm_status IN ('rascunho', 'pronto')")

        where_sql = (" WHERE " + " AND ".join(where)) if where else ""
        conn = get_conn()
        try:
            cfg = get_cfg(conn)
            total = conn.execute(
                f"SELECT COUNT(*) FROM mandados m LEFT JOIN certidoes c ON c.mandado_id = m.id LEFT JOIN guias_pagamentos g ON g.mandado_id = m.id {where_sql}",
                params,
            ).fetchone()[0]
            rows = [
                enrich_row(r, cfg)
                for r in conn.execute(
                    f"{SELECT_MANDADO_BASE} {where_sql} ORDER BY m.devolvido ASC, COALESCE(NULLIF(m.vencimento_data,''), '9999-12-31') ASC, m.id DESC LIMIT ? OFFSET ?",
                    params + [limit, offset],
                ).fetchall()
            ]
            self.send_json({"total": total, "items": rows, "limit": limit, "offset": offset})
        finally:
            conn.close()

    def handle_get_mandado(self, mid):
        conn = get_conn()
        try:
            cfg = get_cfg(conn)
            row = conn.execute(SELECT_MANDADO_BASE + " WHERE m.id = ?", (mid,)).fetchone()
            if not row:
                self.send_json({"erro": "Mandado não encontrado"}, HTTPStatus.NOT_FOUND)
                return
            self.send_json(enrich_row(row, cfg))
        finally:
            conn.close()

    def handle_create_mandado(self, b):
        conn = get_conn()
        try:
            cfg = get_cfg(conn)
            p_ato_def = float(cfg.get("preco_ato") or 0.0)
            p_gas_def = float(cfg.get("preco_gasolina") or 0.0)
            ufesp_val = float(cfg.get("ufesp_valor") or 38.42)
            modo = cfg.get("modo_calculo") or "ufesp"

            origem = str(b.get("sistema_origem") or "SAJPG5").strip()
            if origem not in SISTEMAS_VALIDOS:
                origem = "SAJPG5"
            cump_mod = str(b.get("cumprimento_modalidade") or "deslocamento").strip().lower()
            if cump_mod not in UFESP_MODALIDADES:
                cump_mod = "deslocamento"
            ufesp_qtd = to_float(b.get("ufesp_qtd"), ufesp_qtd_for(cump_mod)) or ufesp_qtd_for(cump_mod)
            cdm_status = str(b.get("cdm_status") or "rascunho").strip()
            if cdm_status not in CDM_STATUS_VALIDOS:
                cdm_status = "rascunho"
            cdm_enviado_em = (b.get("cdm_enviado_em") or "").strip() or None
            if cdm_status in ("enviado", "retificado") and not cdm_enviado_em:
                cdm_enviado_em = datetime.now().strftime("%Y-%m-%d %H:%M")

            jg = to_bool_int(b.get("justica_gratuita", 1 if "gratu" in str(b.get("forma_pagamento", "")).lower() else 0))
            fazenda = to_bool_int(b.get("fazenda", 0))
            devolucao_data = (b.get("devolucao_data") or "").strip() or None
            devolvido = 1 if (to_bool_int(b.get("devolvido", 0)) or devolucao_data) else 0
            situacao = (b.get("situacao") or "").strip() or ("Cumprido" if devolvido else "Aguardando Cumprimento")
            seq_id = next_seq_id(conn)

            cur = conn.execute(
                """
                INSERT INTO mandados (
                    mandado_num, processo, processo_saj, processo_meio, autor, reu,
                    cpf, telefone_reu, acao, tipo_acao, competencia, vara, zona, juiz,
                    carga_data, vencimento_data, audiencia_data, finalidade, classificacao,
                    forma_pagamento, justica_gratuita, fazenda, endereco, bairro, km,
                    local_atribuido, escritorio_adv, advogado, fone_adv, email_adv,
                    bem, depositario, data_penhora, situacao, devolvido, devolvido_hoje, arquivado_mapa,
                    sistema_origem, cdm_status, cdm_enviado_em, cdm_motivo_devolucao, cdm_seq_id,
                    cumprimento_modalidade, ufesp_qtd,
                    nivel_sigilo, testemunha_protegida, endereco_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    b.get("mandado_num", ""),
                    b.get("processo", ""),
                    b.get("processo_saj", ""),
                    b.get("processo_meio", ""),
                    b.get("autor", ""),
                    b.get("reu", ""),
                    b.get("cpf", ""),
                    b.get("telefone_reu", ""),
                    b.get("acao", ""),
                    b.get("tipo_acao", ""),
                    b.get("competencia", ""),
                    b.get("vara", ""),
                    b.get("zona", ""),
                    b.get("juiz", ""),
                    (b.get("carga_data") or "").strip() or date.today().isoformat(),
                    (b.get("vencimento_data") or "").strip() or None,
                    (b.get("audiencia_data") or "").strip() or None,
                    b.get("finalidade", ""),
                    b.get("classificacao", ""),
                    b.get("forma_pagamento", "Justiça Gratuita" if jg else ("Fazenda" if fazenda else "Justiça Paga")),
                    jg, fazenda,
                    b.get("endereco", ""),
                    b.get("bairro", ""),
                    to_float(b.get("km"), 0.0) if b.get("km") not in (None, "") else None,
                    b.get("local_atribuido", cfg.get("nome_oficial", "")),
                    b.get("escritorio_adv", ""),
                    b.get("advogado", ""),
                    b.get("fone_adv", ""),
                    b.get("email_adv", ""),
                    b.get("bem", ""),
                    b.get("depositario", ""),
                    (b.get("data_penhora") or "").strip() or None,
                    situacao, devolvido,
                    to_bool_int(b.get("devolvido_hoje", 0)),
                    to_bool_int(b.get("arquivado_mapa", 0)),
                    origem, cdm_status, cdm_enviado_em,
                    b.get("cdm_motivo_devolucao", ""),
                    seq_id, cump_mod, ufesp_qtd,
                    max(0, min(5, to_int(b.get("nivel_sigilo", 0), 0))),
                    to_bool_int(b.get("testemunha_protegida", 0)),
                    "inativo" if str(b.get("endereco_status", "ativo")).strip().lower() == "inativo" else "ativo",
                ),
            )
            mid = cur.lastrowid

            num_atos = max(0, to_int(b.get("num_atos", 1), 1))
            litros = max(0.0, to_float(b.get("litros_gasolina", 0), 0.0))
            p_ato = to_float(b.get("preco_ato"), p_ato_def) or p_ato_def
            p_gas = to_float(b.get("preco_gasolina"), p_gas_def) or p_gas_def
            resultado = b.get("resultado", "pendente")
            if resultado not in ("pendente", "positiva", "negativa"):
                resultado = "pendente"
            data_cumprimento = (b.get("data_cumprimento") or "").strip() or None

            conn.execute(
                """
                INSERT INTO certidoes (
                    mandado_id, diligencia_valor, devolucao_data, data_cumprimento, procedimento,
                    justificativa, resultado, ninguem_residencia,
                    num_atos, litros_gasolina, preco_ato, preco_gasolina
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mid, to_float(b.get("diligencia_valor", 0)), devolucao_data, data_cumprimento,
                    b.get("procedimento", ""), b.get("justificativa", ""), resultado,
                    to_bool_int(b.get("ninguem_residencia", 0)),
                    num_atos, litros, p_ato, p_gas,
                ),
            )

            val_ban = to_float(b.get("valor_banespa", 0))
            val_cx = to_float(b.get("valor_caixa", 0))
            val_correto, falta, resta = recalc_valores(
                num_atos, litros, p_ato, p_gas, val_ban, val_cx, jg,
                modo_calculo=b.get("modo_calculo") or modo,
                ufesp_valor=to_float(b.get("ufesp_valor"), ufesp_val) or ufesp_val,
                ufesp_qtd=ufesp_qtd,
            )

            conn.execute(
                """
                INSERT INTO guias_pagamentos (
                    mandado_id, num_guia, valor_guia, valor_banespa, valor_caixa,
                    banespa, caixa, guia_paga, pagto_parcial, pagto_correto,
                    margeado, margeado_pago, diligencia_completa, valor_a_receber, falta, resta
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mid, b.get("num_guia", ""), to_float(b.get("valor_guia", 0)),
                    val_ban, val_cx,
                    to_bool_int(b.get("banespa", 0)),
                    to_bool_int(b.get("caixa", 0)),
                    to_bool_int(b.get("guia_paga", 0)),
                    to_bool_int(b.get("pagto_parcial", 0)),
                    to_bool_int(b.get("pagto_correto", 1 if (not jg and falta == 0 and (val_ban + val_cx) > 0) else 0)),
                    to_bool_int(b.get("margeado", 1 if falta > 0 else 0)),
                    to_bool_int(b.get("margeado_pago", 0)),
                    to_bool_int(b.get("diligencia_completa", 0)),
                    val_correto, falta, resta,
                ),
            )
            conn.commit()
            row = conn.execute(SELECT_MANDADO_BASE + " WHERE m.id = ?", (mid,)).fetchone()
            self.send_json(enrich_row(row, cfg), HTTPStatus.CREATED)
        finally:
            conn.close()

    def handle_update_mandado(self, mid, b):
        conn = get_conn()
        try:
            cfg = get_cfg(conn)
            existing = conn.execute(SELECT_MANDADO_BASE + " WHERE m.id = ?", (mid,)).fetchone()
            if not existing:
                self.send_json({"erro": "Mandado não encontrado"}, HTTPStatus.NOT_FOUND)
                return
            cur_d = dict(existing)

            def val(key, default=None):
                return b[key] if key in b else cur_d.get(key, default)

            origem = str(val("sistema_origem", "SAJPG5")).strip()
            if origem not in SISTEMAS_VALIDOS:
                origem = "SAJPG5"
            cump_mod = str(val("cumprimento_modalidade", "deslocamento")).strip().lower()
            if cump_mod not in UFESP_MODALIDADES:
                cump_mod = "deslocamento"
            ufesp_qtd = to_float(b["ufesp_qtd"], ufesp_qtd_for(cump_mod)) if "ufesp_qtd" in b else ufesp_qtd_for(cump_mod)

            cdm_status = str(val("cdm_status", "rascunho")).strip()
            if cdm_status not in CDM_STATUS_VALIDOS:
                cdm_status = "rascunho"
            cdm_enviado_em = (str(val("cdm_enviado_em") or "")).strip() or None
            if cdm_status in ("enviado", "retificado") and (cdm_status != cur_d.get("cdm_status") or not cdm_enviado_em):
                cdm_enviado_em = datetime.now().strftime("%Y-%m-%d %H:%M")

            jg = to_bool_int(val("justica_gratuita", 0))
            fazenda = to_bool_int(val("fazenda", 0))
            devolucao_data = (str(val("devolucao_data") or "")).strip() or None
            devolvido = to_bool_int(val("devolvido", 0))
            if devolucao_data and not devolvido and "devolvido" not in b:
                devolvido = 1

            resultado = str(val("resultado", "pendente"))
            if resultado not in ("pendente", "positiva", "negativa"):
                resultado = "pendente"

            situacao = str(val("situacao", "")).strip() or ("Cumprido" if devolvido else "Aguardando Cumprimento")

            conn.execute(
                """
                UPDATE mandados SET
                    mandado_num=?, processo=?, processo_saj=?, processo_meio=?,
                    autor=?, reu=?, cpf=?, telefone_reu=?, acao=?, tipo_acao=?,
                    competencia=?, vara=?, zona=?, juiz=?, carga_data=?, vencimento_data=?,
                    audiencia_data=?, finalidade=?, classificacao=?, forma_pagamento=?,
                    justica_gratuita=?, fazenda=?, endereco=?, bairro=?, km=?,
                    local_atribuido=?, escritorio_adv=?, advogado=?, fone_adv=?, email_adv=?,
                    bem=?, depositario=?, data_penhora=?, situacao=?, devolvido=?,
                    devolvido_hoje=?, arquivado_mapa=?,
                    sistema_origem=?, cdm_status=?, cdm_enviado_em=?, cdm_motivo_devolucao=?,
                    cumprimento_modalidade=?, ufesp_qtd=?,
                    nivel_sigilo=?, testemunha_protegida=?, endereco_status=?,
                    atualizado_em=datetime('now','localtime')
                WHERE id=?
                """,
                (
                    val("mandado_num", ""), val("processo", ""), val("processo_saj", ""), val("processo_meio", ""),
                    val("autor", ""), val("reu", ""), val("cpf", ""), val("telefone_reu", ""),
                    val("acao", ""), val("tipo_acao", ""), val("competencia", ""), val("vara", ""),
                    val("zona", ""), val("juiz", ""),
                    (str(val("carga_data") or "")).strip() or None,
                    (str(val("vencimento_data") or "")).strip() or None,
                    (str(val("audiencia_data") or "")).strip() or None,
                    val("finalidade", ""), val("classificacao", ""), val("forma_pagamento", ""),
                    jg, fazenda, val("endereco", ""), val("bairro", ""),
                    to_float(val("km"), 0.0) if val("km") not in (None, "") else None,
                    val("local_atribuido", ""), val("escritorio_adv", ""), val("advogado", ""),
                    val("fone_adv", ""), val("email_adv", ""), val("bem", ""), val("depositario", ""),
                    (str(val("data_penhora") or "")).strip() or None,
                    situacao, devolvido,
                    to_bool_int(val("devolvido_hoje", 0)),
                    to_bool_int(val("arquivado_mapa", 0)),
                    origem, cdm_status, cdm_enviado_em,
                    val("cdm_motivo_devolucao", ""),
                    cump_mod, ufesp_qtd,
                    max(0, min(5, to_int(val("nivel_sigilo", 0), 0))),
                    to_bool_int(val("testemunha_protegida", 0)),
                    "inativo" if str(val("endereco_status", "ativo")).strip().lower() == "inativo" else "ativo",
                    mid,
                ),
            )

            num_atos = max(0, to_int(val("num_atos", 1), 1))
            litros = max(0.0, to_float(val("litros_gasolina", 0), 0.0))
            p_ato = max(0.0, to_float(val("preco_ato", 0), 0.0))
            p_gas = max(0.0, to_float(val("preco_gasolina", 0), 0.0))
            data_cumprimento = (str(val("data_cumprimento") or "")).strip() or None

            conn.execute(
                """
                UPDATE certidoes SET
                    diligencia_valor=?, devolucao_data=?, data_cumprimento=?,
                    procedimento=?, justificativa=?,
                    resultado=?, ninguem_residencia=?, num_atos=?, litros_gasolina=?,
                    preco_ato=?, preco_gasolina=?, atualizado_em=datetime('now','localtime')
                WHERE mandado_id=?
                """,
                (
                    to_float(val("diligencia_valor", 0)), devolucao_data, data_cumprimento,
                    val("procedimento", ""), val("justificativa", ""), resultado,
                    to_bool_int(val("ninguem_residencia", 0)),
                    num_atos, litros, p_ato, p_gas, mid,
                ),
            )

            val_ban = to_float(val("valor_banespa", 0))
            val_cx = to_float(val("valor_caixa", 0))
            modo = b.get("modo_calculo") or cfg.get("modo_calculo") or "ufesp"
            ufesp_val = float(cfg.get("ufesp_valor") or 38.42)
            val_correto, falta, resta = recalc_valores(
                num_atos, litros, p_ato, p_gas, val_ban, val_cx, jg,
                modo_calculo=modo, ufesp_valor=ufesp_val, ufesp_qtd=ufesp_qtd,
            )

            conn.execute(
                """
                UPDATE guias_pagamentos SET
                    num_guia=?, valor_guia=?, valor_banespa=?, valor_caixa=?,
                    banespa=?, caixa=?, guia_paga=?, pagto_parcial=?, pagto_correto=?,
                    margeado=?, margeado_pago=?, diligencia_completa=?,
                    valor_a_receber=?, falta=?, resta=?, atualizado_em=datetime('now','localtime')
                WHERE mandado_id=?
                """,
                (
                    val("num_guia", ""), to_float(val("valor_guia", 0)), val_ban, val_cx,
                    to_bool_int(val("banespa", 0)), to_bool_int(val("caixa", 0)),
                    to_bool_int(val("guia_paga", 0)), to_bool_int(val("pagto_parcial", 0)),
                    to_bool_int(val("pagto_correto", 0)),
                    to_bool_int(val("margeado", 1 if falta > 0 else 0)),
                    to_bool_int(val("margeado_pago", 0)),
                    to_bool_int(val("diligencia_completa", 0)),
                    val_correto, falta, resta, mid,
                ),
            )
            conn.commit()
            updated = conn.execute(SELECT_MANDADO_BASE + " WHERE m.id = ?", (mid,)).fetchone()
            self.send_json(enrich_row(updated, cfg))
        finally:
            conn.close()

    def handle_delete_mandado(self, mid):
        conn = get_conn()
        try:
            cur = conn.execute("DELETE FROM mandados WHERE id = ?", (mid,))
            conn.commit()
            if cur.rowcount == 0:
                self.send_json({"erro": "Mandado não encontrado"}, HTTPStatus.NOT_FOUND)
                return
            self.send_json({"ok": True, "id": mid})
        finally:
            conn.close()

    def handle_lote(self, b):
        ids = [int(i) for i in b.get("ids", []) if str(i).isdigit()]
        if not ids:
            self.send_json({"erro": "Nenhum mandado selecionado"}, HTTPStatus.BAD_REQUEST)
            return

        procedimento = b.get("procedimento")
        justificativa = b.get("justificativa")
        resultado = b.get("resultado")
        num_atos = b.get("num_atos")
        devolucao_data = (b.get("devolucao_data") or "").strip() or None
        marcar_devolvido = to_bool_int(b.get("marcar_devolvido", 0))
        marcar_devolvido_hoje = to_bool_int(b.get("marcar_devolvido_hoje", 0))
        cdm_status = (b.get("cdm_status") or "").strip()
        sistema_origem = (b.get("sistema_origem") or "").strip()

        conn = get_conn()
        try:
            now_ts = datetime.now().strftime("%Y-%m-%d %H:%M")
            for mid in ids:
                if procedimento is not None and str(procedimento).strip() != "":
                    conn.execute("UPDATE certidoes SET procedimento=?, atualizado_em=datetime('now','localtime') WHERE mandado_id=?", (procedimento, mid))
                if justificativa is not None and str(justificativa).strip() != "":
                    conn.execute("UPDATE certidoes SET justificativa=?, atualizado_em=datetime('now','localtime') WHERE mandado_id=?", (justificativa, mid))
                if resultado in ("positiva", "negativa", "pendente"):
                    conn.execute("UPDATE certidoes SET resultado=?, atualizado_em=datetime('now','localtime') WHERE mandado_id=?", (resultado, mid))
                    if resultado == "positiva":
                        conn.execute("UPDATE mandados SET situacao='Cumprido - Ato positivo' WHERE id=?", (mid,))
                    elif resultado == "negativa":
                        conn.execute("UPDATE mandados SET situacao='Cumprido - Ato negativo' WHERE id=?", (mid,))
                if num_atos is not None and str(num_atos) != "":
                    conn.execute("UPDATE certidoes SET num_atos=?, atualizado_em=datetime('now','localtime') WHERE mandado_id=?", (max(0, to_int(num_atos, 1)), mid))
                if devolucao_data:
                    conn.execute("UPDATE certidoes SET devolucao_data=?, atualizado_em=datetime('now','localtime') WHERE mandado_id=?", (devolucao_data, mid))
                if marcar_devolvido:
                    conn.execute("UPDATE mandados SET devolvido=1, atualizado_em=datetime('now','localtime') WHERE id=?", (mid,))
                if marcar_devolvido_hoje:
                    conn.execute("UPDATE mandados SET devolvido_hoje=1, atualizado_em=datetime('now','localtime') WHERE id=?", (mid,))
                if cdm_status in CDM_STATUS_VALIDOS:
                    if cdm_status in ("enviado", "retificado"):
                        conn.execute("UPDATE mandados SET cdm_status=?, cdm_enviado_em=?, atualizado_em=datetime('now','localtime') WHERE id=?", (cdm_status, now_ts, mid))
                    else:
                        conn.execute("UPDATE mandados SET cdm_status=?, atualizado_em=datetime('now','localtime') WHERE id=?", (cdm_status, mid))
                if sistema_origem in SISTEMAS_VALIDOS:
                    conn.execute("UPDATE mandados SET sistema_origem=?, atualizado_em=datetime('now','localtime') WHERE id=?", (sistema_origem, mid))
            conn.commit()
            self.send_json({"ok": True, "atualizados": len(ids)})
        finally:
            conn.close()

    def handle_devolver_sem_cumprimento(self, mid, b):
        motivo = str(b.get("motivo") or "").strip()
        if not motivo:
            self.send_json({"erro": "Informe o motivo da devolução sem cumprimento."}, HTTPStatus.BAD_REQUEST)
            return
        if len(motivo) > 255:
            self.send_json({"erro": "O motivo deve ter no máximo 255 caracteres (padrão Infoeproc 177)."}, HTTPStatus.BAD_REQUEST)
            return
        conn = get_conn()
        try:
            cfg = get_cfg(conn)
            exists = conn.execute("SELECT id FROM mandados WHERE id = ?", (mid,)).fetchone()
            if not exists:
                self.send_json({"erro": "Mandado não encontrado"}, HTTPStatus.NOT_FOUND)
                return
            conn.execute(
                """
                UPDATE mandados SET
                    situacao='Devolvido sem cumprimento',
                    devolvido=1,
                    devolvido_hoje=1,
                    cdm_status='rascunho',
                    atualizado_em=datetime('now','localtime')
                WHERE id=?
                """,
                (mid,),
            )
            conn.execute(
                """
                UPDATE certidoes SET
                    sem_cumprimento=1,
                    motivo_sem_cumprimento=?,
                    resultado='pendente',
                    data_cumprimento=NULL,
                    devolucao_data=?,
                    atualizado_em=datetime('now','localtime')
                WHERE mandado_id=?
                """,
                (motivo, date.today().isoformat(), mid),
            )
            conn.commit()
            row = conn.execute(SELECT_MANDADO_BASE + " WHERE m.id = ?", (mid,)).fetchone()
            self.send_json(enrich_row(row, cfg))
        finally:
            conn.close()

    def handle_cdm_status(self, b):
        ids = [int(i) for i in b.get("ids", []) if str(i).isdigit()]
        status = str(b.get("cdm_status") or "").strip()
        motivo = str(b.get("motivo") or "").strip()
        if not ids or status not in CDM_STATUS_VALIDOS:
            self.send_json({"erro": "IDs ou status CDM inválidos"}, HTTPStatus.BAD_REQUEST)
            return
        conn = get_conn()
        try:
            now_ts = datetime.now().strftime("%Y-%m-%d %H:%M")
            qmarks = ",".join("?" for _ in ids)
            if status in ("enviado", "retificado"):
                conn.execute(
                    f"UPDATE mandados SET cdm_status=?, cdm_enviado_em=?, atualizado_em=datetime('now','localtime') WHERE id IN ({qmarks})",
                    [status, now_ts] + ids,
                )
            elif status == "devolvido_central":
                conn.execute(
                    f"UPDATE mandados SET cdm_status=?, cdm_motivo_devolucao=?, arquivado_mapa=0, atualizado_em=datetime('now','localtime') WHERE id IN ({qmarks})",
                    [status, motivo] + ids,
                )
            elif status == "aprovado":
                conn.execute(
                    f"UPDATE mandados SET cdm_status=?, arquivado_mapa=1, atualizado_em=datetime('now','localtime') WHERE id IN ({qmarks})",
                    [status] + ids,
                )
            else:
                conn.execute(
                    f"UPDATE mandados SET cdm_status=?, atualizado_em=datetime('now','localtime') WHERE id IN ({qmarks})",
                    [status] + ids,
                )
            conn.commit()
            self.send_json({"ok": True, "atualizados": len(ids), "cdm_status": status, "cdm_enviado_em": now_ts if status in ("enviado", "retificado") else None})
        finally:
            conn.close()

    def handle_cdm_auditoria(self, qs):
        incluir_arq = qs.get("incluir_arquivados", ["0"])[0] in ("1", "true", "sim")
        conn = get_conn()
        try:
            cfg = get_cfg(conn)
            sql = SELECT_MANDADO_BASE + ("" if incluir_arq else " WHERE m.arquivado_mapa = 0") + " ORDER BY m.id DESC"
            items = []
            erros = 0
            avisos = 0
            for r in conn.execute(sql).fetchall():
                d = enrich_row(r, cfg)
                if d["alertas"]:
                    items.append(d)
                    erros += d["qtd_erros"]
                    avisos += d["qtd_avisos"]
            self.send_json({
                "total_com_alerta": len(items),
                "total_erros": erros,
                "total_avisos": avisos,
                "items": items,
            })
        finally:
            conn.close()

    def handle_limpar_devolvidos_hoje(self):
        conn = get_conn()
        try:
            cur = conn.execute("UPDATE mandados SET devolvido_hoje = 0 WHERE devolvido_hoje = 1")
            conn.commit()
            self.send_json({"ok": True, "limpos": cur.rowcount})
        finally:
            conn.close()

    def handle_mapa(self, tipo, qs):
        incluir_arq = qs.get("incluir_arquivados", ["0"])[0] in ("1", "true", "sim")
        mes = qs.get("mes", [""])[0].strip() or None
        origem = qs.get("origem", [""])[0].strip() or None
        sql, params = build_mapa_query(tipo, incluir_arq, mes, origem)
        if not sql:
            self.send_json({"erro": "Tipo de mapa inválido"}, HTTPStatus.BAD_REQUEST)
            return
        conn = get_conn()
        try:
            cfg = get_cfg(conn)
            rows = [enrich_row(r, cfg) for r in conn.execute(sql, params).fetchall()]
            total_atos = sum(int(r.get("num_atos") or 0) for r in rows)
            total_valor = round(sum(float(r.get("valor_a_receber") or 0.0) for r in rows), 2)
            total_falta = round(sum(float(r.get("falta") or 0.0) for r in rows), 2)
            total_ufesp = round(sum(float(r.get("ufesp_qtd") or 0.0) for r in rows), 2)
            total_erros = sum(int(r.get("qtd_erros") or 0) for r in rows)
            total_avisos = sum(int(r.get("qtd_avisos") or 0) for r in rows)
            self.send_json({
                "tipo": tipo,
                "items": rows,
                "resumo": {
                    "quantidade": len(rows),
                    "total_atos": total_atos,
                    "total_valor": total_valor,
                    "total_falta": total_falta,
                    "total_ufesp": total_ufesp,
                    "total_erros": total_erros,
                    "total_avisos": total_avisos,
                },
                "oficial": cfg,
                "proxima_janela_cdm": proxima_janela_cdm(),
            })
        finally:
            conn.close()

    def handle_mapa_csv(self, tipo, qs):
        incluir_arq = qs.get("incluir_arquivados", ["0"])[0] in ("1", "true", "sim")
        mes = qs.get("mes", [""])[0].strip() or None
        origem = qs.get("origem", [""])[0].strip() or None
        sql, params = build_mapa_query(tipo, incluir_arq, mes, origem)
        if not sql:
            self.send_json({"erro": "Tipo de mapa inválido"}, HTTPStatus.BAD_REQUEST)
            return
        conn = get_conn()
        try:
            cfg = get_cfg(conn)
            rows = [enrich_row(r, cfg) for r in conn.execute(sql, params).fetchall()]
            buf = io.StringIO()
            buf.write("\ufeff")
            writer = csv.writer(buf, delimiter=";")
            writer.writerow([
                "ID Seq", "Origem", "Status CDM", "Enviado CDM", "Processo", "SAJ",
                "Nº Mandado (SEEU)", "Carga", "Devolução", "Autor", "Réu",
                "Endereço", "Bairro", "Resultado", "Atos", "Modalidade", "UFESPs",
                "Valor a Receber", "Guia/GRD", "Falta", "Alertas Anti-Devolução", "Justificativa"
            ])
            for r in rows:
                alertas_txt = " | ".join(a["msg"] for a in (r.get("alertas") or []))
                writer.writerow([
                    r.get("cdm_seq_id") or r.get("id") or "",
                    r.get("sistema_origem") or "SAJPG5",
                    r.get("cdm_status_label") or "",
                    r.get("cdm_enviado_em") or "",
                    r.get("processo") or "",
                    r.get("processo_saj") or "",
                    r.get("mandado_num") or "",
                    r.get("carga_data") or "",
                    r.get("devolucao_data") or "",
                    r.get("autor") or "",
                    r.get("reu") or "",
                    r.get("endereco") or "",
                    r.get("bairro") or "",
                    r.get("resultado") or "",
                    r.get("num_atos") or 0,
                    r.get("cumprimento_modalidade") or "deslocamento",
                    f"{float(r.get('ufesp_qtd') or 0):.1f}".replace(".", ","),
                    f"{float(r.get('valor_a_receber') or 0):.2f}".replace(".", ","),
                    r.get("num_guia") or "",
                    f"{float(r.get('falta') or 0):.2f}".replace(".", ","),
                    alertas_txt,
                    r.get("justificativa") or "",
                ])
            data = buf.getvalue().encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="mapa_cdm_{tipo}_{date.today().isoformat()}.csv"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        finally:
            conn.close()

    def handle_arquivar_mapa(self, tipo, b):
        ids = [int(i) for i in b.get("ids", []) if str(i).isdigit()]
        conn = get_conn()
        try:
            if ids:
                qmarks = ",".join("?" for _ in ids)
                cur = conn.execute(f"UPDATE mandados SET arquivado_mapa = 1, cdm_status = 'aprovado', atualizado_em = datetime('now','localtime') WHERE id IN ({qmarks})", ids)
            else:
                sql, params = build_mapa_query(tipo, incluir_arquivados=False)
                if not sql:
                    self.send_json({"erro": "Tipo inválido"}, HTTPStatus.BAD_REQUEST)
                    return
                target_ids = [r["id"] for r in conn.execute(sql, params).fetchall()]
                if not target_ids:
                    self.send_json({"ok": True, "arquivados": 0})
                    return
                qmarks = ",".join("?" for _ in target_ids)
                cur = conn.execute(f"UPDATE mandados SET arquivado_mapa = 1, cdm_status = 'aprovado', atualizado_em = datetime('now','localtime') WHERE id IN ({qmarks})", target_ids)
            conn.commit()
            self.send_json({"ok": True, "arquivados": cur.rowcount})
        finally:
            conn.close()

    def handle_desarquivar_mapa(self, b):
        ids = [int(i) for i in b.get("ids", []) if str(i).isdigit()]
        if not ids:
            self.send_json({"erro": "Nenhum registro informado"}, HTTPStatus.BAD_REQUEST)
            return
        conn = get_conn()
        try:
            qmarks = ",".join("?" for _ in ids)
            cur = conn.execute(f"UPDATE mandados SET arquivado_mapa = 0, cdm_status = 'retificado', atualizado_em = datetime('now','localtime') WHERE id IN ({qmarks})", ids)
            conn.commit()
            self.send_json({"ok": True, "desarquivados": cur.rowcount})
        finally:
            conn.close()

    def handle_list_modelos(self):
        conn = get_conn()
        try:
            rows = [row_to_dict(r) for r in conn.execute("SELECT * FROM modelos_documentos ORDER BY padrao DESC, categoria, titulo").fetchall()]
            self.send_json({"items": rows})
        finally:
            conn.close()

    def handle_create_modelo(self, b):
        titulo = (b.get("titulo") or "").strip()
        corpo = b.get("corpo") or ""
        if not titulo:
            self.send_json({"erro": "Título obrigatório"}, HTTPStatus.BAD_REQUEST)
            return
        codigo = re.sub(r"[^A-Z0-9]+", "_", titulo.upper()).strip("_")[:40] + "_" + datetime.now().strftime("%H%M%S")
        conn = get_conn()
        try:
            cur = conn.execute(
                "INSERT INTO modelos_documentos (codigo, titulo, categoria, corpo, padrao) VALUES (?, ?, ?, ?, 0)",
                (codigo, titulo, b.get("categoria") or "Certidão", corpo),
            )
            conn.commit()
            row = row_to_dict(conn.execute("SELECT * FROM modelos_documentos WHERE id=?", (cur.lastrowid,)).fetchone())
            self.send_json(row, HTTPStatus.CREATED)
        finally:
            conn.close()

    def handle_update_modelo(self, mid, b):
        conn = get_conn()
        try:
            cur = conn.execute(
                "UPDATE modelos_documentos SET titulo=?, categoria=?, corpo=?, atualizado_em=datetime('now','localtime') WHERE id=?",
                (b.get("titulo", ""), b.get("categoria", "Certidão"), b.get("corpo", ""), mid),
            )
            conn.commit()
            if cur.rowcount == 0:
                self.send_json({"erro": "Modelo não encontrado"}, HTTPStatus.NOT_FOUND)
                return
            row = row_to_dict(conn.execute("SELECT * FROM modelos_documentos WHERE id=?", (mid,)).fetchone())
            self.send_json(row)
        finally:
            conn.close()

    def handle_delete_modelo(self, mid):
        conn = get_conn()
        try:
            conn.execute("DELETE FROM modelos_documentos WHERE id=?", (mid,))
            conn.commit()
            self.send_json({"ok": True})
        finally:
            conn.close()

    def handle_list_ruas(self):
        conn = get_conn()
        try:
            rows = [row_to_dict(r) for r in conn.execute("SELECT * FROM rotas_ruas ORDER BY rua ASC, id DESC").fetchall()]
            self.send_json({"items": rows})
        finally:
            conn.close()

    def handle_create_rua(self, b):
        rua = (b.get("rua") or "").strip()
        if not rua:
            self.send_json({"erro": "Nome da rua/local obrigatório"}, HTTPStatus.BAD_REQUEST)
            return
        conn = get_conn()
        try:
            cur = conn.execute(
                "INSERT INTO rotas_ruas (rua, parte, certidao) VALUES (?, ?, ?)",
                (rua, b.get("parte", ""), b.get("certidao", "")),
            )
            conn.commit()
            row = row_to_dict(conn.execute("SELECT * FROM rotas_ruas WHERE id=?", (cur.lastrowid,)).fetchone())
            self.send_json(row, HTTPStatus.CREATED)
        finally:
            conn.close()

    def handle_update_rua(self, rid, b):
        conn = get_conn()
        try:
            conn.execute(
                "UPDATE rotas_ruas SET rua=?, parte=?, certidao=? WHERE id=?",
                (b.get("rua", ""), b.get("parte", ""), b.get("certidao", ""), rid),
            )
            conn.commit()
            row = row_to_dict(conn.execute("SELECT * FROM rotas_ruas WHERE id=?", (rid,)).fetchone())
            self.send_json(row)
        finally:
            conn.close()

    def handle_delete_rua(self, rid):
        conn = get_conn()
        try:
            conn.execute("DELETE FROM rotas_ruas WHERE id=?", (rid,))
            conn.commit()
            self.send_json({"ok": True})
        finally:
            conn.close()

    def handle_get_config(self):
        conn = get_conn()
        try:
            self.send_json(get_cfg(conn))
        finally:
            conn.close()

    def handle_setup(self, b):
        nome = str(b.get("nome_oficial") or "").strip()
        matricula = str(b.get("matricula") or "").strip()
        comarca = str(b.get("comarca") or "").strip()
        if not nome or not matricula or not comarca:
            self.send_json({"erro": "Preencha Nome completo, Matrícula TJSP e Cidade / Comarca."}, HTTPStatus.BAD_REQUEST)
            return
        conn = get_conn()
        try:
            ufesp_val = max(0.0, to_float(b.get("ufesp_valor", 38.42), 38.42))
            conn.execute(
                """
                UPDATE configuracoes_oficial SET
                    nome_oficial=?, comarca=?, rg=?, matricula=?, n_conta=?,
                    endereco_oficial=?, lotacao=?, ufesp_valor=?, modo_calculo='ufesp',
                    setup_concluido=1, atualizado_em=datetime('now','localtime')
                WHERE id = 1
                """,
                (
                    nome,
                    comarca,
                    str(b.get("rg") or "").strip(),
                    matricula,
                    str(b.get("n_conta") or "").strip(),
                    str(b.get("endereco_oficial") or "").strip(),
                    str(b.get("lotacao") or "").strip(),
                    ufesp_val,
                ),
            )
            conn.commit()
            self.send_json(get_cfg(conn))
        finally:
            conn.close()

    def handle_update_config(self, b):
        conn = get_conn()
        try:
            modo = str(b.get("modo_calculo") or "ufesp").strip()
            if modo not in ("ufesp", "legado"):
                modo = "ufesp"
            ufesp_val = max(0.0, to_float(b.get("ufesp_valor", 38.42), 38.42))
            nome = str(b.get("nome_oficial") or "").strip()
            setup_done = 1 if nome else 0
            conn.execute(
                """
                UPDATE configuracoes_oficial SET
                    nome_oficial=?, comarca=?, rg=?, matricula=?, n_conta=?,
                    endereco_oficial=?, lotacao=?,
                    preco_ato=?, preco_gasolina=?, ufesp_valor=?, modo_calculo=?,
                    setup_concluido=?,
                    atualizado_em=datetime('now','localtime')
                WHERE id = 1
                """,
                (
                    nome,
                    str(b.get("comarca") or "").strip(),
                    str(b.get("rg") or "").strip(),
                    str(b.get("matricula") or "").strip(),
                    str(b.get("n_conta") or "").strip(),
                    str(b.get("endereco_oficial") or "").strip(),
                    str(b.get("lotacao") or "").strip(),
                    to_float(b.get("preco_ato", 0)),
                    to_float(b.get("preco_gasolina", 0)),
                    ufesp_val,
                    modo,
                    setup_done,
                ),
            )
            conn.commit()
            self.send_json(get_cfg(conn))
        finally:
            conn.close()

    def handle_importar(self, b):
        linhas = b.get("rows", [])
        origem_imp = (b.get("origem") or "Central (CSV/Colagem)").strip()
        sistema_padrao = str(b.get("sistema_origem") or "SAJPG5").strip()
        if sistema_padrao not in SISTEMAS_VALIDOS:
            sistema_padrao = "SAJPG5"
        if not isinstance(linhas, list) or not linhas:
            self.send_json({"erro": "Nenhuma linha recebida para importar"}, HTTPStatus.BAD_REQUEST)
            return

        conn = get_conn()
        try:
            cfg = get_cfg(conn)
            p_ato_def = float(cfg.get("preco_ato") or 0.0)
            p_gas_def = float(cfg.get("preco_gasolina") or 0.0)
            ufesp_val = float(cfg.get("ufesp_valor") or 38.42)
            local_def = cfg.get("nome_oficial", "")
            inseridos = 0
            duplicados = 0

            for r in linhas:
                proc = str(r.get("processo") or "").strip()
                saj = str(r.get("processo_saj") or "").strip()
                mand = str(r.get("mandado_num") or "").strip()
                if not any([proc, saj, r.get("autor"), r.get("reu"), r.get("endereco")]):
                    continue

                if proc or saj:
                    dup = conn.execute(
                        "SELECT id FROM mandados WHERE (processo != '' AND processo = ?) AND (processo_saj = ? OR ? = '') AND COALESCE(mandado_num, '') = ?",
                        (proc, saj, saj, mand),
                    ).fetchone()
                    if dup:
                        duplicados += 1
                        continue

                forma = str(r.get("forma_pagamento") or "").strip()
                jg = 1 if ("gratu" in forma.lower() or not forma) else 0
                fazenda = 1 if "fazenda" in forma.lower() else 0
                sis = str(r.get("sistema_origem") or sistema_padrao).strip()
                if sis not in SISTEMAS_VALIDOS:
                    sis = sistema_padrao
                seq_id = next_seq_id(conn)

                cur = conn.execute(
                    """
                    INSERT INTO mandados (
                        mandado_num, processo, processo_saj, processo_meio, autor, reu,
                        endereco, bairro, carga_data, vencimento_data, audiencia_data,
                        finalidade, classificacao, forma_pagamento, justica_gratuita,
                        fazenda, local_atribuido, vara, zona, juiz, acao, tipo_acao,
                        competencia, situacao, sistema_origem, cdm_status, cdm_seq_id,
                        cumprimento_modalidade, ufesp_qtd
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'rascunho', ?, 'deslocamento', 3.0)
                    """,
                    (
                        mand, proc, saj, r.get("processo_meio", ""),
                        r.get("autor", ""), r.get("reu", ""),
                        r.get("endereco", ""), r.get("bairro", ""),
                        r.get("carga_data") or date.today().isoformat(),
                        r.get("vencimento_data") or None,
                        r.get("audiencia_data") or None,
                        r.get("finalidade", ""),
                        r.get("classificacao", ""),
                        forma or "Justiça Gratuita",
                        jg, fazenda,
                        r.get("local_atribuido") or local_def,
                        r.get("vara", ""), r.get("zona", ""), r.get("juiz", ""),
                        r.get("acao", ""), r.get("tipo_acao", ""),
                        r.get("competencia", ""),
                        r.get("situacao") or "Aguardando Cumprimento",
                        sis, seq_id,
                    ),
                )
                mid = cur.lastrowid
                conn.execute(
                    "INSERT INTO certidoes (mandado_id, preco_ato, preco_gasolina, num_atos) VALUES (?, ?, ?, 1)",
                    (mid, p_ato_def, p_gas_def),
                )
                conn.execute(
                    "INSERT INTO guias_pagamentos (mandado_id, valor_a_receber) VALUES (?, ?)",
                    (mid, round(3.0 * ufesp_val, 2)),
                )
                inseridos += 1

            conn.execute(
                "INSERT INTO importacoes_log (origem, total_linhas, inseridos, duplicados, observacoes) VALUES (?, ?, ?, ?, ?)",
                (origem_imp, len(linhas), inseridos, duplicados, f"Importação via assistente web ({sistema_padrao})"),
            )
            conn.commit()
            self.send_json({"ok": True, "inseridos": inseridos, "duplicados": duplicados, "total": len(linhas)})
        finally:
            conn.close()

    def handle_list_importacoes(self):
        conn = get_conn()
        try:
            rows = [row_to_dict(r) for r in conn.execute("SELECT * FROM importacoes_log ORDER BY id DESC LIMIT 20").fetchall()]
            self.send_json({"items": rows})
        finally:
            conn.close()

    def handle_backup(self):
        if not os.path.isfile(DB_PATH):
            self.send_json({"erro": "Banco não encontrado"}, HTTPStatus.NOT_FOUND)
            return
        with open(DB_PATH, "rb") as f:
            data = f.read()
        fname = f"oficijus_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main():
    if not os.path.isfile(DB_PATH):
        print(f"AVISO: Banco não encontrado em {DB_PATH}. Execute migrate.py primeiro.")
        sys.exit(1)

    server = ThreadingHTTPServer((HOST, PORT), OficijusHandler)
    url = f"http://{HOST}:{PORT}"
    print(f"OFICIJUS Moderno (Padrão TJSP 2026) ativo em {url} (somente local)")
    print("Pressione Ctrl+C para encerrar.")
    if os.environ.get("OFICIJUS_NO_BROWSER") != "1":
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrando servidor...")
        server.server_close()


if __name__ == "__main__":
    main()
