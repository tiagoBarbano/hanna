# Implementation Plan — Backup e restauração agendados com verificação

> **Domínio:** `hanna` • **Feature:** `backup-restauracao`
> **Specification:** `docs/domains/hanna/backup-restauracao/specification.md`
> **Analysis:** `docs/domains/hanna/backup-restauracao/analysis.md`
> **Run SDD:** `docs/plan/sdd-runs/backup-restauracao.json`
>
> O plano deriva da Specification aprovada e usa a Analysis como mapa de
> impactos. Não copia nem cria requisitos. A implementação só começa quando
> `implementationPlan` e `planValidation` estiverem `approved` no run.

- **Data:** 2026-12-10

## 0. Decisões de projeto (resolução das questões 1–10 da Analysis §7)

| # | Questão (Analysis §7) | Decisão | Justificativa |
|---|----------------------|---------|---------------|
| 1 | Ferramentas na imagem + configuração do worker | Adicionar `postgresql-client` e `gnupg` ao `app/back/Dockerfile` (única imagem de api e worker); compose passa `HANNA_POSTGRES_*` explícitos ao worker (interpolação já existente na raiz) e monta o volume de backup + passphrase (read-only) nos serviços `worker` e `api` | Resolve os riscos 1 e 7 sem mecanismo paralelo; a API também monta o volume porque o endpoint de listagem (REQ-060) varre o diretório |
| 2 | Cópia do `.env` sem segredos | **D1 — redação por denylist de chaves**: o artefato de configuração é o `.env` com valores de chaves cujo nome casa com `PASSWORD\|SECRET\|TOKEN\|KEY\|PASSPHRASE\|PRIVATE\|CREDENTIAL` substituídos por `<redacted>`; teste dedicado verifica que nenhum segredo conhecido aparece (AC-069) | D2 (allowlist) perderia chaves legítimas não mapeadas; D3 (copiar `.env.example`) deixaria de refletir a configuração real (prejudica QO-002). Denylist + teste dedicado atende RNF-013/AC-069 com cobertura conservadora |
| 3 | Formato do artefato | **Dois artefatos por execução**, ambos criptografados e verificados: `hanna-<ts>.dump.gpg` (comportamento vigente) + `hanna-<ts>.config.gpg` (env redigido); retenção passa a casar `hanna-*.gpg` | Mantém a rotina testada (`TestBackupScript`) quase intacta (risco 8), mantém verificação por descriptografia real de cada artefato e retenção simples por padrão de nome |
| 4 | Persistência de execuções/cópias | **B1 híbrido**: execuções em `activities` (kind `backup_daily`; statuses `EM_ANDAMENTO/CONCLUIDA/FALHOU` já coincidem com a spec §11 — Analysis §3.5) com metadados das cópias em `payload` JSONB (arquivo, tamanho, verificação); cópias listadas por varredura de `HANNA_BACKUP_DIR` (arquivos são a fonte da verdade: nome com timestamp, tamanho via `stat`, verificação registrada na execução que os produziu) | Sem migração nova (menos entidades, spec §10 permite); o estado em disco é sempre verdadeiro; auditoria fica em `audit_logs` como nos demais runners |
| 5 | Mecanismo de restore + concorrência | **C2 — fila `jobs`** (kind `backup_restore`), enfileirada **somente** pelo endpoint autenticado (RN-026 + guard dedicado espelhando `test_schedule_no_autonomous_creation.py`); o job roda no worker com `pg_restore --clean --if-exists --no-owner` sob `asyncio.Lock` **in-process** compartilhado com o job de backup (scheduler e Poller rodam no mesmo processo do worker — o lock cross-process é desnecessário); timeout via `HANNA_BACKUP_RESTORE_TIMEOUT_SECONDS` (default 300 s) | Evita bloquear a API (risco 5), dá estado `EM_ANDAMENTO` visível, e o lock in-process resolve o risco 6 (backup×restore simultâneos) sem infra extra; enqueue fora do endpoint autenticado é impossível por construção + teste de guard |
| 6 | Preservação da cópia pré-restore | O job de restore **gera primeiro uma cópia de segurança do banco atual** (reaproveita a rotina de backup, mesmo artefato `dump.gpg`), só então restaura; essa cópia entra na retenção normal | Cumpre a delegação da spec §17 ("cópia mais recente pré-restore permanece disponível") sem conceito novo de retenção; custo de disco limitado pela retenção vigente (REQ-057) |
| 7 | Local de exibição (QO-003) | **E1 — página dedicada** `/backup` (+ item em `SHELL_NAV_ITEMS`): último resultado, lista das cópias recentes e ação de restauração com dialog de confirmação | Recomendado pela análise (menor escopo coerente com REQ-059 + REQ-060 sem sobreposição com o dashboard); sem alteração no mural |
| 8 | Opt-in do job | `HANNA_BACKUP_ENABLED` default `false` (precedente `schedules_enabled`); quando desligado, o job não é registrado e a página mostra "backup desabilitado" | Comportamento operacional conservador; AC-068 validado com a flag ligada (dev/prod) |
| 9 | Notificação | Kind novo `backup`; mensagem de falha resumida, truncada `[:500]` (padrão `ScheduleRunRunner._fail`), apenas metadados (motivo curto, sem paths sensíveis além do necessário, sem conteúdo) | Reusa contrato vigente de notificação in-app; AC-070 |
| 10 | QO-001/QO-002 | Intervalo default **21600 s (6 h)** via `HANNA_BACKUP_INTERVAL_SECONDS`; restore via app cobre o banco; o `.env` é restaurado manualmente — procedimento documentado no `app/back/README.md` (descriptografar `config.gpg`, re-redigir, reiniciar contêineres) | Defaults já aprovados pelo PO na specification |

