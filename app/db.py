"""Camada de acesso SOMENTE LEITURA ao banco Firebird (cópia local de CLIPP.FDB).

Restrições de segurança e LGPD:
- Nunca conecta no arquivo original; lê apenas da cópia local configurada.
- Todas as transações usam explicitamente `isc_tpb_read` (READ ONLY) e encerram com rollback().
- Todas as consultas são parametrizadas (`?`).
- Nenhum dado pessoal de clientes (nomes, telefones, endereços) é gravado em log.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from typing import Any, Iterator

import fdb

from app.config import find_fbclient, get_db_copy_path

_API_LOADED = False

RO_TPB = bytes([
    fdb.isc_tpb_version3,
    fdb.isc_tpb_read,
    fdb.isc_tpb_read_committed,
    fdb.isc_tpb_rec_version,
    fdb.isc_tpb_nowait,
])


def _ensure_api() -> None:
    global _API_LOADED
    if not _API_LOADED:
        fdb.load_api(find_fbclient())
        _API_LOADED = True


@contextmanager
def readonly_cursor() -> Iterator[Any]:
    _ensure_api()
    db_path = get_db_copy_path()
    dsn = f"127.0.0.1:{db_path}"
    con = fdb.connect(dsn=dsn, user="SYSDBA", password="masterkey", charset="WIN1252")
    tr = con.trans(default_tpb=RO_TPB)
    tr.begin()
    cur = tr.cursor()
    try:
        yield cur
    finally:
        try:
            cur.close()
        except Exception:
            pass
        try:
            tr.rollback()
        except Exception:
            pass
        try:
            con.close()
        except Exception:
            pass


def _d(val: Any) -> Decimal:
    if val is None:
        return Decimal("0")
    return val if isinstance(val, Decimal) else Decimal(str(val))


def _subtract_months(ref: date, months: int) -> date:
    y = ref.year
    m = ref.month - months
    while m <= 0:
        m += 12
        y -= 1
    # Ajusta dia para o último dia válido do mês alvo
    import calendar
    last_day = calendar.monthrange(y, m)[1]
    return date(y, m, min(ref.day, last_day))


def _format_address(
    end_tipo: str | None,
    lograd: str | None,
    numero: str | None,
    comple: str | None,
    bairro: str | None,
    cidade: str | None,
    uf: str | None,
    cep: str | None,
) -> str:
    parts = []
    street = " ".join(p.strip() for p in (end_tipo, lograd) if p and p.strip())
    if street:
        if numero and numero.strip():
            street = f"{street}, {numero.strip()}"
        if comple and comple.strip():
            street = f"{street} ({comple.strip()})"
        parts.append(street)
    if bairro and bairro.strip():
        parts.append(bairro.strip())
    city_uf = "/".join(p.strip() for p in (cidade, uf) if p and p.strip())
    if city_uf:
        parts.append(city_uf)
    if cep and cep.strip():
        parts.append(f"CEP {cep.strip()}")
    return " - ".join(parts) if parts else "Não informado"


def _format_celular(ddd: str | None, fone: str | None) -> str:
    d = (ddd or "").strip()
    f = (fone or "").strip()
    if d and f:
        return f"({d}) {f}"
    return f or d or "Não informado"


# ---------------------------------------------------------------------------
# 1. Vendas e CMV (TB_NFVENDA_2 + TB_NFV_ITEM_2)
# ---------------------------------------------------------------------------
SQL_VENDAS_PERIODO = """
SELECT
    COUNT(DISTINCT v.ID_NFVENDA) AS qtd_vendas,
    COALESCE(SUM(v.TOTALNOTA), 0) AS total_vendas,
    COALESCE((
        SELECT SUM(COALESCE(i.VLR_CUSTO, 0))
        FROM TB_NFV_ITEM_2 i
        JOIN TB_NFVENDA_2 v2 ON v2.ID_NFVENDA = i.ID_NFVENDA
        WHERE v2.STATUS = 'E'
          AND v2.DT_EMISSAO BETWEEN ? AND ?
    ), 0) AS total_cmv
FROM TB_NFVENDA_2 v
WHERE v.STATUS = 'E'
  AND v.DT_EMISSAO BETWEEN ? AND ?
