# Analysis — `Backup e restauração agendados com verificação`

> **Domínio:** `hanna` • **Feature:** `backup-restauracao`
> **Specification:** `docs/domains/hanna/backup-restauracao/specification.md`
> **Run SDD:** `docs/plan/sdd-runs/backup-restauracao.json`
>
> A Analysis mapeia a specification aprovada contra o sistema existente.
> Não duplica, não altera e não cria requisitos. Separe fatos observados
> de interpretações.

- **Data:** 2026-12-10
- **Spec:** aprovada no run (gate `specification: approved`, aprovador Tiago
  Ventura, 2026-12-10, incluindo defaults QO-001..003). O cabeçalho do
  documento traz `Status: rascunho`, mas o próprio documento declara (linha
  25) que "o status definitivo e a aprovação vivem no run SDD" — não há
  conflito; o run é a fonte normativa do estado.

## 0. Fontes consultadas

- Specification aprovada (caminho acima) — critérios REQ-054..060,
  RNF-013/014, RN-026, AC-068..074, QO-001..003.
- Código do backend (`app/back/`), frontend (`app/front/`), scripts,
  migrations, testes e `docker-compose.yml` (leitura direta, evidências
  citadas por caminho e linha).
- Standards aplicáveis: `sdd/standards/quality/definition-of-done.md`,
  `sdd/standards/ai/interaction-protocol.md`, `sdd/standards/architecture/`,
  `sdd/standards/backend/`, `sdd/standards/database/python-sql-asyncpg.md`,
  `sdd/standards/testing/python-pytest.md`, `sdd/standards/frontend/`.