## 1. Arquitetura Proposta

```
worker (mesmo processo: APScheduler + Poller jobs)
  ├─ job "backup_daily" (intervalo, opt-in HANNA_BACKUP_ENABLED)
  │    └─ BackupRunner.run()
  │         ├─ subprocess: scripts/backup.sh (estendido — dump + config redigido)
  │         ├─ activities: backup_daily EM_ANDAMENTO → CONCLUIDA|FALHOU
  │         ├─ audit_logs: metadados das cópias (arquivo, tamanho, verificação)
  │         └─ NotificationService.notify("backup", ...) em FALHOU
  └─ job kind "backup_restore" (fila jobs — só enfileirado pelo endpoint autenticado)
       └─ RestoreRunner.run(artifact)
            ├─ asyncio.Lock (exclusão mútua com backup_daily, in-process)
            ├─ pré-restore: rotina de backup (cópia de segurança do estado atual)
            ├─ descriptografia → pg_restore --clean --if-exists --no-owner (timeout)
            └─ activities + audit_logs + notificação em falha

api
  ├─ GET  /api/v1/backups            → lista cópias (varredura do dir) + última execução
  └─ POST /api/v1/backups/restore    → valida artefato + enfileira backup_restore (202)

front
  └─ página /backup (lista, último resultado, restaurar com dialog de confirmação)
```

Fronteiras reusadas sem alteração: middleware de sessão (AC-073 por padrão),
`ActivityService`, `AuditLogRepository`, `NotificationService`, fila `jobs`
(`FOR UPDATE SKIP LOCKED`), migrations forward-only (nenhuma migração nova —
decisão 4).

