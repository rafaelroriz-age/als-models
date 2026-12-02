"""Dispara o BACKLOG.md em sessões background do Claude Code, integra as concluídas na main e gera o PROGRESSO.md.

Uso:
    python scripts/run_backlog.py run    [--ambiente offline|fabric|humano] [--model X] [--dry]
    python scripts/run_backlog.py colher [--dry]     # commita, faz merge na main e marca done o que terminou
    python scripts/run_backlog.py fechar [--dry]     # Fechamento de lote (docs) das tarefas done ainda não fechadas
    python scripts/run_backlog.py auto   [--ambiente X] [--intervalo 120] [--max 8] [--fechar-cada 8] [--sem-fechar]
                                          # colher + fechar + próximo lote, em loop, até acabar
    python scripts/run_backlog.py restart [T01 T02 ...] [--dry] [--auto]   # recomeça tarefas doing/blocked
    python scripts/run_backlog.py status             # imprime e regenera PROGRESSO.md
O modelo, o esforço e o teto de gasto vêm do campo `Dificuldade` de cada tarefa (tabela ROTA).
Acompanhar: `claude agents`, `claude logs <id>`, `claude attach <id>`, `claude stop <id>`.
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from backlog import gravar_status, ler, lote, prontas, prompt_fechamento  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
PROGRESSO = RAIZ / "PROGRESSO.md"
LOGS = RAIZ / ".claude" / "logs"
WORKTREES = RAIZ / ".claude" / "worktrees"
ICONE = {"todo": "⬜", "doing": "🔄", "done": "✅", "blocked": "⛔"}
ROTA = {
    "baixa": {"model": "haiku", "effort": "low", "budget": "1"},
    "media": {"model": "sonnet", "effort": "medium", "budget": "3"},
    "alta": {"model": "opus", "effort": "high", "budget": "8"},
}
SO_CONTROLE = {"BACKLOG.md", "PROGRESSO.md"}
MAX_PARALELO = 8  # sessões simultâneas (teto; a máquina tem 16 GB)
FECHAR_CADA = 8  # no `auto`, fecha o lote quando houver tantas tarefas done ainda sem fechamento
FECHADOS = LOGS / "fechados.json"

PREAMBULO = (
    "Você roda em background num worktree isolado, sem ninguém para aprovar prompts. "
    "Faça só a tarefa abaixo, rode `python -m pytest`, registre o resultado no doc indicado e, ao terminar, "
    "faça `git add` e `git commit` na branch do worktree (sem push). Não edite BACKLOG.md nem PROGRESSO.md: "
    "o status é atualizado pelo integrador. Seja econômico: leia só os arquivos citados e os que precisar. "
    "Nunca altere dados que já existem no Fabric: leitura e gravação em Files/als_oilmodel/ apenas "
    "(barreira em scripts/fabric_guard.py). "
    f"Os dados reais ficam só no checkout principal: defina ALS_PASTA_DADOS={RAIZ / 'data'} para ler data/ no worktree. "
    "O Python com lightgbm e statsforecast é o da base do Anaconda (~/anaconda3/python.exe). "
    "O dist/colar/ não é versionado: o pacote é regerado na integração. "
    "Rode o backtest local sozinho (máquina de 16 GB) e, se ele cair por memória, reduza o lote em vez de repetir.\n\n"
)


@lru_cache(maxsize=1)
def _identidade():
    ok = all(subprocess.run(["git", "config", "--get", k], capture_output=True, text=True, cwd=RAIZ).stdout.strip()
             for k in ("user.name", "user.email"))
    return [] if ok else ["-c", "user.name=backlog-auto", "-c", "user.email=backlog-auto@localhost"]


def git(*a, cwd=RAIZ):
    # Commits automáticos não dependem de chave de assinatura, agente GPG/SSH nem credenciais (nunca há push).
    sem_chave = ["-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *_identidade()]
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    return subprocess.run(["git", *sem_chave, *a], capture_output=True, text=True, encoding="utf-8", cwd=cwd, env=env)


def salvar_pendentes():
    """Commita as mudanças em arquivos já rastreados da main (não toca em arquivos novos)."""
    if not git("status", "--porcelain", "--untracked-files=no").stdout.strip():
        return False
    git("add", "-u")
    git("commit", "-m", "backlog: salva mudanças pendentes antes de integrar")
    return True


def achar_claude():
    exe = shutil.which("claude")
    if exe:
        return exe
    candidatos = sorted(glob.glob(str(Path.home() / ".vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude*")))
    return candidatos[-1] if candidatos else None


def sessoes_ativas(exe):
    try:
        r = subprocess.run([exe, "agents", "--json"], capture_output=True, text=True, timeout=30, encoding="utf-8")
        return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else []
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []


def rota(t):
    return ROTA.get(t.get("dificuldade", "media"), ROTA["media"])


def commitar_controle(msg):
    if git("diff", "--quiet", "--", "BACKLOG.md").returncode:
        git("commit", "-m", msg, "--", "BACKLOG.md")


def cmd_run(args):
    exe = achar_claude()
    if not exe and not args.dry:
        sys.exit("CLI `claude` não encontrado no PATH nem na extensão do VS Code.")
    linhas, tarefas = ler()
    em_andamento = [t for t in tarefas.values() if t["status"] == "doing"]
    teto = getattr(args, "max", None) or MAX_PARALELO
    vagas = teto - len(em_andamento)
    if vagas <= 0:
        print(f"Sem vaga: {len(em_andamento)} em andamento (teto de {teto} em paralelo).")
        return 0
    candidatas = prontas(tarefas, args.ambiente)
    if getattr(args, "so", None):
        candidatas = [t for t in candidatas if t["id"] in set(args.so)]
    paralelo = lote(candidatas, limite=vagas, ocupadas=em_andamento)
    if not paralelo:
        print("Nenhuma tarefa liberada.")
        return 0
    print(f"{'(simulação) ' if args.dry else ''}Lote de {len(paralelo)} tarefas:")
    disparadas = []
    for t in paralelo:
        nome = f"backlog-{t['id']}"
        r_ = rota(t)
        modelo = args.model or r_["model"]
        # 02/12: `claude -w` cria o worktree a partir de origin/HEAD (3ac19f7f, defasado) e a T136 rodou sobre código
        # antigo ("sem mudanças"). O worktree sai da main local, criado aqui, e a sessão roda dentro dele.
        wt = WORKTREES / nome
        cmd = [exe or "claude", "--bg", "-n", nome, "--model", modelo, "--effort", r_["effort"],
               "--max-budget-usd", r_["budget"], "--permission-mode", "bypassPermissions", "--",PREAMBULO + t["prompt"].strip()]
        rotulo = f"{t['id']}  [{t.get('dificuldade', 'media')} → {modelo}/{r_['effort']}/US${r_['budget']}]"
        if args.dry:
            print(f"  {rotulo} {t['titulo']}")
            continue
        if not wt.exists():
            w = git("worktree", "add", "-b", f"worktree-{nome}", str(wt), "main")
            if w.returncode:
                print(f"  {rotulo} FALHOU ao criar o worktree: {(w.stdout + w.stderr).strip()[:300]}")
                continue
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", cwd=wt)
        saida = (r.stdout + r.stderr).strip()
        if r.returncode == 0:
            gravar_status(linhas, tarefas, t["id"], "doing")
            disparadas.append({"tarefa": t["id"], "modelo": modelo, "effort": r_["effort"], "retorno": saida})
            print(f"  {rotulo} disparada")
        else:
            print(f"  {rotulo} FALHOU (código {r.returncode}): {saida[:300]}")
    if disparadas:
        commitar_controle("backlog: disparo de " + ", ".join(d["tarefa"] for d in disparadas))
        LOGS.mkdir(parents=True, exist_ok=True)
        meta = LOGS / f"lote_{datetime.now():%Y%m%d_%H%M%S}.json"
        meta.write_text(json.dumps(disparadas, indent=2, ensure_ascii=False), encoding="utf-8")
        print("\nQuando terminarem: `python scripts/run_backlog.py colher` (ou deixe `auto` rodando).")
    return len(disparadas)


def integrar(tid, dry):
    """Garante o commit no worktree e faz merge na main. Retorna (ok, mensagem)."""
    wt, branch = WORKTREES / f"backlog-{tid}", f"worktree-backlog-{tid}"
    if not wt.exists():
        return False, "worktree não encontrado"
    if git("status", "--porcelain", cwd=wt).stdout.strip():
        if dry:
            return True, "(simulação) commit automático das mudanças pendentes + merge"
        git("add", "-A", cwd=wt)
        git("commit", "-m", f"{tid}: commit automático do integrador", cwd=wt)
    if not git("log", "--oneline", f"main..{branch}").stdout.strip():
        return False, "terminou sem nenhuma mudança (verifique `claude logs`)"
    if dry:
        return True, "(simulação) merge na main"
    r = git("merge", "--no-ff", "-m", f"Integra {tid} (backlog)", branch)
    if r.returncode:
        conflitos = set(git("diff", "--name-only", "--diff-filter=U").stdout.split())
        if conflitos and conflitos <= SO_CONTROLE:
            git("checkout", "--ours", "--", *conflitos)
            git("add", "--", *conflitos)
            git("commit", "--no-edit")
        else:
            git("merge", "--abort")
            return False, f"conflito de merge em {', '.join(sorted(conflitos)) or (r.stdout + r.stderr).strip()[:200]}; resolva à mão"
    return True, "integrada na main"


def cmd_colher(args):
    exe = achar_claude()
    sessoes = {s.get("name"): s for s in (sessoes_ativas(exe) if exe else [])}
    linhas, tarefas = ler()
    doing = [t for t in tarefas.values() if t["status"] == "doing"]
    if not doing:
        print("Nada em andamento.")
        return 0, 0, 0
    if not args.dry:
        if salvar_pendentes():
            print("  main: mudanças pendentes commitadas automaticamente.")
        if git("status", "--porcelain", "--untracked-files=no").stdout.strip():
            sys.exit("A main continua com mudanças que não puderam ser commitadas (merge em andamento ou hook recusou); verifique `git status`.")
    feitas = ativas = travadas = 0
    for t in doing:
        s = sessoes.get(f"backlog-{t['id']}")
        estado = s.get("status") if s else "encerrada"
        if estado == "busy":
            print(f"  {t['id']}  trabalhando")
            ativas += 1
            continue
        if estado == "waiting":
            print(f"  {t['id']}  esperando {s.get('waitingFor', '?')}: `claude attach {s.get('id')}`")
            ativas += 1
            continue
        ok, msg = integrar(t["id"], args.dry)
        print(f"  {t['id']}  {msg}")
        if not ok:
            travadas += 1
            if msg.startswith("terminou sem") and not args.dry:
                # Sem commit não há o que integrar: bloqueia para o `auto` não esperar para sempre (use `restart`).
                gravar_status(linhas, tarefas, t["id"], "blocked")
                commitar_controle(f"backlog: {t['id']} blocked (sem mudanças)")
        if ok and not args.dry:
            gravar_status(linhas, tarefas, t["id"], "done")
            commitar_controle(f"backlog: {t['id']} done")
            if s and exe:
                subprocess.run([exe, "stop", s["id"]], capture_output=True)
                subprocess.run([exe, "rm", s["id"]], capture_output=True)
            git("worktree", "prune")
            git("branch", "-d", f"worktree-backlog-{t['id']}")
            feitas += 1
    if feitas and not getattr(args, "silencioso", False):
        print("\nLote concluído? Rode `python scripts/run_backlog.py fechar` (Fechamento de lote) antes do próximo.")
    return feitas, ativas, travadas


def _fechados():
    try:
        return set(json.loads(FECHADOS.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return set()


def pendentes_de_fechamento():
    _, tarefas = ler()
    if not FECHADOS.exists():
        # Primeira vez: o que já está done foi fechado à mão nos lotes anteriores; só o que vier depois conta.
        LOGS.mkdir(parents=True, exist_ok=True)
        FECHADOS.write_text(json.dumps(sorted(i for i, t in tarefas.items() if t["status"] == "done")), encoding="utf-8")
    fechados = _fechados()
    return [i for i, t in tarefas.items() if t["status"] == "done" and i not in fechados]


def cmd_fechar(args):
    """Roda o 'Fechamento de lote' (papel @organizador) numa sessão headless e commita só a documentação."""
    ids = pendentes_de_fechamento()
    if not ids:
        print("Nenhuma tarefa done sem fechamento.")
        return False
    print(f"{'(simulação) ' if args.dry else ''}Fechamento de lote: {', '.join(ids)}")
    exe = achar_claude()
    if args.dry:
        return True
    if not exe:
        sys.exit("CLI `claude` não encontrado no PATH nem na extensão do VS Code.")
    salvar_pendentes()
    prompt = (prompt_fechamento() + f"\n\nTarefas concluídas neste lote (ainda sem fechamento): {', '.join(ids)}. "
              "Faça só a consolidação documental e não altere BACKLOG.md nem PROGRESSO.md.")
    r = subprocess.run([exe, "-p", "--model", "sonnet", "--effort", "medium", "--max-budget-usd", "3",
                        "--permission-mode", "bypassPermissions", "--", prompt],
                       capture_output=True, text=True, encoding="utf-8", cwd=RAIZ, timeout=3600)
    if r.returncode:
        print(f"  Fechamento FALHOU (código {r.returncode}): {(r.stdout + r.stderr).strip()[:300]}")
        return False
    git("add", "-u")
    git("add", "docs_fabric")
    if git("diff", "--cached", "--quiet").returncode:
        git("commit", "-m", f"docs: fechamento de lote ({', '.join(ids)})")
    LOGS.mkdir(parents=True, exist_ok=True)
    FECHADOS.write_text(json.dumps(sorted(_fechados() | set(ids))), encoding="utf-8")
    print("  Fechamento concluído e commitado.")
    return True


def cmd_restart(args):
    """Descarta sessão, worktree e branch de tarefas travadas e as devolve para `todo`."""
    linhas, tarefas = ler()
    exe = achar_claude()
    sessoes = {s.get("name"): s for s in (sessoes_ativas(exe) if exe else [])}
    if args.ids:
        alvo = args.ids
    else:
        alvo = [i for i, t in tarefas.items() if t["status"] in ("doing", "blocked")
                and (args.forcar or sessoes.get(f"backlog-{i}", {}).get("status") != "busy")]
        poupadas = [i for i, t in tarefas.items() if t["status"] == "doing" and i not in alvo]
        if poupadas:
            print(f"  Poupadas por estarem trabalhando (use --forcar ou cite o id): {', '.join(poupadas)}")
    desconhecidas = [i for i in alvo if i not in tarefas]
    if desconhecidas:
        sys.exit(f"Tarefas inexistentes: {', '.join(desconhecidas)}")
    feitas = [i for i in alvo if tarefas[i]["status"] == "done"]
    if feitas:
        sys.exit(f"{', '.join(feitas)} já está done (integrada na main); não há o que reiniciar.")
    if not alvo:
        print("Nenhuma tarefa doing/blocked para reiniciar.")
    else:
        for tid in alvo:
            nome, branch = f"backlog-{tid}", f"worktree-backlog-{tid}"
            perdidos = len(git("log", "--oneline", f"main..{branch}").stdout.split("\n")) - 1 if (WORKTREES / nome).exists() else 0
            print(f"  {tid}  {'(simulação) ' if args.dry else ''}reinicia"
                  + (f" (descarta {perdidos} commit(s) não integrados)" if perdidos > 0 else ""))
            if args.dry:
                continue
            s = sessoes.get(nome)
            if s and exe:
                subprocess.run([exe, "stop", s["id"]], capture_output=True)
                subprocess.run([exe, "rm", s["id"]], capture_output=True)
            if (WORKTREES / nome).exists():
                git("worktree", "remove", "-f", "-f", str(WORKTREES / nome))
            git("worktree", "prune")
            git("branch", "-D", branch)
            gravar_status(linhas, tarefas, tid, "todo")
        if not args.dry:
            commitar_controle("backlog: reinicia " + ", ".join(alvo))
    if args.auto and not args.dry:
        cmd_auto(argparse.Namespace(ambiente=args.ambiente, intervalo=args.intervalo, max=MAX_PARALELO,
                                    fechar_cada=FECHAR_CADA, sem_fechar=False))


def cmd_auto(args):
    """Ciclo completo sem intervenção: colhe → fecha o lote (docs) → dispara o próximo, até acabar o backlog.

    Os lotes são "rolantes": cada vaga liberada (até --max) é preenchida na hora, sem esperar o lote inteiro.
    O fechamento roda quando há --fechar-cada tarefas done sem fechamento ou quando nada mais está em andamento.
    """
    while True:
        feitas, ativas, travadas = cmd_colher(argparse.Namespace(dry=False, silencioso=True))
        if not args.sem_fechar:
            pend = pendentes_de_fechamento()
            if pend and (len(pend) >= args.fechar_cada or not ativas):
                cmd_fechar(argparse.Namespace(dry=False))
        disparadas = cmd_run(argparse.Namespace(ambiente=args.ambiente, model=None, dry=False, max=args.max))
        _, tarefas = ler()
        doing = [t for t in tarefas.values() if t["status"] == "doing"]
        if not disparadas and not ativas and not feitas:
            if doing:
                print(f"Parado: {', '.join(t['id'] for t in doing)} sem sessão ativa e sem integrar "
                      "(conflito de merge?). Resolva à mão ou use `restart`.")
            else:
                bloq = [t["id"] for t in tarefas.values() if t["status"] == "blocked"]
                print("Nada em andamento nem liberado. Fim." + (f" Bloqueadas: {', '.join(bloq)}." if bloq else ""))
            return
        time.sleep(args.intervalo)


def gerar_progresso(tarefas, sessoes):
    cont = {s: sum(t["status"] == s for t in tarefas.values()) for s in ICONE}
    prox = lote(prontas(tarefas))
    L = [
        "# Progresso — ALS OilModel",
        "",
        "> Gerado por `python scripts/run_backlog.py status` a partir do [BACKLOG.md](BACKLOG.md). Não edite à mão.",
        "",
        f"Atualizado em {datetime.now():%d/%m/%Y %H:%M} · **{cont['done']}/{len(tarefas)} concluídas** · "
        f"{cont['doing']} em andamento · {cont['todo']} a fazer · {cont['blocked']} bloqueadas",
        "",
        "## Próximo lote (pode rodar em paralelo)",
        "",
    ]
    L += [f"- **{t['id']}** [{t['ambiente']}, {t.get('dificuldade', 'media')} → {rota(t)['model']}] {t['titulo']}"
          for t in prox] or ["- nenhum liberado"]
    bg = [s for s in sessoes if str(s.get("name", "")).startswith("backlog-")]
    L += ["", "## Sessões em background agora", ""]
    L += [f"- {s['name']}: {s.get('status', '?')}" + (f" ({s['waitingFor']})" if s.get("waitingFor") else "")
          for s in bg] or ["- nenhuma"]
    blocos = {}
    for t in tarefas.values():
        blocos.setdefault(t["bloco"], []).append(t)
    for bloco, ts in blocos.items():
        feitas = sum(t["status"] == "done" for t in ts)
        L += ["", f"## {bloco} ({feitas}/{len(ts)})", "",
              "| | Tarefa | Papel | Ambiente | Dificuldade | Depende |", "|---|---|---|---|---|---|"]
        L += [f"| {ICONE[t['status']]} | **{t['id']}** {t['titulo']} | {t['papel']} | {t['ambiente']} | "
              f"{t.get('dificuldade', 'media')} | {t['depende']} |" for t in ts]
    return "\n".join(L) + "\n"


def cmd_status(args):
    _, tarefas = ler()
    exe = achar_claude()
    texto = gerar_progresso(tarefas, sessoes_ativas(exe) if exe else [])
    PROGRESSO.write_text(texto, encoding="utf-8")
    print(texto)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run")
    p.add_argument("--ambiente", choices=("offline", "fabric", "humano"))
    p.add_argument("--model", help="força um modelo para todo o lote (ignora a Dificuldade)")
    p.add_argument("--dry", action="store_true", help="mostra o que seria disparado, sem disparar nem gravar nada")
    p.add_argument("--max", type=int, default=MAX_PARALELO, help="teto de sessões simultâneas, contando as em andamento")
    p.add_argument("--so", nargs="+", metavar="Txx", help="dispara só estas tarefas (se liberadas e sem conflito entre si)")
    sub.add_parser("colher").add_argument("--dry", action="store_true")
    sub.add_parser("fechar", help="Fechamento de lote (docs 06/12/13/LEIA-ME) das tarefas done ainda não fechadas").add_argument("--dry", action="store_true")
    p = sub.add_parser("auto", help="modo totalmente automático: colher + fechar + próximo lote, em loop")
    p.add_argument("--ambiente", choices=("offline", "fabric", "humano"), help="sem o filtro, dispara todos")
    p.add_argument("--intervalo", type=int, default=120, help="segundos entre verificações")
    p.add_argument("--max", type=int, default=MAX_PARALELO, help="teto de sessões simultâneas")
    p.add_argument("--fechar-cada", type=int, default=FECHAR_CADA, help="fecha o lote a cada N tarefas done (e ao esvaziar)")
    p.add_argument("--sem-fechar", action="store_true", help="não roda o Fechamento de lote")
    p = sub.add_parser("restart", help="recomeça tarefas travadas (doing/blocked); sem ids, todas elas")
    p.add_argument("ids", nargs="*")
    p.add_argument("--dry", action="store_true")
    p.add_argument("--forcar", action="store_true", help="inclui também as sessões que estão trabalhando")
    p.add_argument("--auto", action="store_true", help="depois de reiniciar, retoma o fluxo automático")
    p.add_argument("--ambiente", choices=("offline", "fabric", "humano"))
    p.add_argument("--intervalo", type=int, default=120)
    sub.add_parser("status")
    args = ap.parse_args()
    if sys.platform.startswith("win"):
        sys.stdout.reconfigure(encoding="utf-8")
    {"run": cmd_run, "colher": cmd_colher, "fechar": cmd_fechar, "auto": cmd_auto, "restart": cmd_restart, "status": cmd_status}[args.cmd](args)


if __name__ == "__main__":
    main()
