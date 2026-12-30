/* Frontend local do Espelho Financeiro (PT-BR, R$ 1.234,56, dd/mm/aaaa) */
const state = {
  data: null,
  clientes: null,
  cenario: "A",
  clienteSubtab: "bons",
  estoqueSort: { col: "dias_parado", dir: -1 },
};

const fmtBRL = (v) =>
  Number(v || 0).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const fmtNum = (v, dec = 2) =>
  Number(v || 0).toLocaleString("pt-BR", { minimumFractionDigits: dec, maximumFractionDigits: dec });
const fmtPct = (v) => `${fmtNum(v, 1)}%`;
const fmtDate = (iso) => {
  if (!iso) return "—";
  const [y, m, d] = iso.split("-");
  return `${d}/${m}/${y}`;
};
const fmtMonth = (ym) => {
  if (!ym) return "—";
  const [y, m] = ym.split("-");
  return `${m}/${y}`;
};
const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  setTimeout(() => el.classList.remove("show"), 2600);
}

async function fetchDashboard() {
  const res = await fetch("/api/dashboard");
  if (!res.ok) throw new Error(await res.text());
  state.data = await res.json();
  renderAll();
}

async function simulateWith(partialParams) {
  const payload = { ...state.data.parametros, ...partialParams, _salvar: true };
  const res = await fetch("/api/dashboard/simular", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    showToast("Erro ao recalcular parâmetros.");
    return;
  }
  state.data = await res.json();
  renderAll();
  showToast("Parâmetros salvos e indicadores recalculados.");
}

async function fetchClientes(meses = null) {
  const url = meses ? `/api/clientes/reativacao?meses=${meses}` : "/api/clientes/reativacao";
  const res = await fetch(url);
  if (!res.ok) return;
  state.clientes = await res.json();
  renderClientes();
}

function renderAll() {
  const d = state.data;
  if (!d) return;
  document.getElementById("badge-modo").textContent = `v${d.meta.versao || "1.0.0"} · ${d.meta.modo_acesso} · ${d.meta.banco_copia}`;
  document.getElementById("inp-inicio").value = d.parametros.periodo_inicio;
  document.getElementById("inp-fim").value = d.parametros.periodo_fim;
  document.getElementById("inp-ref").value = d.parametros.data_referencia;
  document.getElementById("inp-markup-inf").value = d.parametros.markup_informado_pct;
  document.getElementById("inp-meses-parado").value = d.parametros.meses_estoque_parado;
  document.getElementById("chk-somente-nfv").checked = !!d.parametros.somente_com_venda_nfv_item;
  document.getElementById("inp-meses-cli").value = d.parametros.meses_inatividade_clientes || 3;

  // Parâmetros fluxo
  const p = d.parametros;
  document.getElementById("p-saldo").value = p.saldo_inicial_caixa;
  document.getElementById("p-primeiro-mes").value = p.primeiro_mes_projecao;
  document.getElementById("p-meses").value = p.meses_projecao;
  document.getElementById("p-var-receb").value = p.variacao_mensal_recebimentos_pct;
  document.getElementById("p-cobr-extra").value = p.cobranca_extra_atrasados_mes;
  document.getElementById("p-liq-pct").value = p.liquidacao_estoque_pct_mes;
  document.getElementById("p-liq-desc").value = p.liquidacao_desconto_pct;
  document.getElementById("p-promo-pct").value = p.promocao_pct_mes;
  document.getElementById("p-promo-desc").value = p.promocao_desconto_pct;
  document.getElementById("p-com-pct").value = p.comissao_pct;
  document.getElementById("p-com-enc").value = p.comissao_encargos_pct;
  document.getElementById("p-meta").value = p.meta_mensal_vendas;
  document.getElementById("p-aumento").value = p.aumento_esperado_vendas_pct;

  renderResumo();
  renderRecebimentos();
  renderCompras();
  renderEstoque();
  renderFluxo();
  renderConferencia();
}

function cardHTML(label, value, sub = "", cls = "") {
  return `<div class="card ${cls}"><div class="card-label">${esc(label)}</div><div class="card-value">${esc(value)}</div>${sub ? `<div class="card-sub">${sub}</div>` : ""}</div>`;
}

