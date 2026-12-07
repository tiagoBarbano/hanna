# Analysis — HANNA MVP

> **Domínio:** `hanna` • **Feature:** `mvp`
> **Specification:** `docs/domains/hanna/mvp/specification.md` (status: aprovada; perfil: to-be)
> **Run SDD:** `docs/plan/sdd-runs/hanna-escopo-produto.json` (etapa `analysis`: `approved` — Tiago Ventura, 2026-12-06)
>
> A Analysis mapeia a specification aprovada contra o sistema existente.
> Não duplica, não altera e não cria requisitos. Fatos observados estão
> separados de interpretações; interpretações estão reunidas na seção 8.

---

## 1. Referência à Specification e Fontes Consultadas

### 1.1 Specification de referência

`docs/domains/hanna/mvp/specification.md`, aprovada pelo Product Owner
(Tiago Ventura) em 2026-12-06, com as seguintes decisões confirmadas
incorporadas: CONFLICT-001 resolvido (MVP segue a seção 11 do req.md), 9
questões em aberto resolvidas ou adiadas, e as decisões de escopo de
2026-12-06 (single-user, memória inicial, proatividade restrita, aprovação
por operação com expiração de 15 minutos, controle total da memória).

IDs pertinentes analisados nesta análise (todos os critérios da specification,
pois o MVP não possui implementação existente):

- **Requisitos funcionais:** REQ-001 a REQ-015.
- **Requisitos não funcionais:** RNF-001 a RNF-005.
- **Regras de negócio:** RN-001 a RN-010.
- **Critérios de aceite:** AC-001 a AC-026.
- **Decisões/questões:** CONFLICT-001 (resolvido) e as questões em aberto da
  seção 18 da specification (resolvidas ou adiadas; nenhuma reaparece como
  questão funcional aberta nesta análise — ver seção 7).

### 1.2 Fontes consultadas

| Fonte | Caminho | Uso nesta análise |
|-------|---------|-------------------|
| Specification aprovada | `docs/domains/hanna/mvp/specification.md` | Fonte normativa dos IDs analisados |
| Fonte bruta | `docs/domains/hanna/mvp/sources/req.md` ("HANNA — Escopo Bruto do Produto", v0.2) | Contexto técnico (§7, §8, §9, §14) e mapeamento de módulos |
| Run SDD | `docs/plan/sdd-runs/hanna-escopo-produto.json` | Estado das etapas e evidências do gate |
| Contexto do workspace | `docs/workspace/workspace-context.md` | Registro de projetos do workspace |
| Ciclo de vida SDD | `sdd/core/lifecycle.md`, `sdd/core/quality-gates.md`, `sdd/core/governance.md` | Processo da Etapa 1 |
| Instruções de IA | `sdd/docs/ai/instructions.md` | Encaminhamentos obrigatórios |
| Papel do agente | `sdd/agents/sdd-analysis.agent.md` | Escopo e regras desta atividade |
| Standards | `sdd/standards/` (architecture, backend, database, frontend, messaging, cache, testing, quality, documentation, ai) | Restrições técnicas aplicáveis ao plano |
| Template | `sdd/templates/analysis.md` | Estrutura deste documento |

---

## 2. Mapa de Impactos

**Fato:** não existe código de aplicação no workspace (ver seção 3). Portanto,
**todos os impactos de aplicação são de tipo `novo`** — não há componentes
existentes a alterar ou remover. Os rótulos de "área" abaixo derivam da fonte
bruta (req.md, seções 5 a 7) e servem como vocabulário de mapeamento; a
arquitetura definitiva pertence ao Implementation Plan.

