"""Verificação opcional de nova versão via GitHub Releases.

Privacidade / LGPD:
- Executada APENAS quando o usuário clica em "Verificar versão".
- Faz somente uma requisição GET pública para a API do GitHub (sem enviar
  nenhum dado da loja, financeiro ou de clientes).
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

from app.config import APP_VERSION, GITHUB_REPO


def _parse_version(v: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", v or "")
    return tuple(int(x) for x in nums) if nums else (0,)


def check_for_updates(timeout: int = 8) -> dict[str, Any]:
    repo_url = f"https://github.com/{GITHUB_REPO}"
    releases_url = f"{repo_url}/releases"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"EspelhoFinanceiro/{APP_VERSION}",
    }

    # 1) Tenta /releases/latest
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
        has_update = _parse_version(tag) > _parse_version(APP_VERSION)
        return {
            "ok": True,
            "versao_atual": APP_VERSION,
            "versao_remota": tag.lstrip("vV") or APP_VERSION,
            "atualizacao_disponivel": has_update,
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
                "url_download": releases_url,
                "mensagem": f"Não foi possível consultar o GitHub (HTTP {e.code}).",
            }
    except Exception:
        return {
            "ok": False,
            "versao_atual": APP_VERSION,
            "atualizacao_disponivel": False,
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
                "url_download": releases_url,
                "notas": "",
                "mensagem": (
                    f"Nova versão disponível: v{tag.lstrip('vV')} (atual: v{APP_VERSION})."
                    if has_update
                    else f"Você já está na versão mais recente (v{APP_VERSION})."
                ),
            }
        return {
            "ok": True,
            "versao_atual": APP_VERSION,
            "versao_remota": APP_VERSION,
            "atualizacao_disponivel": False,
            "url_download": releases_url,
            "notas": "",
            "mensagem": f"Você já está na versão mais recente (v{APP_VERSION}).",
        }
    except Exception:
        return {
            "ok": False,
            "versao_atual": APP_VERSION,
            "atualizacao_disponivel": False,
            "url_download": releases_url,
            "mensagem": "Não foi possível verificar atualizações no momento.",
        }
