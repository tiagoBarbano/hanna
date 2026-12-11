# Independent Review — `backup-restauracao`

> **Domínio:** `hanna` • **Feature:** `backup-restauracao`
> **Run SDD:** `docs/plan/sdd-runs/backup-restauracao.json`
> **Entradas recebidas:** specification, analysis, implementation plan,
> plan-validation (V-01..V-08), testing-evidence, traceability, diff
> `4cbd99e~1..HEAD` (`app/back`, `app/front`, Dockerfile, compose, `.env.example`)
> e standards do repositório — sem o histórico ou as conclusões do
> implementador.
>
> Este relatório **não aprova o gate `codeReview`**; a decisão é humana e
> registrada no run.

---

## 0. Limitações do Contexto

- Revisão executada em subagente novo, sem histórico do implementador; todos
  os artefatos e o diff foram lidos diretamente na fonte.
- Verificação executada localmente nesta revisão (não apenas alegação do
  implementador): `pytest` dos 38 testes novos que rodam sem testcontainers
  (`test_backup_runner.py` 13, `test_backup_config_redaction.py` 7,
  `test_backup_flow.py` 13, `test_restore_no_autonomous_creation.py` 5) →
  **38/38 verdes**; `ruff check` limpo nos arquivos do run; `mypy` limpo em
  `src/hanna/features/backup` (8 arquivos).
- **Não executadas nesta revisão:** suíte completa com testcontainers
  (465 testes), Playwright (26 e2e) e validação ao vivo na stack Docker —
  dependem de infraestrutura externa; para esses itens confio nas evidências
  de `testing-evidence.md` (declarado como evidência de terceiros, não
  reproduzida aqui). Nenhum alvo em execução foi autorizado para DAST.
- Caminho deste relatório segue o caminho pedido pelo orquestrador
  (`<feature>/independent-review.md`); a convenção do agente
  (`sdd/agents/sdd-review.agent.md`) seria `<feature>/reviews/<run-id>-independent-review.md` —
  o orquestrador deve vincular o caminho usado em `artifacts.independentReview`.

## 1. Diagnóstico Geral

A entrega implementa a specification `backup-restauracao` de forma fiel ao
plano aprovado: backup agendado no worker (`backup_daily`, opt-in
`HANNA_BACKUP_ENABLED`, default 6 h), estendendo `scripts/backup.sh` com o
artefato de configuração redigido (`config.gpg`); listagem via `GET
/api/v1/backups` (varredura do diretório + cruzamento com `audit_logs`);
restauração exclusivamente por fila `jobs` (kind `backup_restore`)
enfileirada pelo endpoint autenticado `POST /api/v1/backups/restore`, com
snapshot pré-restore fail-closed, `pg_restore --clean --if-exists --no-owner`
com timeout e `max_attempts=1`; página `/backup` no front com dialog de
confirmação. Nenhuma funcionalidade extra fora do escopo aprovado foi
identificada (snapshot pré-restore e página dedicada decorrem de delegações
explícitas da spec §17 e do QO-003).

As resalvas V-01..V-08 da validação do plano estão todas tratadas no código,
e as quatro correções da validação ao vivo (`fa1cc3f`, `0ca620d`, `3960c6c`,
`59c0c16`) foram verificadas como corretas (seção 6). Os requisitos de
segurança centrais (RNF-013) e a regra RN-026 estão atendidos com evidência
de código e de teste.

**Um único entregável aprovado do plano está ausente**: o `app/back/README.md`
não foi atualizado (procedimento de restauração manual do `.env` — QO-002 —
e habilitação em produção), achado classificado como **ALTA** na seção 2.

## 2. Problemas por Severidade

### Bloqueante

Nenhum.

### ALTA (deve ser resolvida antes do gate `codeReview`)

| # | Problema | Evidência | Recomendação |
|---|----------|-----------|--------------|
| A-01 | **README não atualizado — procedimento QO-002 e habilitação em produção ausentes.** O plano (decisão 10 e §5.2) e a resolução da ressalva V-01 exigem documentar em `app/back/README.md` (a) o procedimento manual de restauração do `.env` (descriptografar `config.gpg`, re-redigir, reiniciar contêineres) e (b) a habilitação do backup em produção. O diff `4cbd99e~1..HEAD` **não toca** `app/back/README.md`; a seção existente descreve apenas a rotina legada (cron externo, RNF-003) e nada menciona `config.gpg`, `HANNA_BACKUP_ENABLED` ou restore. Em produção (topologia minipc, sem o mount `./.env` do dev compose) não há documento de operação — lacuna que a própria V-01 usava como mitigação | `docs/domains/hanna/backup-restauracao/implementation-plan.md:27,139,175`; `app/back/README.md:72-94` (única seção de backup, legada); `git diff --stat 4cbd99e~1..HEAD` (arquivo ausente da lista) | Escrever a seção de operação no README (ou registrar desvio com aprovação humana no run). Não altera código; é entregável aprovado do plano |

