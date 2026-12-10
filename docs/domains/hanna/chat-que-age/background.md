# Chat que age — registro de origem (backlog priorizado)

Feature escolhida pelo PO (Tiago Ventura, 2026-12-09) como primeira
prioridade do roadmap pós-`codeReview` (ver
`docs/domains/hanna/backlog.md`).

## Origem da demanda

Roadmap discutido após a entrega das features até `codeReview`. A
sugestão inicial era "memória ativa no chat", mas verificação no código
mostrou que **já existe** (REQ-004/005 do MVP: busca semântica por
embeddings injetada no prompt em
`features/conversations/service.py::build_context`). A prioridade passou
a ser **chat que age**: transformar a conversa em propostas de ações
reais, com o controle de aprovação que já existe.

## Infraestrutura já disponível (verificada no código)

- **Chat:** turnos em streaming com contexto (histórico + memória),
  métricas e persistência (`features/chat`, `features/conversations`);
- **Aprovações por operação:** fluxo completo de solicitação/aprovação
  (`features/approvals`), já usado pelo `CommandService`;
- **Serviços de domínio:** criação de agendamentos
  (`features/schedules`), tarefas (`features/tasks`) e cadastro de sites
  (`features/external_sites`);
- **Comando local:** `CommandService` com permissão + aprovação + sandbox
  existe, porém **dormante** até a resolução de F-01/F-02 — nesta feature
  ele permanece fora do escopo das propostas.

## Hipótese inicial (a validar na specification)

O modelo local, ao perceber que o usuário quer uma ação, emite uma
**proposta estruturada** (tipo de ação + parâmetros). A proposta vira uma
solicitação de aprovação; só após aprovação explícita do usuário a ação
é executada pelos serviços existentes, com registro em atividades/
auditoria. Nenhuma ação é executada sem aprovação.
