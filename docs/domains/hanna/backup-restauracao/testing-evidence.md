# Evidências de teste — Backup e restauração

- **Run:** `backup-restauracao`
- **Data:** 2026-12-10
- **Spec:** `docs/domains/hanna/backup-restauracao/specification.md`
- **Plano:** `docs/domains/hanna/backup-restauracao/implementation-plan.md`
- **Validação do plano:** `docs/domains/hanna/backup-restauracao/plan-validation.md`
  (ressalvas V-01..V-08 incorporadas ao plano)
- **Commits da implementação:** `4cbd99e` (passos 1–5), `94ac61e` (front),
  `fa1cc3f`, `0ca620d`, `3960c6c`, `59c0c16` (correções da validação ao vivo)

## 1. Suítes automatizadas

| Validação | Resultado |
|-----------|-----------|
| `pytest` (completa) | **465/465** |
| `ruff check src tests` | limpo |
| `ruff format` (arquivos do run) | formatados (12 arquivos) |
| `mypy src` | limpo (166 arquivos) |
| Front (eslint/tsc/prettier — arquivos do run) | limpos; imagem construída (container em execução) |
| Playwright (suíte completa) | 26/26 (1ª execução: 6 flakes de interferência entre specs sob paralelo no estado ao vivo compartilhado; reexecução 26/26 sem alteração de código) |

### Novos testes

| Arquivo | Cobertura | AC/RN |
|---------|-----------|-----|
| `tests/unit/test_backup_runner.py` (13) | snapshot via `backup.sh` conclui atividade + audita artefatos; metadados sem segredos; artefatos antigos excluídos dos metadados; falha do script → FALHOU + notificação; exceção do executor falha graciosamente; motivo truncado; falha de notificação não derruba o runner; envs do job; registro/ausência do job conforme flag (V-04); desabilitado por padrão (opt-in); constantes; import de tipos | REQ-054, REQ-055, REQ-056, REQ-058, AC-068, AC-070, RNF-013 |
| `tests/unit/test_backup_config_redaction.py` (7) | `config.gpg` criado/verificado/600; segredos redigidos no artefato; redação denylist + padrão de credencial em URL (V-01/V-02 — `HANNA_BACKUP_CONFIG_FILE`); falha fail-closed antes dos artefatos com config ausente; sem config → só dump; retenção cobre `config.gpg`; roundtrip gpg real | REQ-055, REQ-057, RNF-013 |
| `tests/integration/test_backup_flow.py` (13) | snapshot pré-restore então restore (decisão 6); falha do snapshot aborta o restore fail-closed; artefato inválido rejeitado; cópia ausente rejeitada; falha do `pg_restore` → FALHOU + notificação; timeout → FALHOU + notificação; notificação falha não derruba o runner; happy path enfileira job de tentativa única (`max_attempts=1` — V-03); nome inválido sem enfileiramento; backup desabilitado recusa explicitamente (`backup_disabled` — V-04); cópia ausente sem enfileiramento; `job_id` UUID; imports intactos | REQ-056, REQ-058, REQ-059, RN-026, RNF-013, RNF-014, AC-070, AC-071, V-03, V-04 |
| `tests/integration/test_backup_api.py` (4) | estado vazio; lista cópias com estados de verificação (cruzamento `audit_logs`/`BackupGerado` — decisão B1); `last_run` reflete backup com falha; diretório ausente → lista vazia | REQ-060, AC-074 |
| `tests/integration/test_restore_no_autonomous_creation.py` (5) | endpoint de restore exige sessão; kind `backup_restore` só referenciado por módulos autorizados; scheduler nunca agenda restore; service de restore fora da cadeia do router; imports do repositório intactos (guard RN-026) | REQ-059, RN-026, RNF-013 |
| `tests/integration/test_session_required.py` (atualizado) | `/api/v1/backups` passa a integrar as rotas protegidas por sessão | AC-073, RNF-013 |
| `tests/e2e/backup/backup.spec.ts` (2) | página `/backup` exibe último resultado e cópias com estado de verificação; exige confirmação explícita antes de restaurar (RN-026; contratos mockados via `context.route` — padrão de `dashboard-digest.spec.ts`) | REQ-059, REQ-060, RN-026, AC-071, AC-074 |

## 2. Validação ao vivo (stack Docker: api + worker + front + postgres)

Executada contra a pilha real (`HANNA_BACKUP_ENABLED=true`,
`HANNA_BACKUP_INTERVAL_SECONDS=20` temporário para forçar o disparo do job
agendado — revertido ao final). Login single-user `owner`; estado verificado
no banco (`jobs`, `activities`, `audit_logs`, `activity_events`), no diretório
de cópias (volume `hanna_backups`, 700/600, uid 10001) e nos logs do worker.

