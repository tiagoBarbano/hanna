#!/usr/bin/env python3
"""Validador do registro de execucao SDD (docs/plan/sdd-runs/<run-id>.json).

Uso:
    python3 sdd/schemas/validate_run.py <run.json>

Verifica o contrato normativo definido em sdd/core/governance.md e
estruturalmente descrito em sdd/schemas/sdd-run.schema.json:

- campos obrigatorios na raiz e tipos basicos;
- runId igual ao nome do arquivo (slug kebab-case);
- datas RFC 3339 (createdAt, updatedAt e eventos);
- estados validos por etapa e por perfil (full/lightweight);
- regras de evidencia: not_applicable, blocked, failed e changes_requested
  exigem motivo; estados fora de not_started exigem updatedAt;
- historico append-only: ordem estritamente crescente, ultimo evento de cada
  etapa coerente com o estado atual, ultimo evento global coerente com
  updatedAt;
- ordem dos gates: a etapa seguinte nao sai de not_started antes de o gate
  anterior ser terminal.

Sai com codigo 0 quando o contrato e atendido; 1 caso contrario; 2 em uso
incorreto. Nao substitui as aprovacoes humanas do processo.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

STAGES = [
    "specification",
    "analysis",
    "implementationPlan",
    "planValidation",
    "implementation",
    "testing",
    "traceability",
    "codeReview",
    "deployment",
]

# Estados validos por etapa, sem o not_applicable (que depende do perfil).
BASE_STATUSES = {
    "specification": {"not_started", "in_progress", "awaiting_approval", "approved", "changes_requested", "blocked"},
    "analysis": {"not_started", "in_progress", "awaiting_approval", "approved", "changes_requested", "blocked"},
    "implementationPlan": {"not_started", "in_progress", "awaiting_approval", "approved", "changes_requested", "blocked"},
    "planValidation": {"not_started", "in_progress", "awaiting_approval", "approved", "changes_requested", "blocked"},
    "implementation": {"not_started", "in_progress", "completed", "blocked"},
    "testing": {"not_started", "in_progress", "completed", "blocked"},
    "traceability": {"not_started", "in_progress", "completed", "blocked"},
    "codeReview": {"not_started", "in_progress", "approved", "changes_requested", "blocked"},
    "deployment": {"not_started", "ready", "in_progress", "deployed", "failed", "blocked", "not_applicable"},
}

# Etapas dispensaveis no perfil lightweight (na ordem do processo).
LIGHTWEIGHT_DISPENSABLE = ["analysis", "implementationPlan", "planValidation", "traceability"]

TERMINAL_GATE = {"approved", "completed", "not_applicable", "deployed"}

ARTIFACT_MD_KEYS = {
    "specification",
    "analysis",
    "implementationPlan",
    "traceability",
    "independentReview",
    "checklist",
}

RFC3339_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:[Zz]|[+-]\d{2}:\d{2})$"
)
RUN_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def is_rfc3339(value: object) -> bool:
    if not isinstance(value, str) or not RFC3339_RE.match(value):
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00").replace("z", "+00:00"))
    except ValueError:
        return False
    return True


def validate(data: object, path: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(data, dict):
        return ["raiz: o arquivo deve conter um objeto JSON"], warnings

    # --- Raiz -----------------------------------------------------------
    for field in ("schemaVersion", "runId", "title", "project", "createdAt",
                  "updatedAt", "artifacts", "stages", "history"):
        if field not in data:
            errors.append(f"raiz: campo obrigatorio ausente '{field}'")

    if data.get("schemaVersion") != 1:
        errors.append("raiz: 'schemaVersion' deve ser 1")

    workflow = data.get("workflow", "full")
    if workflow not in ("full", "lightweight"):
        errors.append(f"raiz: 'workflow' invalido '{workflow}' (validos: full, lightweight)")
        workflow = "full"

    run_id = data.get("runId", "")
    if not isinstance(run_id, str) or not RUN_ID_RE.match(run_id):
        errors.append("raiz: 'runId' deve ser slug kebab-case minusculo")
    elif run_id != path.stem:
        errors.append(f"raiz: 'runId' '{run_id}' difere do nome do arquivo '{path.stem}'")

    for field in ("createdAt", "updatedAt"):
        value = data.get(field)
        if value is not None and not is_rfc3339(value):
            errors.append(f"raiz: '{field}' deve ser data RFC 3339")

    # --- Artifacts ------------------------------------------------------
    artifacts = data.get("artifacts")
    if not isinstance(artifacts, dict):
        errors.append("raiz: 'artifacts' deve ser um objeto")
        artifacts = {}
    else:
        for key, value in artifacts.items():
            if not isinstance(value, str) or not value:
                errors.append(f"artifacts.{key}: deve ser string nao vazia")
                continue
            if key in ARTIFACT_MD_KEYS:
                if value.startswith("/") or value.startswith("../") or "/../" in value:
                    errors.append(f"artifacts.{key}: caminho deve ser relativo ao workspace")
                elif not value.endswith(".md"):
                    errors.append(f"artifacts.{key}: deve apontar para um arquivo .md")
            elif key == "pullRequest":
                if not re.match(r"^https?://", value):
                    errors.append("artifacts.pullRequest: deve ser URL http/https")
            else:
                warnings.append(f"artifacts.{key}: chave desconhecida do contrato")

    # --- Stages -----------------------------------------------------------
    stages = data.get("stages")
    if not isinstance(stages, dict):
        errors.append("raiz: 'stages' deve ser um objeto")
        stages = {}
    else:
        for stage in STAGES:
            if stage not in stages:
                errors.append(f"stages: etapa obrigatoria ausente '{stage}'")
        for name, st in stages.items():
            if name not in STAGES:
                errors.append(f"stages: etapa desconhecida '{name}'")
                continue
            if not isinstance(st, dict):
                errors.append(f"stages.{name}: deve ser um objeto")
                continue
            status = st.get("status")
            valid = set(BASE_STATUSES.get(name, set()))
            if name in LIGHTWEIGHT_DISPENSABLE and workflow == "lightweight":
                valid.add("not_applicable")
            if status not in valid:
                errors.append(
                    f"stages.{name}.status invalido '{status}' "
                    f"(validos: {', '.join(sorted(valid))})"
                )
                continue
            if status != "not_started" and not is_rfc3339(st.get("updatedAt")):
                errors.append(f"stages.{name}: status '{status}' exige 'updatedAt' RFC 3339")
            if status in ("blocked", "failed", "changes_requested") and not (
                isinstance(st.get("reason"), str) and st.get("reason", "").strip()
            ):
                errors.append(f"stages.{name}: status '{status}' exige 'reason'")
            if status == "not_applicable" and not (
                isinstance(st.get("reason"), str) and st.get("reason", "").strip()
                and isinstance(st.get("evidence"), list) and st.get("evidence")
            ):
                errors.append(
                    f"stages.{name}: 'not_applicable' exige 'reason' e 'evidence' nao vazia"
                )
            if status in ("approved", "deployed") and not (
                isinstance(st.get("approver"), str) and st.get("approver", "").strip()
                and isinstance(st.get("evidence"), list) and st.get("evidence")
            ):
                errors.append(f"stages.{name}: '{status}' exige 'approver' e 'evidence'")

    if workflow == "lightweight":
        spec_status = stages.get("specification", {}).get("status")
        if spec_status != "approved":
            errors.append(
                f"workflow lightweight exige 'specification' approved (atual: {spec_status})"
            )

    # --- Ordem dos gates ---------------------------------------------------
    for i in range(1, len(STAGES)):
        prev_stage = STAGES[i - 1]
        cur_stage = STAGES[i]
        prev = stages.get(prev_stage, {})
        cur = stages.get(cur_stage, {})
        if not isinstance(prev, dict) or not isinstance(cur, dict):
            continue
        if cur.get("status", "not_started") != "not_started":
            if prev.get("status") not in TERMINAL_GATE:
                errors.append(
                    f"gates: '{cur_stage}' iniciou ({cur.get('status')}) antes de "
                    f"'{prev_stage}' ser terminal (atual: {prev.get('status')})"
                )

    # --- Historico ---------------------------------------------------------
    history = data.get("history")
    if not isinstance(history, list) or not history:
        errors.append("raiz: 'history' deve ser uma lista nao vazia")
        return errors, warnings

    prev_at = None
    last_by_stage: dict[str, dict] = {}
    last_event = None
    for i, event in enumerate(history):
        where = f"history[{i}]"
        if not isinstance(event, dict):
            errors.append(f"{where}: deve ser um objeto")
            continue
        for field in ("at", "stage", "from", "to", "actor", "evidence"):
            if field not in event:
                errors.append(f"{where}: campo obrigatorio ausente '{field}'")
        if not is_rfc3339(event.get("at")):
            errors.append(f"{where}: 'at' deve ser data RFC 3339")
        elif prev_at is not None and event["at"] <= prev_at:
            errors.append(f"{where}: 'at' deve ser estritamente crescente (append-only)")
        else:
            prev_at = event["at"]
        stage = event.get("stage")
        if stage not in STAGES:
            errors.append(f"{where}: etapa desconhecida '{stage}'")
        else:
            last_by_stage[stage] = event
        ev = event.get("evidence")
        if not (isinstance(ev, list) and ev):
            errors.append(f"{where}: 'evidence' deve ser lista nao vazia")
        if not (isinstance(event.get("actor"), str) and event.get("actor", "").strip()):
            errors.append(f"{where}: 'actor' deve ser string nao vazia")
        last_event = event

    # Perfil definido no primeiro evento da etapa specification.
    first_spec = next(
        (e for e in history if isinstance(e, dict) and e.get("stage") == "specification"),
        None,
    )
    if first_spec is not None and "workflow" in first_spec and first_spec["workflow"] not in ("full", "lightweight"):
        errors.append("history: primeiro evento de 'specification' define perfil invalido")

    for name, st in stages.items():
        if not isinstance(st, dict):
            continue
        last = last_by_stage.get(name)
        if last is None:
            if st.get("status") != "not_started":
                errors.append(
                    f"history: etapa '{name}' em '{st.get('status')}' sem evento correspondente"
                )
            continue
        if last.get("to") != st.get("status"):
            errors.append(
                f"history: ultimo evento de '{name}' ('{last.get('to')}') difere do "
                f"estado atual ('{st.get('status')}')"
            )
        if last.get("at") != st.get("updatedAt"):
            warnings.append(
                f"history: ultimo evento de '{name}' ({last.get('at')}) difere do "
                f"updatedAt da etapa ({st.get('updatedAt')})"
            )

    if last_event is not None and last_event.get("at") != data.get("updatedAt"):
        warnings.append(
            f"history: ultimo evento global ({last_event.get('at')}) difere do "
            f"updatedAt da raiz ({data.get('updatedAt')})"
        )

    return errors, warnings


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Uso: python3 sdd/schemas/validate_run.py <run.json>")
        return 2
    path = Path(argv[1])
    if not path.is_file():
        print(f"ERRO: arquivo nao encontrado: {path}")
        return 2
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"ERRO: JSON invalido em {path}: {exc}")
        return 1

    errors, warnings = validate(data, path)
    for w in warnings:
        print(f"AVISO: {w}")
    for e in errors:
        print(f"ERRO: {e}")
    if errors:
        print(f"\n{path}: {len(errors)} erro(s), {len(warnings)} aviso(s).")
        return 1
    print(f"\n{path}: contrato atendido ({len(warnings)} aviso(s)).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
