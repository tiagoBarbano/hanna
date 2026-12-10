# Plan Validation — Backup e restauração agendados com verificação

- **Run:** `backup-restauracao` (`docs/plan/sdd-runs/backup-restauracao.json`;
  pré-condição da Etapa 3 verificada: `implementationPlan: approved`,
  `planValidation: in_progress` — este documento **não altera o run**)
- **Data:** 2026-12-10
- **Plano:** `docs/domains/hanna/backup-restauracao/implementation-plan.md`
- **Especificações:** `specification.md` (REQ-054..060, RNF-013/014, RN-026,
  AC-068..074, QO-001..003 com defaults aprovados) + `analysis.md`
  (riscos 1-11, alternativas A1-A3/B1-B3/C1-C2/D1-D3/E1-E2, questões 1-10)
- **Validador:** agente SDD **independente** (somente leitura no código; este
  documento é a única alteração produzida nesta atividade — nenhum código,
  teste, outro documento ou o run foram alterados)
- **Formato de referência:** precedente
  `docs/domains/hanna/digest-diario-mural/plan-validation.md`

## Veredito

**APROVADO COM RESSALVAS.** O plano cobre todos os requisitos/RNFs/regra/ACs
da specification, resolve as questões 1-10 da Analysis §7 na seção 0, e as
premissas de código foram verificadas diretamente contra o código-fonte
(seção 2) — são verdadeiras nos pontos essenciais, incluindo as duas decisões
mais críticas (B1 sem migração e C2 com lock in-process). Nenhuma
funcionalidade extra fora do escopo aprovado foi identificada.

**Porém, duas ressalvas bloqueiam o início da implementação até revisão
direcionada do plano:** V-01 (origem do arquivo `.env` a ser copiado não
está especificada e é inviável na forma de deploy em contêiner como o plano
o descreve — REQ-055) e V-02 (denylist da redação não cobre chaves cujo
valor embute segredo, ex. `HANNA_DATABASE_URL` — RNF-013/AC-069). As demais
ressalvas (V-03..V-08) são resolvidas durante a implementação sem mudança de
escopo aprovado.

## 1. Cobertura requisito → passo do plano

