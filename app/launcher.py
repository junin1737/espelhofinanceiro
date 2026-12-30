"""Painel Desktop Local do Espelho Financeiro.

Permite ao cliente:
1. Selecionar o caminho do banco de dados CLIPP.FDB ("Procurar...").
2. Copiar o banco para a cópia local somente leitura (nunca altera o original).
3. Iniciar automaticamente o servidor local (127.0.0.1).
4. Clicar no link para abrir a página web no navegador.
"""
from __future__ import annotations

import os
import socket
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox
import webbrowser

# Em executáveis PyInstaller --windowed, sys.stdout e sys.stderr são None.
# Uvicorn/logging podem chamar .isatty() neles; redireciona para os.devnull.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

import uvicorn

from app.config import (
    APP_VERSION,
    BUNDLE_DIR,
    DEFAULT_DB_ORIGINAL,
    get_db_copy_path,
    load_parameters,
    refresh_db_copy,
    save_parameters,
)
from app.main import app as fastapi_app
from app.updater import check_for_updates, download_and_install_update


def _find_free_port(preferred: int = 8000) -> int:
    for port in (preferred, 8001, 8080, 8088, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    return 8000


class LauncherApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Espelho Financeiro — Servidor Local")
        self.root.geometry("620x380")
        self.root.resizable(False, False)
        self.root.configure(bg="#f4f6f9")
        icon_ico = BUNDLE_DIR / "app" / "static" / "icon.ico"
        if icon_ico.exists():
            try:
                self.root.iconbitmap(str(icon_ico))
            except Exception:
                pass

        self.params = load_parameters()
        self.port = _find_free_port(8000)
        self.url = f"http://127.0.0.1:{self.port}"
        self.server: uvicorn.Server | None = None
        self.server_thread: threading.Thread | None = None

        self.db_path_var = tk.StringVar(value=self.params.get("db_original_path", DEFAULT_DB_ORIGINAL))
        self.status_var = tk.StringVar(value="Aguardando seleção do banco de dados...")

        self._build_ui()
        self._auto_bootstrap()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        # Cabeçalho
        header = tk.Frame(self.root, bg="#0f172a", padx=20, pady=14)
        header.pack(fill="x")
        tk.Label(
            header,
            text=f"Espelho Financeiro  v{APP_VERSION}",
            font=("Segoe UI", 16, "bold"),
            fg="#ffffff",
            bg="#0f172a",
        ).pack(anchor="w")
        tk.Label(
            header,
            text="Análise Financeira Local · Somente Leitura · 100% Offline (LGPD)",
            font=("Segoe UI", 9),
            fg="#86efac",
            bg="#0f172a",
        ).pack(anchor="w", pady=(2, 0))

        body = tk.Frame(self.root, bg="#f4f6f9", padx=20, pady=16)
        body.pack(fill="both", expand=True)

        # Seleção do banco de dados
        tk.Label(
            body,
            text="1. Caminho do banco de dados do Clipp (CLIPP.FDB):",
            font=("Segoe UI", 10, "bold"),
            fg="#0f172a",
            bg="#f4f6f9",
        ).pack(anchor="w")

        row_db = tk.Frame(body, bg="#f4f6f9")
        row_db.pack(fill="x", pady=(6, 4))

        self.entry_db = tk.Entry(
            row_db,
            textvariable=self.db_path_var,
            font=("Segoe UI", 10),
            bg="#ffffff",
            fg="#0f172a",
            relief="solid",
            bd=1,
        )
        self.entry_db.pack(side="left", fill="x", expand=True, ipady=5)

        tk.Button(
            row_db,
            text="Procurar...",
            font=("Segoe UI", 9, "bold"),
            bg="#1d4ed8",
            fg="#ffffff",
            activebackground="#1e40af",
            activeforeground="#ffffff",
            relief="flat",
            padx=14,
            pady=5,
            cursor="hand2",
            command=self._browse_db,
        ).pack(side="left", padx=(8, 0))

        row_actions = tk.Frame(body, bg="#f4f6f9")
        row_actions.pack(fill="x", pady=(4, 14))

        tk.Button(
            row_actions,
            text="Atualizar cópia somente leitura",
            font=("Segoe UI", 9),
            bg="#ffffff",
            fg="#0f172a",
            relief="solid",
            bd=1,
            padx=10,
            pady=4,
            cursor="hand2",
            command=self._sync_db_copy,
        ).pack(side="left")

        tk.Label(
            row_actions,
            text="  (o arquivo original nunca é modificado)",
            font=("Segoe UI", 8),
            fg="#64748b",
            bg="#f4f6f9",
        ).pack(side="left")

        # Cartão de acesso à página
        card = tk.Frame(body, bg="#ffffff", relief="solid", bd=1, padx=16, pady=14)
        card.pack(fill="x", pady=(2, 10))

        tk.Label(
            card,
            text="2. Acesse o painel financeiro pelo link abaixo:",
            font=("Segoe UI", 10, "bold"),
            fg="#0f172a",
            bg="#ffffff",
        ).pack(anchor="w")

        self.link_label = tk.Label(
            card,
            text=self.url,
            font=("Segoe UI", 13, "underline bold"),
            fg="#1d4ed8",
            bg="#ffffff",
            cursor="hand2",
        )
        self.link_label.pack(anchor="w", pady=(6, 10))
        self.link_label.bind("<Button-1>", lambda _e: self._open_browser())

        btn_row = tk.Frame(card, bg="#ffffff")
        btn_row.pack(anchor="w", fill="x")

        self.btn_open = tk.Button(
            btn_row,
            text="Abrir Espelho Financeiro no Navegador",
            font=("Segoe UI", 10, "bold"),
            bg="#15803d",
            fg="#ffffff",
            activebackground="#166534",
            activeforeground="#ffffff",
            relief="flat",
            padx=16,
            pady=8,
            cursor="hand2",
            command=self._open_browser,
        )
        self.btn_open.pack(side="left")

        self.btn_update = tk.Button(
            btn_row,
            text="Verificar versão",
            font=("Segoe UI", 9, "bold"),
            bg="#eff6ff",
            fg="#1d4ed8",
            activebackground="#dbeafe",
            activeforeground="#1e40af",
            relief="solid",
            bd=1,
            padx=12,
            pady=8,
            cursor="hand2",
            command=self._check_updates,
        )
        self.btn_update.pack(side="left", padx=(10, 0))

        # Barra de status
        status_bar = tk.Label(
            self.root,
            textvariable=self.status_var,
            font=("Segoe UI", 9),
            fg="#334155",
            bg="#e2e8f0",
            anchor="w",
            padx=14,
            pady=6,
        )
        status_bar.pack(fill="x", side="bottom")

    def _browse_db(self) -> None:
        current = self.db_path_var.get().strip()
        initial_dir = str(Path(current).parent) if current and Path(current).parent.exists() else "C:\\"
        selected = filedialog.askopenfilename(
            title="Selecione o banco de dados CLIPP.FDB",
            initialdir=initial_dir,
            filetypes=[("Banco Firebird (*.FDB)", "*.fdb;*.FDB"), ("Todos os arquivos", "*.*")],
        )
        if selected:
            self.db_path_var.set(selected)
            self._sync_db_copy()

    def _sync_db_copy(self) -> bool:
        src = self.db_path_var.get().strip()
        if not src:
            messagebox.showwarning("Banco não selecionado", "Selecione o arquivo CLIPP.FDB.")
            return False
        self.status_var.set("Copiando banco para cópia local somente leitura...")
        self.root.update_idletasks()
        try:
            dst = refresh_db_copy(src)
            self.status_var.set(f"Servidor ativo em {self.url} · Cópia pronta ({Path(dst).name})")
            if not self.server_thread:
                self._start_server()
            return True
        except Exception as exc:
            self.status_var.set("Erro ao copiar banco de dados.")
            messagebox.showerror("Erro ao acessar o banco", str(exc))
            return False

    def _auto_bootstrap(self) -> None:
        copy_path = Path(get_db_copy_path())
        src_path = Path(self.db_path_var.get().strip())
        if copy_path.exists():
            self._start_server()
        elif src_path.exists():
            self._sync_db_copy()
        else:
            self.status_var.set("Selecione o arquivo CLIPP.FDB clicando em 'Procurar...' para iniciar.")

    def _start_server(self) -> None:
        if self.server_thread and self.server_thread.is_alive():
            return
        config = uvicorn.Config(
            fastapi_app,
            host="127.0.0.1",
            port=self.port,
            log_config=None,
            access_log=False,
        )
        self.server = uvicorn.Server(config)
        self.server_thread = threading.Thread(target=self.server.run, daemon=True)
        self.server_thread.start()
        self.status_var.set(f"Servidor ativo em {self.url} · Somente leitura")

    def _open_browser(self) -> None:
        if not Path(get_db_copy_path()).exists():
            if not self._sync_db_copy():
                return
        if not self.server_thread:
            self._start_server()
        webbrowser.open(self.url)

    def _check_updates(self) -> None:
        self.btn_update.configure(state="disabled", text="Verificando...")
        self.status_var.set("Verificando nova versão no GitHub...")

        def worker() -> None:
            res = check_for_updates()
            self.root.after(0, lambda: self._on_update_result(res))

        threading.Thread(target=worker, daemon=True).start()

    def _on_update_result(self, res: dict) -> None:
        self.btn_update.configure(state="normal", text="Verificar versão")
        self.status_var.set(res.get("mensagem", ""))
        if res.get("atualizacao_disponivel"):
            installer_url = res.get("installer_url")
            if installer_url:
                atualizar = messagebox.askyesno(
                    "Atualização disponível",
                    f"{res['mensagem']}\n\nDeseja baixar e atualizar automaticamente agora?\nO aplicativo será fechado e reaberto na nova versão.",
                )
                if atualizar:
                    self._start_auto_update(installer_url)
            else:
                messagebox.showinfo(
                    "Atualização disponível",
                    f"{res['mensagem']}\n\nPublique o arquivo EspelhoFinanceiro_Setup.exe na Release do GitHub para habilitar o download automático.",
                )
        elif res.get("ok"):
            messagebox.showinfo("Verificar versão", res["mensagem"])
        else:
            messagebox.showwarning("Verificar versão", res.get("mensagem", "Erro ao verificar versão."))

    def _start_auto_update(self, installer_url: str) -> None:
        self.btn_update.configure(state="disabled", text="Atualizando...")
        self.status_var.set("Baixando atualização: 0%...")

        def on_progress(pct: int) -> None:
            self.root.after(0, lambda p=pct: self.status_var.set(f"Baixando atualização: {p}%..."))

        def worker() -> None:
            try:
                download_and_install_update(installer_url, progress_cb=on_progress)
                self.root.after(0, self._finish_for_update)
            except Exception as exc:
                self.root.after(0, lambda e=str(exc): self._on_update_error(e))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_for_update(self) -> None:
        self.status_var.set("Instalando atualização... o aplicativo será reiniciado.")
        if self.server:
            self.server.should_exit = True
        self.root.after(400, lambda: os._exit(0))

    def _on_update_error(self, err: str) -> None:
        self.btn_update.configure(state="normal", text="Verificar versão")
        self.status_var.set("Falha ao baixar atualização.")
        messagebox.showerror("Erro na atualização", f"Não foi possível baixar/instalar a atualização:\n{err}")

    def _on_close(self) -> None:
        if self.server:
            self.server.should_exit = True
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    LauncherApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