/* ---------------- 1. RESUMO ---------------- */
function renderResumo() {
  const { receita, pe_economico, pe_caixa } = state.data;
  const peReal = pe_economico.real;
  const cxCls = pe_caixa.resultado_caixa < 0 ? "negative" : "positive";
  const econCls = peReal.resultado_mensal < 0 ? "negative" : "positive";

  document.getElementById("resumo-cards").innerHTML = [
    cardHTML("Receita Média / Mês", fmtBRL(receita.vendas_medias_mes), `Total ${fmtBRL(receita.vendas_total)} em ${fmtNum(receita.meses, 2)} meses`),
    cardHTML("Margem Bruta Real", fmtPct(receita.margem_bruta_real_pct), `Markup real ${fmtPct(receita.markup_real_pct)} (dif. ${fmtNum(receita.diferenca_markup_pp, 1)} p.p. vs. ${fmtPct(receita.markup_informado_pct)})`),
    cardHTML("Ponto de Equilíbrio (Real)", fmtBRL(peReal.ponto_equilibrio_mes), `${fmtBRL(peReal.ponto_equilibrio_dia)}/dia · Rec/PE ${fmtNum(peReal.receita_sobre_pe, 2)}x`),
    cardHTML("Resultado Econômico / Mês", fmtBRL(peReal.resultado_mensal), `Margem segurança ${fmtPct(peReal.margem_seguranca_pct)}`, econCls),
    cardHTML("Resultado de Caixa / Mês", fmtBRL(pe_caixa.resultado_caixa), `Margem de caixa ${fmtPct(pe_caixa.margem_caixa_pct)} · Rec. necessário ${fmtBRL(pe_caixa.recebimento_necessario)}`, cxCls),
    cardHTML("Situação do Caixa", pe_caixa.situacao, `Compras − CMV: ${fmtBRL(pe_caixa.diferenca_compras_cmv)}/mês vira estoque`, cxCls),
  ].join("");

  const peInf = pe_economico.informado;
  document.getElementById("pe-econ-table").innerHTML = `
    <table>
      <thead><tr><th>Indicador</th><th class="num">Versão Real</th><th class="num">Markup Informado</th></tr></thead>
      <tbody>
        <tr><td>Receita mensal média</td><td class="num">${fmtBRL(peReal.receita_mensal)}</td><td class="num">${fmtBRL(peInf.receita_mensal)}</td></tr>
        <tr><td>CMV mensal</td><td class="num">${fmtBRL(peReal.cmv_mensal)}</td><td class="num">${fmtBRL(peInf.cmv_mensal)}</td></tr>
        <tr><td>Despesas variáveis (Simples + var.)</td><td class="num">${fmtBRL(peReal.variaveis_operacionais)}</td><td class="num">${fmtBRL(peInf.variaveis_operacionais)}</td></tr>
        <tr><td>Margem de contribuição (R$)</td><td class="num">${fmtBRL(peReal.margem_contribuicao_rs)}</td><td class="num">${fmtBRL(peInf.margem_contribuicao_rs)}</td></tr>
        <tr><td>Margem de contribuição (%)</td><td class="num">${fmtPct(peReal.margem_contribuicao_pct)}</td><td class="num">${fmtPct(peInf.margem_contribuicao_pct)}</td></tr>
        <tr><td>Custos fixos (incl. Difal)</td><td class="num">${fmtBRL(peReal.custos_fixos)}</td><td class="num">${fmtBRL(peInf.custos_fixos)}</td></tr>
        <tr class="total-row"><td>Ponto de equilíbrio / mês</td><td class="num">${fmtBRL(peReal.ponto_equilibrio_mes)}</td><td class="num">${fmtBRL(peInf.ponto_equilibrio_mes)}</td></tr>
        <tr><td>Ponto de equilíbrio / dia</td><td class="num">${fmtBRL(peReal.ponto_equilibrio_dia)}</td><td class="num">${fmtBRL(peInf.ponto_equilibrio_dia)}</td></tr>
        <tr><td>Resultado mensal</td><td class="num ${peReal.resultado_mensal < 0 ? "text-neg" : "text-pos"}">${fmtBRL(peReal.resultado_mensal)}</td><td class="num ${peInf.resultado_mensal < 0 ? "text-neg" : "text-pos"}">${fmtBRL(peInf.resultado_mensal)}</td></tr>
        <tr><td>Margem de segurança</td><td class="num">${fmtPct(peReal.margem_seguranca_pct)}</td><td class="num">${fmtPct(peInf.margem_seguranca_pct)}</td></tr>
      </tbody>
    </table>`;

  // Gráfico PE
  const pts = peReal.grafico;
  LocalCharts.renderLineChart(document.getElementById("chart-pe"), {
    labels: pts.map((p) => LocalCharts.fmtBRLShort(p.vendas)),
    series: [
      { name: "Receita", color: "#15803d", values: pts.map((p) => p.receita) },
      { name: "Custo Total (Fixo + Variável)", color: "#b91c1c", values: pts.map((p) => p.custo_total) },
    ],
  });

  // Editor de despesas
  const itens = state.data.despesas_resolvidas.itens;
  document.getElementById("despesas-editor").innerHTML = `
    <table id="tbl-despesas">
      <thead>
        <tr>
          <th>Despesa</th>
          <th>Classificação</th>
          <th>Regra</th>
          <th class="num">Valor / % (Azul)</th>
          <th class="num">Valor Mensal Efetivo</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        ${itens.map((it, idx) => `
          <tr data-idx="${idx}" data-id="${esc(it.id)}">
            <td><input class="input-blue d-nome" value="${esc(it.nome)}" /></td>
            <td>
              <select class="input-blue d-tipo">
                <option value="Fixo" ${it.tipo === "Fixo" ? "selected" : ""}>Fixo</option>
                <option value="Variavel" ${it.tipo === "Variavel" ? "selected" : ""}>Variável</option>
              </select>
            </td>
            <td>
              <select class="input-blue d-modo">
                <option value="fixo" ${it.modo === "fixo" ? "selected" : ""}>Valor mensal (R$)</option>
                <option value="salario_encargos" ${it.modo === "salario_encargos" ? "selected" : ""}>Salário × 1,3</option>
                <option value="pct_receita" ${it.modo === "pct_receita" ? "selected" : ""}>% da receita</option>
                <option value="pct_compras" ${it.modo === "pct_compras" ? "selected" : ""}>% das compras</option>
              </select>
            </td>
            <td class="num"><input type="number" step="0.01" class="input-blue d-valor" value="${it.valor_param}" style="text-align:right;width:110px" /></td>
            <td class="num"><strong>${fmtBRL(it.valor_mensal)}</strong></td>
            <td><button class="btn btn-danger btn-sm btn-del-desp" data-idx="${idx}">×</button></td>
          </tr>`).join("")}
        <tr class="total-row">
          <td colspan="4">Total Despesas Operacionais (Fixos c/ Difal: ${fmtBRL(state.data.despesas_resolvidas.fixos_com_difal)} · Variáveis op.: ${fmtBRL(state.data.despesas_resolvidas.variaveis_operacionais)})</td>
          <td class="num">${fmtBRL(state.data.despesas_resolvidas.fixos_com_difal + state.data.despesas_resolvidas.variaveis_operacionais)}</td>
          <td></td>
        </tr>
      </tbody>
    </table>`;

  document.querySelectorAll(".btn-del-desp").forEach((b) => {
    b.addEventListener("click", () => {
      const idx = Number(b.dataset.idx);
      const list = collectDespesasFromDOM();
      list.splice(idx, 1);
      simulateWith({ despesas: list });
    });
  });

  // Despesas reais do banco
  const dbDesp = state.data.despesas_banco;
  const rowsBanco = [...dbDesp.caixa, ...dbDesp.banco, ...dbDesp.contas_pagar];
  document.getElementById("despesas-banco-table").innerHTML = rowsBanco.length
    ? `<table>
        <thead><tr><th>Origem no Banco</th><th>Conta / Plano de Contas</th><th class="num">Lançamentos</th><th class="num">Total no Período</th></tr></thead>
        <tbody>
          ${rowsBanco.slice(0, 25).map((r) => `<tr><td><code>${esc(r.origem)}</code></td><td>${esc(r.conta)}</td><td class="num">${r.qtd}</td><td class="num">${fmtBRL(r.total)}</td></tr>`).join("")}
        </tbody>
      </table>`
    : `<p class="text-muted">Nenhuma saída operacional registrada em TB_MOVDIARIO_CAIXA, TB_BANCO_CTA_MOVTO ou V_CONTAS_PAGAR no período selecionado.</p>`;
}

