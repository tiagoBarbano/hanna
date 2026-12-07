# Templates SDD

Modelos para inicializar os documentos do workspace e os artefatos de cada
etapa do SDD. Copie o template aplicável para o destino indicado e substitua
os placeholders `<...>`.

## Documentos do workspace

| Template | Destino | Quando usar |
|----------|---------|-------------|
| [workspace-context.md](./workspace-context.md) | `docs/workspace/workspace-context.md` | Inicialização do workspace, antes da primeira demanda. |

## Artefatos por etapa

| Template | Destino | Etapa |
|----------|---------|-------|
| [specification.md](./specification.md) | `docs/domains/<dominio>/<feature>/specification.md` | Etapa 0 — Specification |
| [analysis.md](./analysis.md) | `docs/domains/<dominio>/<feature>/analysis.md` | Etapa 1 — Análise |
| [implementation-plan.md](./implementation-plan.md) | `docs/domains/<dominio>/<feature>/implementation-plan.md` | Etapa 2 — Planejamento |
| [traceability.md](./traceability.md) | `docs/domains/<dominio>/<feature>/traceability.md` | Etapa 6 — Rastreabilidade |
| [independent-review.md](./independent-review.md) | `docs/domains/<dominio>/<feature>/reviews/<run-id>-independent-review.md` | Etapa 7 — Revisão independente pré-PR |

## Registro de execução

| Template | Destino | Quando usar |
|----------|---------|-------------|
| [run-skeleton.json](./run-skeleton.json) | `docs/plan/sdd-runs/<run-id>.json` | Início de uma entrega. |

O esqueleto e apenas um ponto de partida ilustrativo: os valores devem ser
substituidos por dados reais e o arquivo final deve ser validado com
`python3 sdd/schemas/validate_run.py`, respeitando `sdd/core/governance.md`.
Nunca mantenha placeholders no arquivo persistido.

## Regras de uso

- Os templates definem a **estrutura mínima**; o conteúdo permanece sob
  responsabilidade de quem produz o artefato (papel PRD Writer, Analysis
  Agent, Implementation e demais).
- O template [specification.md](./specification.md) atende ao contrato de
  [sdd/schemas/specification.schema.md](../schemas/specification.schema.md);
  valide com `python3 sdd/schemas/validate_specification.py` antes de submeter
  para aprovação.
- Se uma seção do template não se aplicar, registre a justificativa em vez de
  omiti-la silenciosamente.
- O contrato normativo dos artefatos está em `sdd/core/lifecycle.md` e
  `sdd/core/governance.md`; em caso de conflito, prevalece o core.
