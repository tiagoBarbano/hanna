# Analysis — Digest diário no mural

- **Run:** `digest-diario-mural`
- **Data:** 2026-12-10
- **Spec:** `docs/domains/hanna/digest-diario-mural/specification.md`
  (aprovada, Tiago Ventura, 2026-12-10)

## 1. Estado atual (verificado no código)

- **Dashboard back** (`src/hanna/features/dashboard/`): `DashboardRepository`
  (agregações assíncronas via asyncpg), `DashboardService.assemble()` monta
  `DashboardView` (saudação + 5 seções), `DashboardResponse` em `dto.py`,
  `GET /api/v1/dashboard` em `router.py`. Nenhuma regra de escrita.
- **Mural front** (`app/front/src/features/dashboard/dashboard-view.tsx`):
  componente `PostIt` reutilizável (rotação leve determinística por índice,
  pastéis, contraste AA), saudação como post-it de destaque; seções via
  `MuralSection`.
- **Inferência** (`src/hanna/inference/client.py`): `InferenceClient.complete()`
  não-streaming com retries e `max_tokens` (override possível); sem fallback
  externo; erro = `InferenceError`. Usado por chat/agendamentos.
- **Worker** (`src/hanna/worker/scheduler.py` + `__main__.py`): `build_scheduler`
  registra jobs de intervalo (reconciliação de expirações, sweep de
  agendamentos, sweep de propostas — todos `misfire_grace_time=None`,
  `max_instances=1`, `coalesce=True`). Jobs que executam lógica de negócio
  podem ser chamados diretamente pelo APScheduler (padrão dos sweeps) ou
  via fila `jobs` com registro kind→handler (padrão `chat_consult`).
- **Migrations**: até `v012` (somente forward; SQL em `versions/sql/`).
- **Guard RN-012** (`test_schedule_no_autonomous_creation.py`): verifica que
  fluxos não criam agendamentos autonomamente — o digest não deve criar
  agendamentos/tarefas/sites.

## 2. Opções avaliadas

### Alternativa A — job de intervalo direto no worker (recomendada)

`DigestRunner` no worker registra um job APScheduler `digest_daily`
(intervalo de 1 h, mesmos flags dos sweeps) que:

1. coleta metadados do dia (execuções CONCLUIDA/FALHOU, atividades,
   notificações, tarefas do dia/prioritárias) via consultas novas no
   `DashboardRepository` (ou repositório próprio `DigestRepository`);
2. monta prompt curto com `InferenceClient.complete(max_tokens≈300)`;
3. faz upsert em `daily_digests` (unicidade por data local) com status;
4. registra atividade `digest_daily` (CONCLUIDA/FALHOU).

Vantagens: sem linha de job na fila por hora; reusa exatamente o padrão dos
sweeps; regenerar a cada hora é idempotente (upsert por data); falha de
inferência vira status FALHOU e a próxima hora tenta de novo (REQ-052).

### Alternativa B — digest pela fila `jobs` (kind `digest_daily`)

Scheduler hora-a-hora enfileira job `digest_daily`; handler registrado em
`__main__.py`. Mesma lógica de negócio, porém uma linha extra na fila `jobs`
por hora e um registro de atividade a mais; a fila existe para unidades de
trabalho disparadas por aprovação/evento (chat_consult), não para
reconciliação periódica interna. Descartada por desnecessária.

### Alternativa C — geração sob demanda no primeiro acesso do dia

O `GET /dashboard` detectaria ausência do digest do dia e geraria
síncrono. Descartada: atrasa a resposta do dashboard (latência do modelo
local de segundos), conflita com RNF-011 e com o degradação-graciosa
(REQ-052) — erro de inferência derrubaria o carregamento.

## 3. Segurança e privacidade

- **Inferência 100 % local** (RN-024): nenhum egress; `InferenceClient` já
  valida base URL loopback.
- **Prompt só com metadados** (REQ-053): títulos, kinds, statuses e
  horários; nunca corpo de resultado externo (ex.: texto de consultas web)
  nem segredos. O texto enviado ao modelo não volta para log — log apenas
  metadados (status, contagens, duração), coerente com RN-017.
- **Guard RN-012**: o runner não cria agendamentos/tarefas/sites; somente o
  registro de digest. Teste de regressão dedicado (V-06 de
  `consulta-web-agente` como precedente).
- **Contrato aditivo** (RNF-009): campo `digest: DigestResponse | null`
  novo em `GET /api/v1/dashboard`; consumidores antigos inalterados.

## 4. Riscos

| # | Risco | Mitigação |
|---|-------|-----------|
| 1 | Modelo 7B não-determinístico / resposta fora do formato | Parágrafo livre sem parsing estruturado; validação de tamanho (≤600) e descarte se vazia |
| 2 | Prompt longo quando o dia tem muitos itens | Limites por seção (ex.: 10 execuções, 10 atividades, 10 notificações, 10 tarefas) — idêntico aos limites de leitura do dashboard |
| 3 | Fuso horário: "dia corrente" | Data local do servidor (`date.today()`); unicidade por data na tabela |
| 4 | Inferência fora do ar em hora de pico | Upsert FALHOU + retry na próxima hora; mural segue sem post-it |
| 5 | Correr o job enquanto o dia vira (meia-noite) | Intervalo de 1 h + upsert por data: o digest do novo dia é gerado na hora seguinte; campo `generated_at` permite ao front decidir |

## 5. Impacto em guard/standards existentes

- **RN-012** (não criar agendamentos autonomamente): sem alteração; teste
  estendido para `digest_daily` (mesmo padrão de `consult_runner`).
- **RN-017** (corpo de páginas fora de logs): sem alteração; digest não
  lida com corpo externo.
- **RNF-010** (acessibilidade do mural): novo post-it herda o critério
  (contraste AA, `prefers-reduced-motion`, foco).
- **Migrations forward-only**: novo arquivo `V013__daily_digests.sql`.

## 6. Questões em aberto

Defaults da specification já aceitos pelo PO (QO-001..004): manter
saudação, job horário interno, tabela `daily_digests`, parágrafo ≤ 600
caracteres. Nenhuma questão nova que bloqueie o plano.

## 7. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Análise inicial | Agente SDD |