| Critério | Passo(s)/decisão do plano | Avaliação |
|----------|---------------------------|-----------|
| REQ-054 (job no worker, intervalo configurável, registra início/resultado/horário/metadados) | §0 #1/#4/#8; §1; §5.2 (settings, scheduler, `__main__`); §7 passo 3 | PASS — B1: atividade `backup_daily` (payload JSONB com cópias) + `created_at/updated_at` cobrem registro e metadados; statuses coincidem com spec §11 (verificado em `V008__activities_notifications.sql:5`) |
| REQ-055 (banco completo + `.env` sem segredos, criptografado, permissões restritas, sem segredos em logs/auditoria/notificações) | §0 #1/#2/#3; §5.2 (backup.sh, Dockerfile, compose); §7 passos 1-2 | **PASS parcial** — mecanismo de redação e criptografia cobertos, mas a **origem** do `.env` não é especificada nem exequível no contêiner → **V-01**; denylist insuficiente para valores que embutem segredo → **V-02** |
| REQ-056 (toda cópia verificada; não verificada = falha) | §0 #3; §5.2; §7 passo 2 | PASS — verificação por descriptografia real de cada artefato (`dump.gpg` e `config.gpg`); rotina vigente já falha fechada (`backup.sh:98-107`) |
| REQ-057 (retenção; `0` desativa) | §0 #3; §5.2; §7 passo 2 | PASS — retenção passa a `-name 'hanna-*.gpg'` (cobre os dois artefatos); `0` = não apaga já vigente (`backup.sh:113-116`) |
| REQ-058 (falha → notificação in-app + `FALHOU` + nova tentativa na próxima execução) | §0 #9; §5.2 (`BackupRunner`); §7 passo 3 | PASS — kind `backup`, truncamento `[:500]` (padrão verificado `schedules/runner.py:194`); reexecução no próximo ciclo (mesma lógica do digest) |
| REQ-059 (fluxo de restauração: seleção, confirmação explícita, resultado informado/registrado) | §0 #5/#6/#7; §1; §5.1/§5.2; §7 passos 5-6 | PASS — fila `jobs` + endpoint autenticado + dialog de confirmação + atividade/auditoria; semântica de retry do job destrutivo sem decisão explícita → **V-03** |
| REQ-060 (estado das cópias: lista recente + último resultado) | §0 #4/#7; §5.1 (service de varredura); §7 passo 4 | PASS — varredura do diretório (fonte da verdade) + última execução via `activities`; cópias órfãs (cron externo legado, spec §2) sem registro de execução → **V-06** |
| RNF-013 (criptografia gpg AES256, 700/600, passphrase só via arquivo, sessão autenticada, sem dados sensíveis em logs/notificações/auditoria) | §0 #2/#9; script vigente; middleware por padrão; §6 (AC-069/AC-073) | **PASS parcial** — infraestrutura vigente atende (verificado: `backup.sh:37,56-67,91-96`; `middleware.py:22-31,58-73`); vedações de segredo dependem de V-02 |
| RNF-014 (worker fora do caminho das requisições; banco pequeno porte) | §0 #5; §1; §3 (limites) | PASS — C2 assíncrono + timeout `HANNA_BACKUP_RESTORE_TIMEOUT_SECONDS`; limites registrados → **V-08** (informativo) |
| RN-026 (restauração só por ação humana explícita) | §0 #5; §5.1 (guard dedicado); §7 passo 5 | PASS — enqueue somente pelo endpoint autenticado + guard espelhando `test_schedule_no_autonomous_creation.py`; retry automático do job precisa de decisão → **V-03** |
| AC-068..AC-074 | §6 (mapeamento) | PASS com lacunas de cenário → **V-04** |
| QO-001 (intervalo 6 h) | §0 #10 | PASS — default 21600 s via `HANNA_BACKUP_INTERVAL_SECONDS` |
| QO-002 (restore via app cobre o banco; `.env` manual + procedimento) | §0 #10; §5.2 (`app/back/README.md`) | PASS — procedimento documentado (descriptografar `config.gpg`, re-redigir, reiniciar contêineres) |
| QO-003 (local da exibição, escopo mínimo) | §0 #7 | PASS — E1 página dedicada `/backup` + item de nav; sem alteração no mural |

**Funcionalidade extra:** nenhuma identificada. O snapshot pré-restore
(C-extra) decorre da delegação da spec §17; o item de nav + página dedicados
decorrem do QO-003 (escopo mínimo); o procedimento manual de `.env` decorre
do QO-002. Nada além do escopo aprovado da spec §3.1.

## 2. Verificação das premissas de código (contra o código-fonte)

Verificadas diretamente no código em 2026-12-10 (leitura somente). Fatos
observados separados das avaliações da seção 3.

### 2.1 Infra/deploy

- **Dockerfile** (`app/back/Dockerfile`): base `python:3.12-slim` (`:4`);
  únicos `COPY` de arquivos são `pyproject.toml`/`alembic.ini`/`src` (`:13-14`);
  usuário non-root `hanna` uid 10001 (`:22`). **Não há `apt-get`, nem
  `postgresql-client`, nem `gnupg` em nenhuma linha do arquivo (1-35).**
  Premissa do plano (risco 1): **VERDADEIRA** — as ferramentas estão ausentes.