### MÉDIA

Nenhuma. (As resalvas V-03..V-08 foram verificadas como tratadas — seção 6.)

### BAIXA

| # | Problema | Evidência | Recomendação |
|---|----------|-----------|--------------|
| B-01 | **Estado de verificação lossy: lookback 20 entradas × até 50 cópias exibidas.** `_VERIFICATION_LOOKBACK = 20` (`service.py:44`) enquanto `_MAX_COPIES = 50` (`service.py:47`). Com intervalo de 6 h, cópias mais antigas que ~20 execuções (~5 dias) aparecem como `desconhecida` na listagem mesmo tendo sido verificadas — o estado de verificação de REQ-060/AC-074 fica visualmente incorreto para cópias antigas (não é risco de segurança; o dump em si permanece criptografado e íntegro) | `app/back/src/hanna/features/backup/service.py:44,47,168-187` | Igualar o lookback à janela exibida (ou paginar o cruzamento), ou registrar o comportamento como conhecido na documentação da feature |
| B-02 | **Dump em texto claro temporário órfão em caso de crash.** O restore descriptografa para `tempfile.mkstemp(dir=backup_dir, prefix=".hanna-restore-", suffix=".dump")` (`restore_runner.py:145-148`) e remove no `finally` (`:196-198`). Se o processo for morto entre decrypt e unlink (OOM, SIGKILL, queda de energia), um dump **não criptografado** do banco completo permanece no diretório; nem a retenção (`find -name 'hanna-*.gpg'`, `backup.sh:166`) nem a listagem (`glob("hanna-*.gpg")`, `service.py:99`) casam esse nome — nunca é limpo nem exibido | `app/back/src/hanna/features/backup/restore_runner.py:145-148,196-198`; `app/back/scripts/backup.sh:166-167` | Varredura de `.hanna-restore-*` no início do runner (ou `trap` no processo) para limpar temporários órfãos; risco residual baixo (diretório 700, uid dedicado) |
| B-03 | **Flag desligada após enqueue gera job sem handler.** O handler `backup_restore` só é registrado com `backup_enabled=true` (`worker/__main__.py:353-356`). Um job enfileirado com a flag ligada e processado após restart com a flag desligada vira job órfão (`LookupError` → falha → `DEAD` com `max_attempts=1`). A V-04 cobre o endpoint com flag desligada, mas não este caminho de transição | `app/back/src/hanna/worker/__main__.py:353-356`; `app/back/src/hanna/features/backup/service.py:150-155` | Registrar como limite conhecido (operacional: não desligar a flag com jobs pendentes) ou tratar `LookupError` do kind com registro `FALHOU` explícito |
| B-04 | **E2E com flakes na primeira execução.** A evidência registra 6 flakes de interferência entre specs sob paralelo no estado compartilhado, resolvidos por reexecução sem alteração de código. Não é defeito da feature, mas indica fragilidade de isolamento da suíte Playwright no estado ao vivo compartilhado | `docs/domains/hanna/backup-restauracao/testing-evidence.md:21` | Investigar isolamento das specs (estado compartilhado/paralelismo) em atividade separada; fora do escopo desta correção |

### Informativo