"""


def fetch_vendas_periodo(dt_inicio: date, dt_fim: date) -> dict[str, Any]:
    with readonly_cursor() as cur:
        cur.execute(SQL_VENDAS_PERIODO, (dt_inicio, dt_fim, dt_inicio, dt_fim))
        row = cur.fetchone()
        return {
            "qtd_vendas": int(row[0] or 0),
            "vendas_total": _d(row[1]),
            "cmv_total": _d(row[2]),
        }


# ---------------------------------------------------------------------------
# 2. Contas a Receber (V_CONTAS_RECEBER_2 deduplicada por ID_CTAREC)
# ---------------------------------------------------------------------------
SQL_RECEBIVEIS_ABERTOS = """
SELECT
    ID_CTAREC,
    MAX(DOCUMENTO) AS DOCUMENTO,
    MAX(HISTORICO) AS HISTORICO,
    MAX(DT_EMISSAO) AS DT_EMISSAO,
    MAX(DT_VENCTO) AS DT_VENCTO,
    MAX(ID_CLIENTE) AS ID_CLIENTE,
    MAX(NOME) AS CLIENTE,
    MAX(COALESCE(VLR_CTAREC, 0)) AS VLR_CTAREC,
    MAX(COALESCE(VLRPAGO, 0)) AS VLR_PAGO,
    MAX(COALESCE(VLRRESTANTE, 0)) AS VLR_RESTANTE
FROM V_CONTAS_RECEBER_2
WHERE COALESCE(VLRRESTANTE, 0) > 0
GROUP BY ID_CTAREC
"""

SQL_RECEBIVEIS_LIQUIDADOS_12M = """
SELECT
    ID_CTAREC,
    MAX(DOCUMENTO) AS DOCUMENTO,
    MAX(HISTORICO) AS HISTORICO,
    MAX(DT_EMISSAO) AS DT_EMISSAO,
    MAX(DT_VENCTO) AS DT_VENCTO,
    MAX(DT_BAIXA) AS DT_RECEB,
    MAX(COALESCE(VLRPAGO, 0)) AS VLR_PAGO
FROM V_CONTAS_RECEBER_2
WHERE COALESCE(VLRRESTANTE, 0) = 0
GROUP BY ID_CTAREC
HAVING MAX(DT_BAIXA) > ? AND MAX(DT_BAIXA) <= ?
"""


def fetch_recebiveis(data_referencia: date) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    dt_12m = _subtract_months(data_referencia, 12)
    with readonly_cursor() as cur:
        cur.execute(SQL_RECEBIVEIS_ABERTOS)
        abertos = [
            {
                "id_ctarec": r[0],
                "documento": (r[1] or "").strip(),
                "historico": (r[2] or "").strip(),
                "dt_emissao": r[3],
                "dt_vencto": r[4],
                "id_cliente": r[5],
                "cliente": (r[6] or "").strip(),
                "vlr_ctarec": _d(r[7]),
                "vlr_pago": _d(r[8]),
                "vlr_restante": _d(r[9]),
            }
            for r in cur.fetchall()
        ]

        cur.execute(SQL_RECEBIVEIS_LIQUIDADOS_12M, (dt_12m, data_referencia))
        liquidados = [
            {
                "id_ctarec": r[0],
                "documento": (r[1] or "").strip(),
                "historico": (r[2] or "").strip(),
                "dt_emissao": r[3],
                "dt_vencto": r[4],
                "dt_receb": r[5],
                "vlr_pago": _d(r[6]),
            }
            for r in cur.fetchall()
        ]
    return abertos, liquidados


# ---------------------------------------------------------------------------
# 3. Compras e Parcelas (TB_NFCOMPRA + TB_NFC_CTAPAG + TB_CONTA_PAGAR + V_CONTAS_PAGAR)
# ---------------------------------------------------------------------------
SQL_COMPRAS_PARCELAS = """
SELECT
    n.ID_NFCOMPRA,
    n.NF_NUMERO,
    n.STATUS,
    COALESCE(f.NOME, '') AS FORNECEDOR,
    n.DT_EMISSAO,
    n.DT_ENTRADA,
    cp.ID_CTAPAG,
    cp.DT_VENCTO,
    COALESCE(cp.VLR_CTAPAG, 0) AS VLR_CTAPAG,
    COALESCE(fp.VLR_PAGTO, 0) AS VLR_NOTA_REF
