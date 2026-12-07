# Scripts SDD

Verificações automáticas do kit. Rode localmente antes de propor alterações:

```bash
python3 sdd/scripts/check_consistency.py
```

## check_consistency.py

Verifica a consistência estrutural de todo o repositório:

1. **H1 único** por arquivo Markdown (arquivos ponteiro `@...`, como
   `CLAUDE.md`, e adaptadores de ferramentas são exceções legítimas);
2. **Sem saltos de nível** em headings (ex.: `H1` → `H3`);
3. **Links internos** para `.md` não quebrados (incluindo os adaptadores);
4. **Frontmatter** com `name` e `description` nos agents canônicos
   (`sdd/agents/`) e `description` nos workflows (`sdd/workflows/*.prompt.md`);
5. **Nomenclatura** kebab-case em `sdd/` (`README`, `AGENTS`, `CLAUDE`,
   `CHANGELOG` e `LICENSE` seguem convenção aceita; nenhum nome iniciado por
   dígito);
6. **`quality/` genérico**: `definition-of-done.md` e `code-review.md`
   presentes em `sdd/standards/quality/`;
7. **`sdd/schemas/sdd-run.schema.json`**: JSON válido;
   `sdd/schemas/validate_run.py` presente;
8. **`sdd/VERSION`**: existe e segue semver (`MAJOR.MINOR.PATCH`);
9. **`CHANGELOG.md`**: existe na raiz e sua última entrada de versão
   (`## [X.Y.Z]`) corresponde ao `sdd/VERSION`.

Sai com código `0` quando tudo passa; `1` listando cada violação.

## Versionamento

O kit segue [Versionamento Semântico](https://semver.org/lang/pt-BR/):
Keep a Changelog). Ao mudar a versão, atualize `sdd/VERSION` **e** adicione a
entrada correspondente no changelog — o verificador falha se as duas
divergirem.

## CI

este verificador e os testes de regressão dos validadores de schemas
([`sdd/schemas/`](../schemas/README.md)):

- a specification fixture
  [`sdd/schemas/testdata/minimal-valid-specification.md`](../schemas/testdata/minimal-valid-specification.md)
  deve passar (código `0`);
- o template `sdd/templates/specification.md` deve falhar (código `1`), por
  conter escolhas pendentes de `status` e `perfil de uso`;
- o run fixture [`sdd/schemas/testdata/minimal-valid-run.json`](../schemas/testdata/minimal-valid-run.json)
  deve passar no validador de runs `validate_run.py` (código `0`).
