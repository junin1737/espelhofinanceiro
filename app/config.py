"""Configuração local e persistência de parâmetros editáveis (células azuis)."""
from __future__ import annotations

import json
import os
import shutil
import sys
from datetime import date
from pathlib import Path
from typing import Any


def get_bundle_dir() -> Path:
    """Diretório dos recursos embutidos (static/html/js) - suporta PyInstaller."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def get_app_data_dir() -> Path:
    """Diretório gravável para config/parametros.json e data/CLIPP_copy.FDB."""
    if getattr(sys, "frozen", False):
        # Quando instalado (ex.: C:\Program Files\EspelhoFinanceiro ou pasta do usuário),
        # usa %LOCALAPPDATA%\EspelhoFinanceiro para evitar erro de permissão em Program Files.
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            return Path(local_app) / "EspelhoFinanceiro"
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


BASE_DIR = get_app_data_dir()
BUNDLE_DIR = get_bundle_dir()
CONFIG_DIR = BASE_DIR / "config"
DATA_DIR = BASE_DIR / "data"
PARAMS_FILE = CONFIG_DIR / "parametros.json"

APP_VERSION = "1.0.1"
GITHUB_REPO = "junin1737/espelhofinanceiro"

DEFAULT_DB_ORIGINAL = r"C:\Work\MT\Cliente\Clipp\Base\CLIPP.FDB"
DEFAULT_DB_COPY = str(DATA_DIR / "CLIPP_copy.FDB")

FBCLIENT_CANDIDATES = [
    str(BUNDLE_DIR / "fbclient-4.0.dll"),
    str(BUNDLE_DIR / "fbclient.dll"),
    str(BASE_DIR / "fbclient-4.0.dll"),
    str(BASE_DIR / "fbclient.dll"),
    r"C:\Program Files\Common Files\MariaDBShared\HeidiSQL\fbclient-4.0.dll",
    r"C:\Program Files\HeidiSQL\fbclient-5.0.dll",
    r"C:\Program Files\ConversorPHY\dll\fbclient64.dll",
    r"C:\Program Files\Firebird\Firebird_2_5\bin\fbclient.dll",
    r"C:\Program Files (x86)\Firebird\Firebird_2_5\bin\fbclient.dll",
]


def find_fbclient() -> str:
    env_path = os.environ.get("ESPELHO_FBCLIENT")
    if env_path and Path(env_path).exists():
        return env_path
    for path in FBCLIENT_CANDIDATES:
        if Path(path).exists():
            return path
    return FBCLIENT_CANDIDATES[0]


def get_db_copy_path() -> str:
    return os.environ.get("ESPELHO_DB_PATH", DEFAULT_DB_COPY)


def refresh_db_copy(source_path: str | None = None) -> str:
    """Copia o arquivo CLIPP.FDB original para a cópia local somente leitura."""
    params = load_parameters()
    src = Path(source_path or params.get("db_original_path") or DEFAULT_DB_ORIGINAL)
    if not src.exists() or not src.is_file():
        raise FileNotFoundError(f"Banco de dados não encontrado em: {src}")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    dst = Path(get_db_copy_path())
    shutil.copy2(str(src), str(dst))
    if source_path:
        params["db_original_path"] = str(src)
        save_parameters(params)
    return str(dst)


def default_parameters() -> dict[str, Any]:
    today = date.today()
    # Padrão: 01/01 do ano corrente até 17/12/2026 (última data do banco) ou hoje
    return {
        "db_original_path": DEFAULT_DB_ORIGINAL,
        "periodo_inicio": f"{today.year}-01-01",
        "periodo_fim": "2026-12-17",
        "data_referencia": today.isoformat(),
        "markup_informado_pct": 110.0,
        "saldo_inicial_caixa": 0.0,
        "primeiro_mes_projecao": "2027-01",
        "variacao_mensal_recebimentos_pct": 0.0,
        "cobranca_extra_atrasados_mes": 0.0,
        "meses_projecao": 12,
        "aliquota_simples_pct": 5.5,
        "aliquota_difal_pct": 7.0,
        "encargos_funcionarios_mult": 1.3,
        "comissao_pct": 2.0,
        "comissao_encargos_pct": 30.0,
        "meta_mensal_vendas": 30000.0,
        "aumento_esperado_vendas_pct": 10.0,
        "meses_estoque_parado": 5,
        "somente_com_venda_nfv_item": False,
        "promocao_pct_mes": 3.0,
        "promocao_desconto_pct": 30.0,
        "liquidacao_estoque_pct_mes": 2.0,
        "liquidacao_desconto_pct": 30.0,
        "meses_inatividade_clientes": 3,
        "despesas": [
            {"id": "aluguel", "nome": "Aluguel", "tipo": "Fixo", "valor": 2000.0, "modo": "fixo"},
            {"id": "funcionarios", "nome": "Funcionários (salário base × 1,3)", "tipo": "Fixo", "valor": 1600.0, "modo": "salario_encargos"},
            {"id": "energia", "nome": "Energia elétrica", "tipo": "Fixo", "valor": 450.0, "modo": "fixo"},
            {"id": "agua", "nome": "Água", "tipo": "Fixo", "valor": 120.0, "modo": "fixo"},
            {"id": "internet", "nome": "Internet", "tipo": "Fixo", "valor": 120.0, "modo": "fixo"},
            {"id": "sistema", "nome": "Sistema (Clipp)", "tipo": "Fixo", "valor": 250.0, "modo": "fixo"},
            {"id": "inss", "nome": "INSS / Pró-labore", "tipo": "Fixo", "valor": 350.0, "modo": "fixo"},
            {"id": "contabilidade", "nome": "Contabilidade", "tipo": "Fixo", "valor": 450.0, "modo": "fixo"},
            {"id": "simples", "nome": "Imposto sobre vendas (Simples Nacional)", "tipo": "Variavel", "valor": 5.5, "modo": "pct_receita"},
            {"id": "difal", "nome": "Difal (sobre compras)", "tipo": "Fixo", "valor": 7.0, "modo": "pct_compras"},
            {"id": "gastos_variaveis", "nome": "Gastos variáveis (lanche e escritório)", "tipo": "Variavel", "valor": 350.0, "modo": "fixo"},
        ],
        "referencia_planilha": {
            "periodo_inicio": "2026-01-01",
            "periodo_fim": "2026-12-17",
            "meses": 11.5,
            "vendas": 315720.75,
            "custo": 164354.86,
            "margem_bruta_pct": 47.9,
            "markup_real_pct": 92.1,
            "recebimento_prazo_mes": 19150.51,
            "recebimento_vista_mes": 9655.82,
            "atrasados_30d_mes": 13030.47,
            "contas_receber_aberto": 78970.95,
            "contas_receber_atraso": 70060.35,
            "estoque_custo": 375646.01,
            "estoque_venda": 836846.06,
            "estoque_markup_pct": 122.8,
            "compras_notas": 191,
            "compras_valor": 255625.07,
            "compras_parcelas": 621,
            "compras_prazo_medio": 64.5,
            "compras_pct_3x": 73.0,
            "compras_media_mes_planilha": 21295.0,
            "compras_media_mes_notas": 22152.0,
            "resultado_caixa_mensal": -1171.54,
        },
    }


def load_parameters() -> dict[str, Any]:
    defaults = default_parameters()
    if not PARAMS_FILE.exists():
        save_parameters(defaults)
        return defaults
    try:
        with PARAMS_FILE.open("r", encoding="utf-8") as f:
            saved = json.load(f)
        merged = {**defaults, **saved}
        if "despesas" not in saved or not isinstance(saved["despesas"], list):
            merged["despesas"] = defaults["despesas"]
        if "referencia_planilha" not in saved:
            merged["referencia_planilha"] = defaults["referencia_planilha"]
        return merged
    except Exception:
        return defaults


def save_parameters(params: dict[str, Any]) -> dict[str, Any]:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with PARAMS_FILE.open("w", encoding="utf-8") as f:
        json.dump(params, f, ensure_ascii=False, indent=2)
    return params
