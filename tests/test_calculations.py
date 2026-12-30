"""Testes automatizados para as fórmulas das Seções 4.1 a 4.7 e casos de borda."""
from datetime import date
from decimal import Decimal

import pytest

from app.calculations import (
    D,
    calc_aumento_minimo_comissao,
    calc_compras_prazos,
    calc_estoque,
    calc_fluxo_caixa_cenarios,
    calc_ponto_equilibrio_caixa,
    calc_ponto_equilibrio_economico,
    calc_recebimentos_inadimplencia,
    calc_receita_margem,
    distribute_installment_to_months,
    resolve_despesas,
)
from app.config import default_parameters


def test_4_1_receita_margem_planilha():
    res = calc_receita_margem(
        vendas_total=D("315720.75"),
        cmv_total=D("164354.86"),
        periodo_inicio=date(2026, 1, 1),
        periodo_fim=date(2026, 12, 17),
        markup_informado_pct=D("110.0"),
    )
    assert res["dias"] == 350
    assert pytest.approx(res["meses"], abs=0.05) == 11.5
    assert pytest.approx(res["margem_bruta_real_pct"], abs=0.1) == 47.9
    assert pytest.approx(res["markup_real_pct"], abs=0.1) == 92.1
    assert pytest.approx(res["diferenca_markup_pp"], abs=0.1) == -17.9


def test_4_2_ponto_equilibrio_economico():
    params = default_parameters()
    receita = D("27458.75")
    cmv = D("13164.54")
    compras = D("22232.12")
    desp = resolve_despesas(params["despesas"], receita, compras)
    pe = calc_ponto_equilibrio_economico(receita, cmv, D("110.0"), desp)

    assert pe["real"]["custos_fixos"] > 0
    assert pe["real"]["margem_contribuicao_pct"] > 0
    assert pe["real"]["ponto_equilibrio_mes"] > 0
    assert pytest.approx(pe["real"]["ponto_equilibrio_dia"], abs=0.02) == round(pe["real"]["ponto_equilibrio_mes"] / 30, 2)
    assert len(pe["real"]["grafico"]) == 11
    # Verifica que o Difal entra como fixo na versão real
    assert desp["difal_valor"] > 0
    assert desp["fixos_com_difal"] == desp["fixos_sem_difal"] + desp["difal_valor"]


def test_4_3_recebimentos_e_inadimplencia():
    ref = date(2026, 12, 29)
    liquidados = [
        {"dt_emissao": date(2026, 5, 1), "dt_vencto": date(2026, 6, 1), "dt_receb": date(2026, 7, 15), "vlr_pago": D("1200.00")},  # a prazo + atraso > 30d
        {"dt_emissao": date(2026, 8, 10), "dt_vencto": date(2026, 8, 10), "dt_receb": date(2026, 8, 10), "vlr_pago": D("600.00")},  # à vista
        {"dt_emissao": date(2026, 9, 1), "dt_vencto": date(2026, 10, 1), "dt_receb": None, "vlr_pago": D("500.00")},  # sem data recebimento -> ignorado
    ]
    abertos = [
        {"id_cliente": 1, "cliente": "A", "dt_vencto": date(2026, 12, 10), "vlr_restante": D("100.00")},  # 19d (1-30)
        {"id_cliente": 2, "cliente": "B", "dt_vencto": date(2026, 11, 1), "vlr_restante": D("300.00")},   # 58d (31-90)
        {"id_cliente": 2, "cliente": "B", "dt_vencto": date(2025, 10, 1), "vlr_restante": D("400.00")},   # >365d (+1 ano)
        {"id_cliente": 3, "cliente": "C", "dt_vencto": date(2027, 1, 15), "vlr_restante": D("200.00")},   # a vencer
    ]
    res = calc_recebimentos_inadimplencia(abertos, liquidados, ref)
    assert res["recebimento_prazo_mes"] == 100.00
    assert res["recebimento_vista_mes"] == 50.00
    assert res["cobrancas_atrasados_mes"] == 100.00
    assert res["recebimento_medio_mensal"] == 150.00
    assert res["contas_receber_aberto"] == 1000.00
    assert res["em_atraso"] == 800.00
    assert res["pct_em_atraso"] == 80.0
    assert res["top10_valor"][0]["id_cliente"] == 2
    assert res["top10_valor"][0]["valor_atraso"] == 700.00
    assert res["top10_tempo"][0]["id_cliente"] == 2