## 2. Alternativas Técnicas Consideradas

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| A1 — runner invoca `scripts/backup.sh` via subprocess | Reaproveita rotina já testada (suíte `TestBackupScript`); acopla por exit code/stderr | **escolhida** |
| A2 — rotina reimplementada em Python | Parsing estruturado, mas duplica lógica validada e diverge dos testes vigentes | descartada |
| A3 — só registrar o job (script manual) | Inviável: REQ-054 exige execução pelo worker | descartada |
| B1 — `activities` + varredura do diretório | Sem migração; payload JSONB carrega metadados; listagem lê o disco (fonte da verdade) | **escolhida** |
| B2 — tabela dedicada v014 | Consultas tipadas, porém nova entidade sem necessidade real (spec §10 minimiza) | descartada |
| B3 — híbrido tabela+atividade | Custo de migração sem ganho sobre B1 neste escopo | descartada |
| C1 — restore síncrono na API | Simples, mas bloqueia requisições (risco 5) e o lock de concorrência não cruzaria processos | descartada |
| C2 — restore na fila `jobs` | Reusa infra vigente; estado visível; lock in-process resolve risco 6 | **escolhida** |
| C-extra — snapshot pré-restore | Custo de disco/tempo; exigido pela delegação da spec §17 | **escolhida** (dentro do C2) |
| D1 — redação por denylist | Cobre `.env` real; risco residual mitigado por teste dedicado | **escolhida** |
| D2 — allowlist | Conservadora demais: perderia chaves legítimas desconhecidas | descartada |
| D3 — copiar `.env.example` | Sem segredos por construção, mas não reflete a configuração real (prejudica QO-002) | descartada |
| E1 — página dedicada `/backup` | Cobre REQ-059+REQ-060 com escopo mínimo; +1 item de nav | **escolhida** |
| E2 — seção no mural | Fluxo de restauração exigiria UI adicional de qualquer forma; sobreposição | descartada |

## 3. Riscos Técnicos, Modos de Falha e Limites

| Risco | Mitigacao/Controle | Responsável |
|-------|--------------------|-------------|
| Ferramentas ausentes na imagem (Analysis risco 1) | `apt-get install -y --no-install-recommends postgresql-client gnupg` no Dockerfile; verificação no build (`pg_dump --version`, `gpg --version`, `pg_restore --version`) | Implementação |
| Vazamento de segredos (risco 2) | Redação por denylist + teste dedicado que varre o artefato de config e logs/auditoria em busca dos valores reais; RNF-013 | Implementação + testes |
| Restore destrutivo em banco vivo (risco 3) | RN-026 (confirmação explícita no front + guard de enqueue), snapshot pré-restore obrigatório (decisão 6), auditoria completa, `pg_restore --clean --if-exists --no-owner` | Implementação + PO (aceite do fluxo) |
| Retenção apagar pré-restore (risco 4) | Pré-restore é um artefato normal `hanna-<ts>.dump.gpg`; sobrevive à retenção por idade como qualquer cópia (janela = retenção configurada) | Decisão 6 registrada |
| Restore longo (risco 5) | Fila `jobs` + `HANNA_BACKUP_RESTORE_TIMEOUT_SECONDS` (default 300 s); falha por timeout vira `FALHOU` + notificação | Implementação |
| Concorrência backup×restore (risco 6) | `asyncio.Lock` in-process no worker (scheduler e Poller são o mesmo processo); `max_instances=1` no job de backup | Implementação |
| Passphrase/diretório no container (risco 7) | Compose: volume `hanna_backups` (worker rw, api ro) + bind-mount read-only do arquivo de passphrase (600 no host); documentado no `.env.example` e README | Implementação + operação |
| Regressão em `backup.sh` (risco 8) | Extensão mínima (novo artefato + padrão de retenção); suíte `TestBackupScript` estendida e mantida verde | Implementação + testes |
| Conexões ativas atrapalham `--clean` (risco 3 derivado) | `pg_restore` com `--if-exists` tolera ausência; em conflito, falha registrada `FALHOU` com motivo (usuário pode reexecutar); opção futura: terminar backends antes do restore (fora do escopo mínimo) | Registro no plano |
| Extensão `vector` no alvo (risco 9) | Restore é sempre no mesmo banco de origem (dump completo inclui a extensão); sem restore cross-banco neste escopo | Escopo |
| RPO de até 6 h (risco 10) | Default aprovado pelo PO (QO-001); intervalo configurável | Aceito |

Limites: restore suportado para banco de pequeno porte (RNF-014); não há
replicação off-site nem restauração automática (fora do escopo da spec).

## 4. Componentes Envolvidos

