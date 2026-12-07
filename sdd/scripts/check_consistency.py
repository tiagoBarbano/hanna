#!/usr/bin/env python3
"""Verifica a consistência estrutural do kit SDD.

Uso:
    python3 sdd/scripts/check_consistency.py [--root PATH] [--skip-release-checks]

    --root PATH             verifica a árvore em PATH (padrão: raiz do kit);
    --skip-release-checks   ignora VERSION/CHANGELOG (usado pelo instalador em
                            destinos, onde o kit é copiado sem CHANGELOG).

Checagens executadas:
    1. H1 unico por arquivo Markdown (arquivos ponteiro "@..." sao ignorados);
    2. Sem saltos de nivel em headings (ex.: H1 -> H3);
    3. Links internos para .md nao quebrados;
    4. Frontmatter com name e description nos agents canonicos (sdd/agents/);
    5. Frontmatter com description nos workflows (sdd/workflows/*.prompt.md);
    6. Nomenclatura kebab-case em sdd/ (README/AGENTS/CLAUDE/CHANGELOG/LICENSE
       seguem convencao aceita); nenhum nome iniciado por digito;
    7. quality/ generico: definition-of-done.md e code-review.md presentes;
    8. sdd/schemas/sdd-run.schema.json e JSON valido; validate_run.py existe;
    9. sdd/VERSION existe e segue semver (MAJOR.MINOR.PATCH);
    10. CHANGELOG.md existe na raiz e sua ultima versao corresponde ao
        sdd/VERSION.

Sai com codigo 0 quando tudo passa; 1 caso contrario, listando cada violacao.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKIP_DIRS = {".git", "node_modules", "__pycache__", "plugin", "dist", "build"}
# Adaptadores seguem o formato de cada ferramenta (frontmatter proprio, sem
# H1 obrigatorio); continuam cobertos pela verificacao de links internos.
ADAPTER_DIRS = {".github", ".opencode", ".clinerules", ".continue", ".agents"}
NAMING_ALLOWED = {"README", "AGENTS", "CLAUDE", "CHANGELOG", "LICENSE"}
NAMING_RE = re.compile(r"^[a-z][a-z0-9]*(?:[.-][a-z0-9]+)*$")
QUALITY_REQUIRED = ["definition-of-done.md", "code-review.md"]


def is_pointer(lines: list[str]) -> bool:
    for line in lines:
        if line.strip():
            return line.strip().startswith("@")
    return False


def iter_md_files():
    for path in sorted(ROOT.rglob("*.md")):
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        yield path


def read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def fence_aware_headings(lines: list[str]):
    """Yield (lineno, level) de headings fora de blocos de código."""
    infence = False
    for i, line in enumerate(lines):
        if re.match(r"^```", line):
            infence = not infence
            continue
        if infence:
            continue
        m = re.match(r"^(#{1,6})\s", line)
        if m:
            yield i + 1, len(m.group(1))


def frontmatter(lines: list[str]) -> dict[str, str] | None:
    """Retorna o frontmatter YAML simples (chave: valor) ou None."""
    if not lines or lines[0].strip() != "---":
        return None
    meta: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return meta
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if m:
            meta[m.group(1)] = m.group(2).strip().strip("'\"")
    return None


def rel(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def check_version(errors: list[str]) -> None:
    version_path = ROOT / "sdd" / "VERSION"
    try:
        version = version_path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        errors.append("sdd/VERSION: arquivo ausente")
        return
    if not re.match(r"^\d+\.\d+\.\d+$", version):
        errors.append(
            f"sdd/VERSION: '{version}' nao e semver valido (esperado MAJOR.MINOR.PATCH)"
        )
        return

    changelog = ROOT / "CHANGELOG.md"
    if not changelog.is_file():
        errors.append("CHANGELOG.md: ausente na raiz do repositorio")
        return
    match = re.search(r"^## \[(\d+\.\d+\.\d+)\]", changelog.read_text(encoding="utf-8"), re.M)
    if not match:
        errors.append("CHANGELOG.md: nenhuma entrada de versao '## [X.Y.Z]' encontrada")
    elif match.group(1) != version:
        errors.append(
            f"CHANGELOG.md: ultima versao [{match.group(1)}] difere de sdd/VERSION [{version}]"
        )


def check_headings(path: Path, lines: list[str], errors: list[str]) -> None:
    if is_pointer(lines):
        return
    if path.relative_to(ROOT).parts[0] in ADAPTER_DIRS:
        return
    headings = list(fence_aware_headings(lines))
    h1 = [ln for ln, lvl in headings if lvl == 1]
    if len(h1) != 1:
        errors.append(f"{rel(path)}: espera-se 1 H1, encontrados {len(h1)} (linhas {h1[:5]})")
        return
    prev = None
    for ln, lvl in headings:
        if prev is not None and lvl - prev > 1:
            errors.append(f"{rel(path)}:{ln}: salto de nivel H{prev} -> H{lvl}")
        prev = lvl


def check_links(path: Path, lines: list[str], errors: list[str]) -> None:
    infence = False
    for i, line in enumerate(lines):
        if re.match(r"^```", line):
            infence = not infence
            continue
        if infence:
            continue
        for m in re.finditer(r"\]\(([^)\s]+)\)", line):
            target = m.group(1).split("#")[0]
            if not target.endswith(".md"):
                continue
            if target.startswith(("http://", "https://", "mailto:", "/")):
                continue
            resolved = (path.parent / target).resolve()
            if not resolved.exists():
                errors.append(f"{rel(path)}:{i + 1}: link quebrado para {target}")


def check_agents(path: Path, lines: list[str], errors: list[str]) -> None:
    if path.name == "README.md":
        # README de documentacao da pasta, nao e um agente canonico.
        return
    meta = frontmatter(lines)
    if meta is None:
        errors.append(f"{rel(path)}: agent canonico sem frontmatter YAML")
        return
    for campo in ("name", "description"):
        if not meta.get(campo):
            errors.append(f"{rel(path)}: frontmatter sem '{campo}' nao vazio")


def check_workflows(path: Path, lines: list[str], errors: list[str]) -> None:
    meta = frontmatter(lines)
    if meta is None:
        errors.append(f"{rel(path)}: workflow sem frontmatter YAML")
        return
    if not meta.get("description"):
        errors.append(f"{rel(path)}: frontmatter sem 'description' nao vazia")


def check_naming(path: Path, errors: list[str]) -> None:
    if not path.is_relative_to(ROOT / "sdd"):
        return
    stem = path.stem  # remove a primeira extensao (.md)
    if stem in NAMING_ALLOWED:
        return
    if not NAMING_RE.match(stem):
        errors.append(
            f"{rel(path)}: nome fora do padrao kebab-case "
            f"(convencao: minusculas, alfanumerico, hifens; README/AGENTS/CLAUDE/CHANGELOG/LICENSE exceto)"
        )


def main() -> int:
    global ROOT
    parser = argparse.ArgumentParser(description="Verifica a consistência estrutural do kit SDD.")
    parser.add_argument("--root", type=Path, default=None, help="raiz a verificar (padrão: raiz do kit)")
    parser.add_argument(
        "--skip-release-checks",
        action="store_true",
        help="ignora VERSION/CHANGELOG (destinos instalados pelo sdd init)",
    )
    args = parser.parse_args()
    if args.root is not None:
        ROOT = args.root.resolve()

    errors: list[str] = []
    checked = 0

    for path in iter_md_files():
        lines = read_lines(path)
        checked += 1
        check_headings(path, lines, errors)
        check_links(path, lines, errors)

    for path in sorted((ROOT / "sdd" / "agents").glob("*.md")):
        check_agents(path, read_lines(path), errors)

    for path in sorted((ROOT / "sdd" / "workflows").glob("*.prompt.md")):
        check_workflows(path, read_lines(path), errors)

    for path in iter_md_files():
        check_naming(path, errors)

    quality = ROOT / "sdd" / "standards" / "quality"
    for name in QUALITY_REQUIRED:
        if not (quality / name).is_file():
            errors.append(f"sdd/standards/quality/{name}: obrigatorio no quality/ generico")

    run_schema = ROOT / "sdd" / "schemas" / "sdd-run.schema.json"
    try:
        json.loads(run_schema.read_text(encoding="utf-8"))
    except FileNotFoundError:
        errors.append("sdd/schemas/sdd-run.schema.json: arquivo ausente")
    except json.JSONDecodeError as exc:
        errors.append(f"sdd/schemas/sdd-run.schema.json: JSON invalido ({exc})")

    run_validator = ROOT / "sdd" / "schemas" / "validate_run.py"
    if not run_validator.is_file():
        errors.append("sdd/schemas/validate_run.py: arquivo ausente")

    if not args.skip_release_checks:
        check_version(errors)

    if errors:
        for err in errors:
            print(f"ERRO: {err}")
        print(f"\n{len(errors)} violacao(oes) de consistencia em {checked} arquivos Markdown.")
        return 1

    print(f"OK: consistencia verificada em {checked} arquivos Markdown; nenhuma violacao.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