| # | Observação | Evidência |
|---|------------|-----------|
| I-01 | **Restore bloqueia a fila de jobs do worker** (handlers sequenciais do poller, até o timeout de 300 s) e o `asyncio.Lock` é por processo (um worker no compose). Ambos são limites já registrados no plano (§3, V-08) — coerente com RNF-014/banco de pequeno porte; mantenha visível se houver escala horizontal futura | `implementation-plan.md:96-100`; `worker/__main__.py:310-345` |
| I-02 | **Restore recria as tabelas do dump** (`pg_restore --clean`): `jobs`/`activities` posteriores ao ponto do dump desaparecem; o rastro auditável fica em `audit_logs` (`BackupRestaurado`). Comportamento esperado de restauração destrutiva, diagnosticado e documentado pelo implementador; a decisão B1 (arquivos como fonte da verdade) absorve o efeito na listagem | `testing-evidence.md:62-87` |
| I-03 | **Egress de build no Dockerfile** (repositório PGDG `apt.postgresql.org` + chave `ACCC4CF8.asc` do postgresql.org, `signed-by`). Procedência verificável (chave assinada, cliente 16 alinhado ao servidor `pg16`); vale submeter ao agente de licenças/cadeia de suprimentos antes de produção | `app/back/Dockerfile:12-27` |
| I-04 | **Dev compose monta `./.env`** como fonte do artefato de configuração (read-only). O `.env` é gitignored (`.gitignore:2`) e o compose já o exige (`HANNA_POSTGRES_PASSWORD:?`); se ausente, o Docker criaria um diretório e o script falha fail-closed (`backup.sh:70-73`) — comportamento aceitável, mas o operador deve saber que o artefato `config.gpg` do dev é o `.env` real redigido | `docker-compose.yml` (worker, volumes); `app/back/scripts/backup.sh:70-73` |
| I-05 | **`RestoreRunner` recebe `passphrase_file=None`** quando não configurada: `gpg --passphrase-file None` falha → `FALHOU` + notificação (fail-closed, sem crash). Idem `backup.sh` (variável obrigatória). Correto, apenas registrado | `restore_runner.py:159-160`; `backup.sh:55` |

## 3. Cobertura da Specification

| Requisito | Implementação (verificada) | Teste/evidência | Status |
|-----------|---------------------------|-----------------|--------|
| REQ-054 | `BackupRunner` + job `backup_daily` no scheduler (intervalo configurável `HANNA_BACKUP_INTERVAL_SECONDS`, default 21600, opt-in); registra início/resultado/horário/metadados (atividade + `audit_logs` `BackupGerado`) | `runner.py:97-145`; `scheduler.py:85-92,164-176`; `test_backup_runner.py` (envs, registro/ausência por flag); ao vivo AC-068 | **PASS** |
| REQ-055 | pg_dump completo + `config.gpg` redigido (denylist de chaves + padrão de credencial em valor, `backup.sh:95-100,139-158`); gpg AES256; 700/600; fail-closed com config ausente (`backup.sh:70-73`); segredos só em metadados | `test_backup_config_redaction.py` (7, executados e verdes nesta revisão); ao vivo AC-069 | **PASS** |
| REQ-056 | Verificação por descriptografia real + `pg_restore --list` de cada artefato antes da retenção (`backup.sh:125-134,151-155`); saída ≠ 0 → `FALHOU` (`runner.py:138-141`) | `test_backup_config_redaction.py`; `test_backup_runner.py`; ao vivo AC-068 | **PASS** |
| REQ-057 | Retenção `hanna-*.gpg` (cobre dump + config) com `0` = não apaga (`backup.sh:163-168`) | `test_retention_covers_config_artifacts`; ao vivo AC-072 (cópia de 60 dias removida) | **PASS** |
| REQ-058 | Falha → atividade `FALHOU` + auditoria + notificação in-app kind `backup` truncada `[:500]`; falha de notificação não derruba o runner; próxima execução tenta de novo (job de intervalo) | `runner.py:204-228`; `test_backup_runner.py:218-283`; ao vivo AC-070 | **PASS** |
| REQ-059 | `POST /backups/restore` autenticado → fila `backup_restore` (`max_attempts=1`); snapshot pré-restore fail-closed; `pg_restore --clean --if-exists --no-owner` com timeout; resultado informado (202 + job) e registrado (atividade/evento/auditoria); dialog de confirmação no front | `router.py:69-91`; `service.py:130-166`; `restore_runner.py:126-210`; `backup-view.tsx:266-315`; e2e `backup.spec.ts:60-107` | **PASS** |
| REQ-060 | `GET /backups`: lista (nome, tamanho, data, verificação) + `last_run`; órfãs nunca ocultas (`desconhecida`) | `service.py:90-128`; `test_backup_api.py` (4); e2e; ao vivo AC-074 | **PASS** |
| RNF-013 | gpg AES256; diretório 700/arquivo 600 (`umask 077` + `chmod`); passphrase **somente** via arquivo (permissões verificadas, `backup.sh:76-80`; restore também usa `--passphrase-file`, `restore_runner.py:159`); credenciais do `pg_restore` via envs libpq derivadas da URL — **nunca em argv** (`restore_runner.py:61-75,216`); rotas protegidas por sessão (middleware default-deny + `PROTECTED_PATHS`); sem segredos em logs/notificações/auditoria (só metadados, motivos truncados) | `test_session_required.py`; `test_restore_no_autonomous_creation.py:58-64`; revisão de código acima | **PASS** |
| RNF-014 | Rotina no worker, fora do caminho das requisições; restore assíncrono com timeout `HANNA_BACKUP_RESTORE_TIMEOUT_SECONDS` (default 300 s); limites de fila/lock registrados (I-01) | `restore_runner.py:212-231`; `test_backup_flow.py` (timeout → FALHOU + notificação) | **PASS** (com limites documentados) |
| RN-026 | Enqueue **somente** em `service.request_restore`, chamado só pelo router autenticado; scheduler nunca agenda `backup_restore` (apenas `backup_daily`); `max_attempts=1` (sem retry automático de job destrutivo); confirmação explícita no UI (dialog com aviso de destrutividade); guard AST dedicado (3 camadas) | `service.py:130-166`; `scheduler.py:164-176`; `test_restore_no_autonomous_creation.py` (5, executados e verdes); e2e (Cancelar não enfileira; Confirmar enfileira) | **PASS** |
| AC-068..074 | Mapeados em `traceability.md` §3, todos com teste automatizado e evidência ao vivo; validados parcialmente nesta revisão (38 testes executados) | `traceability.md`; `testing-evidence.md` §2 | **PASS** |