def test_4_4_distribuicao_pagamento_soma_100_porcento():
    # Testa diversos prazos, inclusive bordas (negativo, 0, intermediário, >180 dias)
    for dias in [-5, 0, 15, 30, 45, 64, 90, 120, 185, 250]:
        dist = distribute_installment_to_months(dias, max_month=6)
        assert sum(dist.values(), D("0")) == D("1")

    # Testa calc_compras_prazos com parcelas duplicadas e nota cancelada
    parcelas = [
        {"id_nfcompra": 1, "nf_numero": 100, "status": "E", "fornecedor": "F1", "dt_emissao": date(2026, 1, 1), "dt_entrada": date(2026, 1, 11), "id_ctapag": 10, "dt_vencto": date(2026, 2, 10), "vlr_ctapag": D("1000.00")},
        {"id_nfcompra": 1, "nf_numero": 100, "status": "E", "fornecedor": "F1", "dt_emissao": date(2026, 1, 1), "dt_entrada": date(2026, 1, 11), "id_ctapag": 10, "dt_vencto": date(2026, 2, 10), "vlr_ctapag": D("1000.00")},  # duplicada
        {"id_nfcompra": 1, "nf_numero": 100, "status": "E", "fornecedor": "F1", "dt_emissao": date(2026, 1, 1), "dt_entrada": date(2026, 1, 11), "id_ctapag": 11, "dt_vencto": date(2026, 3, 12), "vlr_ctapag": D("1000.00")},
        {"id_nfcompra": 1, "nf_numero": 100, "status": "E", "fornecedor": "F1", "dt_emissao": date(2026, 1, 1), "dt_entrada": date(2026, 1, 11), "id_ctapag": 12, "dt_vencto": date(2026, 4, 11), "vlr_ctapag": D("1000.00")},
        {"id_nfcompra": 2, "nf_numero": 101, "status": "C", "fornecedor": "F2", "dt_emissao": date(2026, 2, 1), "dt_entrada": date(2026, 2, 5), "id_ctapag": 20, "dt_vencto": date(2026, 3, 5), "vlr_ctapag": D("9999.00")},  # cancelada
    ]
    res = calc_compras_prazos(parcelas, D("11.5"))
    assert res["total_notas"] == 1
    assert res["total_parcelas"] == 3
    assert res["total_valor"] == 3000.00
    assert res["diferenca_conferencia"] == 0.00
    assert sum(res["distribuicao_pesos_dec"], D("0")) == D("1")
    assert pytest.approx(sum(x["pct"] for x in res["distribuicao_pagamento"]), abs=0.05) == 100.0


def test_4_5_ponto_equilibrio_caixa():
    params = default_parameters()
    desp = resolve_despesas(params["despesas"], D("27458.75"), D("22232.12"))
    pe_cx = calc_ponto_equilibrio_caixa(
        receita_mensal=D("27458.75"),
        custo_medio_mes=D("13164.54"),
        compras_medias_mes=D("22232.12"),
        recebimento_medio_mensal=D("28806.33"),
        desp=desp,
    )
    assert pe_cx["situacao"] in ("Caixa no vermelho", "Caixa positivo")
    assert pe_cx["diferenca_compras_cmv"] == round(22232.12 - 13164.54, 2)
    assert pe_cx["recebimento_necessario"] > 0