| Critério(s) | Área/Componente afetado | Tipo de impacto |
|-------------|-------------------------|-----------------|
| REQ-001, AC-001 | Interface Web (frontend): canal de interação, acompanhamento e controle | novo |
| REQ-002, AC-002 | Chat: conversação contínua, comandos, apresentação de resultados, exibição de atividades de agentes | novo |
| REQ-003, AC-003 | Núcleo de inferência local: integração com a capacidade de inferência local (interpretação e geração) | novo |
| REQ-004, AC-004 | Histórico de conversas: persistência de conversas/mensagens e recuperação de contexto | novo |
| REQ-005, AC-005 | Memória persistente inicial: fatos, preferências e episódios com busca semântica por embeddings (store relacional + vetorial) | novo |
| REQ-006, AC-006 | Controle do usuário sobre a memória: visualizar, buscar, editar e excluir | novo |
| REQ-007, AC-007 | Gestão de agentes: cadastro de agentes especializados (especialidade, instruções, configurações), independentes e reutilizáveis | novo |
| REQ-008, AC-008 | Execução de agentes: execução individual sob demanda com acompanhamento de estado, resultados, erros e logs | novo |
| REQ-009, AC-009 | Sistema básico de permissões: governança de ações e operações; bloqueio de execução irrestrita de comandos | novo |
| REQ-010, RN-002, AC-010, AC-025 | Aprovação de operações protegidas: solicitação de autorização explícita antes da execução | novo |
| RN-003, AC-011, AC-022 | Expiração de aprovação: validade por operação, prazo de 15 minutos e transição Pendente → Expirada | novo |
| RN-004, AC-022 | Falha registrada no histórico quando a aprovação expira (mecanismo de detecção de expiração) | novo |
| RN-001, AC-024 | Autonomia condicionada: registro no log de atividades, reversibilidade/auditabilidade, revogação por agente ou ferramenta | novo |
| RN-008, AC-025 | Comando em sistema local tratado como operação protegida; permissão individual por ferramenta e registro de utilização | novo |
| REQ-011, AC-012 | Gerenciamento de tarefas: criação, prioridades, prazos, categorias, relação com projetos, status e histórico | novo |
| REQ-012, AC-013 | Tarefas por conversação e atualização por agentes autorizados (integração chat ↔ tarefas) | novo |
| REQ-013, AC-014 | Dashboard inicial: saudação contextual, atividades em andamento, tarefas prioritárias, notificações e agentes ativos | novo |
| REQ-014, AC-015, AC-024 | Registro de atividades: estado rastreável, histórico e cancelamento quando aplicável (execuções relevantes e de agentes) | novo |
| REQ-015, RN-005, AC-016 | Proatividade restrita a sugestões e notificações (sem ação autônoma) | novo |
| RN-007, AC-023 | Notificações exclusivamente in-app (chat e dashboard) | novo |
| RN-006 | Modelo de dados: entidade de usuário desde o início, preparado para multiusuário, sem registro/convites | novo |
| RNF-001, AC-017 | Autenticação e controle de sessões | novo |
| RNF-002, AC-018 | Proteção de credenciais e isolamento da execução de comandos | novo |
| RNF-003, AC-019 | Criptografia em trânsito e backups protegidos | novo |
| RNF-004, RN-009, AC-020, AC-026 | Controle de dados enviados a serviços externos: nenhum envio por padrão; configuração explícita com divulgação obrigatória | novo |
| RNF-005, AC-021 | Observabilidade e auditoria de operações; acompanhamento de atividades registradas | novo |
| (transversal) RN-003, RN-004, REQ-008, REQ-014 | Execução assíncrona/workers e agendador de expirações: suporta aprovações com prazo, execuções de agentes e cancelamentos | novo |
| (transversal) RN-010 | Desempenho do chat: sem meta mensurável no MVP; meta a fixar no Implementation Plan junto com o modelo local | novo |

---

## 3. Comportamento Atual (com evidências verificáveis)

**Fato:** não existe comportamento de aplicação existente — o workspace é
GREENFIELD. Evidências verificáveis:

- **Ausência de código de aplicação.** Busca na raiz do workspace
  (`find . -path ./sdd -prune -o -path ./.opencode -prune -o -path ./.sdd
  -prune -o -type f \( -name 'package.json' -o -name 'pyproject.toml' -o
  -name '*.py' -o -name '*.ts' -o -name 'docker-compose*' -o -name
  'Dockerfile' \) -print`), executada em 2026-12-06, retornou zero arquivos.
  Não há frontend, backend, workers, migrations ou infraestrutura.
