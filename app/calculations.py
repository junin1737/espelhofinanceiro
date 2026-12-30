"""Motor de cálculo financeiro puro (Decimal, sem dependência de banco de dados).

Regras implementadas conforme Seções 4.1 a 4.7 da especificação:
- 4.1 Receita e margem
- 4.2 Ponto de equilíbrio econômico (informado e real)
- 4.3 Recebimentos e inadimplência (faixas e Top 10)
- 4.4 Prazos de compra de fornecedores e distribuição mensal de pagamentos (soma 100%)
- 4.5 Ponto de equilíbrio de caixa
- 4.6 Estoque atual e estoque parado
- 4.7 Fluxo de caixa projetado (3 cenários A/B/C, 12 meses, estoque projetado)
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

ZERO = Decimal("0")
ONE = Decimal("1")
HUNDRED = Decimal("100")
DAYS_PER_MONTH = Decimal("30.44")
DAYS_COMMERCIAL = Decimal("30")
TWO_PLACES = Decimal("0.01")
FOUR_PLACES = Decimal("0.0001")
SIX_PLACES = Decimal("0.000001")


def D(value: Any) -> Decimal:
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def q2(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def q4(value: Decimal) -> Decimal:
    return value.quantize(FOUR_PLACES, rounding=ROUND_HALF_UP)


def f2(value: Decimal) -> float:
    return float(q2(value))


def f4(value: Decimal) -> float:
    return float(q4(value))


def safe_div(num: Decimal, den: Decimal, default: Decimal = ZERO) -> Decimal:
    if den == ZERO:
        return default
    return num / den


# ---------------------------------------------------------------------------
# 4.1 Receita e margem
# ---------------------------------------------------------------------------
def calc_receita_margem(
    vendas_total: Decimal,
    cmv_total: Decimal,
    periodo_inicio: date,
    periodo_fim: date,
    markup_informado_pct: Decimal,
) -> dict[str, Any]:
    dias = max((periodo_fim - periodo_inicio).days, 1)
    meses = D(dias) / DAYS_PER_MONTH
    vendas_medias_mes = safe_div(vendas_total, meses)
    custo_medio_mes = safe_div(cmv_total, meses)
    lucro_bruto = vendas_total - cmv_total
    margem_bruta_real = safe_div(lucro_bruto, vendas_total)
    markup_real = safe_div(vendas_total, cmv_total) - ONE if cmv_total > ZERO else ZERO
    markup_inf = markup_informado_pct / HUNDRED
    diferenca_markup = markup_real - markup_inf

    return {
        "dias": dias,
        "meses": f4(meses),
        "meses_dec": meses,
        "vendas_total": f2(vendas_total),
        "cmv_total": f2(cmv_total),
        "lucro_bruto_total": f2(lucro_bruto),
        "vendas_medias_mes": f2(vendas_medias_mes),
        "vendas_medias_mes_dec": vendas_medias_mes,
        "custo_medio_mes": f2(custo_medio_mes),
        "custo_medio_mes_dec": custo_medio_mes,
        "margem_bruta_real_pct": f2(margem_bruta_real * HUNDRED),
        "margem_bruta_real_dec": margem_bruta_real,
        "markup_real_pct": f2(markup_real * HUNDRED),
        "markup_real_dec": markup_real,
        "markup_informado_pct": f2(markup_informado_pct),
        "diferenca_markup_pp": f2(diferenca_markup * HUNDRED),
    }


# ---------------------------------------------------------------------------
# Despesas mensais efetivas (células azuis)
# ---------------------------------------------------------------------------
def resolve_despesas(
    despesas_cfg: list[dict[str, Any]],
    vendas_medias_mes: Decimal,
    compras_medias_mes: Decimal,
    encargos_mult: Decimal = Decimal("1.3"),
) -> dict[str, Any]:
    itens: list[dict[str, Any]] = []
    fixos_sem_difal = ZERO
    difal_valor = ZERO
    simples_valor = ZERO
    gastos_variaveis_valor = ZERO
    aliquota_simples = ZERO
    aliquota_difal = ZERO

    for item in despesas_cfg:
        modo = item.get("modo", "fixo")
        tipo = item.get("tipo", "Fixo")
        raw = D(item.get("valor", 0))
        item_id = item.get("id", "")

        if modo == "salario_encargos":
            efetivo = raw * encargos_mult
        elif modo == "pct_receita":
            efetivo = vendas_medias_mes * (raw / HUNDRED)
            if item_id == "simples":
                aliquota_simples = raw / HUNDRED
                simples_valor += efetivo
        elif modo == "pct_compras":
            efetivo = compras_medias_mes * (raw / HUNDRED)
            if item_id == "difal":
                aliquota_difal = raw / HUNDRED
                difal_valor += efetivo
        else:
            efetivo = raw

        if item_id == "difal":
            # Difal sempre entra como despesa fixa na versão real e no caixa
            pass
        elif tipo == "Fixo":
            fixos_sem_difal += efetivo
        else:
            if item_id != "simples":
                gastos_variaveis_valor += efetivo

        itens.append({
            "id": item_id,
            "nome": item.get("nome", ""),
            "tipo": tipo,
            "modo": modo,
            "valor_param": f2(raw),
            "valor_mensal": f2(efetivo),
            "valor_mensal_dec": efetivo,
        })

    fixos_com_difal = fixos_sem_difal + difal_valor
    variaveis_operacionais = simples_valor + gastos_variaveis_valor

    return {
        "itens": itens,
        "fixos_sem_difal": fixos_sem_difal,
        "difal_valor": difal_valor,
        "fixos_com_difal": fixos_com_difal,
        "simples_valor": simples_valor,
        "gastos_variaveis_valor": gastos_variaveis_valor,
        "variaveis_operacionais": variaveis_operacionais,
        "aliquota_simples": aliquota_simples,
        "aliquota_difal": aliquota_difal,
    }


# ---------------------------------------------------------------------------
# 4.2 Ponto de equilíbrio econômico
# ---------------------------------------------------------------------------
def _calc_pe_block(
    receita: Decimal,
    cmv_mensal: Decimal,
    variaveis_op: Decimal,
    custos_fixos: Decimal,
) -> dict[str, Any]:
    custos_variaveis = cmv_mensal + variaveis_op
    mc_rs = receita - custos_variaveis
    mc_pct = safe_div(mc_rs, receita)
    pe_mes = safe_div(custos_fixos, mc_pct) if mc_pct > ZERO else ZERO
    pe_dia = safe_div(pe_mes, DAYS_COMMERCIAL)
    receita_sobre_pe = safe_div(receita, pe_mes) if pe_mes > ZERO else ZERO
    resultado_mensal = mc_rs - custos_fixos
    margem_seguranca = safe_div(receita - pe_mes, receita) if receita > ZERO else ZERO

    # Série para gráfico (eixo X = vendas mensais, 11 pontos de 0 até 1.5x max(receita, pe))
    max_x = max(receita, pe_mes, Decimal("10000")) * Decimal("1.5")
    var_ratio = ONE - mc_pct
    pontos = []
    for i in range(11):
        x = max_x * D(i) / D(10)
        custo_total = custos_fixos + x * var_ratio
        pontos.append({
            "vendas": f2(x),
            "receita": f2(x),
            "custo_total": f2(custo_total),
        })

    return {
        "receita_mensal": f2(receita),
        "cmv_mensal": f2(cmv_mensal),
        "variaveis_operacionais": f2(variaveis_op),
        "custos_variaveis": f2(custos_variaveis),
        "custos_fixos": f2(custos_fixos),
        "margem_contribuicao_rs": f2(mc_rs),
        "margem_contribuicao_pct": f2(mc_pct * HUNDRED),
        "ponto_equilibrio_mes": f2(pe_mes),
        "ponto_equilibrio_dia": f2(pe_dia),
        "receita_sobre_pe": f4(receita_sobre_pe),
        "resultado_mensal": f2(resultado_mensal),
        "margem_seguranca_pct": f2(margem_seguranca * HUNDRED),
        "grafico": pontos,
    }


def calc_ponto_equilibrio_economico(
    receita_mensal: Decimal,
    custo_medio_mes: Decimal,
    markup_informado_pct: Decimal,
    desp: dict[str, Any],
) -> dict[str, Any]:
    # Versão com markup informado pela dona
    markup_inf = markup_informado_pct / HUNDRED
    cmv_informado = safe_div(receita_mensal, ONE + markup_inf)
    versao_informada = _calc_pe_block(
        receita=receita_mensal,
        cmv_mensal=cmv_informado,
        variaveis_op=desp["variaveis_operacionais"],
        custos_fixos=desp["fixos_com_difal"],
    )

    # Versão real (margem bruta real, Difal como despesa fixa)
    versao_real = _calc_pe_block(
        receita=receita_mensal,
        cmv_mensal=custo_medio_mes,
        variaveis_op=desp["variaveis_operacionais"],
        custos_fixos=desp["fixos_com_difal"],
    )

    return {
        "real": versao_real,
        "informado": versao_informada,
    }


# ---------------------------------------------------------------------------
# 4.3 Recebimentos e inadimplência
# ---------------------------------------------------------------------------
def calc_recebimentos_inadimplencia(
    titulos_abertos: list[dict[str, Any]],
    titulos_liquidados_12m: list[dict[str, Any]],
    data_referencia: date,
) -> dict[str, Any]:
    # Liquidados nos últimos 12 meses (data_baixa > ref - 12m e <= ref)
    prazo_12m = ZERO
    vista_12m = ZERO
    atraso_30d_12m = ZERO

    for t in titulos_liquidados_12m:
        dt_emissao = t.get("dt_emissao")
        dt_vencto = t.get("dt_vencto")
        dt_receb = t.get("dt_receb")
        vlr_pago = D(t.get("vlr_pago", 0))
        if not dt_receb or vlr_pago <= ZERO:
            continue
        if dt_emissao and dt_emissao == dt_receb:
            vista_12m += vlr_pago
        else:
            prazo_12m += vlr_pago
        if dt_vencto and (dt_receb - dt_vencto).days > 30:
            atraso_30d_12m += vlr_pago

    prazo_mes = prazo_12m / D(12)
    vista_mes = vista_12m / D(12)
    atraso_30d_mes = atraso_30d_12m / D(12)
    recebimento_medio_mensal = prazo_mes + vista_mes

    # Carteira em aberto e inadimplência
    total_aberto = ZERO
    total_atraso = ZERO
    qtd_titulos_abertos = 0
    qtd_titulos_atraso = 0

    faixas_defs = [
        ("1-30 dias", 1, 30),
        ("31-90 dias", 31, 90),
        ("91-180 dias", 91, 180),
        ("181-365 dias", 181, 365),
        ("+1 ano", 366, 999999),
    ]
    faixas_val = {label: ZERO for label, _, _ in faixas_defs}
    faixas_qtd = {label: 0 for label, _, _ in faixas_defs}

    clientes_atraso: dict[int, dict[str, Any]] = {}

    for t in titulos_abertos:
        restante = D(t.get("vlr_restante", 0))
        if restante <= ZERO:
            continue
        qtd_titulos_abertos += 1
        total_aberto += restante

        dt_vencto = t.get("dt_vencto")
        if dt_vencto and dt_vencto < data_referencia:
            dias_atraso = (data_referencia - dt_vencto).days
            qtd_titulos_atraso += 1
            total_atraso += restante

            for label, dmin, dmax in faixas_defs:
                if dmin <= dias_atraso <= dmax:
                    faixas_val[label] += restante
                    faixas_qtd[label] += 1
                    break

            cid = t.get("id_cliente") or 0
            entry = clientes_atraso.get(cid)
            if not entry:
                entry = {
                    "id_cliente": cid,
                    "cliente": t.get("cliente") or "Não identificado",
                    "valor_atraso": ZERO,
                    "qtd_titulos": 0,
                    "vencimento_mais_antigo": dt_vencto,
                    "dias_mais_antigo": dias_atraso,
                }
                clientes_atraso[cid] = entry
            entry["valor_atraso"] += restante
            entry["qtd_titulos"] += 1
            if dt_vencto < entry["vencimento_mais_antigo"]:
                entry["vencimento_mais_antigo"] = dt_vencto
                entry["dias_mais_antigo"] = dias_atraso

    pct_atraso = safe_div(total_atraso, total_aberto) * HUNDRED

    faixas_out = []
    for label, _, _ in faixas_defs:
        v = faixas_val[label]
        faixas_out.append({
            "faixa": label,
            "qtd_titulos": faixas_qtd[label],
            "valor": f2(v),
            "pct_atraso": f2(safe_div(v, total_atraso) * HUNDRED),
        })

    clientes_list = list(clientes_atraso.values())
    top10_valor = sorted(clientes_list, key=lambda x: x["valor_atraso"], reverse=True)[:10]
    top10_tempo = sorted(clientes_list, key=lambda x: (x["dias_mais_antigo"], x["valor_atraso"]), reverse=True)[:10]

    def fmt_cli(c: dict[str, Any]) -> dict[str, Any]:
        return {
            "id_cliente": c["id_cliente"],
            "cliente": c["cliente"],
            "valor_atraso": f2(c["valor_atraso"]),
            "qtd_titulos": c["qtd_titulos"],
            "vencimento_mais_antigo": c["vencimento_mais_antigo"].isoformat(),
            "dias_mais_antigo": c["dias_mais_antigo"],
        }

    return {
        "recebimento_prazo_mes": f2(prazo_mes),
        "recebimento_prazo_mes_dec": prazo_mes,
        "recebimento_vista_mes": f2(vista_mes),
        "recebimento_vista_mes_dec": vista_mes,
        "cobrancas_atrasados_mes": f2(atraso_30d_mes),
        "recebimento_medio_mensal": f2(recebimento_medio_mensal),
        "recebimento_medio_mensal_dec": recebimento_medio_mensal,
        "qtd_liquidados_12m": len(titulos_liquidados_12m),
        "contas_receber_aberto": f2(total_aberto),
        "qtd_titulos_abertos": qtd_titulos_abertos,
        "em_atraso": f2(total_atraso),
        "qtd_titulos_atraso": qtd_titulos_atraso,
        "pct_em_atraso": f2(pct_atraso),
        "faixas_atraso": faixas_out,
        "top10_valor": [fmt_cli(c) for c in top10_valor],
        "top10_tempo": [fmt_cli(c) for c in top10_tempo],
    }


# ---------------------------------------------------------------------------
# 4.4 Prazos de compra (fornecedores) e distribuição mensal de pagamentos
# ---------------------------------------------------------------------------
def distribute_installment_to_months(days_from_entry: int, max_month: int = 6) -> dict[int, Decimal]:
    """Distribui uma parcela de d dias entre os dois meses vizinhos (mês de 30 dias).

    Peso = 1 - |d/30 - mês|. Meses fora de [0, max_month] são consolidados nas bordas
    para garantir que os pesos somem exatamente 1.0 (100%).
    """
    pos = D(days_from_entry) / DAYS_COMMERCIAL
    if pos <= ZERO:
        return {0: ONE}
    if pos >= D(max_month):
        return {max_month: ONE}

    m_low = int(pos)
    m_high = m_low + 1
    frac = pos - D(m_low)
    w_low = ONE - frac
    w_high = frac

    res: dict[int, Decimal] = {}
    if w_low > ZERO:
        res[m_low] = w_low
    if w_high > ZERO:
        res[m_high] = w_high
    return res


def calc_compras_prazos(
    parcelas_compras: list[dict[str, Any]],
    meses_periodo: Decimal,
    max_month: int = 6,
) -> dict[str, Any]:
    """Processa notas de compra e suas parcelas (deduplicadas por ID_CTAPAG)."""
    seen_ctapag: set[int] = set()
    notas_map: dict[int, dict[str, Any]] = {}

    for row in parcelas_compras:
        if (row.get("status") or "").strip().upper() == "C":
            continue
        cid = row.get("id_ctapag")
        if cid is not None:
            if cid in seen_ctapag:
                continue
            seen_ctapag.add(cid)

        nid = row["id_nfcompra"]
        nota = notas_map.get(nid)
        if not nota:
            nota = {
                "id_nfcompra": nid,
                "nf_numero": row.get("nf_numero"),
                "fornecedor": row.get("fornecedor") or "",
                "dt_emissao": row.get("dt_emissao"),
                "dt_entrada": row.get("dt_entrada"),
                "valor_nota_ref": D(row.get("valor_nota_ref", 0)),
                "parcelas": [],
            }
            notas_map[nid] = nota
        nota["parcelas"].append({
            "id_ctapag": cid,
            "dt_vencto": row.get("dt_vencto"),
            "valor": D(row.get("vlr_ctapag", 0)),
        })

    total_notas = len(notas_map)
    total_parcelas = 0
    total_valor_parcelas = ZERO
    total_valor_notas_ref = ZERO
    soma_ponderada_entrada = ZERO
    soma_ponderada_emissao = ZERO
    soma_intervalo_emissao_entrada = ZERO
    notas_com_intervalo = 0

    por_num_parcelas: dict[int, dict[str, Any]] = {}
    condicoes_count: dict[str, int] = defaultdict(int)
    dist_valor = {m: ZERO for m in range(max_month + 1)}

    for nota in notas_map.values():
        parcs = sorted(nota["parcelas"], key=lambda p: p["dt_vencto"] or date.min)
        n_parcs = len(parcs)
        if n_parcs == 0:
            continue

        dt_ent = nota["dt_entrada"]
        dt_emi = nota["dt_emissao"]
        val_nota = sum((p["valor"] for p in parcs), ZERO)

        total_parcelas += n_parcs
        total_valor_parcelas += val_nota
        if nota["valor_nota_ref"] > ZERO:
            total_valor_notas_ref += nota["valor_nota_ref"]
        else:
            total_valor_notas_ref += val_nota

        if dt_ent and dt_emi:
            soma_intervalo_emissao_entrada += D((dt_ent - dt_emi).days)
            notas_com_intervalo += 1

        dias_entrada_list: list[int] = []
        dias_emissao_list: list[int] = []
        nota_pond_ent = ZERO

        for p in parcs:
            dt_v = p["dt_vencto"]
            v = p["valor"]
            d_ent = (dt_v - dt_ent).days if (dt_v and dt_ent) else 0
            d_emi = (dt_v - dt_emi).days if (dt_v and dt_emi) else d_ent
            dias_entrada_list.append(d_ent)
            dias_emissao_list.append(d_emi)

            soma_ponderada_entrada += v * D(d_ent)
            soma_ponderada_emissao += v * D(d_emi)
            nota_pond_ent += v * D(d_ent)

            for m_idx, w in distribute_installment_to_months(d_ent, max_month=max_month).items():
                dist_valor[m_idx] += v * w

        # Condição negociada arredondada ao múltiplo de 5 dias mais próximo para agrupar ex. 30/60/90
        # Mantemos exata se <= 5 dias de diferença de múltiplos de 5, senão exata
        cond_tokens = []
        for d in dias_emissao_list:
            nearest5 = int(round(d / 5.0) * 5)
            cond_tokens.append(str(nearest5 if abs(d - nearest5) <= 2 else d))
        cond_label = "/".join(cond_tokens)
        condicoes_count[cond_label] += 1

        # Intervalo médio entre parcelas da nota
        if n_parcs > 1:
            diffs = [dias_entrada_list[i + 1] - dias_entrada_list[i] for i in range(n_parcs - 1)]
            interv_medio = D(sum(diffs)) / D(len(diffs))
        else:
            interv_medio = D(dias_entrada_list[0])

        grp = por_num_parcelas.get(n_parcs)
        if not grp:
            grp = {
                "parcelas": n_parcs,
                "notas": 0,
                "valor": ZERO,
                "soma_pond_entrada": ZERO,
                "soma_intervalo": ZERO,
            }
            por_num_parcelas[n_parcs] = grp
        grp["notas"] += 1
        grp["valor"] += val_nota
        grp["soma_pond_entrada"] += nota_pond_ent
        grp["soma_intervalo"] += interv_medio

    prazo_medio_entrada = safe_div(soma_ponderada_entrada, total_valor_parcelas)
    prazo_medio_emissao = safe_div(soma_ponderada_emissao, total_valor_parcelas)
    intervalo_medio_emi_ent = safe_div(soma_intervalo_emissao_entrada, D(notas_com_intervalo))

    tabela_parcelas = []
    for n_parcs in sorted(por_num_parcelas.keys()):
        g = por_num_parcelas[n_parcs]
        tabela_parcelas.append({
            "parcelas": f"{n_parcs}x",
            "num_parcelas": n_parcs,
            "notas": g["notas"],
            "valor": f2(g["valor"]),
            "pct_valor": f2(safe_div(g["valor"], total_valor_parcelas) * HUNDRED),
            "intervalo_medio_dias": f2(safe_div(g["soma_intervalo"], D(g["notas"]))),
            "prazo_medio_dias": f2(safe_div(g["soma_pond_entrada"], g["valor"])),
        })

    tabela_condicoes = [
        {
            "condicao": cond,
            "notas": cnt,
            "pct_notas": f2(safe_div(D(cnt), D(total_notas)) * HUNDRED),
        }
        for cond, cnt in sorted(condicoes_count.items(), key=lambda x: (-x[1], x[0]))[:15]
    ]

    # Vetor de distribuição ponderado pelo valor (garantido somar 100%)
    dist_pct_dec: list[Decimal] = []
    for m in range(max_month + 1):
        dist_pct_dec.append(safe_div(dist_valor[m], total_valor_parcelas))
    soma_dist = sum(dist_pct_dec, ZERO)
    if soma_dist > ZERO and soma_dist != ONE:
        dist_pct_dec[-1] += ONE - soma_dist

    distribuicao_pagamento = [
        {
            "mes_offset": m,
            "label": f"Mês +{m}",
            "peso": float(dist_pct_dec[m].quantize(SIX_PLACES, rounding=ROUND_HALF_UP)),
            "pct": f2(dist_pct_dec[m] * HUNDRED),
        }
        for m in range(max_month + 1)
    ]

    compras_medias_mes = safe_div(total_valor_parcelas, meses_periodo)
    saldo_medio_fornecedores = compras_medias_mes * prazo_medio_entrada / DAYS_COMMERCIAL

    return {
        "total_notas": total_notas,
        "total_parcelas": total_parcelas,
        "total_valor": f2(total_valor_parcelas),
        "total_valor_dec": total_valor_parcelas,
        "total_valor_notas_ref": f2(total_valor_notas_ref),
        "diferenca_conferencia": f2(total_valor_parcelas - total_valor_notas_ref),
        "prazo_medio_entrada_dias": f2(prazo_medio_entrada),
        "prazo_medio_entrada_dec": prazo_medio_entrada,
        "prazo_medio_emissao_dias": f2(prazo_medio_emissao),
        "intervalo_medio_emissao_entrada_dias": f2(intervalo_medio_emi_ent),
        "compras_medias_mes": f2(compras_medias_mes),
        "compras_medias_mes_dec": compras_medias_mes,
        "saldo_medio_fornecedores": f2(saldo_medio_fornecedores),
        "tabela_parcelas": tabela_parcelas,
        "tabela_condicoes": tabela_condicoes,
        "distribuicao_pagamento": distribuicao_pagamento,
        "distribuicao_pesos_dec": dist_pct_dec,
    }


# ---------------------------------------------------------------------------
# 4.5 Ponto de equilíbrio de caixa
# ---------------------------------------------------------------------------
def calc_ponto_equilibrio_caixa(
    receita_mensal: Decimal,
    custo_medio_mes: Decimal,
    compras_medias_mes: Decimal,
    recebimento_medio_mensal: Decimal,
    desp: dict[str, Any],
) -> dict[str, Any]:
    saidas_fixas = compras_medias_mes + desp["difal_valor"] + desp["fixos_sem_difal"]
    pct_variavel = safe_div(desp["simples_valor"] + desp["gastos_variaveis_valor"], receita_mensal)
    recebimento_necessario = safe_div(saidas_fixas, ONE - pct_variavel) if (ONE - pct_variavel) > ZERO else ZERO
    saidas_variaveis = pct_variavel * receita_mensal
    saidas_totais = saidas_fixas + saidas_variaveis
    resultado_caixa = recebimento_medio_mensal - saidas_totais
    margem_caixa = safe_div(resultado_caixa, recebimento_medio_mensal) * HUNDRED
    situacao = "Caixa no vermelho" if resultado_caixa < ZERO else "Caixa positivo"
    diferenca_compras = compras_medias_mes - custo_medio_mes

    return {
        "compras_mes": f2(compras_medias_mes),
        "difal_mes": f2(desp["difal_valor"]),
        "custos_fixos_mes": f2(desp["fixos_sem_difal"]),
        "saidas_fixas_caixa": f2(saidas_fixas),
        "pct_variavel": f2(pct_variavel * HUNDRED),
        "saidas_variaveis_caixa": f2(saidas_variaveis),
        "saidas_totais_caixa": f2(saidas_totais),
        "recebimento_medio_mensal": f2(recebimento_medio_mensal),
        "recebimento_necessario": f2(recebimento_necessario),
        "resultado_caixa": f2(resultado_caixa),
        "resultado_caixa_dec": resultado_caixa,
        "margem_caixa_pct": f2(margem_caixa),
        "situacao": situacao,
        "diferenca_compras_cmv": f2(diferenca_compras),
    }


# ---------------------------------------------------------------------------
# 4.6 Estoque atual e estoque parado (V_ESTOQUE_2, QTD_ATUAL > 0, Compra x Venda)
# ---------------------------------------------------------------------------
def calc_estoque(
    itens_estoque: list[dict[str, Any]],
    custo_medio_mes: Decimal,
    data_referencia: date,
    meses_parado: int = 5,
    somente_com_venda_nfv_item: bool = False,
) -> dict[str, Any]:
    total_custo = ZERO
    total_venda = ZERO
    total_pecas = ZERO
    total_itens_validos = 0

    parado_custo = ZERO
    parado_venda = ZERO
    parado_pecas = ZERO
    itens_parados: list[dict[str, Any]] = []

    resumo_cv: dict[str, dict[str, Any]] = {
        "Vendeu após última compra": {"situacao": "Vendeu após última compra", "parado_itens": 0, "parado_custo": ZERO, "giro_ok_itens": 0, "giro_ok_custo": ZERO},
        "Nunca vendido (só compra)": {"situacao": "Nunca vendido (só compra)", "parado_itens": 0, "parado_custo": ZERO, "giro_ok_itens": 0, "giro_ok_custo": ZERO},
        "Recomprou após última venda": {"situacao": "Recomprou após última venda", "parado_itens": 0, "parado_custo": ZERO, "giro_ok_itens": 0, "giro_ok_custo": ZERO},
    }

    cutoff_days = int(round(meses_parado * 30.44))

    for it in itens_estoque:
        qtd = D(it.get("qtd_atual", 0))
        # Regra obrigatória: analisar somente produtos com QTD_ATUAL > 0
        if qtd <= ZERO:
            continue
        total_itens_validos += 1
        prc_custo = D(it.get("prc_custo", 0))
        prc_venda = D(it.get("prc_venda", 0))
        custo_item = qtd * prc_custo
        venda_item = qtd * prc_venda

        total_pecas += qtd
        total_custo += custo_item
        total_venda += venda_item

        ult_venda_nfv = it.get("ult_venda_nfv")
        ult_venda_est = it.get("ult_venda_est")
        ult_compra_nfc = it.get("ult_compra_nfc")
        ult_compra_est = it.get("ult_compra_est") or it.get("ult_compra")
        dt_cadast = it.get("dt_cadast")

        ult_venda_datas = [d for d in (ult_venda_nfv, ult_venda_est) if d is not None]
        ult_compra_datas = [d for d in (ult_compra_nfc, ult_compra_est, dt_cadast) if d is not None]
        ult_venda = max(ult_venda_datas) if ult_venda_datas else None
        ult_compra = max(ult_compra_datas) if ult_compra_datas else None

        # Regra de comparação Compra × Venda
        if ult_venda and ult_compra:
            if ult_compra > ult_venda:
                situacao = "Recomprou após última venda"
                ref_dt = ult_compra
                origem_dt = "Última compra (após venda)"
            else:
                situacao = "Vendeu após última compra"
                ref_dt = ult_venda
                origem_dt = "Última venda"
        elif ult_venda:
            situacao = "Vendeu após última compra"
            ref_dt = ult_venda
            origem_dt = "Última venda"
        else:
            situacao = "Nunca vendido (só compra)"
            ref_dt = ult_compra
            origem_dt = "Última compra / cadastro"

        dias_parado = max((data_referencia - ref_dt).days, 0) if ref_dt else 9999
        esta_parado = dias_parado > cutoff_days

        grp = resumo_cv[situacao]
        if esta_parado:
            grp["parado_itens"] += 1
            grp["parado_custo"] += custo_item
        else:
            grp["giro_ok_itens"] += 1
            grp["giro_ok_custo"] += custo_item

        if somente_com_venda_nfv_item and ult_venda_nfv is None:
            continue

        if esta_parado:
            parado_custo += custo_item
            parado_venda += venda_item
            parado_pecas += qtd
            itens_parados.append({
                "id_identificador": it.get("id_identificador"),
                "referencia": (it.get("referencia") or "").strip(),
                "descricao": (it.get("descricao") or "").strip(),
                "quantidade": float(qtd),
                "custo_unitario": f2(prc_custo),
                "preco_venda": f2(prc_venda),
                "custo_total": f2(custo_item),
                "venda_total": f2(venda_item),
                "ultima_compra": ult_compra.isoformat() if ult_compra else None,
                "ultima_venda": ult_venda.isoformat() if ult_venda else None,
                "ultima_movimentacao": ref_dt.isoformat() if ref_dt else None,
                "qtd_comprada": float(D(it.get("qtd_comprada", 0))),
                "qtd_vendida": float(D(it.get("qtd_vendida", 0))),
                "situacao_compra_venda": situacao,
                "origem_data": origem_dt,
                "dias_parado": dias_parado,
            })

    itens_parados.sort(key=lambda x: (-x["dias_parado"], -x["custo_total"]))
    markup_embutido = safe_div(total_venda, total_custo) - ONE if total_custo > ZERO else ZERO
    cobertura_meses = safe_div(total_custo, custo_medio_mes) if custo_medio_mes > ZERO else ZERO

    resumo_compra_venda_out = [
        {
            "situacao": g["situacao"],
            "parado_itens": g["parado_itens"],
            "parado_custo": f2(g["parado_custo"]),
            "parado_pct": f2(safe_div(g["parado_custo"], total_custo) * HUNDRED),
            "giro_ok_itens": g["giro_ok_itens"],
            "giro_ok_custo": f2(g["giro_ok_custo"]),
        }
        for g in resumo_cv.values()
    ]

    return {
        "total_itens": total_itens_validos,
        "total_pecas": float(total_pecas),
        "estoque_custo": f2(total_custo),
        "estoque_custo_dec": total_custo,
        "estoque_venda": f2(total_venda),
        "estoque_venda_dec": total_venda,
        "markup_embutido_pct": f2(markup_embutido * HUNDRED),
        "markup_embutido_dec": markup_embutido,
        "cobertura_meses": f2(cobertura_meses),
        "meses_criterio_parado": meses_parado,
        "somente_com_venda_nfv_item": somente_com_venda_nfv_item,
        "parado_itens_qtd": len(itens_parados),
        "parado_pecas": float(parado_pecas),
        "parado_custo": f2(parado_custo),
        "parado_custo_dec": parado_custo,
        "parado_venda": f2(parado_venda),
        "parado_pct_custo": f2(safe_div(parado_custo, total_custo) * HUNDRED),
        "parado_pct_pecas": f2(safe_div(parado_pecas, total_pecas) * HUNDRED),
        "resumo_compra_venda": resumo_compra_venda_out,
        "itens_parados": itens_parados,
    }


# ---------------------------------------------------------------------------
# 4.7 Fluxo de caixa projetado (3 cenários A/B/C)
# ---------------------------------------------------------------------------
def _month_keys(primeiro_mes: str, n_meses: int) -> list[str]:
    y, m = map(int, primeiro_mes.split("-"))
    keys = []
    for _ in range(n_meses):
        keys.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m = 1
            y += 1
    return keys


def _shift_month(ym: str, offset: int) -> str:
    y, m = map(int, ym.split("-"))
    total = y * 12 + (m - 1) + offset
    ny, nm = divmod(total, 12)
    return f"{ny:04d}-{nm + 1:02d}"


def _simulate_scenario(
    cenario_id: str,
    nome: str,
    meses_keys: list[str],
    saldo_inicial: Decimal,
    receb_prazo_base: Decimal,
    receb_vista_base: Decimal,
    variacao_mensal_pct: Decimal,
    cobranca_extra_mes: Decimal,
    vendas_base_mes: Decimal,
    cmv_base_mes: Decimal,
    compras_base_mes: Decimal,
    estoque_inicial_custo: Decimal,
    estoque_parado_inicial_custo: Decimal,
    markup_estoque_dec: Decimal,
    desp: dict[str, Any],
    dist_pesos: list[Decimal],
    parcelas_reais_futuras: dict[str, Decimal],
    compras_historicas_por_mes: dict[str, Decimal],
    params: dict[str, Any],
) -> dict[str, Any]:
    n_meses = len(meses_keys)
    var_mult = ONE + D(variacao_mensal_pct) / HUNDRED
    difal_ratio = safe_div(desp["difal_valor"], compras_base_mes)
    aliquota_simples = desp["aliquota_simples"]
    simples_base = desp["simples_valor"]
    gastos_var_base = desp["gastos_variaveis_valor"]

    fixas_linhas = [
        {"id": it["id"], "nome": it["nome"], "valor": it["valor_mensal_dec"]}
        for it in desp["itens"]
        if it["tipo"] == "Fixo" and it["id"] != "difal"
    ]
    fixas_total_mes = sum((x["valor"] for x in fixas_linhas), ZERO)

    # Parâmetros Cenário B e C
    liq_pct = D(params.get("liquidacao_estoque_pct_mes", 2.0)) / HUNDRED
    liq_desc = D(params.get("liquidacao_desconto_pct", 30.0)) / HUNDRED
    promo_pct = D(params.get("promocao_pct_mes", 3.0)) / HUNDRED
    promo_desc = D(params.get("promocao_desconto_pct", 30.0)) / HUNDRED
    com_pct = D(params.get("comissao_pct", 2.0)) / HUNDRED
    com_enc = D(params.get("comissao_encargos_pct", 30.0)) / HUNDRED
    meta_mensal = D(params.get("meta_mensal_vendas", 30000.0))
    aumento_esperado = D(params.get("aumento_esperado_vendas_pct", 10.0)) / HUNDRED

    # Compras planejadas por mês da projeção
    compras_proj: list[Decimal] = []
    for _ in range(n_meses):
        if cenario_id == "A":
            compras_proj.append(compras_base_mes)
        elif cenario_id == "B":
            compras_proj.append(cmv_base_mes)
        else:  # C: acompanha o aumento esperado das vendas regulares
            compras_proj.append(cmv_base_mes * (ONE + aumento_esperado))

    # Calcular saídas de pagamento de compras mês a mês:
    # 1) Parcelas reais já comprometidas no banco (TB_CONTA_PAGAR) para compras anteriores ao mês 0
    # 2) Caso não haja parcelas reais para um mês futuro, usar compras históricas reais anteriores + distribuição
    # 3) Compras novas projetadas (mês 0..n-1) distribuídas pelo vetor da seção 4.4
    tem_parcelas_reais = any(v > ZERO for v in parcelas_reais_futuras.values())
    pagto_compras_mes = [ZERO for _ in range(n_meses)]

    for idx, ym in enumerate(meses_keys):
        if tem_parcelas_reais:
            pagto_compras_mes[idx] += D(parcelas_reais_futuras.get(ym, ZERO))
        else:
            # Fallback usando histórico real de compras dos meses anteriores
            for back in range(1, len(dist_pesos)):
                prev_ym = _shift_month(ym, -back)
                if prev_ym < meses_keys[0]:
                    hist_val = D(compras_historicas_por_mes.get(prev_ym, ZERO))
                    if hist_val > ZERO:
                        pagto_compras_mes[idx] += hist_val * dist_pesos[back]

    for c_idx, c_val in enumerate(compras_proj):
        for offset, peso in enumerate(dist_pesos):
            target = c_idx + offset
            if target < n_meses:
                pagto_compras_mes[target] += c_val * peso

    saldo_atual = saldo_inicial
    est_atual = estoque_inicial_custo
    est_parado_disp = estoque_parado_inicial_custo

    meses_out: list[dict[str, Any]] = []
    totais = defaultdict(lambda: ZERO)

    for idx, ym in enumerate(meses_keys):
        fator_cresc = var_mult ** idx
        fator_c = (ONE + aumento_esperado) if cenario_id == "C" else ONE

        receb_prazo = receb_prazo_base * fator_cresc * fator_c
        receb_vista = receb_vista_base * fator_cresc * fator_c
        cobranca_extra = cobranca_extra_mes

        vendas_regulares = vendas_base_mes * fator_c
        cmv_regular = cmv_base_mes * fator_c

        custo_liquidado = ZERO
        venda_extra_vista = ZERO

        if cenario_id == "B":
            alvo_liq = estoque_inicial_custo * liq_pct
            custo_liquidado = min(max(est_atual, ZERO), alvo_liq)
            venda_extra_vista = custo_liquidado * (ONE + markup_estoque_dec) * (ONE - liq_desc)
        elif cenario_id == "C":
            alvo_promo = estoque_parado_inicial_custo * promo_pct
            custo_liquidado = min(max(est_parado_disp, ZERO), max(est_atual, ZERO), alvo_promo)
            est_parado_disp = max(est_parado_disp - custo_liquidado, ZERO)
            venda_extra_vista = custo_liquidado * (ONE + markup_estoque_dec) * (ONE - promo_desc)

        entradas = receb_prazo + receb_vista + cobranca_extra + venda_extra_vista

        compras_mes = compras_proj[idx]
        pagto_compras = pagto_compras_mes[idx]
        difal_mes = compras_mes * difal_ratio

        # Simples: base proporcional às vendas regulares + alíquota sobre venda extra (promoção/liquidação)
        simples_mes = simples_base * fator_c + venda_extra_vista * aliquota_simples
        gastos_var_mes = gastos_var_base * fator_c

        comissao_mes = ZERO
        if cenario_id == "C":
            vendas_totais_mes = vendas_regulares + venda_extra_vista
            if vendas_totais_mes >= meta_mensal:
                comissao_mes = vendas_totais_mes * com_pct * (ONE + com_enc)

        saidas = pagto_compras + difal_mes + simples_mes + gastos_var_mes + fixas_total_mes + comissao_mes
        resultado = entradas - saidas
        saldo_final = saldo_atual + resultado

        est_inicial_m = est_atual
        est_final_m = max(est_inicial_m + compras_mes - cmv_regular - custo_liquidado, ZERO)
        cobertura_m = safe_div(est_final_m, cmv_regular) if cmv_regular > ZERO else ZERO

        row_dict = {
            "mes": ym,
            "saldo_inicial": f2(saldo_atual),
            "receb_prazo": f2(receb_prazo),
            "receb_vista": f2(receb_vista),
            "cobranca_extra": f2(cobranca_extra),
            "venda_extra": f2(venda_extra_vista),
            "entradas": f2(entradas),
            "compras_mes": f2(compras_mes),
            "pagto_compras": f2(pagto_compras),
            "difal": f2(difal_mes),
            "simples": f2(simples_mes),
            "gastos_variaveis": f2(gastos_var_mes),
            "despesas_fixas": f2(fixas_total_mes),
            "despesas_fixas_detalhe": {x["id"]: f2(x["valor"]) for x in fixas_linhas},
            "comissao": f2(comissao_mes),
            "saidas": f2(saidas),
            "resultado": f2(resultado),
            "saldo_final": f2(saldo_final),
            "estoque_inicial": f2(est_inicial_m),
            "custo_vendas_regulares": f2(cmv_regular),
            "custo_pecas_liquidadas": f2(custo_liquidado),
            "estoque_final": f2(est_final_m),
            "cobertura_meses": f2(cobertura_m),
        }
        meses_out.append(row_dict)

        for k, v in [
            ("receb_prazo", receb_prazo),
            ("receb_vista", receb_vista),
            ("cobranca_extra", cobranca_extra),
            ("venda_extra", venda_extra_vista),
            ("entradas", entradas),
            ("compras_mes", compras_mes),
            ("pagto_compras", pagto_compras),
            ("difal", difal_mes),
            ("simples", simples_mes),
            ("gastos_variaveis", gastos_var_mes),
            ("despesas_fixas", fixas_total_mes),
            ("comissao", comissao_mes),
            ("saidas", saidas),
            ("resultado", resultado),
            ("custo_vendas_regulares", cmv_regular),
            ("custo_pecas_liquidadas", custo_liquidado),
        ]:
            totais[k] += v

        saldo_atual = saldo_final
        est_atual = est_final_m

    total_row = {k: f2(v) for k, v in totais.items()}
    total_row["saldo_inicial"] = f2(saldo_inicial)
    total_row["saldo_final"] = f2(saldo_atual)
    total_row["estoque_inicial"] = f2(estoque_inicial_custo)
    total_row["estoque_final"] = f2(est_atual)

    media_row = {k: f2(safe_div(v, D(n_meses))) for k, v in totais.items()}
    media_row["saldo_final"] = f2(saldo_atual)
    media_row["estoque_final"] = f2(est_atual)

    return {
        "id": cenario_id,
        "nome": nome,
        "fixas_linhas": [{"id": x["id"], "nome": x["nome"], "valor": f2(x["valor"])} for x in fixas_linhas],
        "meses": meses_out,
        "media_mes": media_row,
        "total": total_row,
    }


def calc_aumento_minimo_comissao(
    margem_bruta_real_dec: Decimal,
    aliquota_simples_dec: Decimal,
    comissao_pct: Decimal,
    encargos_pct: Decimal,
) -> float:
    """Aumento mínimo de vendas para a comissão se pagar:
    comissão_com_encargos / (margem_bruta_real - alíquota_simples - comissão_com_encargos)
    """
    com_efetiva = (comissao_pct / HUNDRED) * (ONE + encargos_pct / HUNDRED)
    denom = margem_bruta_real_dec - aliquota_simples_dec - com_efetiva
    if denom <= ZERO:
        return 0.0
    return f2(safe_div(com_efetiva, denom) * HUNDRED)


def calc_fluxo_caixa_cenarios(
    receita_info: dict[str, Any],
    receb_info: dict[str, Any],
    compras_info: dict[str, Any],
    estoque_info: dict[str, Any],
    desp: dict[str, Any],
    parcelas_reais_futuras: dict[str, Decimal],
    compras_historicas_por_mes: dict[str, Decimal],
    params: dict[str, Any],
) -> dict[str, Any]:
    n_meses = max(1, min(int(params.get("meses_projecao", 12)), 36))
    primeiro_mes = params.get("primeiro_mes_projecao", "2027-01")
    meses_keys = _month_keys(primeiro_mes, n_meses)
    saldo_inicial = D(params.get("saldo_inicial_caixa", 0.0))

    common = dict(
        meses_keys=meses_keys,
        saldo_inicial=saldo_inicial,
        receb_prazo_base=receb_info["recebimento_prazo_mes_dec"],
        receb_vista_base=receb_info["recebimento_vista_mes_dec"],
        variacao_mensal_pct=D(params.get("variacao_mensal_recebimentos_pct", 0.0)),
        cobranca_extra_mes=D(params.get("cobranca_extra_atrasados_mes", 0.0)),
        vendas_base_mes=receita_info["vendas_medias_mes_dec"],
        cmv_base_mes=receita_info["custo_medio_mes_dec"],
        compras_base_mes=compras_info["compras_medias_mes_dec"],
        estoque_inicial_custo=estoque_info["estoque_custo_dec"],
        estoque_parado_inicial_custo=estoque_info["parado_custo_dec"],
        markup_estoque_dec=estoque_info["markup_embutido_dec"],
        desp=desp,
        dist_pesos=compras_info["distribuicao_pesos_dec"],
        parcelas_reais_futuras=parcelas_reais_futuras,
        compras_historicas_por_mes=compras_historicas_por_mes,
        params=params,
    )

    cen_a = _simulate_scenario("A", "Atual (sem considerar o estoque)", **common)
    cen_b = _simulate_scenario("B", "Com estoque (reposição = CMV + liquidação)", **common)
    cen_c = _simulate_scenario("C", "Plano comissão + promoção de peças paradas", **common)

    aumento_min_comissao = calc_aumento_minimo_comissao(
        margem_bruta_real_dec=receita_info["margem_bruta_real_dec"],
        aliquota_simples_dec=desp["aliquota_simples"],
        comissao_pct=D(params.get("comissao_pct", 2.0)),
        encargos_pct=D(params.get("comissao_encargos_pct", 30.0)),
    )

    return {
        "meses_keys": meses_keys,
        "aumento_minimo_comissao_pct": aumento_min_comissao,
        "cenarios": {
            "A": cen_a,
            "B": cen_b,
            "C": cen_c,
        },
    }


# ---------------------------------------------------------------------------
# Conferência contra a planilha (Seção 5.6 e Seção 6)
# ---------------------------------------------------------------------------
def build_conferencia(
    receita: dict[str, Any],
    receb: dict[str, Any],
    compras: dict[str, Any],
    estoque: dict[str, Any],
    pe_caixa: dict[str, Any],
    ref: dict[str, Any],
) -> list[dict[str, Any]]:
    def item(nome: str, valor_pagina: float, valor_planilha: float, unidade: str = "R$", obs: str = "") -> dict[str, Any]:
        diff = round(valor_pagina - valor_planilha, 2)
        return {
            "indicador": nome,
            "unidade": unidade,
            "pagina": valor_pagina,
            "planilha": valor_planilha,
            "diferenca": diff,
            "observacao": obs,
        }

    pct_3x = next((r["pct_valor"] for r in compras["tabela_parcelas"] if r["num_parcelas"] == 3), 0.0)

    return [
        item("Vendas no período", receita["vendas_total"], ref["vendas"], "R$"),
        item(
            "CMV (Custo da Mercadoria Vendida)",
            receita["cmv_total"],
            ref["custo"],
            "R$",
            "Na TB_NFV_ITEM_2 o custo real é R$ 151.365,89; o valor R$ 164.354,86 da planilha corresponde ao Lucro Bruto (Vendas − CMV).",
        ),
        item("Margem bruta real", receita["margem_bruta_real_pct"], ref["margem_bruta_pct"], "%", "Reflexo do CMV real da TB_NFV_ITEM_2."),
        item("Markup real", receita["markup_real_pct"], ref["markup_real_pct"], "%", "Reflexo do CMV real da TB_NFV_ITEM_2."),
        item("Recebimento a prazo / mês", receb["recebimento_prazo_mes"], ref["recebimento_prazo_mes"], "R$"),
        item("Recebimento à vista / mês", receb["recebimento_vista_mes"], ref["recebimento_vista_mes"], "R$"),
        item("Cobranças de atrasados (>30d) / mês", receb["cobrancas_atrasados_mes"], ref["atrasados_30d_mes"], "R$"),
        item("Contas a receber em aberto", receb["contas_receber_aberto"], ref["contas_receber_aberto"], "R$"),
        item("Contas a receber em atraso", receb["em_atraso"], ref["contas_receber_atraso"], "R$"),
        item("Estoque a custo", estoque["estoque_custo"], ref["estoque_custo"], "R$"),
        item("Estoque a preço de venda", estoque["estoque_venda"], ref["estoque_venda"], "R$"),
        item("Markup embutido no estoque", estoque["markup_embutido_pct"], ref["estoque_markup_pct"], "%"),
        item("Compras — Quantidade de notas", float(compras["total_notas"]), float(ref["compras_notas"]), "un"),
        item("Compras — Valor total", compras["total_valor"], ref["compras_valor"], "R$"),
        item("Compras — Quantidade de parcelas", float(compras["total_parcelas"]), float(ref["compras_parcelas"]), "un"),
        item("Compras — Prazo médio (da entrada)", compras["prazo_medio_entrada_dias"], ref["compras_prazo_medio"], "dias"),
        item("Compras — Participação em 3x", pct_3x, ref["compras_pct_3x"], "%"),
        item(
            "Compras médias / mês (notas vs. estimativa planilha)",
            compras["compras_medias_mes"],
            ref["compras_media_mes_planilha"],
            "R$",
            f"A página usa o real das notas (ref. notas: R$ {ref['compras_media_mes_notas']:,.2f}).",
        ),
        item(
            "Resultado de caixa mensal",
            pe_caixa["resultado_caixa"],
            ref["resultado_caixa_mensal"],
            "R$",
            "Depende das despesas mensais editáveis cadastradas na tela.",
        ),
    ]
