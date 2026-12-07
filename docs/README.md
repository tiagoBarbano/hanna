# Documentação do workspace

Esta pasta contém documentação e artefatos produzidos para o workspace e suas
demandas. O processo SDD reutilizável e os standards do kit ficam em `sdd/`.

## Organização

- `input/`: fontes recebidas, ainda em triagem ou classificadas antes de serem
  vinculadas à feature.
- `workspace/`: contexto transversal do workspace.
- `domains/<dominio>/<feature>/`: specification, análise, plano, rastreabilidade,
  fontes originais e revisões da feature. Consulte `domains/README.md`.
- `plan/sdd-runs/`: registros de execução SDD (JSON versionado por entrega).

Não misture standards do processo em `docs/`: eles pertencem a `sdd/standards/`.
Mantenha os artefatos da feature juntos e não sobrescreva documentos de outra
feature.
