# 41 · Instalar o projeto em outro PC

> Escrito em 10/12/2026. O repositório no GitHub é **público**: o que o git não leva (dados, planilhas, memória do Claude) vai por um pacote à parte, por canal privado (pendrive ou OneDrive da empresa). Nunca subir o pacote para o GitHub.

## 1. O que levar

Pasta `als-oilmodel-transferencia/`, ao lado do repositório:

| Item | Conteúdo |
|---|---|
| `als-oilmodel.bundle` | histórico git completo, inclusive os commits ainda não enviados ao GitHub |
| `extras/` | arquivos fora do git: `data/`, planilhas, propostas, documentos de `docs_fabric/` com dados de clientes, `.claude/settings.local.json`, `.vscode/`, regras locais do git (`git-info-exclude`) |
| `memoria-claude/` | memória do Claude Code deste projeto |

## 2. Instalar

Precisa de Git, Python 3.14 (testado em 3.14.6), VS Code e Claude Code. Coloque o projeto **fora de pasta sincronizada pelo OneDrive**, se puder (os worktrees e o ambiente virtual geram muitos arquivos). Em PowerShell, com `$T` apontando para a pasta de transferência:

```powershell
git clone "$T\als-oilmodel.bundle" als-oilmodel
cd als-oilmodel
git remote set-url origin https://github.com/rafaelroriz-age/als-models
git config user.name "Rafael Roriz"
git config user.email "<seu e-mail>"
Copy-Item "$T\extras\*" . -Recurse -Force -Exclude git-info-exclude
Copy-Item "$T\extras\git-info-exclude" .git\info\exclude
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-lock.txt
pip install -e . --no-deps
python -m pytest -q
```

Use as versões do `requirements-lock.txt`. Instalar sem ele traz o pandas 3, que quebra o código (por isso o `pyproject.toml` limita a `pandas<3`).

## 3. Memória do Claude Code

A pasta da memória tem o nome derivado do caminho do projeto. Abra o Claude Code uma vez dentro do projeto novo, feche, e copie o conteúdo de `memoria-claude\` para `%USERPROFILE%\.claude\projects\<pasta do projeto novo>\memory\`.

## 4. O que não vai no pacote

- `.claude/worktrees/`: cópias de trabalho antigas; todos os branches já estão na `main`.
- `dist/`, `build/`, `__pycache__/`: gerados (`python scripts/fabric_colar.py`).
- `8b09f0ab-…/`, `.vfscache/`, `.vfsmeta/`, `.stubs/`: recriados pela extensão Fabric Data Engineering do VS Code ao entrar na conta e abrir o workspace.
- Logins (Fabric, GitHub, conectores do Claude): fazer de novo no outro PC.

`AUTOMATIZACAO.md` cita caminhos desta máquina (`C:\Users\dynatest\…`); trocar pelos do PC novo antes de usar.