- **Conteúdo do workspace.** `ls -R docs` confirma apenas documentação de
  processo e SDD: `docs/domains/hanna/mvp/{specification.md, sources/req.md}`,
  `docs/input/inbox/`, `docs/plan/sdd-runs/hanna-escopo-produto.json`,
  `docs/workspace/` e `docs/README.md`.
- **Registro de projetos do workspace.** `docs/workspace/workspace-context.md`
  (linhas 58-60) declara: "Não há outros projetos registrados neste
  workspace"; o único projeto registrado é o próprio template SDD.
- **Primeira baseline funcional.** `docs/domains/hanna/mvp/specification.md`,
  seção 15: "Não foi localizada specification existente para o domínio
  `hanna` ou feature `mvp`; esta specification é a primeira baseline funcional
  `to-be` localizada para o MVP."
- **Estado do run.** `docs/plan/sdd-runs/hanna-escopo-produto.json`:
  `specification: approved`, `analysis: in_progress`, demais etapas
  `not_started`.

**Comportamento atual de produto:** nenhum (produto não implementado).
O único comportamento existente é o do processo SDD documentado
(`sdd/core/lifecycle.md`, `sdd/core/governance.md`).

---

## 4. Impactos Técnicos, Dependências e Restrições

Restrições aprovadas e fontes de evidência (não duplicam a specification;
apontam onde cada restrição se materializa tecnicamente):

- **Local-first; nenhum dado externo por padrão.** RN-009 e RNF-004
  (specification) restringem toda a cadeia de dados: inferência local
  (REQ-003), embeddings da memória (REQ-005) e eventuais observabilidade
  precisam operar sem dependência externa por padrão. Evidência:
  `specification.md` RN-009; req.md §7.1 e §9.
- **GPU NVIDIA RTX 3060 12 GB para inferência local.** Define o teto de
  recursos para o modelo local (tamanho, quantização, contexto) e limita
  concorrência de inferência e de geração de embeddings. Evidência: req.md
  §8 (linha 485); RN-010 adia a meta de latência para o Implementation Plan.
- **Infraestrutura e stack da fonte (contexto técnico, a avaliar).**
  req.md §7.2 propõe Next.js+TS+Tailwind+shadcn/ui, Python+FastAPI, msgspec,
  PostgreSQL+pgvector, SQL direto sem ORM, LangGraph "(a avaliar)", workers
  Python, APScheduler "ou equivalente", Langfuse "(a avaliar)" e Docker.
  req.md §14 fixa diretriz de monólito modular com workers independentes.
  Estas escolhas não são requisitos; são entradas para o plano.
- **SQL direto sem ORM pesado + pgvector.** req.md §7.3 e §7.2; alinhado ao
  standard `sdd/standards/database/python-sql-asyncpg.md` (migrations
  versionadas, schema nunca alterado automaticamente, SQL explícito). O
  pgvector impõe decisão de modelo de embeddings e índice vetorial.
- **Single-user com entidade de usuário desde o início.** RN-006; não há
  registro/convites, mas o schema deve nascer multiusuário. Impacta todas as
  entidades (FK para usuário) e o mecanismo de autenticação (RNF-001), cujo
  mecanismo é decisão do plano.
- **Aprovações com expiração de 15 minutos.** RN-003/RN-004 exigem um
  mecanismo confiável de prazo (agendador, polling ou verificação preguiçosa
  com registro de falha); sem fila/agendador definido na fonte. AC-022 exige
  que a expiração produza falha registrada no histórico.
- **Comandos em sistema local são operações protegidas.** RN-008 e RNF-002
  exigem aprovação por operação, permissão individual por ferramenta e
  isolamento de execução — isolamento não tem tecnologia definida na fonte.
- **Notificações exclusivamente in-app.** RN-007: não há integração com
  canais externos; notificações dependem do chat e do dashboard.
- **Sem meta de latência no MVP.** RN-010: a meta deve ser definida no
  Implementation Plan junto com a fixação do modelo local.
- **Backups protegidos e criptografia em trânsito.** RNF-003: backups do
  PostgreSQL/pgvector e do armazenamento de memória precisam ser protegidos;
  o ambiente é local (Docker em req.md §7.2).
