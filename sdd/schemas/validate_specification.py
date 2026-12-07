#!/usr/bin/env python3
"""Valida uma specification.md contra o contrato em specification.schema.md.

Uso:
    python3 sdd/schemas/validate_specification.py <caminho/specification.md>

Sai com codigo 0 quando o contrato e atendido; 1 caso contrario, listando
cada violacao. Warnings (prefixo "AVISO:") nao alteram o codigo de saida.

O validador nao substitui a aprovacao humana nem registra nada no run.
"""

from __future__ import annotations

import re
import sys
import unicodedata
from pathlib import Path

ID_RE = re.compile(r"\b(REQ|RNF|RN|AC)-(\d{3})\b")
PLACEHOLDER_RE = re.compile(r"<[^>\n]{2,}>")

REQUIRED_SECTIONS = {
    "objetivo": "Objetivo",
    "escopo": "Escopo",
    "requisitos funcionais": "Requisitos Funcionais",
    "criterios de aceite": "Critérios de Aceite",
    "questoes em aberto": "Questões em Aberto",
    "rastreabilidade": "Rastreabilidade",
}

VALID_STATUS = {"rascunho", "em_revisao", "aguardando_aprovacao", "aprovada"}
VALID_PERFIL = {"to-be", "as-is"}


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.lower().strip()


def parse_sections(lines: list[str]):
    """Retorna lista de (nivel, titulo_normalizado, titulo, inicio, fim)."""
    sections = []
    for i, line in enumerate(lines):
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            title = m.group(2).strip()
            sections.append(
                {
                    "level": len(m.group(1)),
                    "title": title,
                    "norm": normalize(title),
                    "start": i,
                }
            )
    for idx, s in enumerate(sections):
        s["end"] = sections[idx + 1]["start"] if idx + 1 < len(sections) else len(lines)
    return sections


def section_body(lines: list[str], sec, max_level: int | None = None) -> str:
    """Corpo da secao; se max_level for dado, inclui subsecoes mais profundas
    e para apenas na proxima secao de nivel <= max_level."""
    if max_level is None:
        return "\n".join(lines[sec["start"] + 1 : sec["end"]])
    end = len(lines)
    for i in range(sec["start"] + 1, len(lines)):
        m = re.match(r"^(#{1,6})\s", lines[i])
        if m and len(m.group(1)) <= max_level:
            end = i
            break
    return "\n".join(lines[sec["start"] + 1 : end])


