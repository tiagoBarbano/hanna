# Registros de execução SDD

Esta pasta contém os registros `sdd-runs/<run-id>.json`, mantidos diretamente
pelos agentes conforme `sdd/core/governance.md`. Os demais artefatos da
execução ficam agrupados em `docs/domains/<dominio>/<feature>/`.

Ao criar ou alterar um run, siga o contrato canônico e valide com
`python3 sdd/schemas/validate_run.py docs/plan/sdd-runs/<run-id>.json`.