function collectDespesasFromDOM() {
  const rows = document.querySelectorAll("#tbl-despesas tbody tr[data-idx]");
  return Array.from(rows).map((tr, i) => ({
    id: tr.dataset.id || `custom_${i}`,
    nome: tr.querySelector(".d-nome").value.trim() || "Despesa",
    tipo: tr.querySelector(".d-tipo").value,
    modo: tr.querySelector(".d-modo").value,
    valor: parseFloat(tr.querySelector(".d-valor").value) || 0,
  }));
}

/* ---------------- 2. RECEBIMENTOS ---------------- */
function renderRecebimentos() {
  const r = state.data.recebimentos;
  document.getElementById("receb-cards").innerHTML = [
    cardHTML("Recebimento Médio / Mês", fmtBRL(r.recebimento_medio_mensal), `${r.qtd_liquidados_12m} títulos liquidados nos últimos 12 meses`),
    cardHTML("A Prazo / Mês", fmtBRL(r.recebimento_prazo_mes), `Dos quais atrasados (>30d): ${fmtBRL(r.cobrancas_atrasados_mes)}`),
    cardHTML("À Vista / Mês", fmtBRL(r.recebimento_vista_mes), "Emissão = data do recebimento"),
    cardHTML("Contas a Receber (Aberto)", fmtBRL(r.contas_receber_aberto), `${r.qtd_titulos_abertos} títulos em aberto`),
    cardHTML("Em Atraso", fmtBRL(r.em_atraso), `${fmtPct(r.pct_em_atraso)} da carteira (${r.qtd_titulos_atraso} títulos)`, r.pct_em_atraso > 30 ? "negative" : "warn"),
  ].join("");

  document.getElementById("faixas-table").innerHTML = `
    <table>
      <thead><tr><th>Faixa de Atraso</th><th class="num">Títulos</th><th class="num">Valor</th><th class="num">% do Atraso</th></tr></thead>
      <tbody>
        ${r.faixas_atraso.map((f) => `<tr><td>${esc(f.faixa)}</td><td class="num">${f.qtd_titulos}</td><td class="num">${fmtBRL(f.valor)}</td><td class="num">${fmtPct(f.pct_atraso)}</td></tr>`).join("")}
        <tr class="total-row"><td>Total em Atraso</td><td class="num">${r.qtd_titulos_atraso}</td><td class="num">${fmtBRL(r.em_atraso)}</td><td class="num">100,0%</td></tr>
      </tbody>
    </table>`;

  LocalCharts.renderBarChart(document.getElementById("chart-faixas"), {
    labels: r.faixas_atraso.map((f) => f.faixa),
    values: r.faixas_atraso.map((f) => f.valor),
    color: "#b91c1c",
  });

  document.getElementById("top10-valor-table").innerHTML = `
    <table>
      <thead><tr><th>#</th><th>Cliente</th><th class="num">Títulos</th><th class="num">Valor em Atraso</th></tr></thead>
      <tbody>
        ${r.top10_valor.map((c, i) => `<tr><td>${i + 1}</td><td>${esc(c.cliente)}</td><td class="num">${c.qtd_titulos}</td><td class="num text-neg">${fmtBRL(c.valor_atraso)}</td></tr>`).join("")}
      </tbody>
    </table>`;

  document.getElementById("top10-tempo-table").innerHTML = `
    <table>
      <thead><tr><th>#</th><th>Cliente</th><th class="num">Venc. + Antigo</th><th class="num">Dias</th><th class="num">Valor</th></tr></thead>
      <tbody>
        ${r.top10_tempo.map((c, i) => `<tr><td>${i + 1}</td><td>${esc(c.cliente)}</td><td class="num">${fmtDate(c.vencimento_mais_antigo)}</td><td class="num text-neg">${c.dias_mais_antigo}d</td><td class="num">${fmtBRL(c.valor_atraso)}</td></tr>`).join("")}
      </tbody>
    </table>`;
}