def find_section(sections, norm_title: str):
    for s in sections:
        # tolera numeracao: "## 3. Escopo" -> "3. escopo"
        base = re.sub(r"^\d+(\.\d+)*\.?\s*", "", s["norm"])
        if base == norm_title:
            return s
    return None


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2

    path = Path(sys.argv[1])
    errors: list[str] = []
    warnings: list[str] = []

    if not path.is_file():
        print(f"ERRO: arquivo nao encontrado: {path}")
        return 1

    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()

    # --- H1 obrigatorio -----------------------------------------------
    h1 = [l for l in lines if re.match(r"^# (?!#)", l)]
    if not h1:
        errors.append("falta o titulo H1 (# Nome da Funcionalidade)")

    # --- Cabecalho de metadados ---------------------------------------
    head = "\n".join(lines[:40])
    meta = dict(re.findall(r"\*\*([^*<>|]+):\*\*\s*([^\n]*)", head))
    meta_norm = {normalize(k): v.strip() for k, v in meta.items()}

    for campo in ("dominio", "feature", "status", "perfil de uso", "fontes"):
        if campo not in meta_norm or not meta_norm[campo]:
            errors.append(f"cabecalho: campo obrigatorio '**{campo}:**' ausente ou vazio")

    def check_enum(field: str, raw: str, valid: set[str]) -> str:
        value = normalize(raw)
        if not value:
            return ""
        if value in valid:
            return value
        if "|" in raw:  # template: opcoes ainda nao escolhidas
            errors.append(
                f"cabecalho: '{field}' deve escolher um dos valores: "
                f"{', '.join(sorted(valid))}"
            )
        else:
            errors.append(
                f"cabecalho: '{field}' invalido '{raw}' "
                f"(validos: {', '.join(sorted(valid))})"
            )
        return ""

    status = check_enum("status", meta_norm.get("status", ""), VALID_STATUS)
    perfil = check_enum("perfil de uso", meta_norm.get("perfil de uso", ""), VALID_PERFIL)

    # Run SDD obrigatorio: todo registro de execucao e versionado (governance.md)
    if "run sdd" not in meta_norm:
        errors.append("cabecalho: campo '**Run SDD:**' obrigatorio")

    # --- Secoes obrigatorias ------------------------------------------
    sections = parse_sections(lines)
    found = {}
    for norm, label in REQUIRED_SECTIONS.items():
        sec = find_section(sections, norm)
        if sec is None:
            errors.append(f"secao obrigatoria ausente: {label}")
        else:
            found[norm] = sec

    # Escopo: subsecoes Incluso / Nao incluido (corpo vai ate o proximo H2)
    if "escopo" in found:
        body = normalize(section_body(lines, found["escopo"], max_level=2))
        has_nao = "nao incluido" in body
        # remove a ocorrecao "nao incluido" antes de checar "incluido",
        # pois a segunda eh substring da primeira
        has_incl = "incluido" in body.replace("nao incluido", "")
        if not has_incl or not has_nao:
            errors.append("escopo: deve conter as subsecoes 'Incluído' e 'Não incluído'")

    # Questoes em aberto: presente; se vazia, declarar "Nenhuma"
    if "questoes em aberto" in found:
        body = section_body(lines, found["questoes em aberto"]).strip()
        stripped = re.sub(r"[|\-\s:]", "", body)
        if not stripped or normalize(body).startswith(("nenhuma", "n/a", "na")):
            if "nenhuma" not in normalize(body):
                errors.append(
                    "questoes em aberto: secao vazia deve declarar 'Nenhuma' explicitamente"
                )

    # --- Identificadores REQ/AC ----------------------------------------
    ids: dict[str, list[str]] = {"REQ": [], "RNF": [], "RN": [], "AC": []}
    for m in ID_RE.finditer(text):
        ids[m.group(1)].append(m.group(2))

    for prefix in ("REQ", "AC"):
        if not ids[prefix]:
            errors.append(f"nenhum identificador {prefix}-### encontrado no arquivo")

    # Duplicidade de IDs em referencias cruzadas e permitida; o que importa
    # e que cada ID apareca na sua secao de definicao. Verificamos definicoes:

    # Cada AC deve referenciar ao menos um REQ/RNF
    if "criterios de aceite" in found:
        ac_body = section_body(lines, found["criterios de aceite"])
        ac_lines = [l for l in ac_body.splitlines() if re.search(r"\bAC-\d{3}\b", l)]
        for l in ac_lines:
            if not re.search(r"\b(REQ|RNF)-\d{3}\b", l):
                errors.append(f"criterio de aceite sem referencia a requisito: {l.strip()[:80]}")

    # Todo REQ definido deve aparecer na rastreabilidade
    if "rastreabilidade" in found and ids["REQ"]:
        trace = normalize(section_body(lines, found["rastreabilidade"]))
        for n in set(ids["REQ"]):
            if n not in trace:
                errors.append(f"REQ-{n} definido mas ausente da matriz de Rastreabilidade")

    # Definicoes unicas: cada REQ-/AC- deve ser definido uma única vez como
    # item de lista ("- **REQ-001**") ou tabela; contamos ocorrencias de
    # definicao e avisamos sobre duplicatas suspeitas.
    for prefix in ("REQ", "AC", "RNF", "RN"):
        defs: dict[str, int] = {}
        for l in lines:
            for m in re.finditer(rf"^\s*(?:[-*]|\d+\.)\s+\*\*({prefix}-\d{{3}})\*\*", l):
                defs[m.group(1)] = defs.get(m.group(1), 0) + 1
        for key, count in defs.items():
            if count > 1:
                warnings.append(f"{key} definido {count} vezes como item de lista; verifique duplicidade")

    # --- Placeholders ---------------------------------------------------
    placeholders = [
        m.group(0)
        for m in PLACEHOLDER_RE.finditer(text)
        if not m.group(0).startswith(("<!DOCTYPE", "<!--"))
    ]
    if status == "aprovada" and placeholders:
        errors.append(
            f"status 'aprovada' com {len(placeholders)} placeholder(s) do template "
            f"remanescente(s): {', '.join(placeholders[:5])}"
        )
    elif placeholders:
        warnings.append(
            f"{len(placeholders)} placeholder(s) do template ainda presentes "
            f"(obrigatorio substituir antes de submeter)"
        )

    # --- Saidas ----------------------------------------------------------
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
    sys.exit(main())