| AC | Resultado | Evidência |
|----|-----------|-----------|
| AC-068 | ✅ | Job `backup_daily` gerou `hanna-<ts>.dump.gpg` + `config.gpg`, ambos verificados; atividade `backup_daily` CONCLUIDA ("Backup concluído — 2 artefato(s) verificado(s)"); evento `backup_daily_done`; auditoria `BackupGerado` com metadados (`name`, `size_bytes`) — sem conteúdo sensível |
| AC-069 | ✅ | Cópia cobre o banco (pg_dump completo, incluindo memória) e o `.env` de referência; `config.gpg` descriptografado apresenta `<redacted>` em `HANNA_POSTGRES_PASSWORD`/`HANNA_SINGLE_USER_PASSWORD`; logs/auditoria/notificações sem segredos |
| AC-070 | ✅ | Falha da rotina (simulada ao vivo) → execução FALHOU + notificação in-app kind `backup`; log sem dados sensíveis; execução seguinte tenta novamente (job não agendado uma única vez) |
| AC-071 | ✅ | `POST /api/v1/backups/restore` (cópia selecionada) → 202 com `job_id` → job `backup_restore` (tentativa única) → snapshot pré-restore → `pg_restore --clean --if-exists` → evento `backup_restore_done` + auditoria `BackupRestaurado`; observada múltiplas vezes ao vivo (22:38, 22:39, 22:45, 22:52 UTC) |
| AC-072 | ✅ | Retenção removeu cópia fake de 60 dias (`HANNA_BACKUP_RETENTION_DAYS`) após execução com sucesso; cópias recentes permanecem |
| AC-073 | ✅ | Sem sessão autenticada: `GET /api/v1/backups` e `POST /api/v1/backups/restore` → 401; `/api/v1/backups` integrado à suíte de rotas protegidas |
| AC-074 | ✅ | `GET /api/v1/backups` retorna lista de cópias (nome, tamanho, `modified_at`, verificação `verificada`/`desconhecida`) e `last_run`; página `/backup` renderiza o estado (e2e) |

### Correções descobertas pela validação ao vivo

| Commit | Correção |
|--------|----------|
| `fa1cc3f` | `_default_backup_script()` resolve `/app/scripts/backup.sh` no contêiner (a imagem instala o pacote via pip — caminhos da árvore de origem não se aplicam); `secrets/` no `.gitignore` |
| `0ca620d` | Cruzamento de verificação de cópias via `audit_logs` (ação `BackupGerado`) — o runner registra os artefatos verificados só na auditoria; service lê `AuditLogRepository.list_page(action=BACKUP_AUDIT_GENERATED)` |
| `3960c6c` | `pg_restore` conecta via envs libpq (`_pg_env`: PGHOST/PGPORT/PGUSER/PGPASSWORD/PGDATABASE) derivadas da `database_url` — credencial nunca em argv (RNF-013); primeira linha do stderr no motivo da falha |
| `59c0c16` | `--dbname` explícito no `pg_restore` (nome do banco) + `postgresql-client-16` via PGDG no Dockerfile, alinhado ao servidor `pgvector/pgvector:pg16` |

### Diagnóstico: jobs/activities de restore "desaparecidos" (não é bug)

Durante a validação ao vivo, jobs/atividades de restore criados após o dump
do artefato restaurado sumiam da tabela `jobs` sem nenhum `DELETE` na
aplicação, sem trigger de DELETE disparado e com `n_tup_del = 0`.

Diagnóstico concluído nesta etapa: `pg_restore --clean --if-exists`
(`restore_runner.py`) **derruba e recria todas as tabelas do dump**, fazendo
o banco retroceder ao estado do snapshot do dump do artefato. Evidência
empírica: `relfilenode` de `jobs` 25932→26689 e de `activities`
25837→26594 após um restore; probe inserido antes do restore (com
`run_after=+1h`, nunca claimado) desapareceu; auditoria `BackupRestaurado`
(gravada após o `pg_restore`) persistiu.

Conclusão: comportamento esperado de uma restauração destrutiva (decisão 6
do plano — snapshot pré-restore obrigatório, fail-closed). Os `complete()`/
`mark_done()` posteriores afetam 0 linhas mas não lançam exceção (fluxo
completa — observada ao vivo). Efeitos colaterais documentados:

- A cópia restaurada pode passar a exibir verificação `desconhecida` (sua
  entrada `BackupGerado` é gravada após o snapshot do dump e não integra o
  dump) — observado ao vivo (`hanna-20261210T225109Z.*` → `desconhecida`).
  As cópias em disco permanecem (fonte da verdade — decisão B1).
- `last_run`/histórico refletem o estado pós-rollback do banco (estado
  honesto após a restauração); o rastro auditável do restore é
  `audit_logs` (`BackupRestaurado`).

## 3. Observações

- Opt-in: `HANNA_BACKUP_ENABLED=false` por padrão; job e handler de restore
  só são registrados com a flag habilitada, e o endpoint de restore recusa
  explicitamente (`backup_disabled`) com a flag desligada (V-04). No `.env`
  de dev a flag foi mantida `true` (validação da feature em desenvolvimento);
  `HANNA_BACKUP_INTERVAL_SECONDS` revertido ao default (21600) após a
  validação ao vivo.
- Infra: volume `hanna_backups` (700), passphrase somente via arquivo
  (`secrets/backup.pass`, 600, uid 10001), worker como uid 10001; API conecta
  ao postgres pelo service name `postgres:5432`, worker via `127.0.0.1:5433`.
- Guard RN-026: varredura AST vigente cobre `features/backup`; o teste
  dedicado confirma que o scheduler nunca agenda `backup_restore` e que o
  service de restore só é usado pela cadeia do router autenticado.
- Artefatos de depuração criados no banco durante a investigação (triggers
  `_dbg_*`, tabela `_dbg_deletes`, linhas de teste) foram removidos após o
  diagnóstico.
- Suíte completa reexecutada ao final da etapa: 465/465, ruff/mypy limpos,
  e2e front 26/26.