FROM TB_NFCOMPRA n
LEFT JOIN TB_FORNECEDOR f ON f.ID_FORNEC = n.ID_FORNEC
JOIN TB_NFC_CTAPAG nc ON nc.ID_NFCOMPRA = n.ID_NFCOMPRA
JOIN TB_CONTA_PAGAR cp ON cp.ID_CTAPAG = nc.ID_CTAPAG
LEFT JOIN (
    SELECT ID_NFCOMPRA, SUM(COALESCE(VLR_PAGTO, 0)) AS VLR_PAGTO
    FROM TB_NFCOMPRA_FMAPAGTO
    GROUP BY ID_NFCOMPRA
) fp ON fp.ID_NFCOMPRA = n.ID_NFCOMPRA
WHERE COALESCE(n.STATUS, '') <> 'C'
  AND n.DT_ENTRADA BETWEEN ? AND ?
ORDER BY n.DT_ENTRADA, n.ID_NFCOMPRA, cp.DT_VENCTO
"""

SQL_PARCELAS_REAIS_FUTURAS = """
SELECT
    EXTRACT(YEAR FROM cp.DT_VENCTO) AS ANO,
    EXTRACT(MONTH FROM cp.DT_VENCTO) AS MES,
    SUM(COALESCE(cp.VLR_CTAPAG, 0)) AS TOTAL
FROM V_CONTAS_PAGAR cp
JOIN TB_NFCOMPRA n ON n.ID_NFCOMPRA = cp.ID_NFCOMPRA
WHERE COALESCE(n.STATUS, '') <> 'C'
  AND COALESCE(cp.CANCELADA, '') <> 'S'
  AND cp.DT_VENCTO >= ?
GROUP BY 1, 2
ORDER BY 1, 2
"""

SQL_COMPRAS_HISTORICO_MENSAL = """
SELECT
    EXTRACT(YEAR FROM n.DT_ENTRADA) AS ANO,
    EXTRACT(MONTH FROM n.DT_ENTRADA) AS MES,
    SUM(COALESCE(cp.VLR_CTAPAG, 0)) AS TOTAL
FROM TB_NFCOMPRA n
JOIN TB_NFC_CTAPAG nc ON nc.ID_NFCOMPRA = n.ID_NFCOMPRA
JOIN TB_CONTA_PAGAR cp ON cp.ID_CTAPAG = nc.ID_CTAPAG
WHERE COALESCE(n.STATUS, '') <> 'C'
  AND n.DT_ENTRADA >= ?
GROUP BY 1, 2
ORDER BY 1, 2
"""


def fetch_compras_e_futuras(dt_inicio: date, dt_fim: date, primeiro_mes_proj: str) -> tuple[list[dict[str, Any]], dict[str, Decimal], dict[str, Decimal]]:
    y_proj, m_proj = map(int, primeiro_mes_proj.split("-"))
    dt_proj_inicio = date(y_proj, m_proj, 1)
    dt_hist_inicio = _subtract_months(dt_proj_inicio, 7)

    with readonly_cursor() as cur:
        cur.execute(SQL_COMPRAS_PARCELAS, (dt_inicio, dt_fim))
        parcelas = [
            {
                "id_nfcompra": r[0],
                "nf_numero": r[1],
                "status": (r[2] or "").strip(),
                "fornecedor": (r[3] or "").strip(),
                "dt_emissao": r[4],
                "dt_entrada": r[5],
                "id_ctapag": r[6],
                "dt_vencto": r[7],
                "vlr_ctapag": _d(r[8]),
                "valor_nota_ref": _d(r[9]),
            }
            for r in cur.fetchall()
        ]

        cur.execute(SQL_PARCELAS_REAIS_FUTURAS, (dt_proj_inicio,))
        futuras: dict[str, Decimal] = {}
        for r in cur.fetchall():
            if r[0] and r[1]:
                futuras[f"{int(r[0]):04d}-{int(r[1]):02d}"] = _d(r[2])

        cur.execute(SQL_COMPRAS_HISTORICO_MENSAL, (dt_hist_inicio,))
        historico: dict[str, Decimal] = {}
        for r in cur.fetchall():
            if r[0] and r[1]:
                historico[f"{int(r[0]):04d}-{int(r[1]):02d}"] = _d(r[2])

    return parcelas, futuras, historico


# ---------------------------------------------------------------------------
# 4. Estoque Atual (V_ESTOQUE_2, QTD_ATUAL > 0) + Comparação Compra x Venda
# ---------------------------------------------------------------------------
SQL_ESTOQUE_ATUAL = """
SELECT
    e.ID_IDENTIFICADOR,
    COALESCE(e.REFERENCIA, '') AS REFERENCIA,
    COALESCE(e.PROD_SERV, '') AS DESCRICAO,
    COALESCE(e.QTD_ATUAL, 0) AS QTD_ATUAL,
    COALESCE(e.PRC_CUSTO, 0) AS PRC_CUSTO,
    COALESCE(e.PRC_VENDA, 0) AS PRC_VENDA,
    ls.ULT_VENDA_NFV,
    e.ULT_VENDA,
    lc.ULT_COMPRA_NFC,
    e.ULT_COMPRA,
    e.DT_CADAST,
    COALESCE(ls.QTD_VENDIDA, 0) AS QTD_VENDIDA,
    COALESCE(lc.QTD_COMPRADA, 0) AS QTD_COMPRADA