- **docker-compose.yml**: serviço `worker` (`:69-99`) **não tem chave
  `volumes:`** e recebe apenas `HANNA_DATABASE_URL` + flags de schedules/external
  via `environment:` (`:77-93`); `network_mode: host` (`:76`); comando
  `python -m hanna.worker` (`:97`). **Não há `env_file:` em nenhum serviço**
  (verificado por grep). A API aplica `alembic upgrade head` no boot (`:49-52`).
  Interpolação `${HANNA_POSTGRES_*}` já existe na raiz (`:20-22`, `:39-41`).
  Premissas do plano (decisão 1): **VERDADEIRAS**. Fato adicional relevante:
  o worker usa rede do host e o postgres publica `127.0.0.1:5433` (`:25`),
  enquanto os defaults do script são `127.0.0.1:5432` (`backup.sh:50-51`) —
  ver V-07.
- **Ausência de `.env` nos contêineres:** confirmado (acima). A decisão 1 do
  plano monta somente volume de backup + passphrase; **nenhum ponto do plano
  especifica qual arquivo de configuração é copiado nem como ele chega ao
  worker** — ver V-01.

### 2.2 Rotina de backup existente

- **`app/back/scripts/backup.sh`**: etapas pg_dump custom (`:77-86`), gpg
  simétrica AES256 (`:90-96`), verificação por descriptografia +
  `pg_restore --list` (`:98-107`), retenção (`:112-117`) com padrão
  **`-name 'hanna-*.dump.gpg'`** (`:114`) e `0` = não apaga (`:113`).
  Envs obrigatórios (`:46-48`), checagem de passphrase com permissão
  restritiva (`:56-64`), `umask 077` (`:37`), `chmod 700`/`600` (`:66-67`,
  `:96`), temporários por `trap` (`:71-73`). Premissas do plano (decisão 3,
  risco 8): **VERDADEIRAS**. A extensão proposta (artefato `config.gpg` +
  retenção `hanna-*.gpg`) é compatível com a estrutura atual.
- **TestBackupScript** (`app/back/tests/unit/test_transport_encryption_and_backup.py:279-446`):
  cobre happy path com 700/600 e args (`:288-317`), passphrase permissiva
  recusada (`:319-327`), env obrigatório ausente (`:338-343`), falhas de
  dump/criptografia/verificação com limpeza (`:345-376`), retenção
  (`:378-393`) e round-trip com gpg real (`:395-446`). Premissa de
  regressão do plano: **VERDADEIRA** — a suíte existe e deve permanecer
  verde (o teste de retenção em `:383-393` usa `hanna-*.dump.gpg` e precisará
  de extensão, como o plano prevê).

### 2.3 Configuração, worker e contratos

- **`settings.py`**: `env_prefix="HANNA_"` (`:18`); opt-in `schedules_enabled`
  default `False` (`:270-276`); campo de intervalo `digest_interval_seconds`
  com `gt=0, le=86400` (`:298-306`). Padrões citados pela decisão 8/#10:
  **VERDADEIROS**.
- **`scheduler.py`**: `build_scheduler` (`:81-148`) registra jobs de intervalo
  com `max_instances=1`, `coalesce=True`, `misfire_grace_time=None` (`:109-111`
  e análogos); IDs de job em `:30,33,36,39`. Padrão citado pelo plano:
  **VERDADEIRO**.
- **`worker/__main__.py`**: `compose_worker` compõe **scheduler e Poller no
  mesmo processo** (handlers `:288-294`; Poller `:297-302`;
  `build_scheduler` `:303-310`); `run_worker` inicia o scheduler (`:348`) e
  cria a task do poller (`:350`) no mesmo event loop; `main` roda via
  `asyncio.run` (`:385`). **A premissa da decisão 5 (lock `asyncio.Lock`
  in-process válido porque scheduler e Poller rodam no mesmo processo do
  worker) é VERDADEIRA.** Gate opt-in por flag existente no padrão
  `schedules_enabled` (`:295-296`) — coerente com a decisão 8.
- **`worker/poller.py`**: handlers executados **sequencialmente** no loop do
  poller (`:63-66`); handler ausente → `LookupError` → falha do job (`:69-76`).
  Fato com duas consequências: (a) restore longo (timeout 300 s) bloqueia a
  fila de jobs do worker durante esse período; (b) se o handler
  `backup_restore` não for registrado (`backup_enabled=false`), um enqueue
  gera job órfão que falha em retry até `DEAD` — ver V-04/V-08.
