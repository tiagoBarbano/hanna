# Specification — Dashboard: última execução dos agendamentos

- **Run:** `dashboard-ultima-execucao`
- **Status:** aprovada (gate `specification`, Tiago Ventura, 2026-12-09)
- **Data:** 2026-12-09
- **Domínio:** hanna / dashboard

## 1. Contexto e origem

A demanda veio de teste manual pelo Product Owner (2026-12-09): após uma
execução de agendamento concluir, o resultado (resumo da análise) só é
visível clicando no agendamento em `/schedules` ou no feed de atividades.
O PO avaliou como "muito ruim" não ver o resultado e pediu: **"seria legal
a última execução ficar no dashboard"**.

## 2. Objetivo

Exibir no dashboard as **últimas execuções de agendamentos concluídas**,
com o resumo de cada uma, para que o usuário veja o resultado sem sair do
dashboard.

## 3. Requisitos

### REQ-028 — Dashboard exibe últimas execuções

O dashboard passa a exibir um card/lista com as últimas execuções de
agendamentos já concluídas (status `CONCLUIDA`, mais recentes primeiro),
mostrando:

- título do agendamento;
- resumo (`result.summary`) truncado com tooltip/expand para o texto
  completo;
- horário da conclusão.

Limite inicial: **5 execuções mais recentes**. Execuções `FALHOU` não são
exibidas neste card (o status de falha permanece visível no histórico de
agendamentos e no feed de atividades).

### REQ-029 — Link para o detalhe

Cada item do card navega para `/schedules` (o agendamento correspondente),
mantendo o dashboard como visão resumida e a página de agendamentos como
fonte de detalhes.

## 4. Requisitos não funcionais

### RNF-006 — Reuso de API existente

A leitura usa os endpoints já existentes (lista de agendamentos + execuções
por agendamento, ou agregação equivalente já exposta); nenhuma nova regra
de acesso — o dashboard respeita a autenticação de sessão vigente.

### RNF-007 — Desempenho e degradação graciosa

O card não pode atrasar o carregamento do dashboard: falha na busca das
execuções não impede a renderização das demais seções (o card mostra
estado vazio/erro próprio).

## 5. Critérios de aceitação

### AC-041

Dado um agendamento com ao menos uma execução `CONCLUIDA`, quando o
usuário abre o dashboard, então o card de últimas execuções lista a
execução com título do agendamento, resumo e horário de conclusão.

### AC-042

Dado o limite de 5 execuções concluídas mais recentes, quando há mais de
5, então o card exibe exatamente as 5 mais recentes.

### AC-043

Dado que a busca das execuções falha, quando o dashboard carrega, então as
demais seções renderizam normalmente e o card exibe estado de erro/vazio
sem quebrar a página.

## 6. Fora de escopo

- Gráficos/histórico de tendências (possível evolução futura).
- Execuções `FALHOU` no card (decisão inicial; reavaliar se o PO pedir).
- Alterações no contrato da API de agendamentos além do necessário para
  alimentação do card (se necessária, avaliar endpoint dedicado na
  specification/analysis).

## 7. Questões em aberto

| ID | Questão | Responsável |
|----|---------|-------------|
| QO-011 | O card deve mesclar execuções de todos os agendamentos (ordenadas por conclusão) ou listar por agendamento? **Respondida:** mesclado, mais recente primeiro — adotado no plano aprovado pelo PO (gate `implementationPlan`, 2026-12-09). | PO |
| QO-012 | Falhas devem aparecer no card com destaque, ou ficar de fora? **Respondida:** ficam de fora (proposta adotada) — aprovado no plano pelo PO (gate `implementationPlan`, 2026-12-09). | PO |

## 8. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Rascunho inicial da specification a partir da demanda do PO | Agente SDD |
