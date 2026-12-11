# Traceability — Backup e restauração agendados com verificação

- **Run:** `backup-restauracao`
- **Data:** 2026-12-10
- **Spec:** `docs/domains/hanna/backup-restauracao/specification.md` (aprovada)
- **Analysis:** `docs/domains/hanna/backup-restauracao/analysis.md` (aprovada)
- **Implementation Plan:** `docs/domains/hanna/backup-restauracao/implementation-plan.md` (aprovado)
- **Plan Validation:** `docs/domains/hanna/backup-restauracao/plan-validation.md`
  (ressalvas V-01..V-08 incorporadas ao plano; V-01/V-02 tratadas na seção 4)
- **Evidências de teste:** `docs/domains/hanna/backup-restauracao/testing-evidence.md`
- **Commits da implementação:** `4cbd99e` (passos 1–5), `94ac61e` (front),
  `fa1cc3f`, `0ca620d`, `3960c6c`, `59c0c16` (correções da validação ao vivo)

---

## 1. Método

1. Marcadores `SDD:` no código de implementação e nos testes, conforme
   `sdd/core/lifecycle.md` (seção "Marcadores de Rastreabilidade").
2. Validação automática:

   ```bash
   python3 sdd/scripts/check_traceability.py \
     docs/domains/hanna/backup-restauracao/specification.md \
     app/back/src app/back/tests app/front/src app/front/tests
   ```

**Resultado do validador (execução desta etapa):** todos os IDs desta feature
(REQ-054..REQ-060, RNF-013/RNF-014, RN-026, AC-068..AC-074) **possuem
marcadores** na semente impressa; **zero erros `sem marcador`** e **zero erros
que não sejam `marcador desconhecido`**. Os 150 erros `marcador desconhecido`
referem-se a IDs das specifications `mvp`, `sites-permitidos`,
`agendamentos-tarefas` e afins marcados em código/testes compartilhados entre
features (ex.: `test_session_required.py`, `test_auth_flow.py`,
`features/schedules/*`) — ruído esperado do cruzamento uma-especie-contra-
todo-o-código, documentado como divergência na seção 5 (mesmo padrão
registrado em `sites-permitidos/traceability.md`).

### Correções de marcadores aplicadas nesta etapa (somente comentários)

| Arquivo | Correção |
|---------|----------|
| `app/back/scripts/backup.sh` | adicionado `SDD: REQ-057, AC-072` na seção 4 (retenção) — REQ-057 não estava marcada em lugar algum |
| `app/back/tests/unit/test_backup_config_redaction.py` | acrescido `SDD: REQ-057, AC-072` na docstring de `test_retention_covers_config_artifacts` |
| `app/back/tests/integration/test_session_required.py` | acrescido `AC-073` ao marcador de `/api/v1/backups` (AC-073 sem marcador apesar de a evidência de teste declará-lo) |

Após as correções: `ruff check` limpo e os testes tocados reexecutados
(23/23 verdes). `REQ-054`/`AC-019` (contexto MVP — criptografia em trânsito)
já possuíam marcadores em código compartilhado (`config/settings.py`,
`serve.py`, `tests/unit/test_transport_encryption_and_backup.py`); nenhuma
mudança de código foi necessária para eles.

---

## 2. Matriz requisito → implementação → teste

