(() => {
  "use strict";

  const state = {
    view: "dashboard",
    config: { ufesp_valor: 38.42, modo_calculo: "ufesp" },
    modelos: [],
    ruas: [],
    mandados: [],
    mandadosTotal: 0,
    filters: {
      q: "", status: "", modalidade: "", origem: "", cdm_status: "",
      classificacao: "", resultado: "", filtro: "", arquivado: "", offset: 0, limit: 50,
    },
    selectedIds: new Set(),
    mapaTipo: "jg",
    mapaIncluirArq: false,
    mapaMes: "",
    mapaOrigem: "",
    mapaData: null,
    editingModeloId: null,
    importPreviewRows: [],
  };

  const VIEW_META = {
    dashboard: ["Painel do Dia — TJSP 2026", "Copiloto local da CDM (Controladoria Digital de Mandados) com UFESP"],
    mandados: ["Mandados", "Consulta, origem (SAJPG5 / eproc / SEEU), status CDM e ações em lote"],
    mapas: ["Mapas & Fechamento (CDM)", "Pré-conferência Anti-Devolução, envio à CDM, impressão e CSV"],
    modelos: ["Modelos de Documentos", "Certidões (incl. Remota WhatsApp e SEEU), Autos e Ofícios editáveis"],
    ruas: ["Rotas / Ruas", "Anexo rápido de endereços, partes e observações de certidão"],
    importar: ["Importar Central", "Cole ou envie CSV/TSV de SAJPG5, eproc ou SEEU com proteção contra duplicados"],
    config: ["Configurações do Oficial", "Dados cadastrados uma única vez e referência UFESP 2026"],
  };

  const PLACEHOLDERS = [
    "{{NOME_OFICIAL}}", "{{COMARCA}}", "{{LOTACAO}}", "{{ENDERECO_OFICIAL}}",
    "{{MATRICULA}}", "{{RG}}", "{{N_CONTA}}",
    "{{SISTEMA_ORIGEM}}", "{{CUMPRIMENTO_MODALIDADE}}", "{{UFESP_QTD}}",
    "{{PROCESSO}}", "{{PROCESSO_SAJ}}", "{{MANDADO}}", "{{AUTOR}}", "{{REU}}",
    "{{ACAO}}", "{{TIPO_ACAO}}", "{{VARA}}", "{{ENDERECO}}", "{{BAIRRO}}",
    "{{VENCIMENTO}}", "{{AUDIENCIA}}", "{{FINALIDADE}}", "{{BEM}}", "{{DEPOSITARIO}}",
    "{{PROCEDIMENTO}}", "{{JUSTIFICATIVA}}", "{{NUM_ATOS}}", "{{NUM_GUIA}}", "{{DATA_HOJE}}",
  ];

  const UFESP_QTD_MAP = { deslocamento: 3.0, remoto: 1.0, complementar: 2.0 };
  const CDM_LABEL = {
    rascunho: "Rascunho",
    pronto: "Pronto p/ envio",
    enviado: "Enviado CDM",
    devolvido_central: "Devolvido Central",
    retificado: "Retificado",
    aprovado: "Aprovado",
  };

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  function esc(v) {
    return String(v ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtMoney(v) {
    return Number(v || 0).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
  }

  function fmtDate(iso) {
    if (!iso) return "—";
    const s = String(iso).slice(0, 10);
    if (/^\d{4}-\d{2}-\d{2}$/.test(s)) {
      const [y, m, d] = s.split("-");
      return `${d}/${m}/${y}`;
    }
    return esc(s);
  }

  function todayBR() {
    return new Date().toLocaleDateString("pt-BR", { day: "2-digit", month: "long", year: "numeric" });
  }

  function toast(msg, type = "") {
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = msg;
    $("#toast-container").appendChild(el);
    setTimeout(() => el.remove(), 3500);
  }

  async function api(url, opts = {}) {
    const res = await fetch(url, { headers: { "Content-Type": "application/json" }, ...opts });
    if (!res.ok) {
      let msg = `Erro ${res.status}`;
      try { const d = await res.json(); if (d.erro) msg = d.erro; } catch {}
      throw new Error(msg);
    }
    return res.json();
  }

  function badgeResultado(r) {
    if (r === "positiva") return `<span class="badge badge-success">Positiva</span>`;
    if (r === "negativa") return `<span class="badge badge-danger">Negativa</span>`;
    return `<span class="badge badge-muted">Pendente</span>`;
  }

  function badgeModalidade(m) {
    if (m.justica_gratuita) return `<span class="badge badge-info">JG</span>`;
    if (m.fazenda) return `<span class="badge badge-warning">Fazenda</span>`;
    return `<span class="badge badge-muted">Guia</span>`;
  }

  function badgeOrigem(o) {
    const v = o || "SAJPG5";
    if (v === "eproc") return `<span class="badge badge-eproc">eproc</span>`;
    if (v === "SEEU") return `<span class="badge badge-seeu">SEEU</span>`;
    return `<span class="badge badge-saj">SAJPG5</span>`;
  }

  function badgeCdm(st) {
    const label = CDM_LABEL[st] || st || "Rascunho";
    if (st === "aprovado") return `<span class="badge badge-success">${label}</span>`;
    if (st === "devolvido_central") return `<span class="badge badge-danger">${label}</span>`;
    if (st === "enviado" || st === "retificado") return `<span class="badge badge-info">${label}</span>`;
    if (st === "pronto") return `<span class="badge badge-warning">${label}</span>`;
    return `<span class="badge badge-muted">${label}</span>`;
  }

  function badgeAlertas(m) {
    const errs = m.qtd_erros || 0;
    const warns = m.qtd_avisos || 0;
    if (errs > 0) {
      const tip = (m.alertas || []).map((a) => a.msg).join(" | ");
      return `<span class="badge badge-danger" title="${esc(tip)}">⛔ ${errs} erro(s)</span>`;
    }
    if (warns > 0) {
      const tip = (m.alertas || []).map((a) => a.msg).join(" | ");
      return `<span class="badge badge-warning" title="${esc(tip)}">⚠️ ${warns}</span>`;
    }
    return `<span class="badge badge-success">✓ OK</span>`;
  }

  function switchView(view) {
    state.view = view;
    $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
    $$(".view").forEach((s) => s.classList.toggle("active", s.id === `view-${view}`));
    const [t, sub] = VIEW_META[view] || ["OFICIJUS", ""];
    $("#page-title").textContent = t;
    $("#page-sub").textContent = sub;

    if (view === "dashboard") loadDashboard();
    else if (view === "mandados") loadMandados();
    else if (view === "mapas") loadMapa();
    else if (view === "modelos") loadModelos();
    else if (view === "ruas") loadRuas();
    else if (view === "importar") renderImportar();
    else if (view === "config") loadConfigView();
  }

  // --- Dashboard ---
  async function loadDashboard() {
    const el = $("#view-dashboard");
    el.innerHTML = `<div class="card empty">Carregando indicadores...</div>`;
    try {
      const data = await api("/api/dashboard");
      const k = data.kpis || {};
      if (data.config) state.config = data.config;
      const total = Math.max(1, k.total || 1);

      const bars = (items, cls = "") =>
        (items || [])
          .map(
            (it) => `
          <div class="bar-row">
            <div class="truncate" title="${esc(it.label)}">${esc(it.label)}</div>
            <div class="bar-track"><div class="bar-fill ${cls}" style="width:${Math.max(2, Math.round((it.qtd / total) * 100))}%"></div></div>
            <div style="text-align:right;font-weight:700">${it.qtd}</div>
          </div>`
          )
          .join("");

      const recentRows = (data.recentes || [])
        .map(
          (m) => `
        <tr style="cursor:pointer" data-open-id="${m.id}">
          <td class="mono">${esc(m.processo || m.processo_saj || "—")}</td>
          <td>${badgeOrigem(m.sistema_origem)}</td>
          <td class="truncate" title="${esc(m.reu)}">${esc(m.reu || "—")}</td>
          <td>${badgeCdm(m.cdm_status)}</td>
          <td>${badgeAlertas(m)}</td>
        </tr>`
        )
        .join("");

      const ufesp = Number(k.ufesp_valor || 38.42);

      el.innerHTML = `
        <div class="sync-pill">🕒 Próxima sincronização automática <strong>eproc → CDM</strong>: ${esc(k.proxima_janela_cdm || "07:00 / 19:00")} (janelas fixas 07h e 19h • Infoeproc 78)</div>
        <div class="kpi-grid">
          <button class="kpi-card" data-jump="status:abertos">
            <div class="kpi-label">Em posse do Oficial</div>
            <div class="kpi-value">${k.em_posse || 0}</div>
            <div class="kpi-hint">De ${k.total || 0} registros totais</div>
          </button>
          <button class="kpi-card danger" data-jump="filtro:atrasados">
            <div class="kpi-label">Atrasados</div>
            <div class="kpi-value">${k.atrasados || 0}</div>
            <div class="kpi-hint">Vencimento anterior a hoje</div>
          </button>
          <button class="kpi-card danger" data-jump-mapa="devolvidos_central">
            <div class="kpi-label">Devolvidos pela Central</div>
            <div class="kpi-value">${k.devolvidos_central || 0}</div>
            <div class="kpi-hint">Correção / reenvio CDM</div>
          </button>
          <button class="kpi-card warning" data-jump="filtro:sajpg5_cdm">
            <div class="kpi-label">SAJPG5 p/ lançar na CDM</div>
            <div class="kpi-value">${k.sajpg5_pendente_cdm || 0}</div>
            <div class="kpi-hint">Inserção manual na CDM</div>
          </button>
          <button class="kpi-card warning" data-jump="classificacao:preso,status:abertos">
            <div class="kpi-label">Réu Preso (em aberto)</div>
            <div class="kpi-value">${k.reu_preso_abertos || 0}</div>
            <div class="kpi-hint">Prioridade alta</div>
          </button>
          <button class="kpi-card ${k.alertas_erro > 0 ? "danger" : "success"}" data-jump-mapa="jg">
            <div class="kpi-label">Anti-Devolução (Ativos)</div>
            <div class="kpi-value">${k.alertas_erro || 0}</div>
            <div class="kpi-hint">${k.alertas_aviso || 0} aviso(s) nos não arquivados</div>
          </button>
          <button class="kpi-card info" data-jump-mapa="jg">
            <div class="kpi-label">Mapa JG Pendente</div>
            <div class="kpi-value">${k.mapa_jg_pendente || 0}</div>
            <div class="kpi-hint">${k.devolvidos_hoje || 0} em "Devolvidos Hoje"</div>
          </button>
          <button class="kpi-card" data-view-go="config">
            <div class="kpi-label">UFESP Oficial (${k.modo_calculo === "ufesp" ? "Ativa" : "Legado"})</div>
            <div class="kpi-value" style="font-size:22px">${fmtMoney(ufesp)}</div>
            <div class="kpi-hint">3U: ${fmtMoney(ufesp * 3)} • 1U: ${fmtMoney(ufesp)}</div>
          </button>
        </div>

        <div class="two-col">
          <div class="card">
            <div class="card-title">Distribuição por Situação</div>
            ${bars(data.por_situacao, "")}
          </div>
          <div class="card">
            <div class="card-title">Distribuição por Sistema de Origem</div>
            ${bars(data.por_origem, "info")}
          </div>
        </div>

        <div class="card">
          <div class="card-title">Registros Mais Recentes</div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Processo</th><th>Origem</th><th>Réu / Destinatário</th><th>Status CDM</th><th>Validação</th></tr></thead>
              <tbody>${recentRows || `<tr><td colspan="5" class="empty">Nenhum mandado cadastrado.</td></tr>`}</tbody>
            </table>
          </div>
        </div>
      `;

      $$("[data-jump]", el).forEach((btn) =>
        btn.addEventListener("click", () => {
          Object.assign(state.filters, {
            q: "", status: "", modalidade: "", origem: "", cdm_status: "",
            classificacao: "", resultado: "", filtro: "", arquivado: "", offset: 0,
          });
          btn.dataset.jump.split(",").forEach((pair) => {
            const [key, val] = pair.split(":");
            state.filters[key] = val;
          });
          switchView("mandados");
        })
      );
      $$("[data-jump-mapa]", el).forEach((btn) =>
        btn.addEventListener("click", () => {
          state.mapaTipo = btn.dataset.jumpMapa;
          state.mapaIncluirArq = btn.dataset.jumpMapa === "devolvidos_central";
          switchView("mapas");
        })
      );
      $$("[data-view-go]", el).forEach((btn) => btn.addEventListener("click", () => switchView(btn.dataset.viewGo)));
      $$("[data-open-id]", el).forEach((tr) => tr.addEventListener("click", () => openDrawer(Number(tr.dataset.openId))));
    } catch (e) {
      el.innerHTML = `<div class="card empty">Erro ao carregar painel: ${esc(e.message)}</div>`;
    }
  }

  // --- Mandados ---
  async function loadMandados() {
    const el = $("#view-mandados");
    const f = state.filters;
    const params = new URLSearchParams();
    Object.entries(f).forEach(([k, v]) => {
      if (v !== "" && v !== null && v !== undefined) params.set(k, v);
    });

    const data = await api(`/api/mandados?${params.toString()}`);
    state.mandados = data.items || [];
    state.mandadosTotal = data.total || 0;

    const rows = state.mandados
      .map((m) => {
        const checked = state.selectedIds.has(m.id) ? "checked" : "";
        return `
        <tr>
          <td><input type="checkbox" class="row-check" data-id="${m.id}" ${checked} /></td>
          <td>
            <div class="mono" style="font-weight:600">${esc(m.processo || m.processo_saj || "Sem nº")}</div>
            <div class="muted">#${m.cdm_seq_id || m.id} • ${esc(m.mandado_num ? "Mand. " + m.mandado_num : m.zona || "")}</div>
          </td>
          <td>${badgeOrigem(m.sistema_origem)}<div style="margin-top:4px">${badgeModalidade(m)}</div></td>
          <td>
            <div class="truncate" title="${esc(m.reu)}"><strong>${esc(m.reu || "—")}</strong></div>
            <div class="muted truncate" title="${esc(m.autor)}">${esc(m.autor || "")}</div>
          </td>
          <td>
            <div class="truncate" title="${esc(m.endereco)}">${esc(m.endereco || "—")}</div>
            <div class="muted">${esc(m.bairro || "")}</div>
          </td>
          <td>${badgeCdm(m.cdm_status)}<div class="muted">${m.cdm_enviado_em ? esc(m.cdm_enviado_em.slice(0, 16)) : ""}</div></td>
          <td>${badgeResultado(m.resultado)}</td>
          <td>${badgeAlertas(m)}</td>
          <td>${fmtDate(m.devolucao_data || m.vencimento_data)}</td>
          <td style="white-space:nowrap"><button class="btn btn-secondary btn-sm" data-edit="${m.id}">Abrir</button></td>
        </tr>`;
      })
      .join("");

    const selCount = state.selectedIds.size;
    const from = state.mandadosTotal === 0 ? 0 : f.offset + 1;
    const to = Math.min(state.mandadosTotal, f.offset + f.limit);

    el.innerHTML = `
      <div class="card">
        <div class="toolbar">
          <input type="search" id="f-q" placeholder="Buscar processo, SAJ, mandado SEEU, autor, réu, endereço..." value="${esc(f.q)}" />
          <select id="f-origem">
            <option value="">Origem (todas)</option>
            <option value="SAJPG5" ${f.origem === "SAJPG5" ? "selected" : ""}>SAJPG5</option>
            <option value="eproc" ${f.origem === "eproc" ? "selected" : ""}>eproc</option>
            <option value="SEEU" ${f.origem === "SEEU" ? "selected" : ""}>SEEU</option>
          </select>
          <select id="f-cdm">
            <option value="">Status CDM</option>
            <option value="rascunho" ${f.cdm_status === "rascunho" ? "selected" : ""}>Rascunho</option>
            <option value="pronto" ${f.cdm_status === "pronto" ? "selected" : ""}>Pronto p/ envio</option>
            <option value="enviado" ${f.cdm_status === "enviado" ? "selected" : ""}>Enviado CDM</option>
            <option value="devolvido_central" ${f.cdm_status === "devolvido_central" ? "selected" : ""}>Devolvido Central</option>
            <option value="retificado" ${f.cdm_status === "retificado" ? "selected" : ""}>Retificado</option>
            <option value="aprovado" ${f.cdm_status === "aprovado" ? "selected" : ""}>Aprovado</option>
          </select>
          <select id="f-status">
            <option value="">Posse (todos)</option>
            <option value="abertos" ${f.status === "abertos" ? "selected" : ""}>Em posse</option>
            <option value="devolvidos" ${f.status === "devolvidos" ? "selected" : ""}>Devolvidos</option>
          </select>
          <select id="f-modalidade">
            <option value="">Modalidade</option>
            <option value="jg" ${f.modalidade === "jg" ? "selected" : ""}>Justiça Gratuita</option>
            <option value="fazenda" ${f.modalidade === "fazenda" ? "selected" : ""}>Fazenda</option>
            <option value="paga" ${f.modalidade === "paga" ? "selected" : ""}>Guia / Paga</option>
          </select>
          <select id="f-filtro">
            <option value="">Atalhos</option>
            <option value="atrasados" ${f.filtro === "atrasados" ? "selected" : ""}>Atrasados</option>
            <option value="sajpg5_cdm" ${f.filtro === "sajpg5_cdm" ? "selected" : ""}>SAJPG5 p/ lançar CDM</option>
            <option value="devolvidos_central" ${f.filtro === "devolvidos_central" ? "selected" : ""}>Devolvidos pela Central</option>
            <option value="devolvidos_hoje" ${f.filtro === "devolvidos_hoje" ? "selected" : ""}>Devolvidos hoje</option>
            <option value="margeados" ${f.filtro === "margeados" ? "selected" : ""}>Margeados / Falta</option>
          </select>
          <button class="btn btn-primary btn-sm" id="btn-filtrar">Filtrar</button>
          <button class="btn btn-ghost btn-sm" id="btn-limpar-filtros">Limpar</button>
        </div>

        ${
          selCount > 0
            ? `<div class="bulk-bar">
                <div><strong>${selCount}</strong> mandado(s) selecionado(s)</div>
                <div style="display:flex;gap:8px;flex-wrap:wrap">
                  <button class="btn btn-primary btn-sm" id="btn-abrir-lote">✍️ Certificar / Atualizar em Lote</button>
                  <button class="btn btn-success btn-sm" id="btn-lote-cdm-enviado">🏛️ Marcar Enviados à CDM</button>
                  <button class="btn btn-secondary btn-sm" id="btn-desmarcar-lote">Desmarcar</button>
                </div>
              </div>`
            : ""
        }

        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th style="width:32px"><input type="checkbox" id="check-all" /></th>
                <th>Processo / ID</th>
                <th>Origem</th>
                <th>Réu / Autor</th>
                <th>Endereço</th>
                <th>Status CDM</th>
                <th>Certidão</th>
                <th>Anti-Dev.</th>
                <th>Data</th>
                <th></th>
              </tr>
            </thead>
            <tbody>${rows || `<tr><td colspan="10" class="empty">Nenhum mandado encontrado com esses filtros.</td></tr>`}</tbody>
          </table>
        </div>

        <div class="pagination">
          <div>Exibindo <strong>${from}–${to}</strong> de <strong>${state.mandadosTotal}</strong></div>
          <div style="display:flex;gap:6px">
            <button class="btn btn-secondary btn-sm" id="pg-prev" ${f.offset <= 0 ? "disabled" : ""}>← Anterior</button>
            <button class="btn btn-secondary btn-sm" id="pg-next" ${f.offset + f.limit >= state.mandadosTotal ? "disabled" : ""}>Próxima →</button>
          </div>
        </div>
      </div>
    `;

    const applyFilters = () => {
      state.filters.q = $("#f-q").value.trim();
      state.filters.origem = $("#f-origem").value;
      state.filters.cdm_status = $("#f-cdm").value;
      state.filters.status = $("#f-status").value;
      state.filters.modalidade = $("#f-modalidade").value;
      state.filters.filtro = $("#f-filtro").value;
      state.filters.offset = 0;
      loadMandados();
    };
    $("#btn-filtrar").addEventListener("click", applyFilters);
    $("#f-q").addEventListener("keydown", (e) => { if (e.key === "Enter") applyFilters(); });
    ["f-origem", "f-cdm", "f-status", "f-modalidade", "f-filtro"].forEach((id) =>
      $(`#${id}`).addEventListener("change", applyFilters)
    );
    $("#btn-limpar-filtros").addEventListener("click", () => {
      state.filters = {
        q: "", status: "", modalidade: "", origem: "", cdm_status: "",
        classificacao: "", resultado: "", filtro: "", arquivado: "", offset: 0, limit: 50,
      };
      loadMandados();
    });

    $("#pg-prev")?.addEventListener("click", () => { state.filters.offset = Math.max(0, state.filters.offset - state.filters.limit); loadMandados(); });
    $("#pg-next")?.addEventListener("click", () => { state.filters.offset += state.filters.limit; loadMandados(); });

    $$("[data-edit]", el).forEach((b) => b.addEventListener("click", () => openDrawer(Number(b.dataset.edit))));
    $$(".row-check", el).forEach((chk) =>
      chk.addEventListener("change", () => {
        const id = Number(chk.dataset.id);
        if (chk.checked) state.selectedIds.add(id);
        else state.selectedIds.delete(id);
        loadMandados();
      })
    );
    $("#check-all")?.addEventListener("change", (e) => {
      state.mandados.forEach((m) => (e.target.checked ? state.selectedIds.add(m.id) : state.selectedIds.delete(m.id)));
      loadMandados();
    });
    $("#btn-abrir-lote")?.addEventListener("click", () => {
      $("#lote-count").textContent = state.selectedIds.size;
      $("#lote-modal").classList.add("open");
    });
    $("#btn-lote-cdm-enviado")?.addEventListener("click", async () => {
      const ids = Array.from(state.selectedIds);
      const res = await api("/api/cdm/status", { method: "POST", body: JSON.stringify({ ids, cdm_status: "enviado" }) });
      toast(`${res.atualizados} mandado(s) marcado(s) como Enviado à CDM.`, "success");
      state.selectedIds.clear();
      loadMandados();
    });
    $("#btn-desmarcar-lote")?.addEventListener("click", () => {
      state.selectedIds.clear();
      loadMandados();
    });
  }

  // --- Drawer ---
  async function openDrawer(id = null) {
    const form = $("#mandado-form");
    form.reset();
    $("#doc-preview-text").value = "";
    $("#drawer-alertas-box").innerHTML = "";
    setDrawerTab("dados");

    if (!state.modelos.length) {
      const mRes = await api("/api/modelos");
      state.modelos = mRes.items || [];
    }
    $("#select-modelo-print").innerHTML = state.modelos
      .map((m) => `<option value="${m.id}">${esc(m.titulo)} (${esc(m.categoria)})</option>`)
      .join("");

    const ufespRef = Number(state.config.ufesp_valor || 38.42);
    $("#drawer-ufesp-ref").value = `${fmtMoney(ufespRef)} (${state.config.modo_calculo === "ufesp" ? "UFESP ativa" : "modo legado"})`;

    if (id) {
      const m = await api(`/api/mandados/${id}`);
      $("#drawer-title").textContent = m.processo || `Mandado #${m.id}`;
      $("#drawer-subtitle").textContent = `ID #${m.cdm_seq_id || m.id} • ${m.sistema_origem || "SAJPG5"} • ${m.cdm_status_label || ""}`;
      $("#btn-excluir-mandado").style.display = "inline-flex";
      $("#btn-devolver-sc").style.display = "inline-flex";
      fillForm(form, m);
      renderDrawerAlertas(m.alertas || []);
    } else {
      $("#drawer-title").textContent = "Novo Mandado";
      $("#drawer-subtitle").textContent = "Preencha os dados e salve";
      $("#btn-excluir-mandado").style.display = "none";
      $("#btn-devolver-sc").style.display = "none";
      form.elements.id.value = "";
      form.elements.carga_data.value = new Date().toISOString().slice(0, 10);
      form.elements.sistema_origem.value = "SAJPG5";
      form.elements.cdm_status.value = "rascunho";
      form.elements.endereco_status.value = "ativo";
      form.elements.nivel_sigilo.value = "0";
      form.elements.cumprimento_modalidade.value = "deslocamento";
      form.elements.ufesp_qtd.value = 3;
      form.elements.num_atos.value = 1;
      form.elements.litros_gasolina.value = 0;
      form.elements.preco_ato.value = state.config.preco_ato || 0;
      form.elements.preco_gasolina.value = state.config.preco_gasolina || 0;
      form.elements.justica_gratuita.checked = true;
      form.elements.forma_pagamento.value = "Justiça Gratuita";
      form.elements.situacao.value = "Aguardando Cumprimento";
      form.elements.resultado.value = "pendente";
    }
    updateCalcPreview();
    $("#drawer-backdrop").classList.add("open");
    $("#mandado-drawer").classList.add("open");
  }

  function renderDrawerAlertas(alertas) {
    const box = $("#drawer-alertas-box");
    if (!alertas || !alertas.length) {
      box.innerHTML = `<div class="alert-list"><div class="alert-item" style="background:var(--success-bg);color:var(--success);border-color:#a7f3d0">✓ Nenhum alerta Anti-Devolução detectado.</div></div>`;
      return;
    }
    box.innerHTML = `<div class="alert-list">${alertas
      .map((a) => `<div class="alert-item ${a.nivel}">${a.nivel === "erro" ? "⛔" : "⚠️"} ${esc(a.msg)}</div>`)
      .join("")}</div>`;
  }

  function closeDrawer() {
    $("#drawer-backdrop").classList.remove("open");
    $("#mandado-drawer").classList.remove("open");
  }

  function setDrawerTab(tabName) {
    $$(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabName));
    $$(".tab-pane").forEach((p) => p.classList.toggle("active", p.dataset.pane === tabName));
  }

  function fillForm(form, obj) {
    Array.from(form.elements).forEach((el) => {
      if (!el.name || !(el.name in obj)) return;
      if (el.type === "checkbox") el.checked = Boolean(Number(obj[el.name]));
      else el.value = obj[el.name] ?? "";
    });
  }

  function readForm(form) {
    const out = {};
    Array.from(form.elements).forEach((el) => {
      if (!el.name) return;
      if (el.type === "checkbox") out[el.name] = el.checked ? 1 : 0;
      else out[el.name] = el.value;
    });
    return out;
  }

  function updateCalcPreview() {
    const form = $("#mandado-form");
    const modo = state.config.modo_calculo || "ufesp";
    const ufespVal = Number(state.config.ufesp_valor || 38.42);
    const ufespQtd = Number(form.elements.ufesp_qtd.value || 0);
    const atos = Number(form.elements.num_atos.value || 0);
    const litros = Number(form.elements.litros_gasolina.value || 0);
    const pAto = Number(form.elements.preco_ato.value || 0);
    const pGas = Number(form.elements.preco_gasolina.value || 0);
    const ban = Number(form.elements.valor_banespa.value || 0);
    const cx = Number(form.elements.valor_caixa.value || 0);
    const jg = form.elements.justica_gratuita.checked;

    const receber = modo === "ufesp" ? ufespQtd * ufespVal : atos * pAto + litros * pGas;
    const depositado = ban + cx;
    const diff = receber - depositado;
    const falta = !jg && diff > 0 ? diff : 0;
    const resta = !jg && diff < 0 ? Math.abs(diff) : 0;

    $("#calc-receber").textContent = fmtMoney(receber);
    $("#calc-depositado").textContent = fmtMoney(depositado);
    $("#calc-falta").textContent = fmtMoney(falta);
    $("#calc-resta").textContent = fmtMoney(resta);
  }

  async function saveDrawer() {
    const form = $("#mandado-form");
    const data = readForm(form);
    const id = data.id;
    delete data.id;
    try {
      if (id) {
        const res = await api(`/api/mandados/${id}`, { method: "PUT", body: JSON.stringify(data) });
        renderDrawerAlertas(res.alertas || []);
        toast("Mandado atualizado com sucesso.", "success");
      } else {
        await api("/api/mandados", { method: "POST", body: JSON.stringify(data) });
        toast("Mandado criado com sucesso.", "success");
      }
      closeDrawer();
      if (state.view === "mandados") loadMandados();
      else if (state.view === "dashboard") loadDashboard();
      else if (state.view === "mapas") loadMapa();
    } catch (e) {
      toast(`Erro ao salvar: ${e.message}`, "error");
    }
  }

  async function deleteDrawer() {
    const id = $("#mandado-form").elements.id.value;
    if (!id || !confirm("Tem certeza que deseja excluir este mandado?")) return;
    try {
      await api(`/api/mandados/${id}`, { method: "DELETE" });
      toast("Mandado excluído.", "success");
      closeDrawer();
      if (state.view === "mandados") loadMandados();
      else if (state.view === "dashboard") loadDashboard();
      else if (state.view === "mapas") loadMapa();
    } catch (e) {
      toast(`Erro ao excluir: ${e.message}`, "error");
    }
  }

  function gerarDocumento() {
    const d = readForm($("#mandado-form"));
    const modId = Number($("#select-modelo-print").value);
    const mod = state.modelos.find((m) => m.id === modId);
    if (!mod) return;
    const cfg = state.config || {};
    const modLabel = {
      deslocamento: "Com deslocamento (3 UFESPs)",
      remoto: "Remoto / Sede (1 UFESP)",
      complementar: "Complementar (2 UFESPs)",
    }[d.cumprimento_modalidade] || d.cumprimento_modalidade;

    const protegida = Boolean(Number(d.testemunha_protegida));
    const map = {
      NOME_OFICIAL: cfg.nome_oficial || "Oficial de Justiça",
      COMARCA: cfg.comarca || "Comarca",
      LOTACAO: cfg.lotacao || "—",
      ENDERECO_OFICIAL: cfg.endereco_oficial || "—",
      MATRICULA: cfg.matricula || "—",
      RG: cfg.rg || "—",
      N_CONTA: cfg.n_conta || "—",
      SISTEMA_ORIGEM: d.sistema_origem || "SAJPG5",
      CUMPRIMENTO_MODALIDADE: modLabel,
      UFESP_QTD: d.ufesp_qtd || "3",
      PROCESSO: d.processo || d.processo_saj || "—",
      PROCESSO_SAJ: d.processo_saj || "—",
      MANDADO: d.mandado_num || "—",
      AUTOR: d.autor || "—",
      REU: protegida ? "[IDENTIDADE PROTEGIDA — SIGILO]" : (d.reu || "—"),
      ACAO: d.acao || "—",
      TIPO_ACAO: d.tipo_acao || "—",
      VARA: d.vara || "—",
      ENDERECO: protegida ? "[ENDEREÇO PROTEGIDO — SIGILO]" : (d.endereco || "—"),
      BAIRRO: protegida ? "[SIGILO]" : (d.bairro || "—"),
      VENCIMENTO: fmtDate(d.vencimento_data),
      AUDIENCIA: fmtDate(d.audiencia_data),
      FINALIDADE: d.finalidade || "—",
      BEM: d.bem || "—",
      DEPOSITARIO: d.depositario || "—",
      PROCEDIMENTO: d.procedimento || "[Descreva aqui o ato realizado]",
      JUSTIFICATIVA: d.justificativa || "[Descreva a justificativa]",
      NUM_ATOS: d.num_atos || "1",
      NUM_GUIA: d.num_guia || "—",
      DATA_HOJE: todayBR(),
    };
    $("#doc-preview-text").value = mod.corpo.replace(/\{\{([A-Z0-9_]+)\}\}/g, (_, k) => map[k] ?? `{{${k}}}`);
  }

  function imprimirDocumento() {
    if (!$("#doc-preview-text").value.trim()) gerarDocumento();
    $("#print-area").innerHTML = `<div class="print-doc">${esc($("#doc-preview-text").value)}</div>`;
    window.print();
  }

  // --- Mapas ---
  const MAPA_LABELS = {
    jg: "Mapa Mensal — Justiça Gratuita (SMG)",
    fazenda: "Mapa Fazenda",
    guias: "Mapa Guias — Justiça Paga (SGF)",
    justificativa: "Justificativa (> 1 ato)",
    margeados: "Margeados / Complemento UFESP",
    devolvidos_hoje: "Devolvidos Hoje",
    devolvidos_central: "Devolvidos pela Central (CDM)",
  };

  async function loadMapa() {
    const el = $("#view-mapas");
    const qs = new URLSearchParams();
    if (state.mapaIncluirArq) qs.set("incluir_arquivados", "1");
    if (state.mapaMes) qs.set("mes", state.mapaMes);
    if (state.mapaOrigem) qs.set("origem", state.mapaOrigem);

    const data = await api(`/api/mapas/${state.mapaTipo}?${qs.toString()}`);
    state.mapaData = data;
    const r = data.resumo || {};
    const items = data.items || [];

    const tabsHtml = Object.entries(MAPA_LABELS)
      .map(([k, label]) => `<button class="pill-tab ${state.mapaTipo === k ? "active" : ""}" data-mapa="${k}">${label.split("—")[0].split("(")[0].trim()}</button>`)
      .join("");

    const rowsHtml = items
      .map(
        (m) => `
      <tr>
        <td class="mono">#${m.cdm_seq_id || m.id}</td>
        <td>${badgeOrigem(m.sistema_origem)}</td>
        <td class="mono">${esc(m.processo || m.processo_saj || "—")}</td>
        <td>${fmtDate(m.devolucao_data)}</td>
        <td class="truncate" title="${esc(m.reu)}">${esc(m.reu || "—")}</td>
        <td>${m.num_atos ?? 0}</td>
        <td>${m.justica_gratuita ? "JG" : `${m.ufesp_qtd || 0}U • ${fmtMoney(m.valor_a_receber)}`}</td>
        <td>${badgeCdm(m.cdm_status)}<div class="muted">${m.cdm_enviado_em ? esc(m.cdm_enviado_em.slice(0, 16)) : ""}</div></td>
        <td>${badgeAlertas(m)}</td>
        <td style="white-space:nowrap">
          <button class="btn btn-secondary btn-sm" data-open="${m.id}">Abrir</button>
          ${m.arquivado_mapa ? `<button class="btn btn-ghost btn-sm" data-desarq="${m.id}">Desarq.</button>` : ""}
        </td>
      </tr>`
      )
      .join("");

    el.innerHTML = `
      <div class="tabs">${tabsHtml}</div>
      <div class="card">
        <div class="toolbar">
          <strong style="margin-right:6px;color:var(--primary)">${MAPA_LABELS[state.mapaTipo]}</strong>
          <select id="mapa-origem">
            <option value="">Origem (todas)</option>
            <option value="SAJPG5" ${state.mapaOrigem === "SAJPG5" ? "selected" : ""}>SAJPG5</option>
            <option value="eproc" ${state.mapaOrigem === "eproc" ? "selected" : ""}>eproc</option>
            <option value="SEEU" ${state.mapaOrigem === "SEEU" ? "selected" : ""}>SEEU</option>
          </select>
          <input type="month" id="mapa-mes" value="${esc(state.mapaMes)}" title="Filtrar por mês" />
          <label class="check"><input type="checkbox" id="mapa-arq" ${state.mapaIncluirArq ? "checked" : ""} /> Incluir arquivados</label>
          <div class="spacer"></div>
          <button class="btn btn-secondary btn-sm" id="btn-mapa-copiar">📋 Copiar p/ CDM</button>
          <button class="btn btn-secondary btn-sm" id="btn-mapa-csv">⬇ CSV</button>
          <button class="btn btn-secondary btn-sm" id="btn-mapa-print">🖨️ Imprimir</button>
          ${
            state.mapaTipo === "devolvidos_hoje"
              ? `<button class="btn btn-danger btn-sm" id="btn-limpar-hoje">Limpar Hoje</button>`
              : `<button class="btn btn-primary btn-sm" id="btn-mapa-enviar-cdm" ${items.length === 0 ? "disabled" : ""}>🏛️ Marcar Enviados CDM</button>
                 <button class="btn btn-success btn-sm" id="btn-mapa-arquivar" ${items.filter((i) => !i.arquivado_mapa).length === 0 ? "disabled" : ""}>📦 Arquivar</button>`
          }
        </div>

        ${
          state.mapaTipo === "jg"
            ? `<div class="alert-item aviso" style="margin-bottom:10px">⚠️ <strong>Justiça Gratuita (SMG / Infoeproc 78):</strong> a CDM permite <strong>apenas 1 envio por mês/Oficial</strong>. Só envie ao final do mês (próxima janela eproc → CDM: <strong>${esc(data.proxima_janela_cdm || "07:00 / 19:00")}</strong>).</div>`
            : state.mapaTipo === "guias"
            ? `<div class="alert-item aviso" style="margin-bottom:10px">ℹ️ <strong>Justiça Paga (SGF):</strong> permite mais de um envio/mês, mas excluir um envio na CDM <strong>cancela apenas o último mapa enviado</strong>.</div>`
            : ""
        }
        <div class="summary-strip">
          <div>Qtd: <strong>${r.quantidade || 0}</strong></div>
          <div>Atos: <strong>${r.total_atos || 0}</strong></div>
          <div>UFESPs: <strong>${Number(r.total_ufesp || 0).toFixed(1)}</strong></div>
          <div>Valor (SGF/UFESP): <strong>${fmtMoney(r.total_valor || 0)}</strong></div>
          <div>Falta: <strong>${fmtMoney(r.total_falta || 0)}</strong></div>
          <div>Anti-Devolução: <strong style="color:${r.total_erros > 0 ? "var(--danger)" : "var(--success)"}">${r.total_erros || 0} erro(s) • ${r.total_avisos || 0} aviso(s)</strong></div>
        </div>

        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>ID</th><th>Origem</th><th>Processo</th><th>Devol.</th><th>Réu</th><th>Atos</th><th>Valor / UFESP</th><th>Status CDM</th><th>Anti-Dev.</th><th></th></tr>
            </thead>
            <tbody>${rowsHtml || `<tr><td colspan="10" class="empty">Nenhum mandado neste mapa com os filtros atuais.</td></tr>`}</tbody>
          </table>
        </div>
      </div>
    `;

    $$("[data-mapa]", el).forEach((b) =>
      b.addEventListener("click", () => { state.mapaTipo = b.dataset.mapa; loadMapa(); })
    );
    $("#mapa-origem").addEventListener("change", (e) => { state.mapaOrigem = e.target.value; loadMapa(); });
    $("#mapa-mes").addEventListener("change", (e) => { state.mapaMes = e.target.value; loadMapa(); });
    $("#mapa-arq").addEventListener("change", (e) => { state.mapaIncluirArq = e.target.checked; loadMapa(); });
    $("#btn-mapa-csv").addEventListener("click", () => { window.location.href = `/api/mapas/${state.mapaTipo}/csv?${qs.toString()}`; });
    $("#btn-mapa-print").addEventListener("click", () => printMapa(data));
    $("#btn-mapa-copiar").addEventListener("click", async () => {
      const lines = items.map((m) =>
        [m.cdm_seq_id || m.id, m.sistema_origem, m.processo || m.processo_saj, m.mandado_num || "", m.devolucao_data || "", m.reu || "", m.num_atos || 0, m.justica_gratuita ? "JG" : `${m.ufesp_qtd || 0}U`, m.num_guia || ""].join("\t")
      );
      await navigator.clipboard.writeText("ID\tOrigem\tProcesso\tMandado\tDevolucao\tReu\tAtos\tModalidade\tGRD\n" + lines.join("\n"));
      toast(`${items.length} linha(s) copiadas para colagem/conferência na CDM.`, "success");
    });
    $("#btn-mapa-enviar-cdm")?.addEventListener("click", async () => {
      const ids = items.filter((i) => i.cdm_status !== "aprovado").map((i) => i.id);
      if (!ids.length) return toast("Nenhum mandado pendente de envio.", "");
      if (r.total_erros > 0 && !confirm(`Atenção: há ${r.total_erros} erro(s) Anti-Devolução. Deseja marcar como Enviado à CDM mesmo assim?`)) return;
      await api("/api/cdm/status", { method: "POST", body: JSON.stringify({ ids, cdm_status: "enviado" }) });
      toast(`${ids.length} mandado(s) marcado(s) como Enviado à CDM (com data/hora).`, "success");
      loadMapa();
    });
    $("#btn-mapa-arquivar")?.addEventListener("click", async () => {
      const ativos = items.filter((i) => !i.arquivado_mapa).map((i) => i.id);
      if (!ativos.length) return;
      if (!confirm(`Aprovar e arquivar ${ativos.length} mandado(s) deste mapa?`)) return;
      await api(`/api/mapas/${state.mapaTipo}/arquivar`, { method: "POST", body: JSON.stringify({ ids: ativos }) });
      toast(`${ativos.length} registro(s) arquivado(s).`, "success");
      loadMapa();
    });
    $("#btn-limpar-hoje")?.addEventListener("click", async () => {
      if (!confirm('Desmarcar todos os mandados de "Devolvidos Hoje"?')) return;
      await api("/api/mandados/limpar-devolvidos-hoje", { method: "POST", body: "{}" });
      toast('Lista "Devolvidos Hoje" limpa.', "success");
      loadMapa();
    });
    $$("[data-open]", el).forEach((b) => b.addEventListener("click", () => openDrawer(Number(b.dataset.open))));
    $$("[data-desarq]", el).forEach((b) =>
      b.addEventListener("click", async () => {
        await api("/api/mapas/desarquivar", { method: "POST", body: JSON.stringify({ ids: [Number(b.dataset.desarq)] }) });
        toast("Registro desarquivado (status: Retificado).", "success");
        loadMapa();
      })
    );
  }

  function printMapa(data) {
    const cfg = data.oficial || state.config || {};
    const rows = (data.items || [])
      .map(
        (m) => `
      <tr>
        <td>#${m.cdm_seq_id || m.id}</td>
        <td>${esc(m.sistema_origem || "SAJPG5")}</td>
        <td>${esc(m.processo || m.processo_saj || "")}</td>
        <td>${fmtDate(m.devolucao_data)}</td>
        <td>${esc(m.autor || "")}</td>
        <td>${esc(m.reu || "")}</td>
        <td>${m.num_atos ?? 0}</td>
        <td>${m.justica_gratuita ? "JG" : `${m.ufesp_qtd || 0}U / ${fmtMoney(m.valor_a_receber)}`}</td>
        <td>${esc(m.cdm_status_label || "")}</td>
      </tr>`
      )
      .join("");
    $("#print-area").innerHTML = `
      <div class="print-map">
        <h2>${esc(MAPA_LABELS[data.tipo] || "Mapa CDM")}</h2>
        <p><strong>Oficial:</strong> ${esc(cfg.nome_oficial || "")} &nbsp;|&nbsp; <strong>Matrícula:</strong> ${esc(cfg.matricula || "")} &nbsp;|&nbsp; <strong>Comarca:</strong> ${esc(cfg.comarca || "")} &nbsp;|&nbsp; <strong>UFESP:</strong> ${fmtMoney(cfg.ufesp_valor || 38.42)} &nbsp;|&nbsp; <strong>Emitido:</strong> ${todayBR()}</p>
        <table>
          <thead><tr><th>ID</th><th>Origem</th><th>Processo</th><th>Devol.</th><th>Autor</th><th>Réu</th><th>Atos</th><th>Valor/UFESP</th><th>Status CDM</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
        <p style="margin-top:10px"><strong>Total:</strong> ${data.resumo.quantidade} mandado(s) &nbsp;|&nbsp; <strong>Atos:</strong> ${data.resumo.total_atos} &nbsp;|&nbsp; <strong>UFESPs:</strong> ${Number(data.resumo.total_ufesp || 0).toFixed(1)} &nbsp;|&nbsp; <strong>Valor:</strong> ${fmtMoney(data.resumo.total_valor)}</p>
      </div>`;
    window.print();
  }

  // --- Modelos ---
  async function loadModelos() {
    const el = $("#view-modelos");
    const res = await api("/api/modelos");
    state.modelos = res.items || [];
    const current = state.modelos.find((m) => m.id === state.editingModeloId) || state.modelos[0] || null;
    state.editingModeloId = current ? current.id : null;

    const listHtml = state.modelos
      .map(
        (m) => `
      <button class="nav-item" style="color:var(--text);background:${current && m.id === current.id ? "#e2e8f0" : "transparent"};width:100%" data-mod="${m.id}">
        <div style="text-align:left"><div style="font-weight:600">${esc(m.titulo)}</div><div class="muted">${esc(m.categoria)}</div></div>
      </button>`
      )
      .join("");
    const chips = PLACEHOLDERS.map((p) => `<button type="button" class="chip" data-ph="${p}">${p}</button>`).join("");

    el.innerHTML = `
      <div class="two-col" style="grid-template-columns: 300px 1fr;">
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
            <div class="card-title" style="margin:0">Modelos (${state.modelos.length})</div>
            <button class="btn btn-primary btn-sm" id="btn-novo-mod">+ Novo</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:4px">${listHtml}</div>
        </div>
        <div class="card">
          ${
            current
              ? `<div class="form-grid">
                  <label class="field"><span>Título</span><input id="mod-titulo" value="${esc(current.titulo)}" /></label>
                  <label class="field"><span>Categoria</span>
                    <select id="mod-cat">
                      <option value="Certidão" ${current.categoria === "Certidão" ? "selected" : ""}>Certidão</option>
                      <option value="Auto" ${current.categoria === "Auto" ? "selected" : ""}>Auto</option>
                      <option value="Ofício" ${current.categoria === "Ofício" ? "selected" : ""}>Ofício</option>
                    </select>
                  </label>
                </div>
                <div style="margin-top:10px"><span class="muted">Clique para inserir um campo automático:</span></div>
                <div class="chips">${chips}</div>
                <textarea id="mod-corpo" class="doc-preview" rows="16">${esc(current.corpo)}</textarea>
                <div style="display:flex;gap:8px;margin-top:12px;flex-wrap:wrap">
                  <button class="btn btn-primary" id="btn-save-mod">Salvar Modelo</button>
                  <button class="btn btn-secondary btn-sm" id="btn-copy-eproc-tags">🔄 Copiar c/ TAGs eproc</button>
                  <button class="btn btn-danger btn-sm" id="btn-del-mod">Excluir</button>
                </div>`
              : `<div class="empty">Crie seu primeiro modelo clicando em "+ Novo".</div>`
          }
        </div>
      </div>
    `;

    $$("[data-mod]", el).forEach((b) => b.addEventListener("click", () => { state.editingModeloId = Number(b.dataset.mod); loadModelos(); }));
    $("#btn-novo-mod").addEventListener("click", async () => {
      const criado = await api("/api/modelos", { method: "POST", body: JSON.stringify({ titulo: "Novo Modelo", categoria: "Certidão", corpo: "CERTIDÃO\n\nProcesso {{PROCESSO}}..." }) });
      state.editingModeloId = criado.id;
      toast("Modelo criado.", "success");
      loadModelos();
    });
    $$("[data-ph]", el).forEach((c) =>
      c.addEventListener("click", () => {
        const ta = $("#mod-corpo");
        if (!ta) return;
        const start = ta.selectionStart;
        ta.value = ta.value.slice(0, start) + c.dataset.ph + ta.value.slice(ta.selectionEnd);
        ta.focus();
      })
    );
    $("#btn-save-mod")?.addEventListener("click", async () => {
      await api(`/api/modelos/${current.id}`, { method: "PUT", body: JSON.stringify({ titulo: $("#mod-titulo").value.trim(), categoria: $("#mod-cat").value, corpo: $("#mod-corpo").value }) });
      toast("Modelo salvo.", "success");
      loadModelos();
    });
    $("#btn-copy-eproc-tags")?.addEventListener("click", async () => {
      const eprocMap = {
        "{{DATA_HOJE}}": "@GMDATACUMPRIMENTO@",
        "{{REU}}": "@GMNOMEDESTINATARIO@",
        "{{ENDERECO}}": "@GMENDERECO@",
        "{{PROCESSO}}": "@PROCESSO_NUM@",
        "{{AUTOR}}": "@AUTOR_NOME@",
        "{{MANDADO}}": "@MANDADO_NUM@",
      };
      let txt = $("#mod-corpo").value;
      Object.entries(eprocMap).forEach(([k, v]) => { txt = txt.split(k).join(v); });
      await navigator.clipboard.writeText(txt);
      toast("Modelo copiado com TAGs do eproc (ALT+T / Texto Padrão)!", "success");
    });
    $("#btn-del-mod")?.addEventListener("click", async () => {
      if (!confirm("Excluir este modelo?")) return;
      await api(`/api/modelos/${current.id}`, { method: "DELETE" });
      state.editingModeloId = null;
      toast("Modelo excluído.", "success");
      loadModelos();
    });
  }

  // --- Rotas / Ruas ---
  async function loadRuas() {
    const el = $("#view-ruas");
    const res = await api("/api/ruas");
    state.ruas = res.items || [];
    const rows = state.ruas
      .map(
        (r) => `
      <tr>
        <td><strong>${esc(r.rua)}</strong></td>
        <td>${esc(r.parte || "—")}</td>
        <td style="white-space:pre-wrap;max-width:420px">${esc(r.certidao || "—")}</td>
        <td style="white-space:nowrap"><button class="btn btn-danger btn-sm" data-del-rua="${r.id}">Excluir</button></td>
      </tr>`
      )
      .join("");

    el.innerHTML = `
      <div class="card">
        <div class="card-title">Adicionar Rua / Referência Rápida</div>
        <div class="form-grid" style="grid-template-columns: 1fr 1fr 2fr auto; align-items:end">
          <label class="field"><span>Rua / Local</span><input id="rua-nome" /></label>
          <label class="field"><span>Parte / Referência</span><input id="rua-parte" /></label>
          <label class="field"><span>Texto de certidão / nota</span><input id="rua-cert" /></label>
          <button class="btn btn-primary" id="btn-add-rua">+ Adicionar</button>
        </div>
      </div>
      <div class="card">
        <div class="card-title">Rotas e Anotações Salvas (${state.ruas.length})</div>
        <div class="table-wrap"><table><thead><tr><th>Rua / Local</th><th>Parte</th><th>Anotação / Certidão</th><th></th></tr></thead><tbody>${rows || `<tr><td colspan="4" class="empty">Nenhuma rua cadastrada.</td></tr>`}</tbody></table></div>
      </div>
    `;
    $("#btn-add-rua").addEventListener("click", async () => {
      const rua = $("#rua-nome").value.trim();
      if (!rua) return toast("Informe o nome da rua/local.", "error");
      await api("/api/ruas", { method: "POST", body: JSON.stringify({ rua, parte: $("#rua-parte").value.trim(), certidao: $("#rua-cert").value.trim() }) });
      toast("Rua adicionada.", "success");
      loadRuas();
    });
    $$("[data-del-rua]", el).forEach((b) =>
      b.addEventListener("click", async () => {
        if (!confirm("Remover este registro?")) return;
        await api(`/api/ruas/${b.dataset.delRua}`, { method: "DELETE" });
        toast("Removido.", "success");
        loadRuas();
      })
    );
  }

  // --- Importar Central ---
  function normalizeHeader(h) {
    return String(h || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]/g, "");
  }

  const HEADER_MAP = {
    processo: "processo", processosaj: "processo_saj", mandado: "mandado_num", cumprimentonumero: "mandado_num",
    meio: "processo_meio", autor: "autor", reu: "reu", endereco: "endereco", bairro: "bairro",
    carga: "carga_data", vencimento: "vencimento_data", audiencia: "audiencia_data",
    finalidade: "finalidade", situacao: "situacao", classificacao: "classificacao",
    formadepagamento: "forma_pagamento", pagamento: "forma_pagamento", local: "local_atribuido",
    vara: "vara", zona: "zona", juiz: "juiz", acao: "tipo_acao", competencia: "competencia",
    origem: "sistema_origem", sistema: "sistema_origem",
  };

  function parseTabular(text) {
    const lines = text.split(/\r?\n/).filter((l) => l.trim().length > 0);
    if (lines.length < 2) return [];
    const sep = lines[0].includes("\t") ? "\t" : lines[0].includes(";") ? ";" : ",";
    const headers = lines[0].split(sep).map((h) => HEADER_MAP[normalizeHeader(h)] || null);
    const out = [];
    for (let i = 1; i < lines.length; i++) {
      const cols = lines[i].split(sep);
      const row = {};
      headers.forEach((field, idx) => {
        if (field && cols[idx] !== undefined) row[field] = cols[idx].trim().replace(/^"|"$/g, "");
      });
      if (Object.values(row).some(Boolean)) out.push(row);
    }
    return out;
  }

  async function renderImportar() {
    const el = $("#view-importar");
    const logs = await api("/api/importacoes");
    const logRows = (logs.items || [])
      .map((l) => `<tr><td>${esc(l.data_hora)}</td><td>${esc(l.origem)}</td><td>${l.total_linhas}</td><td><strong>${l.inseridos}</strong></td><td>${l.duplicados}</td><td class="muted">${esc(l.observacoes || "")}</td></tr>`)
      .join("");

    el.innerHTML = `
      <div class="card">
        <div class="card-title">Importar dados da Central (SAJPG5 / eproc / SEEU)</div>
        <p class="muted">Cole linhas com cabeçalho do Excel/SAJ/eproc/SEEU ou envie um arquivo CSV/TSV. O sistema reconhece automaticamente <code>PROCESSO</code>, <code>MANDADO / $cumprimentoNumero</code>, <code>AUTOR</code>, <code>RÉU</code>, <code>ENDEREÇO</code>, <code>VARA</code>, <code>FORMA DE PAGAMENTO</code>, etc.</p>
        <div class="toolbar">
          <select id="imp-sistema">
            <option value="SAJPG5">Origem padrão: SAJPG5 (manual CDM)</option>
            <option value="eproc">Origem padrão: eproc</option>
            <option value="SEEU">Origem padrão: SEEU</option>
          </select>
          <input type="file" id="imp-file" accept=".csv,.tsv,.txt" />
          <button class="btn btn-secondary btn-sm" id="btn-imp-preview">Pré-visualizar</button>
          <button class="btn btn-primary btn-sm" id="btn-imp-confirm" disabled>Confirmar Importação</button>
        </div>
        <textarea id="imp-text" class="doc-preview" style="font-family:monospace;font-size:12px" rows="7" placeholder="Cole aqui as linhas com cabeçalho..."></textarea>
        <div id="imp-preview-box" style="margin-top:12px"></div>
      </div>
      <div class="card">
        <div class="card-title">Histórico de Importações</div>
        <div class="table-wrap"><table><thead><tr><th>Data/Hora</th><th>Origem</th><th>Lidas</th><th>Inseridas</th><th>Duplicadas</th><th>Observações</th></tr></thead><tbody>${logRows || `<tr><td colspan="6" class="empty">Nenhuma importação registrada.</td></tr>`}</tbody></table></div>
      </div>
    `;

    const doPreview = () => {
      const rows = parseTabular($("#imp-text").value);
      state.importPreviewRows = rows;
      $("#btn-imp-confirm").disabled = rows.length === 0;
      if (!rows.length) { $("#imp-preview-box").innerHTML = `<div class="muted">Nenhuma linha válida encontrada.</div>`; return; }
      const sample = rows.slice(0, 5).map((r) => `<tr><td class="mono">${esc(r.processo || r.processo_saj || "")}</td><td>${esc(r.mandado_num || "")}</td><td>${esc(r.autor || "")}</td><td>${esc(r.reu || "")}</td><td>${esc(r.endereco || "")}</td></tr>`).join("");
      $("#imp-preview-box").innerHTML = `<div class="summary-strip"><strong>${rows.length}</strong> linha(s) prontas (exibindo até 5):</div><div class="table-wrap"><table><thead><tr><th>Processo</th><th>Mandado</th><th>Autor</th><th>Réu</th><th>Endereço</th></tr></thead><tbody>${sample}</tbody></table></div>`;
    };

    $("#imp-file").addEventListener("change", (e) => {
      const file = e.target.files[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => { $("#imp-text").value = reader.result; doPreview(); };
      reader.readAsText(file, "utf-8");
    });
    $("#btn-imp-preview").addEventListener("click", doPreview);
    $("#btn-imp-confirm").addEventListener("click", async () => {
      if (!state.importPreviewRows.length) return;
      const res = await api("/api/importar", {
        method: "POST",
        body: JSON.stringify({ rows: state.importPreviewRows, origem: "Assistente Web", sistema_origem: $("#imp-sistema").value }),
      });
      toast(`Importação concluída: ${res.inseridos} inserido(s), ${res.duplicados} duplicado(s) ignorado(s).`, "success");
      state.importPreviewRows = [];
      renderImportar();
    });
  }

  // --- Configurações ---
  async function loadConfigView() {
    const cfg = await api("/api/config");
    state.config = cfg;
    $("#sidebar-comarca").textContent = `${cfg.comarca || "Comarca"} • UFESP ${fmtMoney(cfg.ufesp_valor || 38.42)}`;
    const el = $("#view-config");
    el.innerHTML = `
      <div class="card" style="max-width:740px">
        <div class="card-title">Dados do Oficial e Parâmetros UFESP (TJSP 2026)</div>
        <form id="cfg-form">
          <div class="form-grid">
            <label class="field span-2"><span>Nome do Oficial</span><input name="nome_oficial" value="${esc(cfg.nome_oficial)}" /></label>
            <label class="field"><span>Comarca / Cidade</span><input name="comarca" value="${esc(cfg.comarca)}" /></label>
            <label class="field"><span>Matrícula TJSP</span><input name="matricula" value="${esc(cfg.matricula)}" /></label>
            <label class="field span-2"><span>Lotação (Central / SADM / Vara)</span><input name="lotacao" value="${esc(cfg.lotacao)}" /></label>
            <label class="field span-2"><span>Endereço do Oficial</span><input name="endereco_oficial" value="${esc(cfg.endereco_oficial)}" /></label>
            <label class="field"><span>RG</span><input name="rg" value="${esc(cfg.rg)}" /></label>
            <label class="field"><span>Nº da Conta</span><input name="n_conta" value="${esc(cfg.n_conta)}" /></label>
            <label class="field"><span>Valor da UFESP 2026 (R$)</span><input name="ufesp_valor" type="number" step="0.01" value="${esc(cfg.ufesp_valor ?? 38.42)}" /></label>
            <label class="field"><span>Modo de Cálculo</span>
              <select name="modo_calculo">
                <option value="ufesp" ${(cfg.modo_calculo || "ufesp") === "ufesp" ? "selected" : ""}>UFESP Oficial TJSP (3U / 2U / 1U)</option>
                <option value="legado" ${cfg.modo_calculo === "legado" ? "selected" : ""}>Legado (Atos × Preço + Gasolina)</option>
              </select>
            </label>
            <label class="field"><span>Preço do Ato — legado (R$)</span><input name="preco_ato" type="number" step="0.01" value="${esc(cfg.preco_ato)}" /></label>
            <label class="field"><span>Preço Gasolina — legado (R$)</span><input name="preco_gasolina" type="number" step="0.01" value="${esc(cfg.preco_gasolina)}" /></label>
          </div>
          <div class="summary-strip" style="margin-top:14px">
            <div>3 UFESPs (Deslocamento): <strong>${fmtMoney((cfg.ufesp_valor || 38.42) * 3)}</strong></div>
            <div>2 UFESPs (Complementar): <strong>${fmtMoney((cfg.ufesp_valor || 38.42) * 2)}</strong></div>
            <div>1 UFESP (Remoto/Sede): <strong>${fmtMoney((cfg.ufesp_valor || 38.42) * 1)}</strong></div>
          </div>
          <div style="display:flex;gap:8px;margin-top:14px">
            <button type="submit" class="btn btn-primary">Salvar Configurações</button>
            <button type="button" class="btn btn-secondary" id="btn-cfg-backup">⬇ Baixar Backup (.db)</button>
          </div>
        </form>
      </div>
    `;
    $("#cfg-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      state.config = await api("/api/config", { method: "PUT", body: JSON.stringify(readForm(e.target)) });
      toast("Configurações atualizadas.", "success");
      loadConfigView();
    });
    $("#btn-cfg-backup").addEventListener("click", () => (window.location.href = "/api/backup"));
  }

  // --- Bootstrap ---
  async function init() {
    $$(".nav-item").forEach((b) => b.addEventListener("click", () => switchView(b.dataset.view)));
    $("#btn-novo-mandado").addEventListener("click", () => openDrawer(null));
    $("#btn-quick-import").addEventListener("click", () => switchView("importar"));
    $("#btn-backup-sidebar").addEventListener("click", () => (window.location.href = "/api/backup"));
    $("#btn-guia-excecoes").addEventListener("click", () => $("#guia-modal").classList.add("open"));

    // Vídeo Explicativo do Manual (lazy load para manter o app rápido e offline-safe)
    const VIDEO_EMBED_URL = "https://drive.google.com/file/d/1izvsBABbdyPDl6gGTZAO35ok232yeCwE/preview";
    const openVideo = () => {
      $("#video-iframe").src = VIDEO_EMBED_URL;
      $("#video-modal").classList.add("open");
    };
    const closeVideo = () => {
      $("#video-modal").classList.remove("open");
      $("#video-iframe").src = "";
    };
    $("#btn-video-manual")?.addEventListener("click", openVideo);
    $("#btn-video-onboarding")?.addEventListener("click", openVideo);
    $("#video-close")?.addEventListener("click", closeVideo);
    $("#video-modal")?.addEventListener("click", (e) => { if (e.target.id === "video-modal") closeVideo(); });
    $("#guia-close").addEventListener("click", () => $("#guia-modal").classList.remove("open"));
    $("#guia-ok").addEventListener("click", () => $("#guia-modal").classList.remove("open"));

    // Devolver sem Cumprimento (Infoeproc 177)
    const closeSc = () => $("#sc-modal").classList.remove("open");
    $("#btn-devolver-sc").addEventListener("click", () => {
      $("#sc-motivo").value = "";
      $("#sc-count").textContent = "0";
      $("#sc-modal").classList.add("open");
    });
    $("#sc-motivo").addEventListener("input", (e) => { $("#sc-count").textContent = e.target.value.length; });
    $("#sc-close").addEventListener("click", closeSc);
    $("#sc-cancel").addEventListener("click", closeSc);
    $("#sc-confirm").addEventListener("click", async () => {
      const id = $("#mandado-form").elements.id.value;
      const motivo = $("#sc-motivo").value.trim();
      if (!motivo) return toast("Informe o motivo da devolução sem cumprimento.", "error");
      try {
        await api(`/api/mandados/${id}/devolver-sem-cumprimento`, { method: "POST", body: JSON.stringify({ motivo }) });
        toast("Devolvido sem cumprimento registrado (Infoeproc 177).", "success");
        closeSc();
        closeDrawer();
        if (state.view === "mandados") loadMandados();
        else if (state.view === "dashboard") loadDashboard();
        else if (state.view === "mapas") loadMapa();
      } catch (e) {
        toast(`Erro: ${e.message}`, "error");
      }
    });

    $("#drawer-close").addEventListener("click", closeDrawer);
    $("#drawer-cancel").addEventListener("click", closeDrawer);
    $("#drawer-backdrop").addEventListener("click", closeDrawer);
    $("#drawer-save").addEventListener("click", saveDrawer);
    $("#btn-excluir-mandado").addEventListener("click", deleteDrawer);
    $$(".tab-btn").forEach((b) => b.addEventListener("click", () => setDrawerTab(b.dataset.tab)));

    $("#mandado-form").elements.cumprimento_modalidade.addEventListener("change", (e) => {
      $("#mandado-form").elements.ufesp_qtd.value = UFESP_QTD_MAP[e.target.value] ?? 3;
      updateCalcPreview();
    });
    ["ufesp_qtd", "num_atos", "litros_gasolina", "preco_ato", "preco_gasolina", "valor_banespa", "valor_caixa", "justica_gratuita"].forEach((name) => {
      const el = $("#mandado-form").elements[name];
      if (el) { el.addEventListener("input", updateCalcPreview); el.addEventListener("change", updateCalcPreview); }
    });
    $("#mandado-form").elements.forma_pagamento.addEventListener("change", (e) => {
      const v = e.target.value;
      $("#mandado-form").elements.justica_gratuita.checked = v === "Justiça Gratuita";
      $("#mandado-form").elements.fazenda.checked = v === "Fazenda";
      updateCalcPreview();
    });

    $("#btn-gerar-doc").addEventListener("click", gerarDocumento);
    $("#btn-imprimir-doc").addEventListener("click", imprimirDocumento);
    $("#btn-copiar-doc").addEventListener("click", async () => {
      if (!$("#doc-preview-text").value.trim()) gerarDocumento();
      await navigator.clipboard.writeText($("#doc-preview-text").value);
      toast("Texto copiado para a área de transferência.", "success");
    });

    const closeLote = () => $("#lote-modal").classList.remove("open");
    $("#lote-close").addEventListener("click", closeLote);
    $("#lote-cancel").addEventListener("click", closeLote);
    $("#lote-apply").addEventListener("click", async () => {
      const payload = {
        ids: Array.from(state.selectedIds),
        resultado: $("#lote-resultado").value || null,
        num_atos: $("#lote-atos").value,
        devolucao_data: $("#lote-devolucao-data").value,
        procedimento: $("#lote-procedimento").value,
        justificativa: $("#lote-justificativa").value,
        cdm_status: $("#lote-cdm-status").value || "",
        sistema_origem: $("#lote-origem").value || "",
        marcar_devolvido: $("#lote-devolvido").checked ? 1 : 0,
        marcar_devolvido_hoje: $("#lote-devolvido-hoje").checked ? 1 : 0,
      };
      const res = await api("/api/mandados/lote", { method: "POST", body: JSON.stringify(payload) });
      toast(`${res.atualizados} mandado(s) atualizado(s) em lote.`, "success");
      state.selectedIds.clear();
      closeLote();
      loadMandados();
    });

    $("#onboarding-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const body = readForm(e.target);
        state.config = await api("/api/setup", { method: "POST", body: JSON.stringify(body) });
        $("#sidebar-comarca").textContent = `${state.config.comarca || "Comarca"} • UFESP ${fmtMoney(state.config.ufesp_valor || 38.42)}`;
        $("#onboarding-overlay").classList.remove("open");
        toast(`Bem-vindo(a), ${state.config.nome_oficial}! Dados salvos localmente.`, "success");
        switchView("dashboard");
      } catch (err) {
        toast(`Erro: ${err.message}`, "error");
      }
    });

    try {
      state.config = await api("/api/config");
      $("#sidebar-comarca").textContent = `${state.config.comarca || "Comarca"} • UFESP ${fmtMoney(state.config.ufesp_valor || 38.42)}`;
      if (!Number(state.config.setup_concluido) || !(state.config.nome_oficial || "").trim()) {
        $("#onboarding-overlay").classList.add("open");
      }
    } catch {}
    switchView("dashboard");
  }

  document.addEventListener("DOMContentLoaded", init);
})();