/* ---------------- 3. COMPRAS ---------------- */
function renderCompras() {
  const c = state.data.compras;
  const confOk = Math.abs(c.diferenca_conferencia) < 0.05;
  document.getElementById("compras-cards").innerHTML = [
    cardHTML("Notas de Compra", `${c.total_notas} notas`, `${c.total_parcelas} parcelas vinculadas`),
    cardHTML("Valor Total das Compras", fmtBRL(c.total_valor), confOk ? "Conferência parcelas = notas OK" : `Dif. parcelas vs notas: ${fmtBRL(c.diferenca_conferencia)}`, confOk ? "positive" : "warn"),
    cardHTML("Compras Médias / Mês", fmtBRL(c.compras_medias_mes), `Saldo médio a pagar: ${fmtBRL(c.saldo_medio_fornecedores)}`),
    cardHTML("Prazo Médio (da Entrada)", `${fmtNum(c.prazo_medio_entrada_dias, 1)} dias`, `Da emissão: ${fmtNum(c.prazo_medio_emissao_dias, 1)}d · Emissão→Entrada: ${fmtNum(c.intervalo_medio_emissao_entrada_dias, 1)}d`),
  ].join("");

  document.getElementById("compras-parcelas-table").innerHTML = `
    <table>
      <thead><tr><th>Parcelamento</th><th class="num">Notas</th><th class="num">Valor</th><th class="num">% Valor</th><th class="num">Intervalo Médio</th><th class="num">Prazo Ponderado</th></tr></thead>
      <tbody>
        ${c.tabela_parcelas.map((r) => `<tr><td><strong>${esc(r.parcelas)}</strong></td><td class="num">${r.notas}</td><td class="num">${fmtBRL(r.valor)}</td><td class="num">${fmtPct(r.pct_valor)}</td><td class="num">${fmtNum(r.intervalo_medio_dias, 1)}d</td><td class="num">${fmtNum(r.prazo_medio_dias, 1)}d</td></tr>`).join("")}
        <tr class="total-row"><td>Total Geral</td><td class="num">${c.total_notas}</td><td class="num">${fmtBRL(c.total_valor)}</td><td class="num">100,0%</td><td class="num">—</td><td class="num">${fmtNum(c.prazo_medio_entrada_dias, 1)}d</td></tr>
      </tbody>
    </table>`;

  LocalCharts.renderBarChart(document.getElementById("chart-dist-compras"), {
    labels: c.distribuicao_pagamento.map((d) => d.label),
    values: c.distribuicao_pagamento.map((d) => d.pct),
    color: "#1d4ed8",
    yFormatter: (v) => `${v.toFixed(0)}%`,
    valueFormatter: (v) => `${fmtNum(v, 1)}%`,
  });

  document.getElementById("compras-condicoes-table").innerHTML = `
    <table>
      <thead><tr><th>Condição Negociada (dias da emissão)</th><th class="num">Notas</th><th class="num">% das Notas</th></tr></thead>
      <tbody>
        ${c.tabela_condicoes.map((r) => `<tr><td>${esc(r.condicao)}</td><td class="num">${r.notas}</td><td class="num">${fmtPct(r.pct_notas)}</td></tr>`).join("")}
      </tbody>
    </table>`;
}

/* ---------------- 4. ESTOQUE ---------------- */
function getFilteredEstoque() {
  const q = (document.getElementById("inp-busca-estoque").value || "").toLowerCase().trim();
  const sit = document.getElementById("sel-situacao-estoque")?.value || "";
  const list = state.data.estoque.itens_parados.filter(
    (it) =>
      (!sit || it.situacao_compra_venda === sit) &&
      (!q || it.referencia.toLowerCase().includes(q) || it.descricao.toLowerCase().includes(q))
  );
  const { col, dir } = state.estoqueSort;
  return list.sort((a, b) => {
    const va = a[col] ?? "";
    const vb = b[col] ?? "";
    if (typeof va === "number" && typeof vb === "number") return (va - vb) * dir;
    return String(va).localeCompare(String(vb), "pt-BR") * dir;
  });
}

