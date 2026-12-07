# Schemas SDD

O contrato normativo do registro de execução está em
[`sdd/core/governance.md`](../core/governance.md), o schema JSON operacional
em [sdd-run.schema.json](./sdd-run.schema.json) e o validador em
[validate_run.py](./validate_run.py). O kit não depende de plugin: os agentes
mantêm os runs diretamente e validam com o script abaixo.

```bash
python3 sdd/schemas/validate_run.py docs/plan/sdd-runs/<run-id>.json
```

## Specification

O contrato mínimo estrutural de uma specification está em
[specification.schema.md](./specification.schema.md), com o validador
operacional [validate_specification.py](./validate_specification.py):

```bash
python3 sdd/schemas/validate_specification.py docs/domains/<dominio>/<feature>/specification.md
```

Use-o antes de submeter uma specification para aprovação (`awaiting_approval`)
e na etapa de revisão. O validador checa estrutura, cabecalho de metadados,
identificadores `REQ-###`/`AC-###` e matriz de rastreabilidade; não substitui a
aprovação humana nem registra nada no run.

## Testes de regressão

[`testdata/minimal-valid-specification.md`](./testdata/minimal-valid-specification.md)
é uma specification fixture mínima e válida; o CI
sempre passe e que o template `sdd/templates/specification.md` sempre falhe
(escolhas pendentes). Para verificar a consistência estrutural geral do kit,
rode [`sdd/scripts/check_consistency.py`](../scripts/check_consistency.py).

