"""Servidor local FastAPI (127.0.0.1 apenas, sem CDN, sem logs de PII)."""
from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.calculations import (
    D,
    build_conferencia,
    calc_compras_prazos,
    calc_estoque,
    calc_fluxo_caixa_cenarios,
    calc_ponto_equilibrio_caixa,
    calc_ponto_equilibrio_economico,
    calc_recebimentos_inadimplencia,
    calc_receita_margem,
    resolve_despesas,
)
from app.config import APP_VERSION, BUNDLE_DIR, default_parameters, get_db_copy_path, load_parameters, save_parameters
from app.updater import check_for_updates, download_and_install_update
from app.db import (
    fetch_compras_e_futuras,
    fetch_despesas_banco,
    fetch_estoque,
    fetch_reativacao_clientes,
    fetch_recebiveis,
    fetch_vendas_periodo,
    get_sql_documentation,
)

# LGPD: reduz verbosidade de log e nunca registra nomes/dados de clientes
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)

app = FastAPI(title="Espelho Financeiro Local", docs_url=None, redoc_url=None)

STATIC_DIR = BUNDLE_DIR / "app" / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _strip_decimals(obj: Any) -> Any:
    """Remove chaves auxiliares `*_dec` antes de serializar JSON."""
    if isinstance(obj, dict):
        return {k: _strip_decimals(v) for k, v in obj.items() if not k.endswith("_dec")}
    if isinstance(obj, list):
        return [_strip_decimals(v) for v in obj]
    return obj


def _compute_dashboard(params: dict[str, Any]) -> dict[str, Any]:
    dt_inicio = date.fromisoformat(params["periodo_inicio"])
    dt_fim = date.fromisoformat(params["periodo_fim"])
    dt_ref = date.fromisoformat(params["data_referencia"])

    vendas_raw = fetch_vendas_periodo(dt_inicio, dt_fim)
    abertos_raw, liquidados_raw = fetch_recebiveis(dt_ref)
    parcelas_raw, parcelas_futuras, compras_hist = fetch_compras_e_futuras(
        dt_inicio, dt_fim, params.get("primeiro_mes_projecao", "2027-01")
    )
    estoque_raw = fetch_estoque()
    despesas_banco = fetch_despesas_banco(dt_inicio, dt_fim)

    receita = calc_receita_margem(
        vendas_total=vendas_raw["vendas_total"],
        cmv_total=vendas_raw["cmv_total"],
        periodo_inicio=dt_inicio,
        periodo_fim=dt_fim,
        markup_informado_pct=D(params.get("markup_informado_pct", 110.0)),
    )

    receb = calc_recebimentos_inadimplencia(abertos_raw, liquidados_raw, dt_ref)

    compras = calc_compras_prazos(parcelas_raw, receita["meses_dec"])

    desp = resolve_despesas(
        despesas_cfg=params.get("despesas", []),
        vendas_medias_mes=receita["vendas_medias_mes_dec"],
        compras_medias_mes=compras["compras_medias_mes_dec"],
        encargos_mult=D(params.get("encargos_funcionarios_mult", 1.3)),
    )

    pe_econ = calc_ponto_equilibrio_economico(
        receita_mensal=receita["vendas_medias_mes_dec"],
        custo_medio_mes=receita["custo_medio_mes_dec"],
        markup_informado_pct=D(params.get("markup_informado_pct", 110.0)),
        desp=desp,
    )

    pe_caixa = calc_ponto_equilibrio_caixa(
        receita_mensal=receita["vendas_medias_mes_dec"],
        custo_medio_mes=receita["custo_medio_mes_dec"],
        compras_medias_mes=compras["compras_medias_mes_dec"],
        recebimento_medio_mensal=receb["recebimento_medio_mensal_dec"],
        desp=desp,
    )

    estoque = calc_estoque(
        itens_estoque=estoque_raw,
        custo_medio_mes=receita["custo_medio_mes_dec"],
        data_referencia=dt_ref,
        meses_parado=int(params.get("meses_estoque_parado", 5)),
        somente_com_venda_nfv_item=bool(params.get("somente_com_venda_nfv_item", False)),
    )

    fluxo = calc_fluxo_caixa_cenarios(
        receita_info=receita,
        receb_info=receb,
        compras_info=compras,
        estoque_info=estoque,
        desp=desp,
        parcelas_reais_futuras=parcelas_futuras,
        compras_historicas_por_mes=compras_hist,
        params=params,
    )

    conferencia = build_conferencia(
        receita=receita,
        receb=receb,
        compras=compras,
        estoque=estoque,
        pe_caixa=pe_caixa,
        ref=params.get("referencia_planilha", default_parameters()["referencia_planilha"]),
    )

    return _strip_decimals({
        "meta": {
            "versao": APP_VERSION,
            "banco_copia": Path(get_db_copy_path()).name,
            "modo_acesso": "SOMENTE LEITURA (isc_tpb_read)",
            "qtd_vendas_periodo": vendas_raw["qtd_vendas"],
            "parcelas_futuras_reais": {k: float(v) for k, v in parcelas_futuras.items()},
        },
        "parametros": params,
        "receita": receita,
        "despesas_resolvidas": {
            "itens": desp["itens"],
            "fixos_sem_difal": float(desp["fixos_sem_difal"]),
            "difal_valor": float(desp["difal_valor"]),
            "fixos_com_difal": float(desp["fixos_com_difal"]),
            "simples_valor": float(desp["simples_valor"]),
            "gastos_variaveis_valor": float(desp["gastos_variaveis_valor"]),
            "variaveis_operacionais": float(desp["variaveis_operacionais"]),
        },
        "despesas_banco": despesas_banco,
        "pe_economico": pe_econ,
        "pe_caixa": pe_caixa,
        "recebimentos": receb,
        "compras": compras,
        "estoque": estoque,
        "fluxo": fluxo,
        "conferencia": conferencia,
        "como_calculado": get_sql_documentation(),
    })


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/parametros")
def api_get_parametros() -> dict[str, Any]:
    return load_parameters()