FROM V_ESTOQUE_2 e
LEFT JOIN (
    SELECT
        ni.ID_IDENTIFICADOR,
        MAX(nv.DT_EMISSAO) AS ULT_VENDA_NFV,
        SUM(COALESCE(ni.QTD_ITEM, 0)) AS QTD_VENDIDA
    FROM TB_NFV_ITEM_2 ni
    JOIN TB_NFVENDA_2 nv ON nv.ID_NFVENDA = ni.ID_NFVENDA
    WHERE nv.STATUS = 'E'
    GROUP BY ni.ID_IDENTIFICADOR
) ls ON ls.ID_IDENTIFICADOR = e.ID_IDENTIFICADOR
LEFT JOIN (
    SELECT
        ci.ID_IDENTIFICADOR,
        MAX(nc.DT_ENTRADA) AS ULT_COMPRA_NFC,
        SUM(COALESCE(ci.QTD_ITEM, 0)) AS QTD_COMPRADA
    FROM TB_NFC_ITEM ci
    JOIN TB_NFCOMPRA nc ON nc.ID_NFCOMPRA = ci.ID_NFCOMPRA
    WHERE COALESCE(nc.STATUS, '') <> 'C'
    GROUP BY ci.ID_IDENTIFICADOR
) lc ON lc.ID_IDENTIFICADOR = e.ID_IDENTIFICADOR
WHERE e.QTD_ATUAL > 0
  AND COALESCE(e.STATUS, 'A') = 'A'
"""


def fetch_estoque() -> list[dict[str, Any]]:
    with readonly_cursor() as cur:
        cur.execute(SQL_ESTOQUE_ATUAL)
        return [
            {
                "id_identificador": r[0],
                "referencia": (r[1] or "").strip(),
                "descricao": (r[2] or "").strip(),
                "qtd_atual": _d(r[3]),
                "prc_custo": _d(r[4]),
                "prc_venda": _d(r[5]),
                "ult_venda_nfv": r[6],
                "ult_venda_est": r[7],
                "ult_compra_nfc": r[8],
                "ult_compra_est": r[9],
                "dt_cadast": r[10],
                "qtd_vendida": _d(r[11]),
                "qtd_comprada": _d(r[12]),
            }
            for r in cur.fetchall()
        ]


# ---------------------------------------------------------------------------
# 5. Despesas Reais do Banco (TB_MOVDIARIO_CAIXA, TB_BANCO_CTA_MOVTO, V_CONTAS_PAGAR)
# ---------------------------------------------------------------------------
SQL_DESPESAS_CAIXA = """
SELECT
    COALESCE(pc.DESCRICAO, 'Caixa (sem plano de contas)') AS CONTA,
    COUNT(*) AS QTD,
    SUM(COALESCE(mc.VLR_MOVTO, 0)) AS TOTAL
FROM TB_MOVDIARIO_CAIXA mc
LEFT JOIN TB_PLANO_CONTAS pc ON pc.ID_CTAPLA = mc.ID_CTAPLA
WHERE mc.DT_MOVTO BETWEEN ? AND ?
  AND mc.TIP_MOVTO = 'C'
  AND UPPER(COALESCE(mc.HISTORICO, '')) NOT CONTAINING 'FECHAMENTO'
  AND UPPER(COALESCE(mc.HISTORICO, '')) NOT CONTAINING 'ABERTURA'
