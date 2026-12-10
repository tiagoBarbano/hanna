# Specification — Dashboard orientado a post-its (mural completo)

- **Run:** `dashboard-mural-postits`
- **Status:** aprovada (gate `specification`, Tiago Ventura, 2026-12-09)
- **Data:** 2026-12-09
- **Domínio:** hanna / dashboard
- **Relacionado:** evolução visual das features `dashboard-ultima-execucao`
  (REQ-028/029) e `dashboard-execucoes-postits` (REQ-030/031/032).

## 1. Contexto e origem

O PO pediu: **"Gostaria q a tela de dash fosse orientada a post-its.
seria possivel?"** (2026-12-09). Em alinhamento, o PO escolheu:

1. **Parede de post-its**: a tela inteira vira um mural — seções (atividades,
   tarefas, notificações, agentes, execuções) como rótulos/grupos e cada
   item como um post-it solto, com rotações e cores;
2. **Falhas no mural**: execuções FALHOU aparecem como post-it destacado em
   tom de alerta — **decisão nova do PO, que substitui a QO-012 anterior**
   (spec `dashboard-ultima-execucao`, que mantinha falhas fora do card).

## 2. Objetivo

Transformar o dashboard de uma grade de cards listados em um **mural de
post-its**, mantendo as mesmas informações, o mesmo contrato de autenticação
e a mesma fonte de dados (`GET /api/v1/dashboard`), com uma adição
necessária ao contrato para suportar o destaque de falhas.

## 3. Requisitos

### REQ-033 — Dashboard como mural de post-its

O dashboard passa a ser orientado a post-its:

- a **saudação contextual** vira um post-it de destaque (maior, no topo do
  mural);
- cada **seção** (atividades em andamento, tarefas prioritárias,
  notificações, agentes ativos, últimas execuções) vira um **grupo com
  rótulo** (título da seção) contendo os itens como **post-its individuais**;
- post-its mantêm a linguagem visual já estabelecida: fundo pastel (tons
  saturados `*-200`), rotação leve determinística (≤ 2°), sombra suave,
  fita adesiva decorativa e hover que endireita;
- seções sem itens exibem o rótulo com estado vazio discreto (o grupo
  permanece visível para preservar a estrutura informada do dashboard —
  REQ-013 continua válida);
- o mural é navegável por rolagem natural; não há abas nem ocultação de
  seções.

### REQ-034 — Conteúdo dos post-its por tipo

Cada tipo de item vira um post-it com conteúdo adaptado (mantendo o que já
é exibido hoje):

- **Atividade**: tipo/kind, resumo, status e horário;
- **Tarefa**: título, prioridade (badge/dispositivo visual), prazo quando
  houver;
- **Notificação**: mensagem e horário;
- **Agente**: nome, status da execução e link/contexto já existentes;
- **Execução de agendamento**: título do agendamento, resumo (quebra de
  linha, sem truncar — decisão do PO em 2026-12-09) e horário; clique
  continua navegando para `/schedules` (REQ-029).

Clique em post-its que hoje navegam mantém o destino; post-its puramente
informativos (notificação, agente, atividade) não ganham navegação nova
(nada de telas inexistentes).

### REQ-035 — Execução falhou destacada (muda comportamento anterior)

Execuções **FALHOU** passam a integrar o mural:

- o contrato `recent_schedule_runs` passa a incluir `FALHOU` (mesmo limite
  de 5 mais recentes, ordenados por conclusão, mais recentes primeiro);
- o contrato ganha campo **aditivo** `status` (ex.: `CONCLUIDA`, `FALHOU`)
  em cada item, sem remover campos existentes;
- no front, post-it de falha usa **tom de alerta** (ex.: paleta de
  alerta/vermelho-rosa coerente com a direção visual) e exibe o status de
  forma visível; resumo de falha usa a mensagem/erro já persistidos ou o
  texto padrão "Execução não concluída";
- `CANCELADA` e execuções pendentes **continuam fora** do mural.

## 4. Requisitos não funcionais

### RNF-009 — Aditividade e acesso

- Nenhuma mudança de autenticação/autorização do dashboard (mantém
  `AuthMiddleware` global);
- Toda mudança de contrato é **aditiva** (campo novo `status`); consumidores
  antigos continuam funcionando;
- Desempenho mantém a degradação graciosa existente (RNF-007 da spec
  anterior): falha na consulta de execuções não derruba as demais seções —
  o grupo "Últimas execuções" fica vazio e o restante do mural renderiza.

### RNF-010 — Acessibilidade e legibilidade no mural

- Texto escuro fixo sobre fundos pastéis (mesmo critério da correção R-01
  da revisão anterior): contraste ≥ 4,5:1 (AA) em tema claro **e** escuro;
- rotação não prejudica leitura nem focagem; elementos clicáveis permanecem
  `<button>`/`<a>` focáveis com `data-testid`;
- `prefers-reduced-motion` neutraliza transições e rotações de hover;
- rótulos das seções permanecem como cabeçalhos (hierarquia semântica
  preservada).

## 5. Critérios de aceitação

### AC-047

Dado o dashboard, quando o usuário o abre, então a saudação e os itens de
todas as seções aparecem como post-its (pastel, rotação leve, sombra)
agrupados sob os rótulos das seções, em página rolável.

### AC-048

Dado um agendamento com execução FALHOU recente, quando o usuário abre o
dashboard, então essa execução aparece como post-it em tom de alerta com o
status visível, integrada às 5 mais recentes por conclusão.

### AC-049

Dado um post-it clicável (execução), quando o usuário o clica, então navega
para `/schedules` (comportamento preservado).

### AC-050

Dado o dashboard no tema escuro, quando o usuário o abre, então todos os
post-its mantêm texto legível (contraste AA medido) e a página não quebra.

### AC-051

Dado o dashboard com falha na consulta de execuções, quando o usuário o
abre, então o mural continua renderizando as demais seções (degradação
graciosa) e o grupo "Últimas execuções" fica com estado vazio.

## 6. Fora de escopo

- Novas rotas, novas telas ou navegação extra;
- Edição/criação de post-its (o mural é leitura; interação de escrita
  permanece nas telas de origem);
- Mudanças em agendamentos/tarefas além do ponto de REQ-035 (inclusão de
  FALHOU + campo `status`);
- Fonte manuscrita nova (mantém-se tipografia do projeto).

## 7. Questões em aberto

| ID | Questão | Responsável |
|----|---------|-------------|
| QO-014 | Ordem dos grupos no mural: proposta é manter a ordem informacional atual (saudação → atividades → tarefas → notificações → agentes → execuções). O PO quer outra ordem/destaque (ex.: tarefas primeiro)? **Respondida:** sem objeção registrada na aprovação da spec e do plano (2026-12-09); ordem atual mantida. | PO |

## 8. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Rascunho inicial a partir da demanda do PO (mural completo + falhas destacadas; QO-012 anterior substituída) | Agente SDD |