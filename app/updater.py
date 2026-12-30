"""Verificação e atualização automática via GitHub Releases.

Privacidade / LGPD:
- Executada APENAS quando o usuário clica em "Verificar versão".
- Faz somente requisições GET públicas para a API/Releases do GitHub
  (sem enviar nenhum dado da loja, financeiro ou de clientes).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from app.config import APP_VERSION, GITHUB_REPO


def _parse_version(v: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", v or "")
    return tuple(int(x) for x in nums) if nums else (0,)


def _find_installer_asset(assets: list[dict[str, Any]]) -> tuple[str | None, str | None]:
    for asset in assets or []:
        name = (asset.get("name") or "").strip()
        url = (asset.get("browser_download_url") or "").strip()
        if name.lower().endswith(".exe") and url:
            return url, name
    return None, None


def check_for_updates(timeout: int = 8) -> dict[str, Any]:
    repo_url = f"https://github.com/{GITHUB_REPO}"
    releases_url = f"{repo_url}/releases"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"EspelhoFinanceiro/{APP_VERSION}",
    }

    # 1) Consulta /releases/latest (fonte principal com instalador .exe anexado)
    try:
        req = urllib.request.Request(
            f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
            headers=headers,
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        tag = (data.get("tag_name") or "").strip()
        html_url = data.get("html_url") or releases_url
        notes = (data.get("body") or "").strip()
        installer_url, installer_name = _find_installer_asset(data.get("assets", []))
        has_update = _parse_version(tag) > _parse_version(APP_VERSION)
        return {
            "ok": True,
            "versao_atual": APP_VERSION,
            "versao_remota": tag.lstrip("vV") or APP_VERSION,
            "atualizacao_disponivel": has_update,
            "installer_url": installer_url,
            "installer_name": installer_name,
            "url_download": html_url,
            "notas": notes[:400],
            "mensagem": (
                f"Nova versão disponível: v{tag.lstrip('vV')} (atual: v{APP_VERSION})."
                if has_update
                else f"Você já está na versão mais recente (v{APP_VERSION})."
            ),
        }
    except urllib.error.HTTPError as e:
        if e.code != 404:
            return {
                "ok": False,
                "versao_atual": APP_VERSION,
                "atualizacao_disponivel": False,
                "installer_url": None,
                "url_download": releases_url,
                "mensagem": f"Não foi possível consultar atualizações (HTTP {e.code}).",
            }
    except Exception:
        return {
            "ok": False,
            "versao_atual": APP_VERSION,
            "atualizacao_disponivel": False,
            "installer_url": None,
            "url_download": releases_url,
            "mensagem": "Sem conexão com a internet para verificar atualizações.",
        }

    # 2) Fallback: /tags caso ainda não haja Release publicada
    try:
        req = urllib.request.Request(
            f"https://api.github.com/repos/{GITHUB_REPO}/tags",
            headers=headers,
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            tags = json.loads(resp.read().decode("utf-8"))
        if tags:
            tag = (tags[0].get("name") or "").strip()
            has_update = _parse_version(tag) > _parse_version(APP_VERSION)
            return {
                "ok": True,
                "versao_atual": APP_VERSION,
                "versao_remota": tag.lstrip("vV") or APP_VERSION,
                "atualizacao_disponivel": has_update,
                "installer_url": None,
                "installer_name": None,
                "url_download": releases_url,
                "notas": "",
                "mensagem": (
                    f"Nova versão v{tag.lstrip('vV')} encontrada (sem instalador .exe anexado na Release)."
                    if has_update
                    else f"Você já está na versão mais recente (v{APP_VERSION})."
                ),
            }
        return {
            "ok": True,
            "versao_atual": APP_VERSION,
            "versao_remota": APP_VERSION,
            "atualizacao_disponivel": False,
            "installer_url": None,
            "url_download": releases_url,
            "notas": "",
            "mensagem": f"Você já está na versão mais recente (v{APP_VERSION}).",
        }
    except Exception:
        return {
            "ok": False,
            "versao_atual": APP_VERSION,
            "atualizacao_disponivel": False,
            "installer_url": None,
            "url_download": releases_url,
            "mensagem": "Não foi possível verificar atualizações no momento.",
        }


def download_and_install_update(
    installer_url: str,
    progress_cb: Callable[[int], None] | None = None,
    timeout: int = 120,
) -> Path:
    """Baixa o instalador .exe para %TEMP% e inicia atualização silenciosa do Inno Setup."""
    if not installer_url or not installer_url.startswith("https://"):
        raise ValueError("URL de instalador inválida.")

    headers = {"User-Agent": f"EspelhoFinanceiro/{APP_VERSION}"}
    req = urllib.request.Request(installer_url, headers=headers)
    dest = Path(tempfile.gettempdir()) / "EspelhoFinanceiro_Setup_update.exe"

    with urllib.request.urlopen(req, timeout=timeout) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        downloaded = 0
        with dest.open("wb") as f:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                f.write(chunk)
                downloaded += len(chunk)
                if progress_cb and total > 0:
                    progress_cb(min(100, int(downloaded * 100 / total)))

    # Inicia o instalador Inno Setup em modo silencioso com fechamento e reinício automático
    subprocess.Popen(
        [
            str(dest),
            "/SILENT",
            "/CLOSEAPPLICATIONS",
            "/RESTARTAPPLICATIONS",
            "/NORESTART",
        ],
        close_fds=True,
    )
    return dest
