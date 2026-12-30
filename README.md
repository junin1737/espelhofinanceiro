# Espelho Financeiro (Local · Somente Leitura)

Aplicação web local (`127.0.0.1:8000`) que lê uma **cópia** do banco Firebird 2.5 do sistema Clipp Store (`CLIPP.FDB`) em modo **estritamente somente leitura** (`isc_tpb_read`) e reproduz a análise financeira da loja, sem nenhuma CDN externa e sem enviar dados para a internet.

## Como instalar e usar no computador do cliente

### Opção 1 — Instalador Windows (recomendada)
1. Execute `installer\Output\EspelhoFinanceiro_Setup.exe`.
2. Durante a instalação, clique em **Procurar...** para indicar onde está o arquivo `CLIPP.FDB` da loja.
3. Ao abrir o **Espelho Financeiro** (atalho na Área de Trabalho ou Menu Iniciar):
   - É possível alterar o caminho do `CLIPP.FDB` a qualquer momento clicando em **Procurar...** ou atualizar os dados clicando em **Atualizar cópia somente leitura**.
   - Clique no link `http://127.0.0.1:8000` (ou no botão **Abrir Espelho Financeiro no Navegador**) para abrir a página web.

### Opção 2 — Execução via scripts `.bat` (modo desenvolvedor)
1. **Primeira vez**: dê duplo clique em `instalar.bat` (cria o `venv`, instala FastAPI/Uvicorn/fdb e copia `C:\Work\MT\Cliente\Clipp\Base\CLIPP.FDB` para `data\CLIPP_copy.FDB`).
2. **Uso diário**: dê duplo clique em `iniciar.bat` — abre automaticamente `http://127.0.0.1:8000`.
3. **Atualizar os dados**: feche o servidor (`Ctrl+C`) e execute `atualizar_copia_banco.bat` para copiar a versão mais recente do `CLIPP.FDB` sem nunca tocar no arquivo original.

Ou via terminal:
```powershell
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --log-level warning
```

## Segurança e LGPD
- Escuta exclusivamente em `127.0.0.1` (localhost).
- Zero CDNs externas: HTML, CSS, JS e gráficos SVG (`app/static/charts.js`) são 100% locais.
- Trabalha sempre sobre a cópia `data\CLIPP_copy.FDB` com transação `READ ONLY` (`isc_tpb_read`) e `rollback()` automático. Nunca executa `INSERT`, `UPDATE`, `DELETE` ou `DDL`.
- Parâmetros editáveis ("células azuis") são salvos apenas em `config\parametros.json`.
- Nomes, endereços e celulares de clientes (`V_CLIENTES`) nunca são gravados em logs.

## Testes automatizados
```powershell
.\venv\Scripts\python.exe -m pytest tests/ -v
```

## Índices sugeridos (apenas documentação — NÃO executar no banco)
Caso deseje otimizar consultas em bases maiores (apenas referência para o DBA do Clipp):
- `TB_NFVENDA_2 (STATUS, DT_EMISSAO)`
- `TB_NFV_ITEM_2 (ID_IDENTIFICADOR, ID_NFVENDA)`
- `TB_NFCOMPRA (STATUS, DT_ENTRADA)`
- `TB_CONTA_RECEBER (ID_NF, VLR_RESTANTE, DT_VENCTO)` e `(ID_NF, DT_RECEB)`