**Escopo extra:** nenhum. Itens que poderían parecer extras decorrem de
delegações aprovadas: snapshot pré-restore (spec §17), página dedicada + item
de nav (QO-003/decisão E1), procedimento manual do `.env` (QO-002 — mas veja
A-01: o documento que o concretiza está ausente).

## 4. Divergências

1. **A-01 (ALTA):** README/QO-002 ausentes — único entregável do plano não
   entregue.
2. B-01..B-03: divergências menores de comportamento vs. plano/evidências
   (lookback de verificação, temporário órfão em crash, transição de flag) —
   nenhuma contradiz a specification.

## 5. Testes

- **Cobertura dos ACs:** Adequada. Cada AC-068..074 tem teste automatizado
  mapeado (`traceability.md` §3) e evidência ao vivo (`testing-evidence.md`
  §2). Os cenários da V-04 (backup desabilitado, artefato inválido, cópia
  ausente, timeout, falha de snapshot fail-closed, `max_attempts=1`) estão
  cobertos em `test_backup_flow.py` (verificados na listagem de testes e
  executados).
- **Guard RN-026:** robusto — 3 camadas (transporte 401, scan AST de
  referências ao kind com `AUTHORIZED`, verificação de que o scheduler não
  agenda restore + que `request_restore` só é chamado no router). Espelha o
  precedente `test_schedule_no_autonomous_creation.py`.
- **Segurança:** teste dedicado de redação cobre denylist **e** padrão de
  credencial em valor (V-02), fail-closed, permissões 600 e round-trip com
  gpg real; teste de metadados sem segredos em `test_backup_runner.py`.
- **Lacunas menores (não bloqueantes):** (a) não há teste automatizado para a
  transição de flag do B-03; (b) o e2e do front mocka contratos via
  `context.route` (aceitável pelo padrão da suíte, mas não exercita o backend
  real — a validação ao vivo cobre por fora); (c) suíte completa/e2e não
  reproduzidas nesta revisão (limitação da seção 0).
- **Qualidade:** 44 testes novos declarados; os 38 sem dependência de
  container executaram verdes nesta revisão; `ruff`/`mypy` limpos nos módulos
  revisados. Marcadores `SDD:` presentes e coerentes (commit `b703c71`
  confirmado como somente comentários).

## 6. Correções da validação ao vivo (item 4 do pedido)

