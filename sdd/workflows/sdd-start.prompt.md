---
description: 'Inicia ou retoma o processo SDD para um requisito.'
---
# SDD Start


Leia e aplique as [instruções gerais e gates compartilhados](../docs/ai/instructions.md),
incluindo standards, evidências e validação do run com `sdd/schemas/validate_run.py`.

Inicie ou retome o processo SDD para o requisito informado.

O requisito pode vir de um documento, PDF, card do Jira ou conteúdo fornecido pelo usuário. Considere somente fontes realmente acessíveis e informe quando não puder ler um arquivo ou consultar o Jira. Jira pode ser fonte de requisitos; não copie IDs/status/histórias para o registro SDD.

O registro de execução é um JSON versionado mantido diretamente por você, conforme
`sdd/core/governance.md`. Não há plugin nem chave de configuração: crie ou retome o
run no fluxo abaixo e valide o arquivo a cada alteração.

Para iniciar uma demanda nova ou retomar uma execução:

1. Leia `sdd/core/lifecycle.md`, `sdd/core/governance.md` e `sdd/agents/sdd-prd-writer.md`.
2. Crie ou retome `docs/plan/sdd-runs/<run-id>.json`. Se o run-id não foi fornecido, gere um identificador slug único com projeto, demanda e data; nunca use Jira key. Em run novo, inicialize as nove etapas como `not_started` e registre no `history` a primeira transição para `specification.in_progress`.
3. Antes de alterar um run existente, execute `python3 sdd/schemas/validate_run.py docs/plan/sdd-runs/<run-id>.json`. Se falhar, pare e peça um checkpoint válido; não reordene nem repare o histórico por inferência. Depois de cada alteração, valide novamente e só siga se o contrato for atendido.
4. Localize a specification funcional relacionada e confirme se está aprovada e cobre a demanda.
5. Se o pedido for explicitamente recuperar o comportamento atual, delegue ao `SDD Reverse Agent` antes do PRD Writer. Produza baseline `as-is`, vincule evidências ao run, marque `specification.awaiting_approval` para revisão de fidelidade e pare. Após confirmação humana, registre `approved` com `reason` indicando aprovação somente de fidelidade; isso não aprova comportamento futuro nem autoriza implementação.
6. Para comportamento desejado sem specification aprovada/suficiente, use o papel **PRD Writer** de `sdd/agents/sdd-prd-writer.md`: `in_progress` durante redação, `awaiting_approval` ao submeter e pause até aprovação humana. Nunca derive requisito `to-be` apenas de código/testes.
7. Se existir specification funcional aprovada e suficiente, reutilize-a; não invoque PRD Writer nem Reverse Agent sem necessidade.
8. Somente após specification `to-be` aprovada e suficiente, delegue Analysis ao `SDD Analysis Agent`, informando run-id e fontes disponíveis.
	Aguarde aprovação da análise antes de planejar; aguarde
	`implementationPlan.approved` antes de iniciar `planValidation` e
	`planValidation.approved` antes de implementar.
9. Atualize run/history em transições observadas, informe o próximo passo e não implemente código automaticamente.

Se já existir uma execução/análise, confirme que corresponde à mesma demanda e às fontes atuais antes de reutilizar ou atualizar. Não sobrescreva registros de outra demanda. A aprovação é sempre humana; não infira `approved` pela existência de arquivos.

Requisito: use a demanda informada pelo usuário. Se não estiver disponível,
solicite-a antes de prosseguir.

Run ID existente: use o identificador informado pelo usuário. Se não houver,
crie um run conforme o processo SDD.