- **Observabilidade/auditoria sem métricas definidas.** RNF-005 e AC-021
  exigem acompanhamento; nenhuma métrica foi definida na fonte.
- **Standards do kit aplicáveis** (`sdd/standards/`): backend Python
  (`python-coding-standards.md`, `python-api-guidelines.md` — REST,
  FastAPI, Pydantic v2), database (`python-sql-asyncpg.md`), frontend
  (`nextjs-typescript.md`), testes (`python-pytest.md` com testcontainers;
  `playwright-e2e.md`), qualidade (`definition-of-done.md`,
  `code-review.md`), mensageria e cache (padrões RabbitMQ/Redis/outbox —
  existem no kit, mas o projeto **não definiu tecnologia de fila**).
- **Lacuna de standard estrutural:** `sdd/standards/architecture/project-
  structure.md` é específico de Java/Spring Boot; não há standard de
  estrutura de projeto para a stack Python/Next.js proposta. O plano deve
  definir a estrutura de projeto e registrar a ausência de complemento.
- **Diretório da aplicação não definido.** `AGENTS.md` exige confirmar o
  diretório-alvo antes de criar a aplicação; `workspace-context.md` não
  registra projeto de aplicação. Questão pendente (seção 7).

---

## 5. Riscos

| Risco | Evidência | Severidade |
|-------|-----------|------------|
| Teto de VRAM de 12 GB limita o modelo local (tamanho/quantização/contexto), a concorrência de inferência e o custo de tempo para gerar embeddings | req.md §8 (linha 485); RN-003/RNF-005 dependem de inferência; RN-010 sem meta de latência | alta |
| Expiração de 15 min (RN-003) exige mecanismo de prazo confiável; sem ele, operações podem executar sem aprovação válida ou falhas de expiração (RN-004) podem não ser registradas | `specification.md` RN-003/RN-004/AC-022; nenhuma tecnologia de agendamento definida na fonte | alta |
| Isolamento de execução de comandos sem tecnologia definida; comandos no sistema local são superfície de risco elevado mesmo sendo protegidos | RNF-002/AC-018; RN-008; req.md §9; specification seção 17 (risco operacional residual) | alta |
| Ausência de decisão de fila/mensageria e de orquestração pode atrasar execuções assíncronas de agentes e o próprio acompanhamento de estado (REQ-008, REQ-014) | req.md §7.2 (fila citada apenas em nota, sem tecnologia na tabela); `specification.md` seção 18 (itens técnicos pertencem ao plano) | media |
| Ciclo de estados de execução de agente e de tarefa não nomeados na specification; risco de implementação ad-hoc e inconsistente entre chat, workers e dashboard | `specification.md` seção 11 ("nenhum estado será inventado... pertencem a Analysis e ao Implementation Plan") | media |
| Dados pessoais em memória (fatos, preferências, episódios) exigem controle total desde o MVP e backups protegidos; risco de tratamento inadequado se o controle for parcial | REQ-005/REQ-006; `specification.md` seção 17 ("Dados pessoais em memória"); RNF-003 | alta |
| Risco de vazamento externo quando o usuário habilita um serviço externo (opt-in); divulgação obrigatória precisa ser implementada em todas as operações | RN-009/RNF-004/AC-020/AC-026; `specification.md` seção 17 ("Risco residual de exposição externa") | media |
| Mecanismo de autenticação single-user (RNF-001) não definido; sessão sem controle liberaria o acesso (AC-017) | `specification.md` RNF-001/AC-017; req.md §9 | media |
| Tensão entre a proposta msgspec (req.md §7.2) e o standard do kit, que prescreve Pydantic v2 na API (`python-api-guidelines.md`); não alinhar pode quebrar o gate de aderência aos standards | req.md §7.2; `sdd/standards/backend/python-api-guidelines.md`; `sdd/core/quality-gates.md` (gate de aderência) | media |
| Notificações in-app podem não alcançar o usuário ausente, atrasando aprovações de operações protegidas (que expiram em 15 min) | RN-007; `specification.md` seção 17 ("Notificações limitadas ao ambiente local") | baixa |
| Auditoria/observabilidade sem métricas definidas; risco de observabilidade insuficiente para atender AC-021 | RNF-005/AC-021; req.md §7.2 ("Logs estruturados e Langfuse (a avaliar)") | baixa |

