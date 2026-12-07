---
description: Prepara o plano de implementação derivado da Specification.
---
# SDD Plan


Leia e aplique as [instruções gerais e gates compartilhados](../docs/ai/instructions.md),
incluindo standards, evidências e validação de candidatos do run.

Prepare um plano de implementação para a Specification informada.

Confirme o perfil do run antes de iniciar. Se o perfil for `lightweight`, não produza plano: essa etapa só pode ser dispensada pelo Orchestrator com motivo e evidência. No perfil `full`, use a Specification aprovada como fonte normativa dos requisitos e a Analysis correspondente como mapa de impactos, estado atual e evidências. Não copie nem crie requisitos na Analysis.

Grave o plano em
`docs/domains/<dominio>/<feature>/implementation-plan.md`, conforme
o processo local. Se a Specification ou a Analysis exigida estiver ausente, não
invente informações: informe o bloqueio e as perguntas pendentes.

Confirme a aprovação humana de specification e analysis no run correspondente.
Submeta o plano como `implementationPlan.awaiting_approval` e pare para
aprovação humana. Não inicie `planValidation` enquanto o plano não estiver
`approved`; a validação e uma etapa posterior, com aprovação própria.

Considere:

- arquitetura existente;
- alternativas técnicas viáveis e trade-offs relevantes, com justificativa da
	opção proposta;
- arquivos e componentes afetados;
- padrões do projeto;
- testes necessários;
- riscos;
- riscos, limites, modos de falha e mitigações técnicas, incluindo pendências e
	responsáveis;
- ordem de implementação.

Não implemente nem altere código ou testes nesta etapa.

Specification ou requisito: use o artefato informado pelo usuário. Se estiver
ausente, solicite-o e não invente informações.