- `BackupRunner` (novo, `features/backup/`) — orquestra o job `backup_daily`: subprocess do script, atividade, auditoria, notificação em falha;
- `RestoreRunner` (novo, `features/backup/`) — job `backup_restore`: lock, snapshot pré-restore, descriptografia, `pg_restore`, registro;
- `BackupRepository`/service de listagem (novo) — varredura de `HANNA_BACKUP_DIR` + última execução via `activities` (kind `backup_daily`);
- `scripts/backup.sh` (alterado) — artefato de configuração redigido + retenção `hanna-*.gpg`;
- `Dockerfile` (alterado) — `postgresql-client` + `gnupg`;
- `docker-compose.yml` (alterado) — volumes/envs de backup em `api` e `worker`;
- `settings.py` (alterado) — `backup_enabled`, `backup_interval_seconds`, `backup_dir`, `backup_passphrase_file`, `backup_retention_days`, `backup_restore_timeout_seconds`;
- Router/DTO de backup (novo, `features/backup/`) — `GET /backups`, `POST /backups/restore`;
- Front `features/backup/` + página `/backup` (novos) — lista, último resultado, restauração com confirmação.

## 5. Arquivos e Classes Afetados

### 5.1 Novos

- `app/back/src/hanna/features/backup/__init__.py`, `runner.py` (`BackupRunner`), `restore_runner.py` (`RestoreRunner`), `service.py` (listagem + validação de artefato + enqueue), `router.py`, `dto/models.py` (`BackupCopyInfo`, `BackupStatusResponse`, `RestoreRequest/Response`), `dependencies.py`;
- `app/back/tests/unit/test_backup_runner.py` — runner com subprocess fake;
- `app/back/tests/unit/test_backup_config_redaction.py` — redação do `.env`;
- `app/back/tests/integration/test_backup_flow.py` — job real (gpg real, pg_dump stub), atividade/notificação/retenção;
- `app/back/tests/integration/test_restore_no_autonomous_creation.py` — guard RN-026;
- `app/back/tests/e2e/backup/backup.spec.ts` — página, confirmação e resultado;
- `app/front/src/features/backup/backup.api.ts`, `backup-view.tsx` (ou página equivalente);
- `app/front/src/app/(shell)/backup/page.tsx`.

### 5.2 Alterados

- `app/back/scripts/backup.sh` — etapa 2b: copiar `.env` (ou o arquivo configurado via `HANNA_BACKUP_CONFIG_FILE`, default raiz do compose) com redação denylist → `hanna-<ts>.config.gpg`; verificação (descriptografia) do novo artefato; retenção passa a `-name 'hanna-*.gpg'`;
- `app/back/Dockerfile` — instalar `postgresql-client` e `gnupg`;
- `docker-compose.yml` — serviço `worker`: `HANNA_POSTGRES_*` explícitos, `HANNA_BACKUP_ENABLED/DIR/PASSPHRASE_FILE/INTERVAL_SECONDS/RETENTION_DAYS`, volumes `hanna_backups` (rw) e passphrase (ro); serviço `api`: `HANNA_BACKUP_DIR`, volume ro, `HANNA_BACKUP_RESTORE_TIMEOUT_SECONDS`; volume nomeado `hanna_backups`;
- `app/back/src/hanna/config/settings.py` — campos novos (padrão `digest_interval_seconds`; `backup_enabled` padrão `false`, precedente `schedules_enabled`);
- `app/back/src/hanna/worker/scheduler.py` — job `backup_daily` (intervalo, flags dos sweeps: `max_instances=1`, `coalesce=True`, `misfire_grace_time=None`);
- `app/back/src/hanna/worker/__main__.py` — compor `BackupRunner`/`RestoreRunner`, handler `backup_restore` na fila `jobs` (só registrado com `backup_enabled`), passar lock compartilhado;
- `app/back/src/hanna/main.py` — incluir router de backup;
- `app/back/tests/integration/test_session_required.py` — novas rotas em `PROTECTED_PATHS`;
- `app/front/src/components/shell/nav-items.ts` — item `/backup`;
- `.env.example` (raiz) e `app/back/.env.example` — documentar `HANNA_BACKUP_*`;
- `app/back/README.md` — procedimento manual de restauração do `.env` (QO-002) e habilitação do backup.

## 6. Testes Previstos

