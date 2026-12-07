#!/usr/bin/env python3
"""Controle determinístico do registro de execucao SDD.

Uso:
    python3 sdd/scripts/control.py new <feature> [opcoes]
    python3 sdd/scripts/control.py start <run> <etapa> [opcoes]
    python3 sdd/scripts/control.py set <run> <etapa> <estado> [opcoes]
    python3 sdd/scripts/control.py request <run> <etapa>
    python3 sdd/scripts/control.py gate <run> <etapa> [opcoes]
    python3 sdd/scripts/control.py artifact <run> <chave> <caminho-ou-url>
    python3 sdd/scripts/control.py status <run>

Fluxo de aprovacao: o agente executa `request` (que registra o gate como
'awaiting_approval' quando documental e imprime o criterio para o humano
revisar), apresenta o pedido na conversa e espera confirmacao explicita.
Somente depois da confirmacao humana o agente aciona `gate`, informando
aprovador e evidencia. O script nunca registra aprovacao sem esses dados.

Objetivo: aplicar a maquina de estados de sdd/core/governance.md em
codigo, para que agentes e pessoas nao precisem reler nem raciocinar
sobre o contrato a cada transicao. Cada comando:

1. carrega o run de docs/plan/sdd-runs/<run-id>.json;
2. valida o par de transicao (from -> to) contra a tabela de governanca;
3. aplica as regras de gate (aprovacao exige aprovador e evidencia;
   mudanca solicitada, bloqueio e falha exigem motivo);
4. adiciona exatamente um evento ao final do historico (append-only);
5. roda o contrato completo de sdd/schemas/validate_run.py e, so entao,
   grava o arquivo.

O script NAO aprova nada por conta propria: `gate` formaliza apenas o
registro de uma decisao humana ja tomada (aprovador e evidencia sao
informados por quem opera). Nenhum estado e inferido de Git, PR, CI ou
arquivos; cada transicao e uma acao explicita.

`artifact` vincula um caminho (.md) ou URL (pullRequest) a artifacts.<chave>
sem alterar estados nem o historico; no perfil 'lightweight' e o meio de
vincular a specification aprovada existente ao run.

Estados e ordem de etapas vem de sdd/schemas/validate_run.py (fonte
maquina do contrato; norma textual em sdd/core/governance.md).

Sai com 0 em sucesso; 1 quando a transicao viola o contrato; 2 em uso
incorreto.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

_SCHEMAS = Path(__file__).resolve().parents[1] / "schemas"
if str(_SCHEMAS) not in sys.path:
    sys.path.insert(0, str(_SCHEMAS))

import validate_run as vr  # noqa: E402

# ---------------------------------------------------------------------------
# Maquina de estados (derivada de sdd/core/governance.md, "Transicoes e
# historico"). Cada etapa pertence a um grupo; o mapa lista, por estado
# de origem, os estados de destino permitidos.
# ---------------------------------------------------------------------------

DOCUMENT_STAGES = {"specification", "analysis", "implementationPlan", "planValidation"}
WORK_STAGES = {"implementation", "testing", "traceability"}

TRANSITIONS: dict[str, dict[str, set[str]]] = {
    # Documentais: specification, analysis, implementationPlan, planValidation.
    "document": {
        "not_started": {"in_progress", "blocked", "not_applicable"},
        # 'approved' direto de 'in_progress': o comando `gate` registra a
        # aprovacao humana do trabalho em andamento; 'awaiting_approval'
        # permanece disponivel como estado intermediario explicito.
        "in_progress": {"awaiting_approval", "approved", "blocked"},
        "awaiting_approval": {"approved", "changes_requested", "in_progress", "blocked"},
        "approved": {"in_progress", "changes_requested", "blocked"},
        "changes_requested": {"in_progress", "blocked"},
        "blocked": {"in_progress", "not_started"},
    },
    # Trabalho: implementation, testing, traceability.
    "work": {
        "not_started": {"in_progress", "blocked", "not_applicable"},
        "in_progress": {"completed", "blocked"},
        "completed": {"in_progress", "not_started"},
        "blocked": {"in_progress", "not_started"},
    },
    # Revisao: codeReview.
    "review": {
        "not_started": {"in_progress", "blocked"},
        "in_progress": {"approved", "changes_requested", "blocked"},
        "approved": {"changes_requested", "blocked"},
        "changes_requested": {"in_progress", "blocked"},
        "blocked": {"in_progress", "not_started"},
    },
    # Implantacao: deployment. deployed e not_applicable sao terminais.
    "deployment": {
        "not_started": {"ready", "blocked", "not_applicable"},
        "ready": {"in_progress", "blocked", "not_applicable"},
        "in_progress": {"deployed", "failed", "blocked"},
        "failed": {"in_progress", "blocked"},
        "blocked": {"in_progress", "not_applicable"},
    },
}

# Estado terminal esperado de cada etapa ao usar o comando `gate`.
GATE_STATE = {
    "specification": "approved",
    "analysis": "approved",
    "implementationPlan": "approved",
    "planValidation": "approved",
    "codeReview": "approved",
    "implementation": "completed",
    "testing": "completed",
    "traceability": "completed",
    "deployment": "deployed",
}

# Estados que exigem aprovador + evidencia explicita (gate de aprovação).
APPROVAL_STATES = {"approved", "deployed"}
# Estados que exigem motivo registrado.
REASON_STATES = {"changes_requested", "blocked", "failed"}

# Criterios de cada gate, extraidos de sdd/core/governance.md ("Gates de
# aprovacao"). Exibidos pelo comando `request` para o humano revisar sem
# que o agente precise reler a governanca.
GATE_CRITERIA = {
    "specification": (
        "Specification nova/alterada aguarda aprovacao humana funcional. "
        "Uma specification preexistente pode ser registrada como aprovada "
        "somente com evidencia verificavel da aprovacao."
    ),
    "analysis": (
        "Validar que fontes, requisitos, evidencias, incertezas e impactos "
        "estao completos antes do planejamento."
    ),
    "implementationPlan": (
        "Registrar o plano e submete-lo ao responsavel tecnico."
    ),
    "planValidation": (
        "Conferir cobertura da specification, ausencia de escopo extra e "
        "nenhuma regra omitida. Implementacao so pode iniciar quando "
        "'implementationPlan' e 'planValidation' estiverem 'approved'."
    ),
    "implementation": (
        "'completed' exige evidencia de codigo dentro do escopo aprovado."
    ),
    "testing": (
        "'completed' exige resultados/evidencias dos testes requeridos."
    ),
    "traceability": (
        "'completed' exige matriz atualizada e checklist preenchido, ou "
        "justificativas para itens nao aplicaveis."
    ),
    "codeReview": (
        "Registrar o resultado humano observado no PR e a referencia como "
        "evidencia. Nao inferir review por existir link ou merge."
    ),
    "deployment": (
        "'deployed' exige ambiente, versao, data e evidencia confirmados "
        "pela pessoa responsavel. Merge de PR nao comprova implantacao."
    ),
}


def stage_group(stage: str) -> str:
    if stage in DOCUMENT_STAGES:
        return "document"
    if stage in WORK_STAGES:
        return "work"
    if stage == "codeReview":
        return "review"
    return "deployment"


def not_applicable_allowed(stage: str, workflow: str) -> bool:
    if stage == "deployment":
        return True
    return workflow == "lightweight" and stage in vr.LIGHTWEIGHT_DISPENSABLE


def check_transition(stage: str, workflow: str, frm: str, to: str) -> str | None:
    """Retorna None se a transicao e valida, ou o motivo da recusa."""
    allowed = TRANSITIONS[stage_group(stage)].get(frm)
    if allowed is None or to not in allowed:
        return f"transicao '{frm}' -> '{to}' nao permitida para a etapa '{stage}'"
    if to == "not_applicable" and not not_applicable_allowed(stage, workflow):
        if workflow == "lightweight":
            return (
                f"'{stage}' nao pode ser dispensada no perfil lightweight "
                f"(dispensaveis: {', '.join(vr.LIGHTWEIGHT_DISPENSABLE)})"
            )
        return f"perfil 'full' so permite 'not_applicable' em 'deployment'"
    return None


# ---------------------------------------------------------------------------
# Utilidades de run
# ---------------------------------------------------------------------------


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def next_time(previous: str | None) -> str:
    """Timestamp RFC 3339 estritamente crescente apos o ultimo evento."""
    candidate = now_iso()
    if previous:
        try:
            last = datetime.fromisoformat(previous.replace("Z", "+00:00"))
        except ValueError:
            return candidate
        while True:
            bump = last + timedelta(seconds=1)
            candidate = bump.strftime("%Y-%m-%dT%H:%M:%SZ")
            if candidate > previous:
                return candidate
    return candidate


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return re.sub(r"-{2,}", "-", slug)


def resolve_run(runs_dir: Path, run: str) -> Path:
    path = Path(run)
    if path.is_file():
        return path
    candidate = runs_dir / f"{run}.json"
    if candidate.is_file():
        return candidate
    raise SystemExit(f"run '{run}' nao encontrado (esperado em {runs_dir}/<run-id>.json)")


def load_run(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"run '{path}' nao e um JSON valido: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"run '{path}': a raiz deve ser um objeto")
    return data


def save_run(path: Path, data: dict) -> None:
    errors, _warnings = vr.validate(data, path)
    if errors:
        print("contrato violado; nada foi gravado:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        raise SystemExit(1)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def apply_transition(
    path: Path,
    stage: str,
    to: str,
    *,
    actor: str,
    evidence: list[str],
    reason: str | None = None,
    approver: str | None = None,
    environment: str | None = None,
    version: str | None = None,
) -> None:
    data = load_run(path)
    stages = data.get("stages")
    if not isinstance(stages, dict) or stage not in stages:
        raise SystemExit(f"etapa desconhecida '{stage}'")
    workflow = data.get("workflow", "full")
    frm = stages[stage].get("status", "not_started")
    if to == frm:
        raise SystemExit(f"etapa '{stage}' ja esta em '{to}'")

    refusal = check_transition(stage, workflow, frm, to)
    if refusal:
        print(f"transicao recusada: {refusal}", file=sys.stderr)
        raise SystemExit(1)

    if to in REASON_STATES and not (reason and reason.strip()):
        raise SystemExit(f"estado '{to}' exige --reason (motivo registrado)")
    if to == "not_applicable" and not (reason and reason.strip() and evidence):
        raise SystemExit("estado 'not_applicable' exige --reason e --evidence")
    if to in APPROVAL_STATES and not (approver and approver.strip() and evidence):
        raise SystemExit(f"estado '{to}' exige --approver e --evidence (aprovacao humana)")

    at = next_time(data["history"][-1]["at"] if data.get("history") else None)
    event = {"at": at, "stage": stage, "from": frm, "to": to, "actor": actor, "evidence": evidence}
    if reason and reason.strip():
        event["reason"] = reason.strip()

    target = stages[stage]
    target["status"] = to
    target["updatedAt"] = at
    if approver and approver.strip():
        target["approver"] = approver.strip()
    if reason and reason.strip():
        target["reason"] = reason.strip()
    if evidence:
        target["evidence"] = list(evidence)
    if environment and environment.strip():
        target["environment"] = environment.strip()
    if version and version.strip():
        target["version"] = version.strip()

    data["updatedAt"] = at
    data["history"].append(event)
    save_run(path, data)
    print(f"{stage}: {frm} -> {to} (run {path.stem})")


# ---------------------------------------------------------------------------
# Comandos
# ---------------------------------------------------------------------------


def cmd_new(args: argparse.Namespace) -> int:
    runs_dir = Path(args.runs_dir) if args.runs_dir else Path.cwd() / "docs" / "plan" / "sdd-runs"
    run_id = slugify(args.feature)
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", run_id):
        raise SystemExit(f"feature '{args.feature}' nao gera um run-id kebab-case valido")
    path = runs_dir / f"{run_id}.json"
    if path.exists():
        raise SystemExit(f"run '{run_id}' ja existe em '{path}'; escolha outra feature")

    title = args.title or args.feature.replace("-", " ").strip()
    if len(title.strip()) < 3:
        raise SystemExit("title deve ter pelo menos 3 caracteres (use --title)")
    workflow = args.workflow
    if workflow == "lightweight" and not (args.approver and args.approver.strip()):
        raise SystemExit(
            "perfil 'lightweight' exige specification ja aprovada: informe --approver e --evidence"
        )

    at = now_iso()
    evidence = list(args.evidence) if args.evidence else [
        f"run criado via sdd/scripts/control.py new '{args.feature}'"
    ]
    stages = {name: {"status": "not_started"} for name in vr.STAGES}

    if workflow == "lightweight":
        # Specification preexistente importada como aprovada, com evidencia
        # verificavel (governanca: "Transicoes e historico").
        frm_spec = "approved"
        stages["specification"] = {
            "status": "approved",
            "updatedAt": at,
            "approver": args.approver.strip(),
            "evidence": evidence,
        }
    else:
        frm_spec = "not_started"
        stages["specification"]["status"] = "in_progress"
        stages["specification"]["updatedAt"] = at

    data = {
        "schemaVersion": 1,
        "workflow": workflow,
        "runId": run_id,
        "title": title.strip(),
        "project": args.project or Path.cwd().name,
        "createdAt": at,
        "updatedAt": at,
        "artifacts": {},
        "stages": stages,
        "history": [
            {
                "at": at,
                "stage": "specification",
                "from": frm_spec,
                "to": "approved" if workflow == "lightweight" else "in_progress",
                "actor": args.actor,
                "evidence": evidence,
            }
        ],
    }
    save_run(path, data)
    print(f"run criado: {path}")
    print(f"  perfil: {workflow}; specification: "
          f"{'approved' if workflow == 'lightweight' else 'in_progress'}")
    return 0


def cmd_start(args: argparse.Namespace) -> int:
    path = resolve_run(Path(args.runs_dir) if args.runs_dir else Path.cwd() / "docs" / "plan" / "sdd-runs", args.run)
    apply_transition(
        path,
        args.stage,
        "in_progress",
        actor=args.actor,
        evidence=list(args.evidence) if args.evidence else [
            f"etapa '{args.stage}' iniciada via sdd/scripts/control.py start"
        ],
    )
    return 0


def cmd_set(args: argparse.Namespace) -> int:
    path = resolve_run(Path(args.runs_dir) if args.runs_dir else Path.cwd() / "docs" / "plan" / "sdd-runs", args.run)
    apply_transition(
        path,
        args.stage,
        args.state,
        actor=args.actor,
        evidence=list(args.evidence) if args.evidence else [
            f"estado '{args.state}' registrado via sdd/scripts/control.py set"
        ],
        reason=args.reason,
        approver=args.approver,
        environment=args.environment,
        version=args.version,
    )
    return 0


def cmd_gate(args: argparse.Namespace) -> int:
    if args.stage not in GATE_STATE:
        raise SystemExit(f"etapa desconhecida '{args.stage}'")
    to = GATE_STATE[args.stage]
    if to in APPROVAL_STATES and not args.approver:
        raise SystemExit(f"gate de '{args.stage}' exige --approver (aprovacao humana registrada)")
    if not args.evidence:
        raise SystemExit(f"gate de '{args.stage}' exige --evidence (referencia da aprovacao/evidencia)")
    path = resolve_run(Path(args.runs_dir) if args.runs_dir else Path.cwd() / "docs" / "plan" / "sdd-runs", args.run)
    apply_transition(
        path,
        args.stage,
        to,
        actor=args.actor,
        evidence=list(args.evidence),
        reason=args.reason,
        approver=args.approver,
        environment=args.environment,
        version=args.version,
    )
    return 0


def cmd_request(args: argparse.Namespace) -> int:
    """Solicita aprovacao humana de um gate.

    Para etapas documentais em 'in_progress', registra a transicao
    'awaiting_approval' (estado real do contrato) e entao imprime o
    pedido de aprovacao para o humano. O agente so deve acionar `gate`
    depois de confirmacao explicita do humano na conversa.
    """
    if args.stage not in GATE_STATE:
        raise SystemExit(f"etapa desconhecida '{args.stage}'")
    path = resolve_run(Path(args.runs_dir) if args.runs_dir else Path.cwd() / "docs" / "plan" / "sdd-runs", args.run)
    data = load_run(path)
    stage = args.stage
    current = data["stages"][stage].get("status", "not_started")

    transitioned = False
    if stage_group(stage) == "document" and current == "in_progress":
        apply_transition(
            path,
            stage,
            "awaiting_approval",
            actor=args.actor,
            evidence=list(args.evidence) if args.evidence else [
                f"etapa '{stage}' submetida a aprovacao humana via sdd/scripts/control.py request"
            ],
        )
        transitioned = True

    target = GATE_STATE[stage]
    print(f"PEDIDO DE APROVACAO — gate '{stage}' (run {data.get('runId', path.stem)})")
    if transitioned:
        print(f"  etapa registrada como 'awaiting_approval' (aguardando aprovacao humana).")
    else:
        print(f"  estado atual da etapa: '{current}'.")
    print("  Criterio do gate (sdd/core/governance.md):")
    print(f"    {GATE_CRITERIA[stage]}")
    print("  O que o humano deve confirmar:")
    print("    1. O criterio acima foi atendido e a evidencia e verificavel;")
    print("    2. O nome do aprovador a registrar (--approver);")
    print("    3. A referencia da evidencia (--evidence), ex.: PR, link ou documento.")
    if target in APPROVAL_STATES:
        print("  Apos a confirmacao explicita do humano, acione:")
        print(
            f"    python3 sdd/scripts/control.py gate {path.stem} {stage} "
            f"--approver \"<nome do aprovador>\" --evidence \"<referencia>\""
        )
    else:
        print("  Apos a confirmacao explicita do humano, acione:")
        print(
            f"    python3 sdd/scripts/control.py set {path.stem} {stage} {target} "
            f"--evidence \"<referencia>\""
        )
    print("  Nunca registre o gate sem confirmacao humana na conversa.")
    return 0


def cmd_artifact(args: argparse.Namespace) -> int:
    """Vincula um artefato ao run (artifacts.<chave> = caminho/URL).

    nao altera estados nem o historico: artefatos sao vinculos, nao
    estados. O updatedAt raiz permanece alinhado ao ultimo evento.
    """
    path = resolve_run(Path(args.runs_dir) if args.runs_dir else Path.cwd() / "docs" / "plan" / "sdd-runs", args.run)
    data = load_run(path)
    if args.key not in vr.ARTIFACT_MD_KEYS and args.key != "pullRequest":
        raise SystemExit(
            f"chave desconhecida '{args.key}' (validos: {', '.join(sorted(vr.ARTIFACT_MD_KEYS | {'pullRequest'}))})"
        )
    value = args.value.strip()
    if not value:
        raise SystemExit("caminho/URL do artefato obrigatorio")
    if args.key != "pullRequest" and not value.endswith(".md"):
        raise SystemExit("artefatos md devem terminar em .md")
    if args.key == "pullRequest" and not value.startswith(("http://", "https://")):
        raise SystemExit("pullRequest deve ser uma URL http(s)")
    data.setdefault("artifacts", {})[args.key] = value
    save_run(path, data)
    print(f"artifacts.{args.key} = {value} (run {path.stem})")
    return 0


def derive(data: dict) -> dict:
    stages = data["stages"]
    current = None
    for name in vr.STAGES:
        if stages[name].get("status", "not_started") not in vr.TERMINAL_GATE:
            current = name
            break
    statuses = [stages[name].get("status", "not_started") for name in vr.STAGES]
    if "blocked" in statuses:
        overall = "blocked"
    elif "changes_requested" in statuses:
        overall = "changes_requested"
    elif "awaiting_approval" in statuses:
        overall = "awaiting_approval"
    elif "failed" in statuses:
        overall = "failed"
    elif statuses[-1] in {"deployed", "not_applicable"}:
        overall = "completed"
    elif all(s == "not_started" for s in statuses):
        overall = "not_started"
    else:
        overall = "in_progress"
    terminal = sum(1 for s in statuses if s in vr.TERMINAL_GATE)
    return {"currentStage": current, "overallStatus": overall, "progress": round(terminal * 100 / len(vr.STAGES))}


def cmd_status(args: argparse.Namespace) -> int:
    path = resolve_run(Path(args.runs_dir) if args.runs_dir else Path.cwd() / "docs" / "plan" / "sdd-runs", args.run)
    data = load_run(path)
    info = derive(data)
    print(f"run {data.get('runId', path.stem)} — {data.get('title', '')}")
    print(f"  perfil: {data.get('workflow', 'full')}")
    print(f"  status geral: {info['overallStatus']}  ({info['progress']}% das etapas em estado terminal)")
    print(f"  etapa atual: {info['currentStage'] or '(todas terminais)'}")
    print("  etapas:")
    for name in vr.STAGES:
        st = data["stages"][name]
        extra = ""
        if st.get("approver"):
            extra += f" [aprovador: {st['approver']}]"
        if st.get("reason"):
            extra += f" [motivo: {st['reason']}]"
        print(f"    {name:<20} {st.get('status', 'not_started')}{extra}")
    last = data["history"][-1]
    print(f"  ultimo evento: {last['stage']} {last['from']} -> {last['to']} em {last['at']} ({last['actor']})")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="control.py",
        description="Controla o registro de execucao SDD sem reler o contrato a cada transicao.",
    )
    parser.add_argument(
        "--runs-dir",
        help="pasta dos runs (padrao: docs/plan/sdd-runs no diretorio atual)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--actor", default="agente-sdd",
                       help="quem registra a transicao (padrao: agente-sdd)")
        p.add_argument("--evidence", action="append",
                       help="evidencia (pode repetir; obrigatoria em gates e aprovacoes)")
        p.add_argument("--reason", help="motivo (obrigatorio em changes_requested, blocked, failed)")

    p_new = sub.add_parser("new", help="cria um run novo (specification em andamento)")
    p_new.add_argument("feature", help="nome da feature (vira o run-id kebab-case)")
    p_new.add_argument("--title", help="titulo legivel do run")
    p_new.add_argument("--project", help="nome do projeto (padrao: pasta atual)")
    p_new.add_argument("--workflow", choices=["full", "lightweight"], default="full")
    p_new.add_argument("--approver", help="aprovador da specification preexistente (obrigatorio no lightweight)")
    common(p_new)
    p_new.set_defaults(func=cmd_new)

    p_start = sub.add_parser("start", help="inicia uma etapa (not_started -> in_progress)")
    p_start.add_argument("run")
    p_start.add_argument("stage", choices=vr.STAGES)
    common(p_start)
    p_start.set_defaults(func=cmd_start)

    p_set = sub.add_parser("set", help="define o estado de uma etapa (valida transicao e contrato)")
    p_set.add_argument("run")
    p_set.add_argument("stage", choices=vr.STAGES)
    p_set.add_argument("state", help="estado de destino (ver sdd/core/governance.md)")
    common(p_set)
    p_set.add_argument("--approver", help="aprovador (obrigatorio para approved/deployed)")
    p_set.add_argument("--environment", help="ambiente de implantacao (deployment)")
    p_set.add_argument("--version", help="versao implantada (deployment)")
    p_set.set_defaults(func=cmd_set)

    p_gate = sub.add_parser("gate", help="registra a decisao humana de um gate (aprovacao/evidencia)")
    p_gate.add_argument("run")
    p_gate.add_argument("stage", choices=vr.STAGES)
    common(p_gate)
    p_gate.add_argument("--approver", help="aprovador humano (obrigatorio em gates de aprovacao)")
    p_gate.add_argument("--environment", help="ambiente de implantacao (deployment)")
    p_gate.add_argument("--version", help="versao implantada (deployment)")
    p_gate.set_defaults(func=cmd_gate)

    p_request = sub.add_parser(
        "request",
        help="solicita aprovacao humana de um gate (etapa vira awaiting_approval quando documental)",
    )
    p_request.add_argument("run")
    p_request.add_argument("stage", choices=vr.STAGES)
    p_request.add_argument("--actor", default="agente-sdd")
    p_request.add_argument("--evidence", action="append", help="evidencia da submissao (pode repetir)")
    p_request.set_defaults(func=cmd_request)

    p_artifact = sub.add_parser("artifact", help="vincula um artefato ao run (ex.: specification, independentReview, pullRequest)")
    p_artifact.add_argument("run")
    p_artifact.add_argument("key", help="specification | analysis | implementationPlan | traceability | independentReview | checklist | pullRequest")
    p_artifact.add_argument("value", help="caminho relativo do .md ou URL (pullRequest)")
    p_artifact.set_defaults(func=cmd_artifact)

    p_status = sub.add_parser("status", help="mostra estado atual, derivacoes e ultimo evento")
    p_status.add_argument("run")
    p_status.set_defaults(func=cmd_status)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
