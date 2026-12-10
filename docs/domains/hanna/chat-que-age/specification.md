# Specification — Chat que age: propostas de ações com aprovação

- **Run:** `chat-que-age`
- **Status:** aprovada (gate `specification`, Tiago Ventura, 2026-12-09)
- **Data:** 2026-12-09
- **Domínio:** hanna / chat
- **Relacionado:** origem e infraestrutura em
  `docs/domains/hanna/chat-que-age/background.md`; backlog em
  `docs/domains/hanna/backlog.md`

## 1. Contexto

O chat da HANNA já sustenta conversa com contexto persistente e memória
semântica (REQ-004/005 do MVP). Faltava transformá-lo em assistente que
**propõe ações reais**: hoje o usuário precisa sair do chat para criar
agendamentos, tarefas ou cadastrar sites.

Infraestrutura existente e reutilizada (nenhuma recriada):

- aprovações por operação (`features/approvals`);
- serviços de agendamentos, tarefas e sites;
- atividades/auditoria.

## 2. Objetivo

Permitir que, a partir da conversa, a HANNA proponha ações estruturadas
e o usuário as aprove (ou recuse) em um clique — mantendo o princípio
de que **nenhuma ação é executada sem aprovação explícita**.

## 3. Requisitos

### REQ-040 — Proposta de ação no chat

- Ao concluir um turno, a HANNA pode emitir **zero ou mais propostas de
  ação**, cada uma com: tipo de ação, parâmetros estruturados e
  justificativa curta (o porquê, derivado da conversa);
- a detecção de proposta é feita pelo modelo local no fluxo normal do
  turno (sem serviço externo adicional);
- propostas são exibidas no chat como **cartões de proposta** (tipo,
  parâmetros legíveis, justificativa) com ações "Aprovar" e "Recusar".

### REQ-041 — Tipos de ação da v1 (lista fechada)

A v1 suporta exclusivamente:

1. `criar_agendamento` — título, instruções, cron, timezone, site
   externo opcional (validados pelos regras vigentes de agendamentos,
   incluindo opt-in externo e allowlist);
2. `criar_tarefa` — título, descrição, prioridade e prazo opcionais;
3. `cadastrar_site` — nome e URL (validados pelas regras vigentes de
   `https://` + SSRF guard de `external_sites`).

Lista fechada: qualquer outro tipo sugerido pelo modelo é **descartado**
com registro, nunca executado (defesa em profundidade contra proposta
fora de escopo).

### REQ-042 — Aprovação explícita antes da execução

- Toda proposta gera uma solicitação de aprovação (reutilizando
  `features/approvals`); a ação só é executada após aprovação do
  usuário;
- recusa encerra a proposta sem efeito colateral, com registro;
- aprovação/recusa é registrada em atividades/auditoria, incluindo o
  payload da proposta (parametros já validados);
- propostas expiram: não aprovadas dentro de um prazo (default proposto:
  24 h — QO-017), são canceladas automaticamente.

### REQ-043 — Validação e isolamento da execução

- Na aprovação, os parâmetros da proposta são **revalidados** pelos
  serviços de destino (regras vigentes de cada feature) — proposta
  malformada ou que viole regra vigente falha com erro claro, sem
  efeito parcial;
- a execução usa os serviços existentes (mesmo código dos formulários
  da UI), garantindo paridade de comportamento e auditoria;
- erro na execução é reportado no chat (mensagem do turno) e registrado
  em atividades.

### REQ-044 — Sem execução autônoma e sem egress novo

- Nenhuma proposta é executada automaticamente, mesmo para "ações
  simples" — aprovação é sempre humana (RN local-first);
- a feature não adiciona rede nova: agendamentos criados seguem as
  regras de opt-in/allowlist vigentes; `comando_local` permanece fora
  (dormente até F-01/F-02);
- propostas nunca contêm segredos nem corpo de conteúdo externo.

## 4. Requisitos não funcionais

### RN-022 — Interpretação exclusivamente local

Detecção de proposta, parâmetros e justificativa gerados apenas pelo
modelo local (llama-server); nenhum conteúdo do chat sai da máquina.

### RN-023 — Desempenho e UX do turno

- A detecção de propostas não pode degradar perceptivelmente o streaming
  do turno (resposta já exibida enquanto a análise de proposta roda, ou
  análise na mesma geração com parse estruturado — decisão na
  implementação, critério: TTFT do turno não piora de forma perceptível);
- propostas chegam no máximo X por turno (default proposto: 2 — QO-018)
  para não poluir a conversa.

## 5. Critérios de aceitação

### AC-056

Dado um pedido de criação de agendamento dito no chat, quando o turno
termina, então aparece um cartão de proposta com tipo, parâmetros e
justificativa; após "Aprovar", o agendamento existe com os mesmos
dados/campos que a criação pelo formulário e há registro em atividades.

### AC-057

Dada uma proposta recusada, então nenhuma ação é criada/alterada e a
recusa fica registrada.

### AC-058

Dado um tipo de ação fora da lista fechada sugerido pelo modelo, então
nada é executado e o descarte é registrado.

### AC-059

Dado um turno sem intenção de ação, então nenhuma proposta é gerada
(sem falso positivo que exija aprovação desnecessária).

## 6. Fora de escopo

- `comando_local` e qualquer execução de código/comando (F-01/F-02);
- aprovação automática ou "confiar sempre" (decisão futura do PO);
- propostas com efeitos em cadeia (uma proposta que cria outra);
- edição de registros existentes (apenas criação na v1);
- novos tipos de ação (evolução futura com nova specification).

## 7. Questões em aberto

| ID | Questão | Responsável |
|----|---------|-------------|
| QO-017 | Prazo de expiração de proposta não aprovada: 24 h ok? | PO |
| QO-018 | Máximo de propostas por turno: 2 ok? | PO |
| QO-019 | Confirma os três tipos de ação da v1 (agendamento, tarefa, site)? Algum outro urgente? | PO |

## 8. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Rascunho inicial a partir de `background.md` (escolha do PO no roadmap) | Agente SDD |