function renderEstoque() {
  const e = state.data.estoque;
  document.getElementById("estoque-cards").innerHTML = [
    cardHTML("Estoque a Custo", fmtBRL(e.estoque_custo), `${e.total_itens} itens · ${fmtNum(e.total_pecas, 0)} peças (QTD_ATUAL > 0)`),
    cardHTML("Estoque a Preço de Venda", fmtBRL(e.estoque_venda), `Markup embutido: ${fmtPct(e.markup_embutido_pct)}`),
    cardHTML("Cobertura de Estoque", `${fmtNum(e.cobertura_meses, 1)} meses`, "Estoque a custo ÷ CMV mensal"),
    cardHTML(`Parado > ${e.meses_criterio_parado} meses (Custo)`, fmtBRL(e.parado_custo), `${fmtPct(e.parado_pct_custo)} do estoque · ${e.parado_itens_qtd} itens (${fmtNum(e.parado_pecas, 0)} peças)`, "warn"),
    cardHTML(`Parado > ${e.meses_criterio_parado} meses (Venda)`, fmtBRL(e.parado_venda), e.somente_com_venda_nfv_item ? "Filtro: apenas já vendidos em TB_NFV_ITEM_2" : "Regra: comparação Compra × Venda (V_ESTOQUE_2)"),
  ].join("");

  const cvRows = e.resumo_compra_venda || [];
  document.getElementById("estoque-cv-table").innerHTML = `
    <table>
      <thead>
        <tr>
          <th>Situação Compra × Venda</th>
          <th class="num">Parados (Itens)</th>
          <th class="num">Parados (Custo)</th>
          <th class="num">% do Estoque</th>
          <th class="num">Giro OK / Recém-comprado (Itens)</th>
          <th class="num">Giro OK (Custo)</th>
        </tr>
      </thead>
      <tbody>
        ${cvRows.map((r) => `
          <tr>
            <td><strong>${esc(r.situacao)}</strong></td>
            <td class="num text-neg">${r.parado_itens}</td>
            <td class="num text-neg">${fmtBRL(r.parado_custo)}</td>
            <td class="num">${fmtPct(r.parado_pct)}</td>
            <td class="num text-pos">${r.giro_ok_itens}</td>
            <td class="num text-pos">${fmtBRL(r.giro_ok_custo)}</td>
          </tr>`).join("")}
      </tbody>
    </table>`;

  const rows = getFilteredEstoque();
  const cols = [
    ["referencia", "Referência", ""],
    ["descricao", "Descrição", ""],
    ["situacao_compra_venda", "Compra × Venda", ""],
    ["quantidade", "Qtd Atual", "num"],
    ["custo_unitario", "Custo Unit.", "num"],
    ["custo_total", "Custo Total", "num"],
    ["preco_venda", "Preço Venda", "num"],
    ["ultima_compra", "Últ. Compra", "num"],
    ["ultima_venda", "Últ. Venda", "num"],
    ["dias_parado", "Dias Parado", "num"],
  ];

  document.getElementById("estoque-parado-table").innerHTML = `
    <p class="text-muted" style="margin:0 0 8px">Exibindo ${Math.min(rows.length, 250)} de ${rows.length} itens parados (clique no cabeçalho para ordenar; use Exportar CSV para todos).</p>
    <table>
      <thead><tr>${cols.map(([k, lbl, cls]) => `<th class="${cls} sortable" data-sort="${k}">${lbl}</th>`).join("")}</tr></thead>
      <tbody>
        ${rows.slice(0, 250).map((it) => `
          <tr>
            <td>${esc(it.referencia)}</td>
            <td>${esc(it.descricao)}</td>
            <td><span class="pill ${it.situacao_compra_venda.startsWith("Nunca") ? "pill-red" : "pill-amber"}">${esc(it.situacao_compra_venda)}</span></td>
            <td class="num">${fmtNum(it.quantidade, 0)}</td>
            <td class="num">${fmtBRL(it.custo_unitario)}</td>
            <td class="num">${fmtBRL(it.custo_total)}</td>
            <td class="num">${fmtBRL(it.preco_venda)}</td>
            <td class="num">${fmtDate(it.ultima_compra)}</td>
            <td class="num">${fmtDate(it.ultima_venda)}</td>
            <td class="num text-neg">${it.dias_parado}d</td>
          </tr>`).join("")}
      </tbody>
    </table>`;

  document.querySelectorAll("#estoque-parado-table th.sortable").forEach((th) => {
    th.addEventListener("click", () => {
      const col = th.dataset.sort;
      if (state.estoqueSort.col === col) state.estoqueSort.dir *= -1;
      else state.estoqueSort = { col, dir: -1 };
      renderEstoque();
    });
  });
}