| Commit | Correção | Avaliação |
|--------|----------|-----------|
| `fa1cc3f` | Resolução de `/app/scripts/backup.sh` (imagem instala via pip; `COPY scripts` do Dockerfile com `WORKDIR /app` torna o caminho válido) + fallback para a árvore do repo + fail-closed se nenhum existir; `secrets/` no `.gitignore` | **Correta e completa.** Verificado: `Dockerfile` copia `scripts` para `/app/scripts`; `_default_backup_script()` devolve o primeiro candidato (falha explícita) quando nenhum existe — coerente com AC-070 |
| `0ca620d` | Cruzamento de verificação via `audit_logs` (`BackupGerado`), já que o runner registra os artefatos verificados só na auditoria | **Correta.** `service.py:168-187` lê `list_page(action=BackupGerado)` e cruza com os nomes do disco; teste semeia a entrada e verifica `verificada`/`desconhecida`. Ressalva de lossiness registrada em B-01 (lookback 20) |
| `3960c6c` | `pg_restore` conecta via envs libpq (`_pg_env`: PGHOST/PGPORT/PGUSER/PGPASSWORD/PGDATABASE) derivadas da URL — credencial nunca em argv | **Correta.** `restore_runner.py:61-75,216`: `urlparse` + `unquote`, valores apenas no `env` do subprocesso; `--dbname` explícito (59c0c16) evita ambiguidade. Observação: `PGUSER` default `hanna` quando a URL não traz usuário — consistente com o default do projeto |
| `59c0c16` | `--dbname={db_name}` explícito + `postgresql-client-16` via PGDG (alinhamento cliente 16 ↔ servidor `pgvector/pgvector:pg16`) | **Correta.** `restore_runner.py:177-188`; `Dockerfile:12-27` (repositório assinado, `signed-by`). A explicação do dump PG17 (`SET transaction_timeout` ignorado pelo PG16) é consistente com o comportamento observado |

Conclusão: as quatro correções estão corretas; nenhuma introduz regressão
identificada (suíte dos testes tocados verde nesta revisão). A ressalva
remanescente mais relevante é B-01 (lookback), não coberta por nenhum dos
commits.

## 7. Verificação contra os Standards

| Standard/Seção | Evidência | Resultado | Pendência |
|----------------|-----------|-----------|-----------|
| `quality/code-review.md` — separação de camadas | Router sem regra de negócio (só valida contrato e chama service); regras no service; subprocesso no runner | atende | — |
| `quality/code-review.md` — API REST | Verbos corretos (GET estado, POST ação 202); status coerentes (401/404/409 documentados); DTOs Pydantic; sem paginação (limite fixo 50 — aceitável p/ escopo mínimo) | atende | — |
| `quality/code-review.md` — marcadores SDD | Marcadores em todos os módulos novos; `b703c71` cobre REQ-057/AC-072/AC-073; validador da traceability sem erros para os IDs da feature | atende | — |
| `quality/definition-of-done.md` — segurança | RNF-013 verificado na seção 3; segredos fora de logs/argv/notificações | atende | — |
| `quality/definition-of-done.md` — testabilidade/observabilidade | Executor injetável nos runners; logs estruturados (`backup_daily_done/failed`, `backup_restore_done/failed`); atividades + auditoria + notificação | atende | — |
| `backend/python-*` | Typos/Annotações (`ANN`), type hints completos, `mypy` limpo, `ruff` limpo (executados nesta revisão) | atende | — |
| `frontend/nextjs-typescript.md` | Feature-first (`features/backup/` + página `(shell)/backup`), tipagem forte com zod espelhando os DTOs, acessibilidade no dialog (`role="dialog"`, `aria-modal`, `aria-label`), padrão de view existente | atende | — |
| `docs/security-process.md` §2 (etapa 4) | Revisão de código com foco em segurança executada nesta atividade; novas dependências de build (PGDG/gnupg) registradas em I-03 para avaliação de licenças/cadeia | atende | Avaliação standalone de licenças antes de produção (sugestão, não bloqueio desta revisão) |
| `sdd-review.agent.md` — isolamento | Subagente novo, sem histórico do implementador; artefatos lidos na fonte; testes reexecutados | atende | — |

## 8. Segurança e Operação (foco da feature)

**Verificado e conforme:**

1. **Segredos em logs/auditoria/notificações:** runners registram apenas
   metadados (nome/tamanho de arquivo, motivo truncado a 200/500 chars);
   `test_backup_runner.py::test_artifacts_metadata_only_no_secrets` e
   `test_secrets_redacted_in_config_artifact` atestam; ao vivo AC-069
   inspecionou logs/auditoria.