@app.post("/api/parametros")
def api_save_parametros(payload: dict[str, Any]) -> dict[str, Any]:
    current = load_parameters()
    merged = {**current, **payload}
    save_parameters(merged)
    return {"ok": True, "parametros": merged}


@app.post("/api/parametros/reset")
def api_reset_parametros() -> dict[str, Any]:
    defaults = default_parameters()
    save_parameters(defaults)
    return {"ok": True, "parametros": defaults}


@app.get("/api/dashboard")
def api_dashboard() -> dict[str, Any]:
    try:
        params = load_parameters()
        return _compute_dashboard(params)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Erro ao calcular análise: {exc}") from exc


@app.post("/api/dashboard/simular")
def api_dashboard_simular(payload: dict[str, Any]) -> dict[str, Any]:
    """Recalcula em tempo real com parâmetros editados (e opcionalmente salva)."""
    try:
        current = load_parameters()
        merged = {**current, **payload}
        if payload.get("_salvar", True):
            merged.pop("_salvar", None)
            save_parameters(merged)
        return _compute_dashboard(merged)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Erro na simulação: {exc}") from exc


@app.get("/api/clientes/reativacao")
def api_clientes_reativacao(meses: int | None = None) -> dict[str, Any]:
    try:
        params = load_parameters()
        dt_ref = date.fromisoformat(params["data_referencia"])
        m = meses if meses is not None else int(params.get("meses_inatividade_clientes", 3))
        return fetch_reativacao_clientes(dt_ref, max(1, m))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Erro ao consultar clientes: {exc}") from exc


@app.get("/api/versao/verificar")
def api_verificar_versao() -> dict[str, Any]:
    return check_for_updates()


@app.post("/api/versao/atualizar")
def api_atualizar_versao() -> dict[str, Any]:
    info = check_for_updates()
    if not info.get("atualizacao_disponivel"):
        return {"ok": False, "mensagem": info.get("mensagem", "Nenhuma atualização disponível.")}
    installer_url = info.get("installer_url")
    if not installer_url:
        return {
            "ok": False,
            "mensagem": "Nova versão encontrada, mas sem arquivo .exe anexado na Release do GitHub.",
        }
    try:
        download_and_install_update(installer_url)
        import os, threading, time

        def _exit_soon() -> None:
            time.sleep(1.0)
            os._exit(0)

        threading.Thread(target=_exit_soon, daemon=True).start()
        return {
            "ok": True,
            "mensagem": f"Atualização para v{info['versao_remota']} iniciada! Aguarde alguns segundos e recarregue a página.",
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Falha ao baixar/instalar atualização: {exc}") from exc