- **`jobs/service.py`**: `handle_failure` **reexecuta** job falho com backoff
  até `max_attempts` (default 3, `:32,39`), marcando `DEAD` ao esgotar
  (`:97-113`). Fato não considerado pelo plano para o restore — ver V-03.
- **`jobs/repository.py`**: claim com `FOR UPDATE SKIP LOCKED` (`:3,96,103`) —
  premissa do plano **VERDADEIRA**.
- **Migrations**: `V008__activities_notifications.sql:5` — check constraint
  de `activities.status` = `('EM_ANDAMENTO','CONCLUIDA','FALHOU','CANCELADA')`
  — **coincide exatamente** com a spec §11; `notifications.kind` é TEXT sem
  constraint (`:25-31`), logo o kind novo `backup` não exige migração.
  `V009__jobs_audit.sql` — `jobs` tem `kind/payload/status/max_attempts/
  idempotency_key` e `audit_logs` tem `actor/action/target/payload`: o kind
  `backup_restore` e os metadados não exigem migração. Decisão 4 (B1 sem
  migração): **VIÁVEL** quanto ao schema.
- **Contratos reusados**: `ActivityService.start/complete/fail`
  (`activities/service.py:48-71`); `AuditLogRepository` em
  `activities/repository.py:201` com `record(actor, action, target, payload)`
  (`:207`); `NotificationService.notify(kind, message)`
  (`notifications/service.py:24-26`, canal exclusivamente in-app);
  truncamento `message[:500]` e kind `schedule_run` em
  `schedules/runner.py:38,194`. Todas as premissas de reuso: **VERDADEIRAS**.
- **Auth**: `AuthMiddleware` exige sessão em toda rota fora de `PUBLIC_PATHS`
  (`auth/middleware.py:22-31,58-73`), resposta `session_required` (`:35`) —
  AC-073 atendida por padrão, sem alteração de middleware. Regressão por rota:
  `tests/integration/test_session_required.py:14-27` (`PROTECTED_PATHS`) —
  as novas rotas devem entrar na lista, como o plano prevê.
- **Guard RN-026 (precedente)**: `tests/integration/test_schedule_no_autonomous_creation.py`
  existe com scan AST + conjuntos `AUTHORIZED`/`forbidden_dirs` — padrão real
  para o guard dedicado de `backup_restore` citado pela decisão 5.

### 2.4 Front

- **`nav-items.ts`**: `SHELL_NAV_ITEMS` existe na forma citada — item `/backup`
  é acréscimo direto. **VERDADEIRO**.
- **Estrutura de páginas**: `app/front/src/app/(shell)/` contém as páginas
  existentes (dashboard, tasks, schedules, memory, etc.) — `backup/page.tsx`
  dentro de `(shell)` é aderente. **VERDADEIRO**.
- **Padrão de teste e2e**: Playwright em `app/front/tests/e2e/<feature>/<nome>.spec.ts`
  (ex. `tests/e2e/dashboard/dashboard-digest.spec.ts`; script `e2e` em
  `app/front/package.json:11`). **O plano erra o caminho**: §5.1 lista
  `app/back/tests/e2e/backup/backup.spec.ts`, mas `app/back/tests/` contém
  apenas `unit/`, `integration/` e `fixtures/` (não há `e2e/`) — ver V-05.
- **API client por feature** (`features/<feature>/<feature>.api.ts`): padrão
  real no front — aderente ao plano.

### 2.5 Avaliação das decisões críticas da seção 0

- **B1 sem migração (questão 4):** viável — statuses coincidem com V008,
  payload JSONB comporta os metadados exigidos pela spec §10, e a varredura
  do diretório cobre data/tamanho. Lacunas: exibição de cópias sem registro
  de execução (V-06) e o fato de `activities` ser feed visível do usuário
  (cada execução a cada 6 h cria uma atividade — aceitável pelo precedente
  do digest, mas deve ser consciente).
