#!/usr/bin/env python3
"""Verifica marcadores de rastreabilidade (SDD:) entre código e specification.

Um marcador é um comentário de código contendo a tag `SDD:` seguida de um ou
mais IDs (REQ-###, RNF-###, RN-###, AC-###), separados por vírgulas e/ou
espaços. A convenção canônica está em sdd/core/lifecycle.md (seção
"Marcadores de Rastreabilidade").

Uso:
    python3 sdd/scripts/check_traceability.py <specification.md> <diretorio> [diretorio...] [--allow-missing]

Regras:
- ID marcado que não aparece na specification é erro.
- REQ-### e AC-### da specification sem nenhum marcador são erro;
  --allow-missing apenas reporta (útil durante a implementação).
- RNF-### e RN-### sem marcador são informativos.
- Imprime uma semente de matriz (ID -> arquivos) para traceability.md.

Sai com código 0 quando tudo passa; 1 caso contrário.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "schemas"))

import validate_specification as vs  # noqa: E402

ID_RE = vs.ID_RE
MARKER_RE = re.compile(r"\bSDD:((?:[\s,]+(?:REQ|RNF|RN|AC)-\d{3})+)")

CODE_EXTS = {
    ".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    ".java", ".kt", ".kts", ".go", ".rs", ".cs", ".php", ".rb",
    ".sql", ".html", ".htm", ".xml", ".vue", ".svelte", ".scala",
    ".c", ".h", ".cpp", ".hpp",
}
SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "dist", "build", "out",
    "target", "coverage", ".venv", "venv", "__pycache__", ".next",
    ".nuxt", ".cache", ".idea", "vendor", "bin", "obj",
}


def rel(path: Path) -> str:
    try:
        return str(path.relative_to(Path.cwd()))
    except ValueError:
        return str(path)


def scan(root: Path) -> dict[str, list[str]]:
    """Mapa ID -> arquivos de código que o marcam."""
    found: dict[str, list[str]] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in CODE_EXTS:
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for marker in MARKER_RE.finditer(text):
            for prefix, num in ID_RE.findall(marker.group(1)):
                ident = f"{prefix}-{num}"
                bucket = found.setdefault(ident, [])
                if rel(path) not in bucket:
                    bucket.append(rel(path))
    return found


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Cruza marcadores SDD: do código com a specification."
    )
    parser.add_argument("specification", type=Path, help="caminho para specification.md")
    parser.add_argument("paths", type=Path, nargs="+", help="diretórios de código a escanear")
    parser.add_argument(
        "--allow-missing",
        action="store_true",
        help="reporta cobertura faltante sem reprovar (útil durante a implementação)",
    )
    args = parser.parse_args()

    if not args.specification.is_file():
        print(f"erro: specification nao encontrada: {args.specification}")
        return 1

    spec_text = args.specification.read_text(encoding="utf-8", errors="replace")
    spec_ids = {f"{prefix}-{num}" for prefix, num in ID_RE.findall(spec_text)}

    found: dict[str, list[str]] = {}
    for root in args.paths:
        if not root.is_dir():
            print(f"erro: diretorio nao encontrado: {root}")
            return 1
        for ident, files in scan(root).items():
            bucket = found.setdefault(ident, [])
            for f in files:
                if f not in bucket:
                    bucket.append(f)

    errors: list[str] = []
    warnings: list[str] = []

    for ident in sorted(set(found) - spec_ids):
        errors.append(f"marcador desconhecido: {ident} em {', '.join(found[ident])}")

    missing = [
        ident
        for prefix in ("REQ", "AC")
        for ident in sorted(i for i in spec_ids if i.startswith(prefix + "-"))
        if ident not in found
    ]
    for ident in missing:
        if args.allow_missing:
            warnings.append(f"{ident} sem marcador em codigo/testes")
        else:
            errors.append(f"{ident} sem marcador em codigo/testes")

    informational = [
        ident
        for prefix in ("RNF", "RN")
        for ident in sorted(i for i in spec_ids if i.startswith(prefix + "-"))
        if ident not in found
    ]

    print("semente da matriz (traceability.md):")
    if found:
        for ident in sorted(found):
            print(f"  {ident}: {', '.join(found[ident])}")
    else:
        print("  (nenhum marcador SDD: encontrado)")
    if informational:
        print("informativo (sem marcador obrigatorio):")
        for ident in informational:
            print(f"  {ident}")
    for warning in warnings:
        print(f"aviso: {warning}")
    for error in errors:
        print(f"erro: {error}")

    if errors:
        print(f"reprovado: {len(errors)} erro(s)")
        return 1
    if warnings:
        print(f"aprovado com {len(warnings)} aviso(s)")
    else:
        print("ok: marcadores consistentes com a specification")
    return 0


if __name__ == "__main__":
    sys.exit(main())