/* ---------------- 5. FLUXO DE CAIXA ---------------- */
function renderFluxo() {
  const fl = state.data.fluxo;
  const cen = fl.cenarios[state.cenario];
  document.getElementById("info-comissao-min").textContent =
    `Aumento mínimo de vendas para a comissão se pagar (Cenário C): ${fmtPct(fl.aumento_minimo_comissao_pct)}`;

  document.getElementById("titulo-chart-fluxo").textContent = `Entradas, Saídas e Saldo — Cenário ${cen.id}: ${cen.nome}`;
  document.getElementById("titulo-tabela-fluxo").textContent = `Projeção Mensal — Cenário ${cen.id}: ${cen.nome}`;

  const labels = cen.meses.map((m) => fmtMonth(m.mes));
  LocalCharts.renderLineChart(document.getElementById("chart-fluxo-cen"), {
    labels,
    series: [
      { name: "Entradas", color: "#15803d", values: cen.meses.map((m) => m.entradas) },
      { name: "Saídas", color: "#b91c1c", values: cen.meses.map((m) => m.saidas) },
      { name: "Saldo Final", color: "#1d4ed8", values: cen.meses.map((m) => m.saldo_final), dashed: true },
    ],
  });

  LocalCharts.renderLineChart(document.getElementById("chart-fluxo-comp"), {
    labels,
    series: [
      { name: "Cenário A (Atual)", color: "#b91c1c", values: fl.cenarios.A.meses.map((m) => m.saldo_final) },
      { name: "Cenário B (Com estoque)", color: "#d97706", values: fl.cenarios.B.meses.map((m) => m.saldo_final) },
      { name: "Cenário C (Comissão + Promoção)", color: "#15803d", values: fl.cenarios.C.meses.map((m) => m.saldo_final) },
    ],
  });

  const rowsSpec = [
    ["Saldo Inicial", "saldo_inicial", false],
    ["(+) Recebimento a prazo", "receb_prazo", false],
    ["(+) Recebimento à vista", "receb_vista", false],
    ["(+) Cobrança extra atrasados", "cobranca_extra", false],
    ["(+) Venda promoção / liquidação", "venda_extra", false],
    ["Total de Entradas", "entradas", true],
    ["(−) Pagamento de compras", "pagto_compras", false],
    ["(−) Difal", "difal", false],
    ["(−) Imposto (Simples Nacional)", "simples", false],
    ["(−) Gastos variáveis", "gastos_variaveis", false],
    ...cen.fixas_linhas.map((fx) => [`(−) Fixo: ${fx.nome}`, `__fx_${fx.id}`, false]),
    ["(−) Comissão vendedora", "comissao", false],
    ["Total de Saídas", "saidas", true],
    ["Resultado do Mês", "resultado", true],
    ["Saldo Final de Caixa", "saldo_final", true],
    ["Estoque Inicial (custo)", "estoque_inicial", false],
    ["Compras do Mês", "compras_mes", false],
    ["CMV Vendas Regulares", "custo_vendas_regulares", false],
    ["Custo Peças Liquidadas", "custo_pecas_liquidadas", false],
    ["Estoque Final (custo)", "estoque_final", true],
    ["Cobertura do Estoque (meses)", "cobertura_meses", false],
  ];

  const getVal = (m, key) => (key.startsWith("__fx_") ? m.despesas_fixas_detalhe[key.slice(5)] : m[key]);
  const getSummary = (obj, key) => {
    if (key.startsWith("__fx_")) {
      const fx = cen.fixas_linhas.find((x) => x.id === key.slice(5));
      return fx ? fx.valor : 0;
    }
    return obj[key];
  };

  document.getElementById("fluxo-table").innerHTML = `
    <table>
      <thead>
        <tr>
          <th>Linha</th>
          ${labels.map((l) => `<th class="num">${l}</th>`).join("")}
          <th class="num">Média/mês</th>
          <th class="num">Total</th>
        </tr>
      </thead>
      <tbody>
        ${rowsSpec.map(([label, key, bold]) => {
          const isCov = key === "cobertura_meses";
          const fmt = isCov ? (v) => `${fmtNum(v, 1)}m` : fmtBRL;
          const mediaVal = isCov ? "—" : key === "saldo_inicial" || key === "estoque_inicial" ? "—" : fmt(getSummary(cen.media_mes, key));
          const totVal = isCov ? "—" : key.startsWith("__fx_") ? fmt(getSummary(cen.media_mes, key) * cen.meses.length) : fmt(getSummary(cen.total, key));
          return `<tr class="${bold ? "total-row" : ""}">
            <td>${esc(label)}</td>
            ${cen.meses.map((m) => {
              const v = getVal(m, key);
              const cls = (key === "resultado" || key === "saldo_final") ? (v < 0 ? "text-neg" : "text-pos") : "";
              return `<td class="num ${cls}">${fmt(v)}</td>`;
            }).join("")}
            <td class="num">${mediaVal}</td>
            <td class="num">${totVal}</td>
          </tr>`;
        }).join("")}
      </tbody>
    </table>`;
}