- **C2 com lock in-process (questão 5):** premissa verificada como
  verdadeira (§2.3). Consequências a registrar: bloqueio da fila de jobs
  durante restore longo e limite de escala (V-08); retry automático do job
  destrutivo (V-03).
- **Snapshot pré-restore (questão 6):** reaproveitar a rotina de backup é
  coerente (mesmo artefato `dump.gpg`, retenção normal). O plano não
  explicita que falha do snapshot deve **abortar** o restore (fail-closed) —
  incluído em V-04.
- **Redação do `.env` (questão 2):** ver V-01 (origem do arquivo) e V-02
  (denylist insuficiente). A justificação D1 > D2/D3 é razoável; o problema
  não é a alternativa escolhida, é a especificação incompleta.

## 3. Cobertura dos riscos da análise (1-11) e riscos novos

| Risco (analysis §5) | Cobertura no plano |
|---------------------|--------------------|
| 1 — ferramentas ausentes | Mitigado (decisão 1 + Dockerfile + verificação de build) |
| 2 — vazamento de segredos | **Parcial** — denylist + teste dedicado, mas vazio de cobertura para valores que embutem segredo em chave não sensível (V-02) |
| 3 — restore destrutivo em banco vivo | Mitigado (RN-026 + snapshot + auditoria + flags); pendência de retry automático (V-03) |
| 4 — retenção apagar pré-restore | Mitigado (decisão 6; janela = retenção configurada, registrada) |
| 5 — restore longo | Mitigado (C2 + timeout 300 s default) |
| 6 — concorrência backup×restore | Mitigado (lock in-process — premissa verificada; `max_instances=1`) |
| 7 — passphrase/diretório no contêiner | Mitigado (volumes + passphrase ro; V-07 detalha valores de env) |
| 8 — regressão em backup.sh | Mitigado (TestBackupScript estendida e mantida verde) |
| 9 — extensão vector no alvo | Tratado por escopo (restore no banco de origem) |
| 10 — RPO 6 h | Aceito (default aprovado pelo PO) |
| 11 — retenção só após sucesso | Comportamento vigente aceito pela spec (REQ-057) |

**Riscos novos não cobertos pelo plano:** (a) retry automático de job
destrutivo (V-03); (b) restore bloqueia a fila de jobs do worker e o lock é
por processo (V-08, limites); (c) endpoint de restore com flag desligada
gera job sem handler (V-04); (d) cópias órfãs na listagem (V-06).

## 4. Testes: mapeamento AC → teste e cenários faltantes

O §6 do plano mapeia AC-068..AC-074 para unit/integrado/e2e de forma
cobradora (guard RN-026, extensão de `TestBackupScript`, `PROTECTED_PATHS`,
`backup.spec.ts`). Cenários **ausentes** do mapeamento (→ V-04):

1. **Backup desabilitado** (`HANNA_BACKUP_ENABLED=false`): job não
   registrado; página mostra "backup desabilitado"; comportamento do
   `POST /backups/restore` com handler não registrado (deve ser recusado
   explicitamente, não gerar job órfão).
2. **Restore com cópia inexistente/corrompida**: validação de artefato no
   endpoint (citada na decisão 5 mas sem teste) e falha na descriptografia
   → `FALHOU` + notificação.
3. **Timeout do restore** (`HANNA_BACKUP_RESTORE_TIMEOUT_SECONDS`) →
   `FALHOU` + notificação (citado na tabela de riscos, sem teste).
4. **Falha do snapshot pré-restore** → restore abortado (fail-closed) +
   registro `FALHOU`.
5. **Retry do job de restore** (decisão explícita de `max_attempts` — ver
   V-03) e exibição de **cópia órfã** (sem execução registrável) na
   listagem (V-06).

## 5. Ressalvas