GROUP BY 1
ORDER BY 3 DESC
"""

SQL_DESPESAS_BANCO = """
SELECT
    COALESCE(pc.DESCRICAO, 'Banco (sem plano de contas)') AS CONTA,
    COUNT(*) AS QTD,
    SUM(ABS(COALESCE(bm.VALOR, 0))) AS TOTAL
FROM TB_BANCO_CTA_MOVTO bm
LEFT JOIN TB_PLANO_CONTAS pc ON pc.ID_CTAPLA = bm.ID_CTAPLA
WHERE bm.DT_MOVTO BETWEEN ? AND ?
  AND bm.TIP_MOVTO = 'D'
GROUP BY 1
ORDER BY 3 DESC
"""

SQL_DESPESAS_CONTAS_PAGAR = """
SELECT
    COALESCE(cp.DESCRICAO_CTA, 'Contas a Pagar (sem plano)') AS CONTA,
    COUNT(*) AS QTD,
    SUM(COALESCE(cp.VLR_CTAPAG, 0)) AS TOTAL
FROM V_CONTAS_PAGAR cp
WHERE cp.DT_VENCTO BETWEEN ? AND ?
  AND cp.ID_NFCOMPRA IS NULL
  AND COALESCE(cp.CANCELADA, '') <> 'S'
GROUP BY 1
ORDER BY 3 DESC
"""


def fetch_despesas_banco(dt_inicio: date, dt_fim: date) -> dict[str, Any]:
    with readonly_cursor() as cur:
        cur.execute(SQL_DESPESAS_CAIXA, (dt_inicio, dt_fim))
        caixa = [{"origem": "TB_MOVDIARIO_CAIXA", "conta": (r[0] or "").strip(), "qtd": int(r[1]), "total": float(_d(r[2]))} for r in cur.fetchall()]

        cur.execute(SQL_DESPESAS_BANCO, (dt_inicio, dt_fim))
        banco = [{"origem": "TB_BANCO_CTA_MOVTO", "conta": (r[0] or "").strip(), "qtd": int(r[1]), "total": float(_d(r[2]))} for r in cur.fetchall()]

        cur.execute(SQL_DESPESAS_CONTAS_PAGAR, (dt_inicio, dt_fim))
        ctapag = [{"origem": "V_CONTAS_PAGAR", "conta": (r[0] or "").strip(), "qtd": int(r[1]), "total": float(_d(r[2]))} for r in cur.fetchall()]

    return {
        "caixa": caixa,
        "banco": banco,
        "contas_pagar": ctapag,
        "total_caixa": round(sum(x["total"] for x in caixa), 2),
        "total_banco": round(sum(x["total"] for x in banco), 2),
        "total_contas_pagar": round(sum(x["total"] for x in ctapag), 2),
    }


# ---------------------------------------------------------------------------
# 6. Reativação de Clientes (V_CLIENTES + TB_NFVENDA_2 + V_CONTAS_RECEBER_2)
# ---------------------------------------------------------------------------
SQL_CLIENTES_COMPRAS = """
SELECT
    v.ID_CLIENTE,
    COUNT(DISTINCT v.ID_NFVENDA) AS QTD_COMPRAS,
    MIN(v.DT_EMISSAO) AS PRIMEIRA_COMPRA,
    MAX(v.DT_EMISSAO) AS ULTIMA_COMPRA,
    SUM(COALESCE(v.TOTALNOTA, 0)) AS TOTAL_COMPRADO
FROM TB_NFVENDA_2 v
WHERE v.STATUS = 'E'
  AND v.ID_CLIENTE IS NOT NULL