/* ---------------- 6. REATIVAÇÃO DE CLIENTES ---------------- */
function renderClientes() {
  if (!state.clientes) return;
  const c = state.clientes;
  document.getElementById("clientes-cards").innerHTML = [
    cardHTML(`Bons Pagadores Inativos (> ${c.meses_inatividade} meses)`, `${c.bons_pagadores_inativos.length} clientes`, `Sem atraso em aberto e última compra antes de ${fmtDate(c.data_corte)}`, "positive"),
    cardHTML("Clientes de Compra Única", `${c.compra_unica.length} clientes`, "Compraram apenas 1 vez em TB_NFVENDA_2 e não retornaram", "warn"),
  ].join("");

  const q = (document.getElementById("inp-busca-clientes").value || "").toLowerCase().trim();
  const src = state.clienteSubtab === "bons" ? c.bons_pagadores_inativos : c.compra_unica;
  const list = src.filter(
    (x) => !q || x.cliente.toLowerCase().includes(q) || x.endereco.toLowerCase().includes(q) || x.celular.toLowerCase().includes(q)
  );

  document.getElementById("clientes-table").innerHTML = `
    <p class="text-muted" style="margin:0 0 8px">Exibindo ${list.length} clientes (dados de V_CLIENTES, apenas em localhost).</p>
    <table>
      <thead>
        <tr>
          <th>Cliente</th>
          <th>Endereço (V_CLIENTES)</th>
          <th>Celular (DDD + Fone)</th>
          <th class="num">Compras</th>
          <th class="num">Últ. Compra</th>
          <th class="num">Dias s/ Comprar</th>
          <th class="num">Total Comprado</th>
          <th class="num">Pontualidade</th>
        </tr>
      </thead>
      <tbody>
        ${list.map((x) => `
          <tr>
            <td><strong>${esc(x.cliente)}</strong></td>
            <td>${esc(x.endereco)}</td>
            <td style="white-space:nowrap">${esc(x.celular)}</td>
            <td class="num">${x.qtd_compras}</td>
            <td class="num">${fmtDate(x.ultima_compra)}</td>
            <td class="num">${x.dias_sem_comprar}d</td>
            <td class="num">${fmtBRL(x.total_comprado)}</td>
            <td class="num"><span class="pill ${x.pct_pontualidade >= 80 ? "pill-green" : "pill-amber"}">${fmtPct(x.pct_pontualidade)}</span></td>
          </tr>`).join("")}
      </tbody>
    </table>`;
}

/* ---------------- 7. CONFERÊNCIA ---------------- */
function renderConferencia() {
  const list = state.data.conferencia;
  const fmtUnit = (v, u) => (u === "R$" ? fmtBRL(v) : u === "%" ? fmtPct(v) : u === "dias" ? `${fmtNum(v, 2)} d` : fmtNum(v, 0));
  document.getElementById("conferencia-table").innerHTML = `
    <table>
      <thead><tr><th>Indicador</th><th class="num">Página (Banco Real)</th><th class="num">Planilha (Ref.)</th><th class="num">Diferença</th><th>Observação</th></tr></thead>
      <tbody>
        ${list.map((r) => {
          const ok = Math.abs(r.diferenca) <= 0.15;
          return `<tr>
            <td><strong>${esc(r.indicador)}</strong></td>
            <td class="num">${fmtUnit(r.pagina, r.unidade)}</td>
            <td class="num">${fmtUnit(r.planilha, r.unidade)}</td>
            <td class="num"><span class="pill ${ok ? "pill-green" : "pill-amber"}">${r.diferenca > 0 ? "+" : ""}${fmtUnit(r.diferenca, r.unidade)}</span></td>
            <td class="text-muted">${esc(r.observacao)}</td>
          </tr>`;
        }).join("")}
      </tbody>
    </table>`;
}