2. **Redação do `.env`:** denylist de chaves (incl. `DATABASE_URL`/`DSN` —
   V-02) **mais** padrão de credencial em valor `scheme://user:pass@`
   (`backup.sh:95-100`); teste reproduz o mesmo pipeline `sed` e assevera
   ausência dos valores reais. Limite inerente ao denylist (D1): segredos em
   chaves fora do padrão e valores fora do formato URL não são redigidos —
   risco aceito e registrado no plano; não há teste que varra valores reais
   genéricos no artefato além dos conhecidos do teste.
3. **Criptografia/permissões:** gpg simétrico AES256, `umask 077`, dir 700,
   artefatos 600, passphrase 600 obrigatória com checagem de modo
   (`backup.sh:76-83,117-123,145-150`); temporários por `trap`.
4. **Passphrase:** somente via `--passphrase-file` (script e restore); nunca
   em argv; compose monta read-only de `./secrets/backup.pass` (gitignored).
5. **Credenciais do banco:** restore via envs libpq (`_pg_env`), nunca argv
   (fix `3960c6c`); `backup.sh` usa `PGPASSWORD=` no env do `pg_dump` com
   `--no-password` (interação nunca necessária).
6. **SSRF/superfície de rede:** nenhum input externo alcança host/porta —
   destino do banco vem de env; artefato de restore validado por regex
   estrita (`^hanna-\d{8}T\d{6}Z\.dump\.gpg$` — sem path traversal, validado
   em duas camadas: `service.py:145` e `restore_runner.py:128`); comandos
   sempre como lista (sem shell, sem injeção); sem egress em runtime
   (local-first).
7. **Rotas sem sessão:** middleware default-deny (`PUBLIC_PATHS` fechado);
   `/api/v1/backups` em `PROTECTED_PATHS`; 401 verificado por teste
   (`test_restore_no_autonomous_creation.py:58-64`, `test_session_required.py`).
8. **RN-026:** verificado na seção 3 — scheduler nunca agenda restore;
   enqueue só pelo endpoint autenticado; `max_attempts=1`; UI exige
   confirmação com aviso de destrutividade e snapshot pré-restore.

**Riscos de operação (item 6 do pedido):** lock in-process e bloqueio da fila
são limites documentados e aceitos (I-01); retenção só após sucesso é
comportamento vigente da spec (REQ-057); o efeito de rollback de
`activities`/`jobs` pelo restore é esperado e diagnosticado (I-02); B-02
(temporário órfão em crash) é o único risco de segurança residual novo
identificado nesta revisão.

## 9. Evidências

- Diff inspecionado: `git log/diff 4cbd99e~1..HEAD -- app/back app/front`
  (+ Dockerfile, `docker-compose.yml`, `.env.example`, `.gitignore`);
  commits `4cbd99e`, `94ac61e`, `fa1cc3f`, `0ca620d`, `3960c6c`, `59c0c16`,
  `b703c71`.
- Testes executados nesta revisão: 38/38 verdes (arquivos listados na seção
  0); `ruff check` limpo; `mypy` limpo (8 arquivos de `features/backup`).
- Artefatos lidos na fonte: specification, analysis (via validação/plano),
  implementation-plan, plan-validation, testing-evidence, traceability,
  standards (`quality/code-review.md`, `quality/definition-of-done.md`,
  `frontend/nextjs-typescript.md`, `docs/security-process.md`).

## 10. Resultado da revisão

**Implementação conforme a specification** nos requisitos, RNFs, RN-026 e ACs
verificados, com segurança (RNF-013) e RN-026 atendidos com evidência de
código e de teste; correções da validação ao vivo corretas; nenhuma
funcionalidade fora de escopo.

**Condição para o gate `codeReview`:** resolver o achado **A-01** (README —
procedimento QO-002 e habilitação em produção) ou registrar o desvio com
decisão humana explícita no run. Os achados BAIXA (B-01..B-04) e
INFORMATIVOS não bloqueiam, mas B-01/B-02 devem entrar no backlog ou no
registro de riscos do run.

Esta revisão **não aprova** o gate `codeReview` nem o PR — a decisão é humana
e deve ser registrada no run com aprovador e evidência.

## 11. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Revisão independente (nível médio): cobertura REQ-054..060/RNF-013/014/RN-026/AC-068..074 verificada; 1 achado ALTA (A-01 README/QO-002), 4 BAIXA, 5 informativos; correções `fa1cc3f`/`0ca620d`/`3960c6c`/`59c0c16` validadas; gate **não** aprovado neste relatório | Agente SDD (revisor independente) |