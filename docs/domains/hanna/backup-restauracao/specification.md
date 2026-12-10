# Specification — `Backup e restauração agendados com verificação`

> **Domínio:** `hanna`
>
> **Feature:** `backup-restauracao`
>
> **Status:** rascunho
>
> **Perfil de uso:** to-be
>
> **Run SDD:** `docs/plan/sdd-runs/backup-restauracao.json`
>
> **Fontes:**
>
> - Backlog priorizado do workspace (`docs/domains/hanna/backlog.md`,
>   item #5 — "Backup e restauração", decisão do PO Tiago Ventura em
>   2026-12-10 nesta conversa);
> - Infraestrutura existente: `app/back/scripts/backup.sh` (pg_dump →
>   criptografia gpg AES256 → verificação → retenção) e envs
>   `HANNA_BACKUP_*` (MVP, RNF-003/AC-019);
> - Decisões do PO na conversa de 2026-12-10: escopo (banco + `.env`),
>   disparo (job no worker), restauração (fluxo no app com confirmação
>   humana explícita), notificação (falhas).
>
> O status definitivo e a aprovação vivem no run SDD, não neste documento.

---

## 1. Objetivo

A HANNA mantém cópias de segurança recentes e **verificadas** do banco de
dados (que inclui a memória) e do arquivo de configurações, geradas
automaticamente em intervalo configurável, com aviso ao usuário quando a
rotina falhar e um fluxo de **restauração** executado somente mediante
confirmação humana explícita.

## 2. Contexto

Já existe uma rotina de backup do banco (`scripts/backup.sh`) que faz
`pg_dump` → criptografia gpg simétrica (AES256) → verificação por
descriptografia + `pg_restore --list` → retenção por dias, com permissões
restritas (MVP RNF-003/AC-019). Hoje ela é **manual/cron externa** e cobre
apenas o banco; não há **restauração** de nenhum tipo, nem visibilidade no
app sobre o resultado das rotinas.