/* ---------------- CSV EXPORT ---------------- */
function downloadCSV(filename, headers, rows) {
  const csv = [headers, ...rows]
    .map((r) => r.map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`).join(";"))
    .join("\r\n");
  const blob = new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8;" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
}

/* ---------------- EVENTS ---------------- */
function bindEvents() {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
      if (btn.dataset.tab === "clientes" && !state.clientes) fetchClientes();
      // Re-render charts on visible tab for accurate width
      if (state.data) {
        if (btn.dataset.tab === "resumo") renderResumo();
        if (btn.dataset.tab === "recebimentos") renderRecebimentos();
        if (btn.dataset.tab === "compras") renderCompras();
        if (btn.dataset.tab === "fluxo") renderFluxo();
      }
    });
  });

  document.getElementById("btn-aplicar-datas").addEventListener("click", () => {
    simulateWith({
      periodo_inicio: document.getElementById("inp-inicio").value,
      periodo_fim: document.getElementById("inp-fim").value,
      data_referencia: document.getElementById("inp-ref").value,
    });
  });

  document.getElementById("btn-verificar-versao").addEventListener("click", async () => {
    const btn = document.getElementById("btn-verificar-versao");
    btn.disabled = true;
    btn.textContent = "Verificando...";
    try {
      const res = await fetch("/api/versao/verificar");
      const info = await res.json();
      if (info.atualizacao_disponivel && info.installer_url) {
        if (confirm(`${info.mensagem}\n\nDeseja baixar e atualizar automaticamente agora?`)) {
          btn.textContent = "Baixando e instalando...";
          const upRes = await fetch("/api/versao/atualizar", { method: "POST" });
          const upInfo = await upRes.json();
          showToast(upInfo.mensagem || "Atualização iniciada! Recarregue em alguns segundos.");
        }
      } else {
        showToast(info.mensagem || "Versão verificada.");
      }
    } catch {
      showToast("Não foi possível verificar atualizações.");
    } finally {
      btn.disabled = false;
      btn.textContent = "Verificar versão";
    }
  });

  document.getElementById("btn-add-despesa").addEventListener("click", () => {
    const list = collectDespesasFromDOM();
    list.push({ id: `desp_${Date.now()}`, nome: "Nova despesa", tipo: "Fixo", modo: "fixo", valor: 0 });
    simulateWith({ despesas: list });
  });

  document.getElementById("btn-salvar-despesas").addEventListener("click", () => {
    simulateWith({
      markup_informado_pct: parseFloat(document.getElementById("inp-markup-inf").value) || 110,
      despesas: collectDespesasFromDOM(),
    });
  });

  document.getElementById("btn-aplicar-estoque").addEventListener("click", () => {
    simulateWith({
      meses_estoque_parado: parseInt(document.getElementById("inp-meses-parado").value, 10) || 5,
      somente_com_venda_nfv_item: document.getElementById("chk-somente-nfv").checked,
    });
  });

  document.getElementById("inp-busca-estoque").addEventListener("input", () => renderEstoque());
  document.getElementById("sel-situacao-estoque").addEventListener("change", () => renderEstoque());

  document.getElementById("btn-export-estoque").addEventListener("click", () => {
    const rows = getFilteredEstoque();
    downloadCSV(
      "estoque_parado.csv",
      ["Referencia", "Descricao", "SituacaoCompraVenda", "Quantidade", "CustoUnitario", "CustoTotal", "PrecoVenda", "UltimaCompra", "UltimaVenda", "QtdComprada", "QtdVendida", "DiasParado"],
      rows.map((r) => [r.referencia, r.descricao, r.situacao_compra_venda, r.quantidade, r.custo_unitario, r.custo_total, r.preco_venda, fmtDate(r.ultima_compra), fmtDate(r.ultima_venda), r.qtd_comprada, r.qtd_vendida, r.dias_parado])
    );
  });

  document.querySelectorAll("#scenario-bar .scenario-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#scenario-bar .scenario-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.cenario = btn.dataset.cen;
      renderFluxo();
    });
  });

  document.getElementById("btn-recalcular-fluxo").addEventListener("click", () => {
    simulateWith({
      saldo_inicial_caixa: parseFloat(document.getElementById("p-saldo").value) || 0,
      primeiro_mes_projecao: document.getElementById("p-primeiro-mes").value || "2027-01",
      meses_projecao: parseInt(document.getElementById("p-meses").value, 10) || 12,
      variacao_mensal_recebimentos_pct: parseFloat(document.getElementById("p-var-receb").value) || 0,
      cobranca_extra_atrasados_mes: parseFloat(document.getElementById("p-cobr-extra").value) || 0,
      liquidacao_estoque_pct_mes: parseFloat(document.getElementById("p-liq-pct").value) || 2,
      liquidacao_desconto_pct: parseFloat(document.getElementById("p-liq-desc").value) || 30,
      promocao_pct_mes: parseFloat(document.getElementById("p-promo-pct").value) || 3,
      promocao_desconto_pct: parseFloat(document.getElementById("p-promo-desc").value) || 30,
      comissao_pct: parseFloat(document.getElementById("p-com-pct").value) || 2,
      comissao_encargos_pct: parseFloat(document.getElementById("p-com-enc").value) || 30,
      meta_mensal_vendas: parseFloat(document.getElementById("p-meta").value) || 30000,
      aumento_esperado_vendas_pct: parseFloat(document.getElementById("p-aumento").value) || 10,
    });
  });

  document.querySelectorAll("#clientes-subtabs .scenario-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#clientes-subtabs .scenario-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.clienteSubtab = btn.dataset.sub;
      renderClientes();
    });
  });

  document.getElementById("btn-recarregar-clientes").addEventListener("click", () => {
    const m = parseInt(document.getElementById("inp-meses-cli").value, 10) || 3;
    fetchClientes(m);
  });

  document.getElementById("inp-busca-clientes").addEventListener("input", () => renderClientes());

  document.getElementById("btn-export-clientes").addEventListener("click", () => {
    if (!state.clientes) return;
    const src = state.clienteSubtab === "bons" ? state.clientes.bons_pagadores_inativos : state.clientes.compra_unica;
    downloadCSV(
      state.clienteSubtab === "bons" ? "bons_pagadores_inativos.csv" : "clientes_compra_unica.csv",
      ["Cliente", "Endereco", "Celular", "QtdCompras", "UltimaCompra", "DiasSemComprar", "TotalComprado", "PontualidadePct"],
      src.map((x) => [x.cliente, x.endereco, x.celular, x.qtd_compras, fmtDate(x.ultima_compra), x.dias_sem_comprar, x.total_comprado, x.pct_pontualidade])
    );
  });

  // Modal "Como foi calculado"
  document.querySelectorAll("[data-help]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const info = state.data?.como_calculado?.[btn.dataset.help];
      if (!info) return;
      document.getElementById("modal-title").textContent = info.titulo;
      document.getElementById("modal-formula").textContent = info.formula;
      document.getElementById("modal-tabelas").textContent = info.tabelas;
      document.getElementById("modal-sql").textContent = info.sql;
      document.getElementById("modal-help").classList.add("open");
    });
  });
  document.getElementById("btn-close-modal").addEventListener("click", () => {
    document.getElementById("modal-help").classList.remove("open");
  });
  document.getElementById("modal-help").addEventListener("click", (e) => {
    if (e.target.id === "modal-help") e.target.classList.remove("open");
  });
}

bindEvents();
fetchDashboard().catch((err) => showToast("Erro ao carregar dados: " + err.message));
