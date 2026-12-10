# Specification — Digest diário no mural

- **Run:** `digest-diario-mural`
- **Status:** rascunho (gate `specification` pendente)
- **Data:** 2026-12-10
- **Domínio:** hanna / dashboard
- **Relacionado:** backlog em `docs/domains/hanna/backlog.md` (item #1);
  reusa o mural de post-its (`dashboard-mural-postits`, REQ-033..035) e a
  inferência local vigente (`InferenceClient`, RN-024).

## 1. Contexto

O mural de post-its já exibe as seções do dia (atividades em andamento,
tarefas prioritárias, notificações, agentes ativos, últimas execuções) e
uma saudação contextual como post-it de destaque. O PO priorizou no
backlog (2026-12-09): **"Digest diário no mural — resumo local das
atividades/execuções/notificações do dia como post-it de destaque; reusa
o padrão visual do mural e a inferência local"** (esforço estimado: baixo).

A ideia é transformar o post-it de saudação (ou um post-it vizinho de
destaque) em um **digest do dia**: um parágrafo curto gerado **localmente**
pelo modelo, resumindo o que aconteceu/está acontecendo — execuções
concluídas e falhas, notificações, atividades em andamento e tarefas do
dia — para o usuário bater o olho e saber o estado do sistema.

## 2. Objetivo

Adicionar ao mural um **post-it de digest diário** gerado por inferência
local (nenhum egress externo), com conteúdo derivado exclusivamente dos
dados já persistidos do dia (execuções de agendamentos, atividades,
notificações, tarefas), degradando graciosamente quando a inferência
local não estiver disponível.

## 3. Requisitos

### REQ-049 — Post-it de digest diário no mural

O mural ganha um post-it de **destaque** (mesma linguagem visual do
post-it de saudação: maior, pastel, rotação leve determinística) com o
digest do dia:

- título do post-it: "Resumo do dia" (data por extenso opcional);
- corpo: resumo curto (≤ 600 caracteres) gerado pelo modelo local a
  partir dos dados do dia;
- o post-it de saudação **permanece** (decisão default QO-001; o digest
  é um post-it novo de destaque, não substitui a saudação);
- o digest é **somente leitura** no mural (não abre modal nem navega).

### REQ-050 — Fonte dos dados do digest

O resumo usa apenas dados locais já persistidos, do **dia corrente**
(fuso do servidor):

- execuções de agendamentos do dia (`CONCLUIDA`/`FALHOU`, com títulos);
- atividades do dia (`activities`, por kind/resumo/status);
- notificações do dia;
- tarefas com prazo no dia (`due_date` = hoje) e tarefas prioritárias
  abertas;
- propostas de ação do dia (quando houver, sem conteúdo sensível).

Nenhum dado externo entra no prompt (RN local-first: inferência 100 %
local, sem egress — coerente com RN-024 vigente e o princípio
local-first do produto).

### REQ-051 — Geração e atualização

- O digest é gerado por um **job do worker** (`digest_daily`), disparado
  por agendamento interno (default: a cada hora, regenerando o digest do
  dia corrente — decisão default QO-002; simples e sem relógio de
  calendário novo);
- o resultado é **persistido** (tabela própria `daily_digests` com
  unicidade por data, ou coluna no registro equivalente) com status
  (`CONCLUIDA`/`FALHOU`) e horário de geração;
- o dashboard passa a expor o digest do dia via campo **aditivo** no
  contrato `GET /api/v1/dashboard` (ex.: `digest: {status, content,
  generated_at} | null`);
- quando não há digest para o dia (ainda não gerado ou falhou), o campo
  vem `null` e o post-it de digest **não aparece** (o mural não quebra).

### REQ-052 — Degradação graciosa

Se a inferência local falhar (modelo fora, timeout):

- o job registra a falha (atividade + log, sem conteúdo do prompt com
  dados do usuário em log — apenas metadados);
- o digest persistido fica com status `FALHOU` e conteúdo nulo;
- na próxima execução horária o job tenta regenerar;
- o mural continua funcionando normalmente sem o post-it (RNF vigente
  de degradação graciosa do dashboard).

### REQ-053 — Conteúdo seguro e auditável

- O prompt de geração recebe apenas **metadados/resumos** dos itens do
  dia (títulos, kinds, statuses, horários) — nunca corpo de conteúdo
  externo (ex.: resultado de consultas web), jamais segredos;
- A geração é auditável (atividade `digest_daily` + auditoria), sem
  criar agendamentos/tarefas/sites (guard RN-012 vigente — o job não
  cria nada além do próprio registro de digest);
- O digest gerado **não** é tratado como conteúdo externo: é derivado de
  dados locais do sistema; ainda assim, entra no prompt do modelo como
  dados (mesmo padrão de delimitadores quando aplicável).

## 4. Requisitos não funcionais

### RNF-011 — Desempenho e custo local

- A geração usa `complete` (não streaming) com prompt curto e
  `max_tokens` limitado (~300); não bloqueia o dashboard (leitura do
  contrato é barata; geração é assíncrona no worker);
- Falha de inferência nunca afeta o carregamento das demais seções;
- Inferência 100 % local (mesmo cliente do chat/agendamentos).

### RNF-012 — Acessibilidade e linguagem visual

- O post-it de digest segue RNF-010 da spec do mural: contraste AA em
  tema claro e escuro, `prefers-reduced-motion` neutraliza rotação/
  transições, foco preservado;
- Texto do digest com quebra de linha adequada (sem truncamento);
- `data-testid` para teste (`dashboard-digest`).

## 5. Critérios de aceitação

### AC-064

Dado o sistema com execuções/notificações/atividades do dia, quando o
job `digest_daily` roda, então um digest é persistido para o dia
corrente e o mural exibe o post-it "Resumo do dia" com o conteúdo.

### AC-065

Dado o contrato `GET /api/v1/dashboard` com digest do dia disponível,
então a resposta inclui o campo aditivo `digest` com `status`,
`content` e `generated_at`; sem digest, o campo é `null` e nenhum
post-it de digest é renderizado.

### AC-066

Dada inferência local fora do ar, quando o job roda, então a geração
falha graciosamente (atividade FALHOU + log sem dados sensíveis), o
mural segue renderizando normalmente e a próxima execução tenta
novamente.

### AC-067

Dado o mural em tema escuro com digest, quando o usuário o abre, então
o post-it mantém contraste AA e a página não quebra (mesmo critério
dos demais post-its).

## 6. Questões em aberto (defaults propostos)

- **QO-001** — Saudação × digest: manter os dois post-its de destaque
  (default: **sim**, digest novo ao lado da saudação). Alternativa:
  digest substitui a saudação.
- **QO-002** — Disparo: job interno a cada hora regenerando o digest do
  dia (default: **sim**). Alternativas: horário fixo único (ex.: 08h);
  geração sob demanda no primeiro acesso do dia.
- **QO-003** — Persistência: tabela `daily_digests` (default: **sim**,
  histórico por dia para auditoria/benchmark futuro). Alternativa:
  coluna única no dashboard (sem histórico).
- **QO-004** — Tamanho do resumo: ≤ 600 caracteres, ~300 tokens de
  saída (default). Alternativa: bullets estruturados em vez de
  parágrafo.

## 7. Fora de escopo

- Digest por e-mail/notificação push (só o post-it no mural);
- Digest semanal/mensal ou configurável pelo usuário;
- Edição do digest pelo usuário (gerado e somente leitura);
- Buscador web ou qualquer egress externo (RN local-first);
- Mudanças no mural além do novo post-it de destaque.

## 8. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Rascunho inicial | Agente SDD |
