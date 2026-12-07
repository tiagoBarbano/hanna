---
description: 'Cria, atualiza ou revisa uma Specification seguindo o SDD existente.'
---
# SDD Specification


Siga o [papel canônico do SDD Specification Agent](../agents/sdd-specification.agent.md)
e as [instruções gerais e gates compartilhados](../docs/ai/instructions.md).

Execute somente a atividade de Specification solicitada, diretamente ou por
delegação do SDD Orchestrator. Não inicie etapas posteriores.

## Entrada

Use a demanda e as fontes informadas pelo usuário. Se faltarem, solicite-as.
Classifique a atividade como:

- **Criação ou atualização:** aplique o papel PRD Writer para requisito bruto sem
  specification aprovada suficiente. Registre `in_progress` e, ao submeter o
  documento, `awaiting_approval`; pare para aprovação humana.
- **Revisão:** avalie consistência, completude, rastreabilidade e conformidade.
  Não altere a specification sem autorização explícita.

## Execução

1. Confirme o domínio, a feature e se a specification pertence a mesma demanda.
2. Consulte `sdd/core/lifecycle.md`, `sdd/core/governance.md`, as specifications
   relacionadas e os standards aplicáveis. Inicialize novos artefatos a partir
   dos templates em `sdd/templates/`.
3. Respeite o estado real de `specification` no run correspondente.
4. Identifique ambiguidades e interrompa somente as atividades dependentes;
   não invente requisitos nem converta esclarecimentos parciais em aprovação.
5. Preserve as fontes, atualize somente os artefatos da demanda e não implemente código.
6. Antes de submeter, valide o contrato estrutural com
   `python3 sdd/schemas/validate_specification.py <caminho/specification.md>`
   (contrato em `sdd/schemas/specification.schema.md`) e corrija as violacoes;
   o validador não substitui a aprovação humana.

## Saída

Apresente o caminho do artefato, as fontes usadas, as lacunas ou decisões
pendentes e o estado real do gate. Uma specification submetida fica em
`awaiting_approval`; não declare `approved` sem confirmação humana explícita.