| Critério | Teste | Tipo |
|----------|-------|------|
| AC-068 | `test_backup_runner.py` (sucesso → atividade `CONCLUIDA` + metadados); `test_backup_flow.py` (job com gpg real/pg_dump stub gera cópia verificada) | unitário + integração |
| AC-069 | `test_backup_config_redaction.py` (chaves sensíveis redigidas; valores reais ausentes); asserção em `test_backup_flow.py` de que auditoria/atividade/notificação não contêm segredos | unitário + integração |
| AC-070 | `test_backup_runner.py` (script falha → `FALHOU` + `NotificationService.notify("backup", …[:500])`; sem conteúdo sensível); teste de reexecução (próximo ciclo tenta de novo — mesma lógica do digest) | unitário |
| AC-071 | `test_restore_no_autonomous_creation.py` (kind `backup_restore` só sai do endpoint autenticado); `test_backup_flow.py` (restore com stubs: snapshot pré-restore criado, `pg_restore` chamado com args corretos, resultado registrado); `backup.spec.ts` (dialog de confirmação obrigatório) | integração + e2e |
| AC-072 | Extensão de `TestBackupScript` (retenção casa `hanna-*.gpg`; `0` não apaga) | unitário (regressão vigente) |
| AC-073 | `test_session_required.py` com `/api/v1/backups` e `/api/v1/backups/restore` | integração (regressão vigente) |
| AC-074 | Teste de integração do `GET /backups` (lista + último resultado) + `backup.spec.ts` (página exibe estado) | integração + e2e |
| — | Guard de regressão geral: suíte completa pytest (baseline 422 + novos), ruff, mypy; front lint/tsc/build; Playwright | suíte |

Validação ao vivo (pós-implementação): job real no worker com gpg/pg_dump
reais no container; restore ponta a ponta em banco de dev; inspeção de
logs/auditoria por ausência de segredos.

## 7. Ordem de Implementação

1. **Imagem e infra** — Dockerfile (+`postgresql-client`, `gnupg`), compose (volumes/envs), `.env.example`, settings — verifica com build da imagem (`pg_dump --version` dentro do container) e `docker compose up` (AC-068 pré-condição);
2. **`backup.sh` estendido** — artefato `config.gpg` redigido + retenção `hanna-*.gpg` — verifica com `TestBackupScript` estendida e verde (AC-069, AC-072);
3. **`BackupRunner` + job `backup_daily`** — runner, scheduler (opt-in), atividade/auditoria/notificação — verifica com `test_backup_runner.py` + `test_backup_flow.py` (AC-068, AC-069, AC-070);
4. **Listagem (REQ-060)** — service de varredura + `GET /backups` — verifica com teste de integração e `test_session_required.py` (AC-073, AC-074);
5. **Restore na fila `jobs`** — endpoint `POST /backups/restore` + `RestoreRunner` (lock, snapshot pré-restore, `pg_restore` com timeout) + guard RN-026 — verifica com `test_restore_no_autonomous_creation.py` + teste de fluxo (AC-071);
6. **Front** — página `/backup` + nav + api client + dialog de confirmação — verifica com lint/tsc/build e `backup.spec.ts` (AC-071, AC-074);
7. **Validação ao vivo + regressão** — suíte completa, ruff/mypy, Playwright, validação AC-068..074 no ambiente compose — verifica com evidências no `testing-evidence.md`.

Dependências: 1→2 (ferramentas para testes de round-trip), 2→3 (artefatos), 3→5 (rotina reusada no snapshot pré-restore), 4/5→6 (contratos antes da UI), 7 ao final.

## 8. Decisões Pendentes

> Nenhuma questão funcional em aberto. Itens de operação registrados:

| Questão | Responsável | Status |
|---------|-------------|--------|
| Criar o arquivo de passphrase no host (`chmod 600`) e habilitar `HANNA_BACKUP_ENABLED=true` nos ambientes-alvo | Operação (Tiago Ventura) | registrada — pré-condição de AC-068 em produção |
| Procedimento manual de restauração do `.env` (QO-002) documentado no README | Implementação (passo 1) | no plano |

## 9. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Plano inicial derivado da specification e analysis aprovadas; questões 1–10 da Analysis §7 resolvidas (seção 0) | Agente SDD (plan) |