def test_4_6_estoque_parado():
    itens = [
        # Vendeu após compra há > 5 meses -> PARADO
        {"id_identificador": 1, "referencia": "R1", "descricao": "Camisa", "qtd_atual": D("2"), "prc_custo": D("50"), "prc_venda": D("110"), "ult_venda_nfv": date(2026, 1, 10), "ult_compra_nfc": date(2025, 12, 1), "dt_cadast": date(2025, 12, 1)},
        # Vendeu recentemente -> GIRO OK
        {"id_identificador": 2, "referencia": "R2", "descricao": "Calça", "qtd_atual": D("1"), "prc_custo": D("100"), "prc_venda": D("225.60"), "ult_venda_nfv": date(2026, 11, 15), "ult_compra_nfc": date(2026, 10, 1), "dt_cadast": date(2026, 10, 1)},
        # Nunca vendido, mas recém-comprado (dez/2026) -> GIRO OK (não é parado!)
        {"id_identificador": 3, "referencia": "R3", "descricao": "Vestido Novo", "qtd_atual": D("1"), "prc_custo": D("80"), "prc_venda": D("180"), "ult_venda_nfv": None, "ult_compra_nfc": date(2026, 12, 1), "dt_cadast": date(2026, 12, 1)},
        # Nunca vendido e comprado há > 5 meses (fev/2026) -> PARADO (Nunca vendido)
        {"id_identificador": 4, "referencia": "R4", "descricao": "Jaqueta Antiga", "qtd_atual": D("1"), "prc_custo": D("120"), "prc_venda": D("260"), "ult_venda_nfv": None, "ult_compra_nfc": date(2026, 2, 1), "dt_cadast": date(2026, 2, 1)},
        # Recomprou em nov/2026 após venda antiga em jan/2026 -> GIRO OK (usa data da recompra!)
        {"id_identificador": 5, "referencia": "R5", "descricao": "Blusa Reposta", "qtd_atual": D("1"), "prc_custo": D("60"), "prc_venda": D("130"), "ult_venda_nfv": date(2026, 1, 5), "ult_compra_nfc": date(2026, 11, 10), "dt_cadast": date(2025, 11, 1)},
        # QTD_ATUAL = 0 -> IGNORADO pela regra (somente QTD_ATUAL > 0)
        {"id_identificador": 6, "referencia": "R6", "descricao": "Zerado", "qtd_atual": D("0"), "prc_custo": D("999"), "prc_venda": D("1999"), "ult_venda_nfv": date(2024, 1, 1), "ult_compra_nfc": date(2023, 1, 1), "dt_cadast": date(2023, 1, 1)},
    ]
    # Regra completa Compra x Venda
    res = calc_estoque(itens, D("100"), date(2026, 12, 29), meses_parado=5, somente_com_venda_nfv_item=False)
    assert res["total_itens"] == 5
    assert res["estoque_custo"] == 460.00
    assert res["parado_itens_qtd"] == 2  # R1 (100) + R4 (120)
    assert res["parado_custo"] == 220.00

    # Filtro opcional: somente itens que já tiveram venda em TB_NFV_ITEM_2
    res_only_sold = calc_estoque(itens, D("100"), date(2026, 12, 29), meses_parado=5, somente_com_venda_nfv_item=True)
    assert res_only_sold["parado_itens_qtd"] == 1  # apenas R1
    assert res_only_sold["parado_custo"] == 100.00


def test_4_7_fluxo_caixa_3_cenarios_e_comissao():
    params = default_parameters()
    rec = calc_receita_margem(D("315720.75"), D("151365.89"), date(2026, 1, 1), date(2026, 12, 17), D("110"))
    desp = resolve_despesas(params["despesas"], rec["vendas_medias_mes_dec"], D("22232.12"))
    receb = {
        "recebimento_prazo_mes_dec": D("19150.51"),
        "recebimento_vista_mes_dec": D("9655.82"),
    }
    compras = {
        "compras_medias_mes_dec": D("22232.12"),
        "distribuicao_pesos_dec": [D("0"), D("0.3"), D("0.4"), D("0.3"), D("0"), D("0"), D("0")],
    }
    estoque = {
        "estoque_custo_dec": D("375646.01"),
        "parado_custo_dec": D("100749.64"),
        "markup_embutido_dec": D("1.2278"),
    }
    fluxo = calc_fluxo_caixa_cenarios(
        receita_info=rec,
        receb_info=receb,
        compras_info=compras,
        estoque_info=estoque,
        desp=desp,
        parcelas_reais_futuras={"2027-01": D("9589.75"), "2027-02": D("4992.30")},
        compras_historicas_por_mes={},
        params=params,
    )
    for cid in ("A", "B", "C"):
        cen = fluxo["cenarios"][cid]
        assert len(cen["meses"]) == 12
        # Saldo final de cada mês vira saldo inicial do mês seguinte
        for i in range(1, 12):
            assert cen["meses"][i]["saldo_inicial"] == cen["meses"][i - 1]["saldo_final"]
    # Cenário B reduz estoque mais que Cenário A
    assert fluxo["cenarios"]["B"]["total"]["estoque_final"] < fluxo["cenarios"]["A"]["total"]["estoque_final"]
    # Aumento mínimo para comissão se pagar > 0
    assert fluxo["aumento_minimo_comissao_pct"] > 0


def test_edge_cases_divisao_por_zero():
    rec = calc_receita_margem(D("0"), D("0"), date(2026, 1, 1), date(2026, 1, 1), D("110"))
    assert rec["margem_bruta_real_pct"] == 0.0
    assert rec["markup_real_pct"] == 0.0
    assert calc_aumento_minimo_comissao(D("0.05"), D("0.055"), D("2.0"), D("30.0")) == 0.0