| Requisito | Implementação | Teste/evidência |
|-----------|---------------|-----------------|
| REQ-054 (worker executa rotina em intervalo configurável, opt-in) | `features/backup/runner.py` (`BackupRunner`); `config/settings.py` (`HANNA_BACKUP_ENABLED`, `HANNA_BACKUP_INTERVAL_SECONDS` default 21600); job `backup_daily` registrado no worker apenas com a flag habilitada (V-04) | `tests/unit/test_backup_runner.py` (envs do job; registro/ausência conforme flag); manual AC-068 |
| REQ-055 (cópia cobre banco completo + `.env` de referência sem segredos) | `scripts/backup.sh` (pg_dump completo + cópia do arquivo de config via `HANNA_BACKUP_CONFIG_FILE`, V-01 fail-closed quando ausente) + redação denylist/padrão de credencial em URL (V-02, `features/backup/runner.py`) + criptografia gpg simétrica | `tests/unit/test_backup_config_redaction.py` (7); `tests/unit/test_backup_runner.py`; manual AC-069 |
| REQ-056 (toda cópia verificada após criptografia) | `scripts/backup.sh` §3 (verificação pós-backup antes da retenção); `features/backup/runner.py` (auditoria `BackupGerado` com metadados dos artefatos verificados) | `tests/unit/test_backup_runner.py`; manual AC-068 |
| REQ-057 (retenção remove cópias antigas) | `scripts/backup.sh` §4 (`HANNA_BACKUP_RETENTION_DAYS`, default 30; 0 = mantém todos); `features/backup/runner.py` (passa a env ao job) | `tests/unit/test_backup_config_redaction.py::test_retention_covers_config_artifacts`; `tests/unit/test_backup_runner.py`; manual AC-072 |
| REQ-058 (falha → FALHOU + notificação in-app; próxima execução tenta de novo) | `features/backup/runner.py` (falha do script/executor → execução FALHOU + notificação kind `backup`; falha de notificação não derruba o runner; motivo truncado sem dados sensíveis) | `tests/unit/test_backup_runner.py`; `tests/integration/test_backup_flow.py`; manual AC-070 |
| REQ-059 (fluxo de restauração: seleção, confirmação explícita, resultado informado/registrado) | `POST /api/v1/backups/restore` autenticado (`features/backup/router.py`, `service.py`); job `backup_restore` de tentativa única (V-03 `max_attempts=1`); snapshot pré-restore fail-closed + `pg_restore --clean --if-exists` (`restore_runner.py`, credenciais via envs libpq — nunca em argv); evento `backup_restore_done` + auditoria `BackupRestaurado`; UI com dialog de confirmação (`app/front/src/features/backup/backup-view.tsx`, `backup.api.ts`, página `app/(shell)/backup/page.tsx`) | `tests/integration/test_backup_flow.py` (13); `tests/integration/test_restore_no_autonomous_creation.py` (5); `app/front/tests/e2e/backup/backup.spec.ts` (2); manual AC-071 |
| REQ-060 (app exibe estado das cópias: lista recente + último resultado) | `GET /api/v1/backups` (`features/backup/router.py`, `service.py`): varredura do diretório como fonte da verdade + cruzamento com `audit_logs` (`BackupGerado`) para estado de verificação (`verificada`/`desconhecida` — decisão B1/V-06); `last_run` via atividades; página `/backup` no front | `tests/integration/test_backup_api.py` (4); `app/front/tests/e2e/backup/backup.spec.ts`; manual AC-074 |
| RNF-013 (segurança: gpg AES256, 700/600, passphrase só via arquivo, sem sessão → recusa, sem segredos em logs/notificações/auditoria) | `scripts/backup.sh` (criptografia + permissões); `features/backup/router.py` (rotas protegidas por sessão); `restore_runner.py` (credenciais pg só por envs libpq); redação de segredos nos artefatos e metadados de auditoria | `tests/unit/test_backup_config_redaction.py`; `tests/integration/test_session_required.py`; `tests/integration/test_backup_flow.py`; manual AC-069/AC-073 |
| RNF-014 (operação sem impacto perceptível: rotina no worker, fora do caminho das requisições) | restore enfileirado como job processado pelo worker; timeout `HANNA_BACKUP_RESTORE_TIMEOUT_SECONDS`; limites registrados (V-08) | `tests/integration/test_backup_flow.py` (timeout → FALHOU + notificação); código (`restore_runner.py`) |
| RN-026 (restauração somente por ação humana explícita) | enqueue somente pelo endpoint autenticado com confirmação no UI; scheduler nunca agenda `backup_restore`; guard AST dedicado | `tests/integration/test_restore_no_autonomous_creation.py` (5); `app/front/tests/e2e/backup/backup.spec.ts` (exige confirmação explícita); manual AC-071 |

## 3. Critérios de aceitação

| AC | Teste automatizado | Evidência ao vivo (testing-evidence.md §2) |
|----|--------------------|--------------------------------------------|
| AC-068 (cópia gerada, verificada, execução CONCLUIDA com metadados) | `tests/unit/test_backup_runner.py` | ✅ job `backup_daily` → 2 artefatos verificados, atividade CONCLUIDA, auditoria `BackupGerado` |
| AC-069 (cobre banco + `.env` sem segredos) | `tests/unit/test_backup_config_redaction.py` | ✅ `config.gpg` descriptografado com `<redacted>`; sem segredos em logs/auditoria/notificações |
| AC-070 (falha → FALHOU + notificação + nova tentativa) | `tests/unit/test_backup_runner.py`, `tests/integration/test_backup_flow.py` | ✅ falha simulada ao vivo → FALHOU + notificação kind `backup`; execução seguinte tenta de novo |
| AC-071 (restauração com confirmação explícita; resultado informado/registrado) | `tests/integration/test_backup_flow.py`, `tests/integration/test_restore_no_autonomous_creation.py`, `app/front/tests/e2e/backup/backup.spec.ts` | ✅ 202 → job `backup_restore` → snapshot → `pg_restore` → evento + auditoria `BackupRestaurado` (observado 4× ao vivo) |
| AC-072 (retenção remove antigas, recentes permanecem) | `tests/unit/test_backup_config_redaction.py`, `tests/integration/test_backup_flow.py` | ✅ cópia de 60 dias removida; recentes permanecem |
| AC-073 (sem sessão → recusa) | `tests/integration/test_session_required.py` | ✅ `GET /backups` e `POST /backups/restore` → 401 sem sessão |
| AC-074 (lista de cópias + último resultado) | `tests/integration/test_backup_api.py`, `app/front/tests/e2e/backup/backup.spec.ts` | ✅ lista com estado de verificação + `last_run`; página `/backup` renderiza |