### V-01 — Origem do arquivo `.env` não especificada; inviável no contêiner como descrito (ALTA — **bloqueia o início da implementação**)

**Fatos:** compose não monta nenhum `.env` nos contêineres (não há `env_file:`
em `docker-compose.yml`; o worker recebe configuração só por `environment:`
— `docker-compose.yml:77-93`); o Dockerfile não copia `.env`
(`Dockerfile:13-14`); a decisão 1 do plano monta apenas o volume de backup e
a passphrase; o §5.2 do plano diz que o passo 2b copia "`.env` (ou o arquivo
configurado via `HANNA_BACKUP_CONFIG_FILE`, default raiz do compose)" —
caminho que **não existe dentro do contêiner do worker**.

**Avaliação:** REQ-055 exige o artefato de configuração em cada execução, mas
não há definição de (a) qual arquivo é a fonte em cada forma de deploy (raiz
`.env` no dev compose? `app/back/.env`? minipc em produção?), (b) como ele
chega ao worker (mount read-only? artefato pré-gerado?), nem (c) do
comportamento quando o arquivo estiver ausente (a spec §5 sugere falha
explícita; o plano é omisso). Como escrito, a decisão de projeto não é
executável na forma de deploy primária.

**Recomendação:** revisar o plano **antes dos passos 1-2** da ordem de
implementação: fixar a fonte por forma de deploy, o mecanismo de entrega ao
worker (ex.: mount read-only de um arquivo dedicado) e a política de ausência
(fail-closed coerente com a spec §5). Não muda o escopo funcional aprovado.

### V-02 — Denylist de redação não cobre chaves cujo valor embute segredo (ALTA — **bloqueia o início da implementação**)

**Fatos:** a denylist da decisão 2 casa nomes de chave com
`PASSWORD|SECRET|TOKEN|KEY|PASSPHRASE|PRIVATE|CREDENTIAL`. O
`app/back/.env.example:6` traz `HANNA_DATABASE_URL=postgresql://hanna:hanna_dev@localhost:5433/hanna`
— o **valor** contém credenciais e o **nome** da chave não casa com nenhum
padrão da denylist. O `.env` real de dev (gitignored) segue o mesmo formato.

**Avaliação:** um `.env` com `HANNA_DATABASE_URL` (ou qualquer
`*_URL`/`*_DSN` com credencial embutida) vazaria a senha do banco para o
artefato de configuração, violando RNF-013/AC-069. O teste dedicado
("nenhum segredo conhecido aparece") pode pegar o vazamento **se** comparar
com os valores reais, mas o desenho da denylist, como escrito, é insuficiente.

**Recomendação:** ampliar a denylist no plano (ex.: incluir `DATABASE_URL`/
`DSN`, ou redigir valores que casem com `scheme://usuario:segredo@`) e
estender o teste dedicado para varrer também padrões de credencial em valor
(`://[^/]*:[^@]*@`). Ajuste localizado na decisão 2; não muda o escopo.

### V-03 — Retry automático de job destrutivo sem decisão explícita (MÉDIA — não bloqueia, mas exige registro no plano)

**Fatos:** `JobService.handle_failure` reexecuta job `FAILED` com backoff até
`max_attempts` (default 3 — `jobs/service.py:32,39,97-113`). O plano não
define a semântica de retry para o kind `backup_restore`.

**Avaliação:** um restore que falha por timeout ou meio-do-caminho seria
**reexecutado automaticamente**, sem reconfirmação humana — tensiona RN-026
(ação humana explícita sobre a cópia selecionada) e pode repetir operação
destrutiva. Recomendação: `max_attempts=1` para `backup_restore` (falha →
`FALHOU` + notificação, nova tentativa só por nova ação do usuário), com
teste. Registrar a decisão no plano durante a implementação.

### V-04 — Cenários de teste ausentes e comportamento com flag desligada (MÉDIA — não bloqueia)