GROUP BY v.ID_CLIENTE
"""

SQL_CLIENTES_PAGAMENTOS = """
SELECT
    ID_CLIENTE,
    SUM(CASE WHEN VLR_REST > 0 AND DT_VENCTO < ? THEN VLR_REST ELSE 0 END) AS VALOR_ATRASO_ABERTO,
    SUM(CASE WHEN VLR_REST = 0 THEN 1 ELSE 0 END) AS QTD_TITULOS_PAGOS,
    SUM(CASE WHEN VLR_REST = 0 AND DT_BAIXA IS NOT NULL AND DT_VENCTO IS NOT NULL AND (DT_BAIXA - DT_VENCTO) <= 15 THEN 1 ELSE 0 END) AS QTD_PAGOS_EM_DIA,
    AVG(CASE WHEN VLR_REST = 0 AND DT_BAIXA IS NOT NULL AND DT_VENCTO IS NOT NULL THEN CAST(DT_BAIXA - DT_VENCTO AS DOUBLE PRECISION) ELSE NULL END) AS MEDIA_DIAS_ATRASO
FROM (
    SELECT
        ID_CTAREC,
        MAX(ID_CLIENTE) AS ID_CLIENTE,
        MAX(DT_VENCTO) AS DT_VENCTO,
        MAX(DT_BAIXA) AS DT_BAIXA,
        MAX(COALESCE(VLRRESTANTE, 0)) AS VLR_REST
    FROM V_CONTAS_RECEBER_2
    WHERE ID_CLIENTE IS NOT NULL
    GROUP BY ID_CTAREC
) t
GROUP BY ID_CLIENTE
"""

SQL_V_CLIENTES = """
SELECT
    ID_CLIENTE,
    NOME,
    END_TIPO,
    END_LOGRAD,
    END_NUMERO,
    END_COMPLE,
    END_BAIRRO,
    CIDADE,
    UF,
    END_CEP,
    DDD_CELUL,
    FONE_CELUL