O backlog (#5) pede backup **agendado** de banco + memória + configurações,
**com verificação**, como pré-requisito prático de produção/deployment.
A "memória" (tabela `memories`, pgvector) já está no PostgreSQL e é
coberta pelo dump; "configurações" hoje são variáveis de ambiente em
`.env` (decisão do PO: incluir o arquivo `.env`, **sem segredos**).

## 3. Escopo

### 3.1 Incluído

- Backup **agendado** executado pelo worker (job interno), em intervalo
  configurável (QO-001);
- Escopo do backup: **banco completo** (inclui memória) + **arquivo de
  configurações** (`.env` de referência, sem segredos);
- **Verificação** de integridade pós-backup (reuso do padrão vigente:
  descriptografia + validação da estrutura do dump);
- **Retenção** de cópias antigas conforme configuração vigente
  (`HANNA_BACKUP_RETENTION_DAYS`);
- **Notificação in-app em falha** da rotina (com registro de atividade);
- **Fluxo de restauração no app**: seleção de uma cópia existente,
  confirmação humana explícita e restauração do banco;
- Visibilidade mínima no app do estado das cópias (lista das cópias
  recentes e do último resultado — QO-003).

### 3.2 Não incluído

- Backup de modelos (GGUFs) e de volumes arbitrários do host (fora do
  `.env`; decisão do PO: "Banco + .env");
- Restauração automática ou agendada (restauração **só** por ação humana
  explícita — RN-026);
- Replicação/off-site de backups (destino local/volume já previsto na
  infra vigente);
- Criptografia nova (reuso da rotina gpg AES256 vigente);
- Alteração da política de criptografia em trânsito (RNF-003 vigente).

## 4. Atores

| Ator | Descrição |
|------|-----------|
| `owner` (single-user) | Usuário autenticado; dispara/visualiza backups e confirma restaurações |
| worker | Job interno que executa a rotina agendada de backup |

## 5. Pré-condições

- Rotina de backup configurada (`HANNA_BACKUP_DIR` e
  `HANNA_BACKUP_PASSPHRASE_FILE`); sem configuração, a rotina agendada
  registra falha explícita (não falha silenciosa);
- Usuário autenticado para acessar o app e o fluxo de restauração.

## 6. Requisitos Funcionais

- **REQ-054** — O worker executa a rotina de backup em intervalo
  configurável (QO-001), registrando para cada execução: início,
  resultado (`CONCLUIDA`/`FALHOU`), horário e metadados das cópias geradas.
- **REQ-055** — O backup agendado cobre o **banco completo** (incluindo
  a memória) e o **arquivo de configurações** (`.env`), criptografados no
  destino com as permissões restritas da infra vigente; segredos nunca
  entram em logs, auditoria ou notificações.
- **REQ-056** — Toda cópia gerada é **verificada** após a criptografia
  (descriptografia em temporário + validação da estrutura do dump); cópia
  não verificada é tratada como falha da execução.
- **REQ-057** — Cópias mais antigas que a retenção configurada
  (`HANNA_BACKUP_RETENTION_DAYS`) são removidas após sucesso da execução;
  retenção `0` desativa a remoção (comportamento vigente).
- **REQ-058** — Em falha da rotina agendada, o usuário recebe **notificação
  in-app** e a execução fica registrada como `FALHOU` (atividade +
  auditoria, sem conteúdo sensível); a próxima execução tenta novamente.
- **REQ-059** — O app oferece um **fluxo de restauração**: o usuário
  seleciona uma cópia de backup disponível, confirma explicitamente
  (RN-026) e o banco é restaurado a partir dela; ao final, o app informa
  o resultado (sucesso/falha) e registra atividade/auditoria.
- **REQ-060** — O app exibe o **estado das cópias**: lista das cópias
  recentes (data, tamanho, verificação) e do último resultado de backup
  (QO-003 — onde exibir fica a cargo do Analysis/Plano).

## 7. Requisitos Não Funcionais

- **RNF-013** — Segurança dos backups: arquivos criptografados (gpg
  AES256 — infra vigente), diretório 700/arquivo 600, passphrase somente
  via arquivo (nunca em linha de comando/logs); restauração exige sessão
  autenticada; nenhum dado sensível em logs/notificações/auditoria
  (RN-017 por analogia).
- **RNF-014** — Operação sem impacto perceptível: a rotina agendada roda
  fora do caminho das requisições do usuário (worker) e não bloqueia o
  app durante backup ou restauração de banco de pequeno porte.

## 8. Regras de Negócio

- **RN-026** — Restauração **somente** por ação humana explícita: o
  sistema nunca restaura automaticamente (nem por agenda, nem por
  detecção de falha); a confirmação exige decisão explícita do usuário
  autenticado sobre a cópia selecionada.

## 9. Fluxos

### 9.1 Fluxo principal — backup agendado

1. Job do worker dispara no intervalo configurado (REQ-054);
2. Coleta: dump do banco + `.env` de referência (sem segredos) (REQ-055);
3. Criptografia no destino + verificação da cópia (REQ-056);
4. Retenção das cópias antigas (REQ-057);
5. Registro da execução (`CONCLUIDA` + metadados) e atualização do
   estado visível no app (REQ-054, REQ-060).

### 9.2 Fluxos alternativos

- **Falha na rotina** (configuração ausente, dump/criptografia/verificação
  falham): execução `FALHOU`, notificação in-app, nova tentativa na
  próxima execução (REQ-058);
- **Restauração**: usuário abre o fluxo, seleciona cópia, confirma
  explicitamente (RN-026), banco restaurado, resultado informado e
  registrado (REQ-059).

## 10. Dados

- Registro de cada execução de backup (resultado, horário, metadados das
  cópias) — persistido para visibilidade no app e auditoria;
- Cópia de backup: arquivo criptografado no destino configurado +
  metadados (data, tamanho, status de verificação);
- Nenhuma nova entidade de domínio além de execuções/cópias (schema físico
  pertence ao Analysis/Plano).

## 11. Estados

- Execução de backup: `EM_ANDAMENTO` → `CONCLUIDA` | `FALHOU`
  (transições observáveis via atividade/registro).

## 12. Permissões

- Backup agendado: executado pelo worker (sistema);
- Listagem de cópias e fluxo de restauração: somente usuário
  autenticado (sessão vigente);
- Restauração: exige confirmação explícita do usuário (RN-026).

## 13. Integrações

- Banco PostgreSQL (dump/restore — infra vigente);
- gpg simétrico (criptografia/verificação — infra vigente);
- Notificações in-app existentes (falha de backup);
- Atividades/auditoria existentes (registro das execuções).

Sem sistemas externos. Nenhum egress (local-first).

## 14. Critérios de Aceite

- **AC-068** — Dado o worker em execução com backup configurado, quando o job agendado roda, então uma cópia é gerada, verificada e a execução é registrada como `CONCLUIDA` com metadados (REQ-054, REQ-055, REQ-056).
- **AC-069** — Dado um backup executado com sucesso, então a cópia cobre o banco (incluindo a memória) e o `.env` de referência, sem segredos em logs/notificações/auditoria (REQ-055, RNF-013).
- **AC-070** — Dada falha da rotina (incl. configuração ausente), quando o job roda, então a execução fica `FALHOU`, o usuário recebe notificação in-app, o log não contém dados sensíveis e a próxima execução tenta de novo (REQ-058).
- **AC-071** — Dado o app com cópias disponíveis, quando o usuário seleciona uma cópia e confirma explicitamente, então o banco é restaurado e o resultado é informado e registrado (REQ-059, RN-026).
- **AC-072** — Dadas cópias além da retenção configurada, quando uma execução termina com sucesso, então as cópias antigas são removidas e as recentes permanecem (REQ-057).
- **AC-073** — Dado um usuário sem sessão autenticada, quando tentar acessar o fluxo de restauração ou listagem de cópias, então o acesso é recusado (RNF-013).
- **AC-074** — Dado o app, quando o usuário consulta o estado do backup, então vê a lista das cópias recentes e o último resultado (REQ-060).

## 15. Impactos

- Operação ganha visibilidade de backup no app (estado das cópias);
- Usuário passa a ser notificado em falhas de backup;
- Restore do banco pelo app é operação destrutiva por natureza — mitigada
  por RN-026 (confirmação explícita) e registro de auditoria;
- Pré-requisito prático destravado para o gate `deployment` dos runs
  anteriores (junto das specs do minipc/benchmark).

## 16. Alternativas de Produto e Decisões

| Questão | Decisão (PO, 2026-12-10) | Observação |
|---------|--------------------------|------------|
| Escopo do backup | Banco + `.env` | Memória já está no banco (pg_dump); `.env` sem segredos |
| Disparo do agendamento | Job no worker | Visível no app (atividade/notificação), sem cron externo |
| Restauração | Fluxo no app | Com confirmação humana explícita (RN-026); alternativa descartada: só procedimento manual |
| Notificação | Notificar falhas | Notificação in-app + atividade; alternativa descartada: só log |

## 17. Riscos, Limites e Mitigações Funcionais

- **Restore é destrutivo**: restaurar substitui o banco atual. Mitigação:
  RN-026 (confirmação explícita com identificação da cópia), auditoria e
  política de que o backup mais recente pré-restore permanece disponível
  (detalhe no Analysis/Plano);
- **`.env` contém caminhos/senhas de referência**: o arquivo de backup de
  configurações não pode conter segredos. Mitigação: RNF-013 + AC-069
  (verificação de que segredos não vazam);
- **Passphrase indisponível no host de produção**: rotina falha de forma
  explícita (AC-070) em vez de gravar backup não criptografado;
- **Espaço em disco**: retenção vigente (REQ-057) limita o acúmulo.

## 18. Questões em Aberto

| Questão | Responsável | Status |
|---------|-------------|--------|
| QO-001 — Intervalo do backup agendado (default proposto: a cada 6 h) | PO (Tiago Ventura) | `aberta` |
| QO-002 — Restauração via app cobre o banco; o `.env` é restaurado manualmente (procedimento documentado), já que exige reinício dos contêineres — confirmar | PO (Tiago Ventura) | `aberta` |
| QO-003 — Onde exibir o estado das cópias no app (página própria vs. seção existente) — default proposto: decisão fica com Analysis/Plano respeitando o escopo mínimo | PO (Tiago Ventura) | `aberta` |

## 19. Rastreabilidade

| Critério | Requisito | Teste | Status |
|----------|-----------|-------|--------|
| AC-068 | REQ-054, REQ-055, REQ-056 | `pendente` | `pendente` |
| AC-069 | REQ-055, RNF-013 | `pendente` | `pendente` |
| AC-070 | REQ-058 | `pendente` | `pendente` |
| AC-071 | REQ-059, RN-026 | `pendente` | `pendente` |
| AC-072 | REQ-057 | `pendente` | `pendente` |
| AC-073 | RNF-013 | `pendente` | `pendente` |
| AC-074 | REQ-060 | `pendente` | `pendente` |

## 20. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Criação do rascunho a partir do backlog (#5) + decisões do PO na conversa | Agente SDD (PRD Writer) |