Cenários listados na seção 4 sem cobertura no §6: backup desabilitado
(incluindo recusa explícita do endpoint de restore quando o handler não está
registrado — hoje um enqueue geraria job sem handler → retry → `DEAD`,
`poller.py:69-76`); restore com cópia inexistente/corrompida; timeout;
falha do snapshot pré-restore (o plano deve explicitar abort fail-closed).
**Recomendação:** acrescentar esses casos ao §6 e fixar o comportamento do
endpoint com flag desligada no texto do plano.

### V-05 — Caminho errado para o teste e2e do front (BAIXA — correção exata)

O §5.1 do plano lista `app/back/tests/e2e/backup/backup.spec.ts`; não existe
`e2e/` em `app/back/tests/` (apenas `unit/`, `integration/`, `fixtures/`).
O padrão Playwright do projeto é `app/front/tests/e2e/<feature>/<nome>.spec.ts`
(ex.: `app/front/tests/e2e/dashboard/dashboard-digest.spec.ts`;
`app/front/package.json:11`). **Correção:**
`app/front/tests/e2e/backup/backup.spec.ts`. Não muda escopo.

### V-06 — Cópias órfãs na listagem (BAIXA — não bloqueia)

A spec §2 registra que a rotina hoje é manual/cron externo; cópias geradas
fora do app não terão registro de execução em `activities`. A decisão 4
("verificação registrada na execução que os produziu") não cobre esse caso:
a listagem deve exibi-las com estado de verificação explícito
("desconhecida/não verificada"), nunca ocultá-las silenciosamente. Registrar
o comportamento no plano (decisão 4) e cobrir no teste de integração de
`GET /backups`.

### V-07 — Valores de `HANNA_POSTGRES_*` no worker dependem da topologia (INFORMATIVA)

O worker usa `network_mode: host` (`docker-compose.yml:76`) e alcança o
postgres em `127.0.0.1:5433` (porta publicada em `:25`); os defaults do
script são `127.0.0.1:5432` (`backup.sh:50-51`). A decisão 1 manda passar
`HANNA_POSTGRES_*` "explícitos", mas o plano não fixa os valores por forma de
deploy — deixar os defaults faria o backup falhar no dev. Registrar os
valores corretos (dev: host 127.0.0.1, porta 5433) na revisão do plano ou na
implementação do passo 1.

### V-08 — Limites do lock in-process e do restore na fila (INFORMATIVA)

Verificado que scheduler e Poller rodam no mesmo processo/event loop
(`worker/__main__.py:303-310,297-302,348,350`), logo o `asyncio.Lock`
in-process é válido. Limites a registrar no plano: (a) handlers do poller
rodam sequencialmente (`poller.py:63-66`) — um restore de até 300 s bloqueia
os demais kinds de job nesse período; (b) o lock é por processo — a
exclusão mútua deixa de valer se houver mais de um worker (o compose tem um
único worker; não há plano de escala horizontal — registrar como limite
conhecido, coerente com RNF-014/banco de pequeno porte).

## 6. Decisões e pendências

- **Decisões da seção 0 avaliadas:** as questões 1-10 da Analysis §7 estão
  resolvidas com justificativas; B1 (questão 4) e C2 (questão 5) são
  viáveis conforme verificação da seção 2; D1 (questão 2) precisa de
  correção (V-01/V-02); E1 (questão 7) aderente ao QO-003.
- **Pendências que exigem devolução/revisão do plano antes da implementação:**
  V-01 e V-02 (revisão direcionada, sem reescrita).
- **Pendências resolvidas durante a implementação (sem mudança de escopo):**
  V-03..V-08.
- **Não há questão funcional nova** introduzida por esta validação; nenhuma
  dela contradiz a specification.

## 7. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Validação do plano (Etapa 3): veredito APROVADO COM RESSALVAS (V-01..V-08); premissas verificadas contra o código; V-01/V-02 bloqueiam o início da implementação até revisão do plano | Agente SDD (validador independente) |