## 4. Ressalvas da validação do plano (V-01..V-08)

| Ressalva | Tratamento | Evidência |
|----------|------------|-----------|
| V-01 (origem do `.env`; fail-closed) — ALTA | `HANNA_BACKUP_CONFIG_FILE` fixa a fonte; arquivo ausente → falha explícita antes dos artefatos | `tests/unit/test_backup_config_redaction.py` ("falha fail-closed antes dos artefatos com config ausente"); manual AC-069 |
| V-02 (denylist insuficiente para credencial embutida no valor) — ALTA | denylist ampliada + padrão `scheme://usuario:segredo@` em valores de URL | `tests/unit/test_backup_config_redaction.py` ("redação denylist + padrão de credencial em URL"); manual AC-069 |
| V-03 (retry automático de job destrutivo) — MÉDIA | `backup_restore` enfileirado com `max_attempts=1`; nova tentativa só por nova ação humana | `tests/integration/test_backup_flow.py` ("happy path enfileira job de tentativa única") |
| V-04 (cenários ausentes; flag desligada) — MÉDIA | opt-in `HANNA_BACKUP_ENABLED=false` default; endpoint recusa explicitamente (`backup_disabled`) com flag desligada; testes dos cenários listados na validação §4 | `tests/unit/test_backup_runner.py`, `tests/integration/test_backup_flow.py` ("backup desabilitado recusa explicitamente") |
| V-05 (caminho do teste e2e) — BAIXA | e2e criado no padrão vigente `app/front/tests/e2e/backup/backup.spec.ts` (contratos mockados via `context.route`, como `dashboard-digest.spec.ts`) | arquivo do teste; suíte front 26/26 |
| V-06 (cópias órfãs na listagem) — BAIXA | listagem exibe todas as cópias do diretório com estado de verificação explícito (`verificada`/`desconhecida`), nunca oculta | `tests/integration/test_backup_api.py`; diagnóstico do testing-evidence §2 ("desconhecida" observado ao vivo) |
| V-07 (valores `HANNA_POSTGRES_*` por topologia) — INFORMATIVA | worker via `127.0.0.1:5433`, API via `postgres:5432`; registrados no testing-evidence §3 | testing-evidence.md §3 |
| V-08 (lock in-process e restore bloqueando fila) — INFORMATIVA | limites registrados: handlers sequenciais no poller e lock por processo (compose com worker único); timeout `HANNA_BACKUP_RESTORE_TIMEOUT_SECONDS` | testing-evidence.md; `tests/integration/test_backup_flow.py` (timeout) |

## 5. Divergências encontradas nesta etapa

1. **Validador uma-especie-contra-código compartilhado (observação, não
   defeito desta feature):** `check_traceability.py` reprova marcadores de
   outras features ao validar esta specification (150 erros `marcador
   desconhecido`; comportamento simétrico registrado em
   `sites-permitidos/traceability.md` §5.1). A cobertura dos IDs desta feature
   está confirmada na semente e nas seções 2–4 acima; nenhum ID desta feature
   gerou erro `sem marcador`.
2. **Marcadores ausentes corrigidos:** REQ-057/AC-072 (retenção) e AC-073
   (sessão) estavam sem marcador no ponto do código/teste correspondente,
   apesar de implementados e validados ao vivo — corrigido com comentários
   (seção 1), sem mudança de comportamento.

## 6. Cobertura (checklist)

- [x] 7/7 requisitos funcionais mapeados (REQ-054..REQ-060);
- [x] 2/2 requisitos não funcionais mapeados (RNF-013, RNF-014);
- [x] 1/1 regra de negócio mapeada (RN-026);
- [x] 7/7 critérios de aceitação mapeados (AC-068..AC-074), todos com teste
      automatizado e evidência ao vivo;
- [x] 8/8 ressalvas da validação do plano tratadas (V-01..V-08);
- [x] validador executa sem erro para os IDs desta feature (apenas ruído
      `marcador desconhecido` de outras specs, justificado na seção 5);
- [x] itens não aplicáveis: nenhum.

## 7. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Matriz inicial; correções de marcadores (REQ-057/AC-072, AC-073); validador reexecutado | Agente SDD |