FROM V_CLIENTES
"""


def fetch_reativacao_clientes(data_referencia: date, meses_inatividade: int = 3) -> dict[str, Any]:
    cutoff_date = _subtract_months(data_referencia, meses_inatividade)

    with readonly_cursor() as cur:
        cur.execute(SQL_V_CLIENTES)
        clientes_cad: dict[int, dict[str, str]] = {}
        for r in cur.fetchall():
            cid = r[0]
            clientes_cad[cid] = {
                "nome": (r[1] or "").strip(),
                "endereco": _format_address(r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9]),
                "celular": _format_celular(r[10], r[11]),
            }

        cur.execute(SQL_CLIENTES_PAGAMENTOS, (data_referencia,))
        pagamentos: dict[int, dict[str, Any]] = {}
        for r in cur.fetchall():
            pagamentos[r[0]] = {
                "valor_atraso_aberto": float(_d(r[1])),
                "qtd_titulos_pagos": int(r[2] or 0),
                "qtd_pagos_em_dia": int(r[3] or 0),
                "media_dias_atraso": round(float(r[4]), 1) if r[4] is not None else 0.0,
            }

        cur.execute(SQL_CLIENTES_COMPRAS)
        bons_pagadores_inativos: list[dict[str, Any]] = []
        compra_unica: list[dict[str, Any]] = []

        for r in cur.fetchall():
            cid = r[0]
            qtd_compras = int(r[1] or 0)
            primeira = r[2]
            ultima = r[3]
            total_comprado = float(_d(r[4]))

            cad = clientes_cad.get(cid)
            if not cad:
                continue
            # Ignora consumidor final genérico se existir
            if cad["nome"].upper().startswith("CONSUMIDOR"):
                continue

            pag = pagamentos.get(cid, {
                "valor_atraso_aberto": 0.0,
                "qtd_titulos_pagos": 0,
                "qtd_pagos_em_dia": 0,
                "media_dias_atraso": 0.0,
            })

            dias_sem_comprar = (data_referencia - ultima).days if ultima else 0
            pct_pontual = (
                round(100.0 * pag["qtd_pagos_em_dia"] / pag["qtd_titulos_pagos"], 1)
                if pag["qtd_titulos_pagos"] > 0
                else 100.0
            )

            base_item = {
                "id_cliente": cid,
                "cliente": cad["nome"],
                "endereco": cad["endereco"],
                "celular": cad["celular"],
                "qtd_compras": qtd_compras,
                "primeira_compra": primeira.isoformat() if primeira else None,
                "ultima_compra": ultima.isoformat() if ultima else None,
                "dias_sem_comprar": dias_sem_comprar,
                "total_comprado": round(total_comprado, 2),
                "qtd_titulos_pagos": pag["qtd_titulos_pagos"],
                "pct_pontualidade": pct_pontual,
                "media_dias_atraso": pag["media_dias_atraso"],
                "valor_atraso_aberto": round(pag["valor_atraso_aberto"], 2),
            }

            if qtd_compras == 1:
                compra_unica.append(base_item)

            # Bom pagador inativo: sem atraso em aberto, >= 1 título pago (ou compras à vista) com pontualidade >= 70% e última compra < cutoff
            if (
                ultima
                and ultima < cutoff_date
                and pag["valor_atraso_aberto"] <= 0.01
                and (pag["qtd_titulos_pagos"] == 0 or pct_pontual >= 70.0)
            ):
                bons_pagadores_inativos.append(base_item)

    bons_pagadores_inativos.sort(key=lambda x: (-x["total_comprado"], -x["dias_sem_comprar"]))
    compra_unica.sort(key=lambda x: (-x["total_comprado"], -x["dias_sem_comprar"]))

    return {
        "meses_inatividade": meses_inatividade,
        "data_corte": cutoff_date.isoformat(),
        "bons_pagadores_inativos": bons_pagadores_inativos,
        "compra_unica": compra_unica,
    }


def get_sql_documentation() -> dict[str, dict[str, str]]:
    """Retorna as consultas SQL e explicações para o botão 'Como foi calculado'."""
    return {
        "resumo": {
            "titulo": "Resumo — Receita, Margem e Ponto de Equilíbrio",
            "formula": (
                "Meses = dias(início, fim) ÷ 30,44; Vendas/mês = Vendas ÷ Meses; "
                "CMV/mês = CMV ÷ Meses; Margem bruta = (Vendas − CMV) ÷ Vendas; "
                "Markup = Vendas ÷ CMV − 1; PE econômico = Fixos ÷ MC%; "
                "PE caixa = (Compras + Difal + Fixos) ÷ (1 − %Variáveis)."
            ),
            "tabelas": "TB_NFVENDA_2, TB_NFV_ITEM_2 (STATUS='E'), V_CONTAS_RECEBER_2, TB_NFCOMPRA, TB_CONTA_PAGAR",
            "sql": SQL_VENDAS_PERIODO.strip(),
        },
        "recebimentos": {
            "titulo": "Recebimentos e Inadimplência",
            "formula": (
                "A prazo/mês = Σ(VLRPAGO) de títulos liquidados nos últimos 12m com DT_EMISSAO ≠ DT_BAIXA ÷ 12; "
                "À vista/mês = idem com DT_EMISSAO = DT_BAIXA ÷ 12; "
                "Atrasados >30d/mês = idem com (DT_BAIXA − DT_VENCTO) > 30 ÷ 12; "
                "Em aberto = Σ(VLRRESTANTE > 0); Em atraso = DT_VENCTO < data_referencia. "
                "Deduplicado por ID_CTAREC na V_CONTAS_RECEBER_2."
            ),
            "tabelas": "V_CONTAS_RECEBER_2 (agrupada por ID_CTAREC)",
            "sql": f"-- Em aberto:\n{SQL_RECEBIVEIS_ABERTOS.strip()}\n\n-- Liquidados 12m:\n{SQL_RECEBIVEIS_LIQUIDADOS_12M.strip()}",
        },
        "compras": {
            "titulo": "Compras e Prazos de Fornecedores",
            "formula": (
                "Notas com STATUS <> 'C' e DT_ENTRADA no período. Prazo de cada parcela = DT_VENCTO − DT_ENTRADA; "
                "Condição negociada = DT_VENCTO − DT_EMISSAO. Distribuição mensal (mês +0..+6): peso = 1 − |d/30 − mês|, "
                "ponderado pelo valor das parcelas (soma exata = 100%)."
            ),
            "tabelas": "TB_NFCOMPRA, TB_FORNECEDOR, TB_NFC_CTAPAG, TB_CONTA_PAGAR, TB_NFCOMPRA_FMAPAGTO, V_CONTAS_PAGAR",
            "sql": SQL_COMPRAS_PARCELAS.strip(),
        },
        "estoque": {
            "titulo": "Estoque Atual e Peças Paradas (V_ESTOQUE_2 · Compra × Venda)",
            "formula": (
                "Analisa somente produtos com QTD_ATUAL > 0 em V_ESTOQUE_2 (STATUS = 'A'). "
                "Estoque a custo = Σ(QTD_ATUAL × PRC_CUSTO); Estoque a venda = Σ(QTD_ATUAL × PRC_VENDA); "
                "Markup = Venda ÷ Custo − 1; Cobertura = Estoque a custo ÷ CMV/mês. "
                "Regra Compra × Venda: compara a data da última venda (MAX entre TB_NFV_ITEM_2 e V_ESTOQUE_2.ULT_VENDA) "
                "com a data da última compra (MAX entre TB_NFC_ITEM/TB_NFCOMPRA, V_ESTOQUE_2.ULT_COMPRA e DT_CADAST). "
                "A peça é considerada parada se a data mais recente entre compra e venda for anterior a (referência − N meses): "
                "(1) Nunca vendido e comprado há > N meses; (2) Recomprou após última venda e está há > N meses sem girar; "
                "(3) Vendeu após última compra e está há > N meses sem nova venda."
            ),
            "tabelas": "V_ESTOQUE_2 (QTD_ATUAL > 0), TB_NFV_ITEM_2, TB_NFVENDA_2, TB_NFC_ITEM, TB_NFCOMPRA",
            "sql": SQL_ESTOQUE_ATUAL.strip(),
        },
        "fluxo": {
            "titulo": "Fluxo de Caixa Projetado (Cenários A, B e C)",
            "formula": (
                "Entradas = Recebimentos (prazo + vista com variação mensal composta) + Cobrança extra + Venda extra à vista; "
                "Saídas = Parcelas reais futuras (V_CONTAS_PAGAR) + Compras novas distribuídas + Difal proporcional + Simples + "
                "Gastos variáveis + Despesas fixas (+ Comissão no Cenário C se vendas >= meta). "
                "Aumento mínimo comissão = com_com_encargos ÷ (margem_bruta − simples − com_com_encargos)."
            ),
            "tabelas": "V_CONTAS_PAGAR, TB_NFCOMPRA, TB_CONTA_PAGAR, V_CONTAS_RECEBER_2, TB_ESTOQUE_2",
            "sql": SQL_PARCELAS_REAIS_FUTURAS.strip(),
        },
        "despesas": {
            "titulo": "Despesas Reais do Banco vs. Parâmetros Editáveis",
            "formula": (
                "Saídas registradas em TB_MOVDIARIO_CAIXA (TIP_MOVTO='C', excluindo Abertura/Fechamento), "
                "TB_BANCO_CTA_MOVTO (TIP_MOVTO='D') e V_CONTAS_PAGAR (ID_NFCOMPRA IS NULL), comparadas às células azuis."
            ),
            "tabelas": "TB_MOVDIARIO_CAIXA, TB_BANCO_CTA_MOVTO, V_CONTAS_PAGAR, TB_PLANO_CONTAS",
            "sql": f"{SQL_DESPESAS_CAIXA.strip()}\n\n{SQL_DESPESAS_BANCO.strip()}\n\n{SQL_DESPESAS_CONTAS_PAGAR.strip()}",
        },
        "clientes": {
            "titulo": "Reativação de Clientes (Bons Pagadores Inativos e Compra Única)",
            "formula": (
                "Dados cadastrais (nome, endereço completo e DDD_CELUL + FONE_CELUL) da V_CLIENTES, "
                "cruzados com compras efetivadas em TB_NFVENDA_2 (STATUS='E') e histórico de pontualidade em V_CONTAS_RECEBER_2. "
                "Bons pagadores inativos: sem atraso em aberto, pontualidade ≥ 70% e última compra há mais de N meses (padrão 3). "
                "Compra única: clientes com exatamente 1 venda efetivada."
            ),
            "tabelas": "V_CLIENTES, TB_NFVENDA_2, V_CONTAS_RECEBER_2",
            "sql": f"{SQL_V_CLIENTES.strip()}\n\n{SQL_CLIENTES_COMPRAS.strip()}",
        },
        "conferencia": {
            "titulo": "Conferência — Página vs. Planilha de Referência",
            "formula": "Diferença = Valor calculado pela página (dados reais do banco) − Valor da planilha de referência (Seção 6).",
            "tabelas": "Todas as consultas das abas anteriores comparadas com config/parametros.json",
            "sql": "-- Conferência calculada em memória sem ocultar divergências.",
        },
    }