---

## 6. Alternativas Técnicas Relevantes (para o Implementation Plan)

> Esta etapa não escolhe arquitetura. As alternativas abaixo precisam de
> avaliação no Implementation Plan, com trade-offs registrados.

- **Orquestração de agentes:** LangGraph (mencionado "a avaliar" no req.md
  §7.2) vs orquestração própria sobre workers Python dentro do monólito
  modular (diretriz req.md §14). Contexto: compatibilidade com modelos
  locais e simplicidade operacional (req.md §7.2, nota).
- **Mecanismo de fila/mensageria:** polling no banco (tabela de jobs/outbox
  transacional) vs fila dedicada (ex.: RabbitMQ ou Redis, para os quais o
  kit possui standards em `sdd/standards/messaging/` e
  `sdd/standards/architecture/messaging-patterns.md`). Contexto: RN-003/RN-004
  exigem prazo confiável; REQ-008/REQ-014 exigem acompanhamento de execuções;
  nenhuma tecnologia de fila está definida na fonte.
- **Agendador de expirações e tarefas periódicas:** APScheduler (req.md
  §7.2) vs equivalente (loop de workers, agendamento por polling no banco,
  verificação preguiçosa na borda com compensação por registro de falha).
- **Observabilidade:** logs estruturados + Langfuse (req.md §7.2, "a
  avaliar") vs equivalente; restrição RN-009: qualquer opção externa precisa
  de opt-in explícito com divulgação (RNF-004).
- **Modelo local na RTX 3060 12 GB:** família/tamanho/quantização e runtime
  de inferência (Strata/Qwen são contexto do req.md §7.2, não decisão);
  impacta RN-010 (meta de latência a fixar no plano).
- **Estratégia de embeddings para a memória:** modelo de embeddings local
  (compatível com RN-009), dimensão e índice no pgvector (HNSW vs IVF),
  quando reindexar após edição/exclusão (REQ-006).
- **Autenticação de sessão single-user:** alternativas de mecanismo
  (sessão via cookie, token, senha única etc.) dentro de RNF-001; deve
  preparar a entidade de usuário de RN-006.
- **Isolamento de execução de comandos:** alternativas dentro de RNF-002
  (ex.: contêiner/sandbox por execução, usuário restrito, allowlist de
  ferramentas, limites de recursos) combinadas com RN-008.
- **Serialização/contratos:** msgspec (req.md §7.2) vs Pydantic v2
  (standard `python-api-guidelines.md`); a decisão precisa conciliar a
  proposta da fonte com o standard do kit e passar pelo gate de aderência.
- **Transporte de dados no chat:** streaming de respostas (ex.: SSE) vs
  resposta única; afeta UX do chat (REQ-002) e a exibição de atividades de
  agentes; sem meta de latência (RN-010), a escolha é qualitativa.
- **Estrutura de projeto:** não há standard de estrutura para a stack
  Python/Next.js (ver seção 4); o plano deve defini-la e registrar a lacuna.

---

## 7. Lacunas, Conflitos e Decisões Pendentes

**Fato:** nenhuma questão funcional em aberto resta — as 9 questões da
seção 18 da specification foram resolvidas ou adiadas por decisão do Product
Owner em 2026-12-06 e não devem reaparecer como abertas. As pendências abaixo
são majoritariamente técnicas e pertencem ao Implementation Plan; nenhuma
impede a conclusão desta análise, mas a implementação precisa de diretório
de aplicação confirmado.

| Questão | Quem resolve | Bloqueia |
|---------|--------------|----------|
| Qual a arquitetura e os componentes do monólito modular (núcleo, workers, fronteiras)? | Implementation Plan (responsável técnico) | `implementationPlan` não; `implementation` sim |
| Qual o mecanismo de fila/mensageria (ou a justificativa de que não há fila)? | Implementation Plan | `implementationPlan` não; `implementation` sim |
| Qual o agendador responsável pelas expirações de 15 min (RN-003) e pelo registro de falhas expiradas (RN-004)? | Implementation Plan | `implementationPlan` não; `implementation` sim |
| Qual o modelo/quantização/runtime de inferência local na 3060 12 GB e qual a meta de latência decorrente (RN-010)? | Implementation Plan (com validação do Product Owner para a meta) | `implementationPlan` não; `implementation` sim |
| Qual o modelo de embeddings e a estratégia de indexação no pgvector? | Implementation Plan | `implementationPlan` não; `implementation` sim |
| Qual o mecanismo de autenticação e controle de sessões single-user (RNF-001)? | Implementation Plan | `implementationPlan` não; `implementation` sim |
| Qual o mecanismo de isolamento de execução de comandos (RNF-002/RN-008)? | Implementation Plan | `implementationPlan` não; `implementation` sim |
| msgspec vs Pydantic v2 para serialização/contratos da API? | Implementation Plan + owner do gate de aderência aos standards | `implementationPlan` não; `implementation` sim |
| Nomes e ciclo de estados de execução de agente e de tarefa (specification seção 11 adia)? | Implementation Plan | `implementationPlan` não; `implementation` sim |
| Em qual diretório do workspace a aplicação HANNA deve ser construída? (`workspace-context.md` não registra projeto; `AGENTS.md` exige confirmação antes de criar) | Product Owner / responsável técnico | Não bloqueia a análise; bloqueia a criação de código |
| LangGraph e Langfuse: adotar, descartar ou substituir? | Implementation Plan | `implementationPlan` não; `implementation` sim |

Conflitos registrados: nenhum conflito normativo novo nesta análise.
CONFLICT-001 já foi resolvido na specification e sua resolução foi
considerada (escopo segue a seção 11 do req.md).

---

## 8. Interpretações (separadas dos fatos)

Itens abaixo são inferência, hipótese ou leitura do analista, não evidência
direta:

- A classificação de todos os impactos como `novo` decorre da constatação
  verificada de ausência de código (seção 3); é uma leitura do estado atual,
  não um requisito da specification.
- A interpretação de que a expiração de 15 min (RN-003) exige um mecanismo
  de prazo ativo (agendador/polling) e não apenas validação no momento do
  uso é inferência de engenharia; a specification exige o efeito, não o
  mecanismo.
- A leitura de que RN-009 (nenhum dado externo por padrão) restringe o
  modelo de embeddings e a observabilidade a opções locais por padrão é
  inferência derivada das regras aprovadas, ainda que a specification não
  nomeie esses componentes.
- A leitura de que existe tensão entre msgspec (req.md §7.2) e o standard
  Pydantic v2 (`python-api-guidelines.md`) é resultado da comparação dos
  documentos; nenhum dos dois foi escolhido ou rejeitado nesta etapa.
- A avaliação de severidade dos riscos na seção 5 é julgamento do analista
  baseada nas evidências citadas; a specification não classifica severidade.
- Os rótulos de área na seção 2 (núcleo, gestão de agentes, memória etc.)
  usam o vocabulário dos módulos do req.md §5 como referência de
  agrupamento; não implicam a adoção desses módulos como arquitetura.
- A necessidade de streaming no chat e a escolha de transporte são
  hipóteses de UX levantadas como alternativa, não comportamento exigido.
- Que o teto de VRAM de 12 GB limitará concorrência é inferência de
  capacidade de hardware; nenhuma medição foi realizada (não há aplicação).

---

## Próximo Passo Recomendado

1. Submeter esta análise para aprovação humana (gate `analysis` →
   `awaiting_approval` no run, com este arquivo vinculado como artefato).
2. Após aprovação, iniciar o Implementation Plan (Etapa 2) avaliando as
   alternativas da seção 6 e fixando a meta de latência (RN-010).
3. Confirmar com o Product Owner/responsável técnico o diretório de destino
   da aplicação antes de qualquer implementação (seção 7).

*Esta análise não duplica, não altera e não cria requisitos da
specification; não implementa código e não altera fontes ou run.*