- Backlog `docs/domains/hanna/backlog.md` (item #5) e artefato de análise
  precedente `docs/domains/hanna/digest-diario-mural/analysis.md` (padrão
  de job no worker mais recente).
- Run `docs/plan/sdd-runs/backup-restauracao.json` (etapa `analysis`
  `in_progress`; este documento não altera o run).

## 1. Referência à Specification

Critérios analisados (todos da specification aprovada):

- **Funcionais:** REQ-054 (job agendado no worker, intervalo QO-001),
  REQ-055 (banco completo + `.env` sem segredos), REQ-056 (verificação pós
  backup), REQ-057 (retenção), REQ-058 (falha → notificação + `FALHOU` +
  nova tentativa), REQ-059 (fluxo de restauração no app com confirmação),
  REQ-060 (estado das cópias visível no app).
- **Não funcionais:** RNF-013 (segurança dos backups/restauração),
  RNF-014 (operação sem impacto perceptível).
- **Regra de negócio:** RN-026 (restauração somente por ação humana
  explícita).
- **Critérios de aceite:** AC-068..AC-074.
- **Questões em aberto com defaults aprovados:** QO-001 (intervalo 6 h),
  QO-002 (restauração via app cobre o banco; `.env` restaurado manualmente),
  QO-003 (local da exibição fica a cargo desta análise/plano, escopo mínimo).

## 2. Mapa de Impactos

> Critério aprovado → áreas, componentes, contratos e integrações afetados.

| Critério | Área/Componente afetado | Tipo de impacto |
|----------|-------------------------|-----------------|
| REQ-054, QO-001 | `src/hanna/worker/scheduler.py` (novo job de intervalo, padrão `digest_daily`), `src/hanna/worker/__main__.py` (composição), `src/hanna/config/settings.py` (novo campo de intervalo; default 6 h = 21600 s) | novo |
| REQ-054, REQ-058, AC-070 | Novo runner de backup (feature `backup` ou módulo do worker); `ActivityService.start/complete/fail`; `AuditLogRepository.record`; `NotificationService.notify` | novo (uso de contratos existentes) |
| REQ-055 | `scripts/backup.sh` (extensão para capturar o `.env` de referência sem segredos) ou rotina equivalente; `Dockerfile` (ferramentas pg_dump/gpg/pg_restore ausentes na imagem); `docker-compose.yml` (envs/volumes do worker) | alterado |
| REQ-056 | `scripts/backup.sh` (verificação já existente: descriptografia + `pg_restore --list`); mapeamento de saída ≠ 0 → execução `FALHOU` no runner | reuso + adaptação |
| REQ-057, AC-072 | `scripts/backup.sh` (retenção existente, `HANNA_BACKUP_RETENTION_DAYS`; 0 = não apaga) — cobre artefatos gerados pela rotina | reuso |
| REQ-058, AC-070 | `src/hanna/features/notifications/` (novo `kind` de notificação; padrão `schedule_run`); atividades `FALHOU` + auditoria sem conteúdo sensível | novo (uso de contratos existentes) |
| REQ-059, RN-026, AC-071 | Novo contrato API (listagem de cópias + restauração), novo service de restauração (operação destrutiva `pg_restore`), middleware de sessão já protege a rota; front: fluxo com confirmação explícita | novo |
| REQ-060, AC-074, QO-003 | Novo contrato API de leitura (cópias recentes + último resultado); front: exibição (local delegada — opções na seção 6); migração para persistência de metadados de execuções/cópias (schema deixado a Analysis/Plano pela spec §10) | novo |
| RNF-013, AC-069, AC-073 | `src/hanna/features/auth/middleware.py` (rotas protegidas por padrão — sem alteração esperada); permissões 700/600 e passphrase via arquivo já no script; ausência de segredos em logs/notificações/auditoria (restrição de implementação do runner) | restrição |
| RNF-014 | Execução no worker (fora do caminho das requisições); restauração: decisão de execução síncrona vs. assíncrona pertence ao plano | restrição |

## 3. Comportamento Atual

> Fatos observados com evidência verificável em código, testes ou
> documentação. Implementação é evidência, não regra de negócio.

### 3.1 Infra de backup existente (`scripts/backup.sh`)

- Rotina: `pg_dump` formato custom → criptografia gpg simétrica AES256 →
  verificação → retenção — evidência: `app/back/scripts/backup.sh`
  (cabeçalho linhas 2–34; etapas nas linhas 77–116).
- Configuração por env: `HANNA_BACKUP_DIR` e `HANNA_BACKUP_PASSPHRASE_FILE`
  obrigatórios (`: "${VAR:?...}"`, linhas 46–47); `HANNA_POSTGRES_PASSWORD`
  obrigatório (linha 48); `HANNA_POSTGRES_HOST/PORT/USER/DB` com defaults
  (linhas 50–53); `HANNA_BACKUP_RETENTION_DAYS` default 30, `0` = não apaga
  (linha 54; bloco de retenção linhas 113–116, `find -mtime +N -delete`
  apenas para `hanna-*.dump.gpg`).
- Segurança do destino: `umask 077` (linha 37), `mkdir -p` + `chmod 700` no
  destino (linhas 66–67), `chmod 600` no artefato (linha 96); passphrase
  obrigatoriamente sem bits de grupo/ouros (linhas 60–64).
- Verificação: descriptografia em temporário (linhas 99–102) +
  `pg_restore --list` quando disponível (linhas 104–107); qualquer falha
  encerra com `exit 1` via `fail` (linhas 41–44) — ou seja, cópia não
  verificada já falha hoje.
- Temporários removidos por `trap` em qualquer saída (linhas 71–73).
- Agendamento hoje: manual/cron externo (exemplo de cron no cabeçalho,
  linhas 19–24; `app/back/README.md` linhas 74–94) — coerente com o
  contexto da spec (§2: "hoje é manual/cron externa").
- Testes existentes: `app/back/tests/unit/test_transport_encryption_and_backup.py`
  (`TestBackupScript`, linhas 279–446; marcador `# SDD: RNF-003, AC-019`
  linha 19) cobre: happy path com 700/600 e args corretos de
  pg_dump/gpg/pg_restore; passphrase permissiva recusada; passphrase
  ausente; env obrigatório ausente; falha de pg_dump com limpeza de
  temporários; falha de criptografia; falha de verificação; retenção;
  round-trip com gpg real. **Qualquer alteração do script deve manter
  estes testes verdes** (evidência de regressão já estabelecida).

### 3.2 Configuração e envs

- Envs de backup documentadas apenas como exemplo comentado no
  `.env.example` da raiz (linhas 26–31) — nenhuma dessas variáveis aparece
  em `src/hanna/config/settings.py` (verificação por grep: ocorrências de
  `HANNA_BACKUP` restringem-se ao script e aos testes).
- `Settings` (pydantic-settings, `env_prefix="HANNA_"`, `env_file=".env"`)
  tem o padrão de jobs por campo de intervalo — ex.: `digest_interval_seconds`
  default 3600 (`settings.py` linhas 298–306) e `schedules_sweep_interval_seconds`
  (linhas 277–283); opt-in via `schedules_enabled` (linhas ~268–276).
- "Configurações" = variáveis de ambiente; não há tabela de configurações no
  banco (migrations V001–V013 listadas em
  `app/back/src/hanna/migrations/versions/sql/`; nenhuma tabela de settings)
  — coerente com a spec §2.
- Os `.env` reais existentes (raiz e `app/back/`, gitignored — `.gitignore`
  linhas 2–3) **contêm segredos** (ex.: `HANNA_POSTGRES_PASSWORD`,
  `HANNA_SINGLE_USER_PASSWORD` no `.env.example` da raiz, linhas 5–8 e
  13–14; o `.env` real de `app/back` existe no host). Consequência direta
  para REQ-055/RNF-013: a cópia de configurações não pode ser o arquivo
  bruto.
- Em compose, a API/worker recebem configuração por `environment:` (ex.:
  `HANNA_DATABASE_URL`); o worker não monta nenhum volume
  (`docker-compose.yml`, serviço `worker`) — não há hoje acesso do worker a
  diretório de backup ou arquivo de passphrase.

### 3.3 Memória no banco

- Tabela `memories` com `embedding vector(384)` + índice HNSW —
  evidência: `app/back/src/hanna/migrations/versions/sql/V004__memory.sql`;
  extensão `vector` criada em `V001__extensions.sql`. `pg_dump` do banco
  cobre a memória (fato de schema; a spec §2 confirma a decisão do PO).

### 3.4 Worker e APScheduler

- Composição do worker em `src/hanna/worker/__main__.py` (`compose_worker`,
  linhas 111–327; `build_scheduler` chamado nas linhas 303–310).
- `build_scheduler` (`src/hanna/worker/scheduler.py`, linhas 81–148) registra
  jobs de intervalo com `max_instances=1`, `coalesce=True`,
  `misfire_grace_time=None` (justificativa do `misfire_grace_time=None` nas
  linhas 95–99). Jobs diretos do scheduler (padrão dos sweeps/runners):
  `reconcile_expirations`, `schedules_sweep`, `proposal_sweep`,
  `digest_daily` (linhas 102–148; IDs nas linhas 27–39).
- Exemplo mais recente do padrão completo (job → runner → atividade →
  auditoria → falha graciosa com retry na próxima execução):
  `DigestRunner` em `src/hanna/features/dashboard/digest_runner.py`
  (`run`, `_complete`, `_fail`) + teste unitário
  `tests/unit/test_digest_runner.py` + fluxo de integração
  `tests/integration/test_digest_flow.py`.
- Alternativa de despacho via fila `jobs` (`kind` → handler em
  `compose_worker`, linhas 288–302) também existe (ex.: `chat_consult`).

### 3.5 Notificações e atividades (contratos a reusar)

- `NotificationService.notify(kind=..., message=...)` —
  `src/hanna/features/notifications/service.py` linhas 24–26; canal
  exclusivamente in-app (RN-007, docstring linhas 1–6).
- Padrão de uso em falha com truncamento: `ScheduleRunRunner._fail`/`_notify`
  em `src/hanna/features/schedules/runner.py` linhas 168–195
  (`message[:500]`); kinds existentes como `schedule_run` (linha 38),
  `suggestion` (`notifications/proactivity.py` linha 21).
- `ActivityService.start/complete/fail` —
  `src/hanna/features/activities/service.py` linhas 48–71; statuses finais
  `CONCLUIDA/FALHOU/CANCELADA` (linha 21).
- Schema de atividades: statuses `EM_ANDAMENTO/CONCLUIDA/FALHOU/CANCELADA`
  com índice por `kind`/`status` — `V008__activities_notifications.sql`;
  `audit_logs` (actor/action/target/payload) — `V009__jobs_audit.sql`;
  `AuditLogRepository.record(actor, action, target, payload)` —
  `src/hanna/features/activities/repository.py` linha 207.
  Os statuses da spec §11 (`EM_ANDAMENTO → CONCLUIDA | FALHOU`) coincidem
  exatamente com o check constraint de `activities`.
- Migrações: Alembic somente forward, SQL em `versions/sql/` com wrapper em
  `versions/vNNN_*.py` (ex.: `v013_V013.py`); a API aplica `alembic upgrade
  head` no boot (`docker-compose.yml`, serviço `api`, bloco `command`); o
  worker **não** executa migrations.

### 3.6 Autenticação/autorização

- Middleware exige sessão em todas as rotas exceto `PUBLIC_PATHS`
  (`/api/v1/health`, `/api/v1/auth/login`, docs) —
  `src/hanna/features/auth/middleware.py` linhas 22–31 e 58–73; resposta
  `session_required` (linha 35). Novas rotas de backup/restauração ficam
  protegidas por padrão (atende AC-073 sem mudança de middleware).
- Teste de regressão de sessão por rota:
  `tests/integration/test_session_required.py` (lista `PROTECTED_PATHS`,
  linhas 11–24) — novas rotas devem ser adicionadas à lista.

### 3.7 Estado atual do código quanto ao escopo

- Não há qualquer código de backup/restauração em `src/` (grep por
  `backup|restore` em `app/back/src` não retorna arquivos) — não existe
  restauração de nenhum tipo hoje (coerente com a spec §2).
- Front-end Next.js (App Router): páginas em `app/front/src/app/(shell)/`
  (`dashboard`, `activities`, `schedules`, `memory`, etc.); navegação em
  `app/front/src/components/shell/nav-items.ts` (`SHELL_NAV_ITEMS`); mural
  de post-its do dashboard em `app/front/src/features/dashboard/dashboard-view.tsx`
  (padrão visual de referência); API client por feature
  (`features/<feature>/<feature>.api.ts`).
- Imagens `api`/`worker` (`app/back/Dockerfile`): base `python:3.12-slim`,
  usuário non-root `hanna` (uid 10001); **não instalados** `postgresql-client`
  (`pg_dump`/`pg_restore`) nem `gnupg` (`gpg`) — verificação direta do
  Dockerfile (nenhum `apt-get`/instalação dessas ferramentas).

## 4. Impactos Técnicos, Dependências e Restrições

- **Ferramentas na imagem:** a rotina depende de `pg_dump`, `gpg` e
  `pg_restore`; a imagem `python:3.12-slim` não as traz
  (`app/back/Dockerfile`). Job no worker e restauração via API exigem
  adicioná-las à imagem (ou mecanismo alternativo) — decisão técnica do
  plano. Evidência: Dockerfile + `scripts/backup.sh` linhas 78–107.
- **Configuração do worker:** hoje o worker recebe apenas
  `HANNA_DATABASE_URL` (compose, serviço `worker`, sem volumes). O script
  espera `HANNA_POSTGRES_*` + `HANNA_POSTGRES_PASSWORD` (linhas 48–54) e
  acesso a `HANNA_BACKUP_DIR`/`HANNA_BACKUP_PASSPHRASE_FILE`. Há
  desconhecimento entre esses dois contratos (URL DSN vs. variáveis
  separadas) — mapeamento/migração de configuração pertence ao plano.
  Evidência: `docker-compose.yml` (bloco `worker`) vs. `backup.sh`.
- **Novos settings:** campo de intervalo do backup (padrão
  `digest_interval_seconds`, `settings.py` linhas 298–306); possível opt-in
  (precedente `schedules_enabled`). Se o job nascer desligado por default,
  AC-068 exige configuração explícita nos testes/ambientes-alvo — registrar
  no plano.
- **Persistência de execuções/cópias:** spec §10 exige registro persistido
  de cada execução e metadados das cópias (data, tamanho, verificação), sem
  nova entidade de domínio além de execuções/cópias; schema físico é
  delegada a Analysis/Plano. Opções: reusar `activities` + `audit_logs`
  (statuses já coincidem com spec §11) e/ou listar cópias por varredura do
  diretório; ou migração nova (próxima `v014`, padrão `v013_V013.py`,
  forward-only). Decisão do plano.
- **`.env` sem segredos:** os `.env` reais contêm segredos (seção 3.2);
  REQ-055/RNF-013/AC-069 exigem que a cópia não contenha segredos.
  Mecanismo (redação por lista de chaves, allowlist de chaves não
  sensíveis, ou cópia de `.env.example`) é decisão do plano; a verificação
  de não vazamento (AC-069) precisa de teste dedicado.
- **Formato do artefato de backup:** hoje a rotina produz um único arquivo
  `hanna-<timestamp>.dump.gpg` (linha 70); a retenção casa apenas esse
  padrão (linha 114). Incluir o `.env` pode ser (a) segundo arquivo com
  retenção própria, (b) embutido no mesmo artefato criptografado, ou
  (c) outro formato — impacto em retenção (REQ-057), verificação
  (REQ-056) e listagem (REQ-060). Decisão do plano.
- **Restauração:** `pg_restore` contra banco em execução é operação
  destrutiva; a API mantém pool de conexões (`DatabasePool`) e o restore
  requereria estratégia (ex.: encerrar conexões/recriar schema). RNF-014
  limita a "banco de pequeno porte" sem limite quantitativo — plano deve
  definir timeout/limites e comportamento em banco grande. A imagem da API
  também não traz `pg_restore` (seção 3.7).
- **RN-026 / guards existentes:** restauração deve ser disparada apenas por
  ação autenticada explícita; se a implementação usar a fila `jobs`
  (padrão existente), o enqueue deve nascer exclusivamente do endpoint
  autenticado. Guard precedente de criação autônoma indevida:
  `tests/integration/test_schedule_no_autonomous_creation.py`.
- **Front:** fluxo de restauração precisa de UI (seleção + confirmação +
  resultado); QO-003 delega o local da exibição das cópias com escopo
  mínimo. Página dedicada exige item em `SHELL_NAV_ITEMS`
  (`nav-items.ts`); seção no mural segue o padrão `dashboard-view.tsx`.
- **Testes:** manter `test_transport_encryption_and_backup.py` verde se o
  script mudar; estender `PROTECTED_PATHS` em `test_session_required.py`;
  padrão de teste de runner: `test_digest_runner.py` (fakes em memória,
  sem banco) + fluxo de integração (`test_digest_flow.py`).
- **Local-first (RN-009/RNF-004):** nenhum egress; backup é local, sem
  impacto nas travas de rede existentes.
- **Migrations são aplicadas pela API no boot** (compose, `api.command`);
  o worker não migra — nova tabela (se houver) só exists após boot da API.

## 5. Riscos

| # | Risco | Evidência | Severidade |
|---|-------|-----------|------------|
| 1 | Ferramentas ausentes na imagem: job agendado no worker (e restauração na API) falhariam sempre em deploy containerizado enquanto `pg_dump`/`gpg`/`pg_restore` não forem adicionados | `app/back/Dockerfile` (sem instalação das ferramentas) vs. `scripts/backup.sh` linhas 78–107 | alta (bloqueia AC-068 em container; resolvível no plano) |
| 2 | Vazamento de segredos na cópia de configurações: `.env` reais contêm `HANNA_POSTGRES_PASSWORD`/`HANNA_SINGLE_USER_PASSWORD`; cópia bruta violaria RNF-013/AC-069 e RN-017 por analogia | `.env.example` raiz linhas 5–8, 13–14; `.gitignore` linhas 2–3 | alta (mitigação exige decisão + teste dedicado no plano) |
| 3 | Restore é destrutivo sobre banco vivo (pool da API segurando conexões); janela de perda se algo falhar no meio | `DatabasePool` em uso pela API; `pg_restore` exige esquema alvo limpo; spec §17 reconhece destrutividade | alta (natureza da operação; RN-026 + estratégia do plano são as mitigações) |
| 4 | Política de "preservar a cópia mais recente pré-restore" não definida: retenção por idade (REQ-057) pode apagar, na próxima execução com sucesso, a cópia imediatamente anterior a um restore | `backup.sh` linhas 113–116 (`-mtime +N`); spec §17 delega o detalhe a Analysis/Plano | média (decisão pendente do plano; spec já delega) |
| 5 | Restore longo bloqueando requisições se implementado síncrono na API | RNF-014 só tolera "banco de pequeno porte"; sem limite quantitativo na spec | média (decisão síncrono vs. assíncrono no plano) |
| 6 | Ausência de mutex entre backup em andamento e restore (ou dois restores): `max_instances=1` do APScheduler cobre apenas o próprio job de backup | `scheduler.py` linhas 102–148; restauração não passa pelo scheduler | média (plano deve definir controle de concorrência) |
| 7 | Passphrase/diretório inacessíveis ao worker containerizado (uid 10001, sem volumes hoje; script exige passphrase mode 600) | `docker-compose.yml` (worker sem volumes); `backup.sh` linhas 56–64, 66–67 | média (ajuste de deploy/infra no plano) |
| 8 | Alterar `backup.sh` quebrar comportamento já testado (regressão RNF-003/AC-019 vigente) | `tests/unit/test_transport_encryption_and_backup.py` linhas 279–446 | média (sujeita a regressão; mitigada pela suíte existente) |
| 9 | Extensão `vector` no alvo de restore: `pg_dump` custom inclui a extensão, mas restore em banco sem `CREATE EXTENSION vector` falha | `V001__extensions.sql`; restore depende de banco alvo íntegro | baixa |
| 10 | RPO de até 6 h com intervalo default do QO-001 (perda de dados até a cópia anterior em caso de falha total) | QO-001 default aprovado; `backup.sh` (cópias a cada execução) | baixa (informacional; default já aprovado pelo PO) |
| 11 | Falhas repetidas sem sucesso mantêm cópias antigas além da retenção (retenção só roda após sucesso) | `backup.sh` linhas 113–116 dentro do fluxo de sucesso | baixa (comportamento vigente já aceito na spec REQ-057) |

## 6. Alternativas Técnicas Relevantes

> Para avaliação no Implementation Plan. Esta análise não escolhe
> arquitetura; as alternativas abaixo precisam ser comparadas com
> trade-offs no plano.

- **A. Mecanismo da rotina agendada no worker**
  - **A1 — job do worker invocando `scripts/backup.sh` via subprocess**
    (exit code + stderr alimentam `FALHOU`/notificação). Reaproveita a
    rotina já testada (seção 3.1); exige as ferramentas na imagem e
    envs/volumes no worker.
  - **A2 — rotina reimplementada em Python** (wrapper asyncpg/subprocess
    para pg_dump/gpg com parsing estruturado de resultados). Mais
    integrável a logs/atividades e testes unitários; duplica lógica já
    validada e se afasta da rotina coberta por `TestBackupScript`.
  - **A3 — manter script para uso manual/host e job no worker apenas
    registrando**: inviável conforme spec (REQ-054 exige execução pelo
    worker); registrada apenas para descartar explicitamente.
- **B. Persistência de execuções/cópias** (spec §10 delega schema)
  - **B1 — reusar `activities` + `audit_logs`** (kind/status já coincidem
    com spec §11 — seção 3.5) e listar cópias por varredura de
    `HANNA_BACKUP_DIR`. Sem migração nova; metadados de verificação/tamanho
    precisariam ir em `payload` JSONB.
  - **B2 — tabela dedicada** (execuções e/ou cópias) via migração `v014`
    (padrão forward-only). Consultas tipadas e estáveis para REQ-060;
    custo de uma nova entidade (a spec permite execuções/cópias).
  - **B3 — híbrido** (atividade para estado + tabela leve para metadados
    de cópia).
- **C. Execução da restauração**
  - **C1 — endpoint síncrono** (`pg_restore` via subprocess na requisição;
    aceitável por RNF-014 apenas para banco de pequeno porte; precisa
    timeout/limites definidos).
  - **C2 — job na fila `jobs`** despachado pelo worker (padrão
    `FOR UPDATE SKIP LOCKED` existente), com estado `EM_ANDAMENTO`
    visível e front consultando progresso; evita bloquear a API, mas o
    enqueue deve nascer só de ação autenticada (RN-026 + precedente
    `test_schedule_no_autonomous_creation.py`).
- **C-extra — pré-restore snapshot:** cópia de segurança do banco atual
  imediatamente antes de restaurar (relaciona-se ao risco 4 e à delegação
  da spec §17; custo de disco e de tempo).
- **D. Cópia do `.env` sem segredos**
  - **D1 — redação por lista de chaves sensíveis** (denylist) sobre o
    `.env` real.
  - **D2 — allowlist de chaves não sensíveis** (só o que é conhecido como
    não secreto) — mais conservador.
  - **D3 — copiar `.env.example` como referência** — garante ausência de
    segredos por construção, mas a cópia deixaria de refletir a
    configuração real do host (relevante para QO-002: `.env` restaurado
    manualmente exige reinício dos contêineres).
- **E. Local de exibição das cópias (QO-003 — decisão delegada, escopo
  mínimo)**
  - **E1 — página dedicada** `app/front/src/app/(shell)/backup/` (+ item
    em `SHELL_NAV_ITEMS`): acomoda lista de cópias, último resultado e o
    fluxo de restauração (REQ-059) num só lugar.
  - **E2 — seção no mural do dashboard** (padrão post-it): escopo mínimo,
    porém o fluxo de restauração com seleção/confirmação (REQ-059)
    precisaria de UI adicional de qualquer forma; combinar seção + página
    pode exceder o "escopo mínimo" pretendido pelo default do QO-003.
  - Recomendação da análise (não é decisão): E1 parece o menor escopo que
    cobre REQ-059 + REQ-060 sem sobreposição; decisão formal no plano.

## 7. Lacunas, Conflitos e Decisões Pendentes

> Nenhuma lacuna contradiz a specification; todas as questões abaixo são
> decisões técnicas delegadas (ou decorrentes de delegação própria da
> spec) que pertencem ao Implementation Plan — nenhuma bloqueia esta
> análise, mas o plano não pode ser aprovado enquanto as marcadas como
> bloqueantes permanecerem sem decisão.

| # | Questão | Quem resolve | Bloqueia |
|---|---------|--------------|----------|
| 1 | Estratégia de ferramentas na imagem (pg_dump/gpg/pg_restore) e de configuração do worker (mapeamento `HANNA_DATABASE_URL` vs. `HANNA_POSTGRES_*`; volumes de backup dir e passphrase) | Plano (técnico; infra/deploy) | Aprovação do plano (implementação fica inviável em container sem isso) |
| 2 | Mecanismo da cópia do `.env` sem segredos (D1/D2/D3) e teste que verifica ausência de segredos (AC-069) | Plano (técnico); validar com PO se D3 (que muda o significado de "configurações") | Aprovação do plano |
| 3 | Formato do artefato (um arquivo com dump+.env vs. arquivos separados) e impacto em retenção/verificação/listagem | Plano (técnico) | Aprovação do plano |
| 4 | Persistência de execuções/cópias (B1/B2/B3) — schema físico delegada pela spec §10 | Plano (técnico) | Aprovação do plano |
| 5 | Mecanismo de restore (C1/C2) com timeout/limites para RNF-014 e controle de concorrência com o job de backup (risco 6) | Plano (técnico) | Aprovação do plano |
| 6 | Política de preservação da cópia pré-restore (risco 4; spec §17 delega "detalhe no Analysis/Plano") | Plano (técnico); custo de disco pode exigir confirmação do PO | Aprovação do plano |
| 7 | Local da exibição (QO-003 — delegada a Analysis/Plano com escopo mínimo): confirmar E1 vs. E2 | Plano (técnico, com base nesta análise) | Aprovação do plano |
| 8 | Opt-in ou sempre-ligado do job de backup (precedente `schedules_enabled`); se opt-in, documentar habilitação nos ambientes-alvo (AC-068) | Plano (técnico) | Não bloqueia (decisão de comportamento operacional) |
| 9 | Nome do `kind` de notificação e conteúdo da mensagem de falha (sem dados sensíveis; truncamento padrão `[:500]` do runner de agendamentos) | Plano (técnico) | Não bloqueia |
| 10 | QO-001 (intervalo 6 h), QO-002 (restore via app cobre o banco; `.env` manual) — defaults já aprovados; QO-002 implica documento de procedimento para restauração manual do `.env` | PO (já decidiu os defaults); Plano registra o procedimento | Não bloqueia |

**Conflitos com a specification:** nenhum conflito funcional identificado.
Verificações feitas: (i) statuses da spec §11 coincidem com o check
constraint de `activities` (V008); (ii) retenção 0 = não apaga (REQ-057)
casa com `backup.sh` linha 113; (iii) verificação pós-backup (REQ-056) já
existe na rotina e falha fechada já é o comportamento vigente; (iv)
proteção de sessão (AC-073) já é garantida por padrão pelo middleware;
(v) o `Status: rascunho` do cabeçalho da spec não conflita com a aprovação
no run (a própria spec §cabeçalho declara o run como fonte do estado).

## 8. Interpretações (separadas dos fatos)

Itens abaixo são inferência/leitura do analista, **não** confirmação por
evidência direta:

- Que a "cópia do `.env`" da spec se refere ao arquivo `.env` do host de
  implantação (raiz do compose em produção; `app/back/.env` em dev) — a
  spec diz "`.env` de referência, sem segredos", mas não identifica qual
  arquivo em cada forma de deploy; em compose os contêineres recebem as
  variáveis por `environment:` e não há `.env` dentro deles.
- Que reusar `activities` (B1) é suficiente para REQ-054/REQ-060 — depende
  de o payload JSONB comportar os metadados exigidos; é hipótese de
  viabilidade, não fato.
- Que a restauração "via app" implica `pg_restore` no processo da API
  (C1) ou na fila do worker (C2) — a spec não escolhe o mecanismo; a
  necessidade de ferramentas na imagem é consequência dessa escolha.
- Que E1 (página dedicada) é o menor escopo coerente com REQ-059 +
  REQ-060 — é recomendação da análise, não decisão; QO-003 delega ao
  Analysis/Plano e a decisão final é do plano (com aval do PO se
  necessário).
- As severidades da seção 5 e a classificação "bloqueia aprovação do
  plano" da seção 7 são julgamento do analista.
- Que o default de QO-001 (6 h) gera RPO de até 6 h (risco 10) é cálculo a
  partir do intervalo aprovado, não afirmação da spec.

## 9. Próximo passo recomendado

Análise concluída: critérios mapeados, fatos do estado atual com
evidência, riscos e decisões pendentes explícitos, **sem conflito com a
specification**. Nenhuma questão funcional nova foi introduzida aqui.

Próximos passos do processo (sujeitos ao gate humano desta etapa):

1. Submeter esta análise para aprovação humana (o run `backup-restauracao`
   deve ser atualizado para `analysis: awaiting_approval` e depois
   `approved` apenas com confirmação explícita — ação não executada por
   esta entrega, conforme instrução da sessão).
2. Aprovada a análise, iniciar o Implementation Plan resolvendo as
   decisões da seção 7 (itens 1–7 são pré-requisitos de aprovação do
   plano), mantendo os defaults aprovados QO-001..003.

## 10. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Análise inicial (Etapa 1) | Agente SDD (analysis) |