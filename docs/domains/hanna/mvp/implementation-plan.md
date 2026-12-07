# Implementation Plan — HANNA MVP

> **Domínio:** `hanna` • **Feature:** `mvp`
>
> **Specification:** `docs/domains/hanna/mvp/specification.md` (status: aprovada; perfil: to-be)
>
> **Analysis:** `docs/domains/hanna/mvp/analysis.md` (mapa de impactos greenfield; alternativas da seção 6)
>
> **Run SDD:** `docs/plan/sdd-runs/hanna-escopo-produto.json` (a gestão do ciclo
> de vida deste plano é do orquestrador; este documento não altera o run)
>
> **Fonte bruta:** `docs/domains/hanna/mvp/sources/req.md` ("HANNA — Escopo
> Bruto do Produto", v0.2), stack proposta §7.2 e hardware §8 (RTX 3060 12 GB).
>
> **Diretório da aplicação:** `app/back/` (backend Python) e `app/front/`
> (frontend Next.js), conforme decisão registrada em
> `docs/workspace/workspace-context.md` (2026-12-06). O conteúdo só será criado
> após aprovação dos gates `implementationPlan` e `planValidation`.
>
> O plano deriva da Specification aprovada e usa a Analysis como mapa de
> impactos. Não copia nem cria requisitos. A implementação só começa quando
> `implementationPlan` e `planValidation` estiverem `approved` no run.

---

## 0. Convenções deste plano

- **Não há código existente** (greenfield, confirmado na Analysis, seção 3);
  portanto **nenhum arquivo é alterado** — tudo listado como "novo" é criação.
- Cada decisão técnica está ancorada em uma restrição aprovada da Specification
  (REQ-001..015, RNF-001..005, RN-001..010) ou registrada como tensão com os
  standards do kit, com a respectiva resolução (seção 2.11).
- Nenhuma métrica é inventada: onde a Specification exige fixação (RN-010,
  meta de latência), o plano propõe metas **condicionadas a benchmark** e
  registra responsáveis e condição de validação (seções 2.5 e 8).
- Preferências técnicas da fonte (req.md §7.2: msgspec, LangGraph, Langfuse,
  Strata/Qwen, APScheduler) não são requisitos; são entradas avaliadas na
  seção 2, sem promoção a regra de produto.
- Estados nomeados (execução de agente, tarefa) são decisões deste plano,
  que a Specification seccional 11 expressamente encaminhou ao Implementation
  Plan; não criam comportamento novo.

---

## 1. Arquitetura Proposta

Monólito modular com workers independentes (diretriz req.md §14, compatível
com as restrições aprovadas), servido localmente via Docker.

```text
┌──────────────────────────── app/front (Next.js) ────────────────────────────┐
│  App Router · features: auth, chat, dashboard, tasks, memory, agents,       │
│  approvals, activities, notifications                                       │
└──────────────────────────────────┬──────────────────────────────────────────┘
                                   │ HTTPS (REST /api/v1 + SSE)
┌──────────────────────────────────▼──────────────────────────────────────────┐
│ app/back — API FastAPI (processo `api`)                                     │
│  routers → services → repositories (asyncpg) · auth/sessões · SSE do chat   │
└───────┬─────────────────────────────────────────────────────────────────────┘
        │ PostgreSQL + pgvector (fonte única de verdade: dados, jobs,
        │ auditoria, aprovações, atividades)
┌───────▼─────────────────────────────────────────────────────────────────────┐
│ app/back — Worker (processo `worker`)                                       │
│  poller de jobs (FOR UPDATE SKIP LOCKED) · APScheduler (expirações de 15    │
│  min) · runner de agentes · executor de comandos em sandbox Docker          │
└───────┬─────────────────────────────────────────────────────────────────────┘
        │ HTTP local (OpenAI-compatible)
┌───────▼──────────────┐   ┌──────────────────────────────┐
│ Servidor de inferência│  │ Embeddings locais             │
│ (llama.cpp + modelo   │  │ (sentence-transformers,       │
│  quantizado, RTX 3060)│  │  mesmo host/GPU)              │
└──────────────────────┘   └──────────────────────────────┘
```

### 1.1 Componentes e fronteiras

- **Frontend (`app/front`)** — única superfície de interação (REQ-001). Sem
  regra de negócio; consome REST e SSE.
- **API (`app/back`, processo `api`)** — recebe requisições, valida contratos
  (Pydantic), aplica autenticação/sessão, governa permissões e cria registros
  transacionais (mensagens, jobs, aprovações, atividades). Não executa trabalho
  demorado.
- **PostgreSQL + pgvector** — fonte única de verdade (req.md §7.3): dados
  relacionais, embeddings e a "fila" de jobs/auditoria. Transações atômicas
  entre efeito de negócio e enfileiramento (outbox transacional no mesmo banco).
- **Worker (processo `worker`, mesmo pacote `app/back`)** — executa jobs de
  forma assíncrona: execuções de agentes (REQ-008), comandos em sandbox
  (RN-008/RNF-002) e o agendador de expirações (RN-003/RN-004).
- **Servidor de inferência local** — processo separado que expõe um endpoint
  OpenAI-compatible (llama.cpp `llama-server`) atendendo a GPU RTX 3060 12 GB.
  A API e o worker o consomem por HTTP **local** (REQ-003).
- **Embeddings locais** — biblioteca de embeddings executada localmente (sem
  serviço externo), usada para busca semântica da memória (REQ-005, RN-009).

### 1.2 Fluxo principal (mapeado do fluxo 9.1 da Specification)

1. Usuário envia mensagem no chat (front → `POST /api/v1/conversations/{id}/messages`).
2. A API persiste a mensagem, recupera contexto (histórico + memória via
   embeddings) e envia um job de interpretação/geração (`AssistantTurn`).
3. O worker consulta o servidor de inferência local, interpreta a solicitação e
   decide a próxima ação (responder, executar agente, criar tarefa, pedir
   aprovação); tokens são transmitidos ao front via SSE da conversa.
4. Antes de qualquer ação, o serviço de permissões classifica a ação (livre /
   condicionada / protegida). Ação protegida (inclui todo comando local,
   RN-008) gera `approval_request` com expiração de 15 min (RN-003) e a
   execução fica bloqueada até aprovação explícita (RN-002).
5. Execuções de agentes viram `agent_run` acompanhado por estado, resultado,
   erro e logs (REQ-008); comandos locais executam em sandbox (RNF-002).
6. Toda atividade relevante é registrada em `activities`/`audit_logs` com
   estado rastreável, histórico e cancelamento quando aplicável (REQ-014).
7. Notificações (RN-007) são gravadas em `notifications` e exibidas apenas no
   chat e no dashboard (REQ-015: apenas sugestões, sem ação autônoma).

### 1.3 Fluxos de erro aprovados

- **Aprovação expirada:** o APScheduler do worker transiciona `approval_request`
  de `PENDENTE` para `EXPIRADA` ao fim dos 15 min e grava a falha no histórico
  de atividades (RN-004, AC-022). Há também verificação preguiçosa na borda de
  uso (dupla checagem: o uso de uma aprovação revalida estado e prazo), para
  impedir execução mesmo se o agendador atrasar.
- **Execução irrestrita bloqueada:** a camada de permissões é o único ponto que
  autoriza ações; fora da allowlist de ferramentas ou sem aprovação válida, a
  ação retorna erro de autorização e é auditada (REQ-009, AC-009).

### 1.4 Integrações afetadas

- Inferência local (REQ-003): cliente HTTP interno com timeout e retry
  limitado; nenhum endpoint externo por padrão (RN-009).
- Nenhum outro serviço externo é integração do MVP (Specification, seção 13).
  O mecanismo de opt-in/divulgação (RNF-004, AC-020/AC-026) é implementado como
  controle genérico: toda execução declara `external` = falso por padrão e
  qualquer configuração futura de serviço externo passa pelo mesmo ponto de
  divulgação obrigatória.

---

## 2. Alternativas Técnicas Consideradas

> Alternativas listadas na Analysis, seção 6. Trade-offs avaliados contra as
> restrições aprovadas (local-first, single-user, operação local simples).

### 2.1 Orquestração de agentes

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| LangGraph (req.md §7.2, "a avaliar") | Grafo de estados poderoso para multi-agente; porém dependência nova, curva de aprendizado, estado do grafo fora do banco (duplicando a rastreabilidade exigida por REQ-008/REQ-014) e complexidade operacional sem benefício no MVP (execuções sequenciais e simples, single-user) | **Descartada** no MVP |
| Orquestração própria em asyncio + máquina de estados persistida no banco | Simplicidade operacional, estado único e auditável (mesmo banco que registra atividades/auditoria), compatível com a diretriz de monólito modular (req.md §14); custo: sem recursos avançados de grafo — aceitável, fases futuras podem reavaliar | **Escolhida** |

**Justificativa:** o MVP exige acompanhamento de estado/resultados/erros/logs
(REQ-008) e cancelamento (REQ-014). Persistir a orquestração no próprio banco
torna esse acompanhamento nativo e atende RNF-005 sem componente extra. LangGraph
fica registrado para reavaliação quando houver coordenação multi-agente real.

### 2.2 Fila/mensageria

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| RabbitMQ ou Redis (kit possui standards em `sdd/standards/messaging/` e `architecture/messaging-patterns.md`) | infra adicional local (operação, backup, monitoramento), rede extra, atomicidade distribuída inexistente (o próprio padrão do kit exige outbox/inbox para consistência); custo operacional desproporcional a um produto single-user local | **Descartada** no MVP |
| Polling no banco com tabela `jobs` (outbox transacional + `SELECT ... FOR UPDATE SKIP LOCKED`) | zero infra extra; enfileiramento atômico com a transação de negócio no mesmo PostgreSQL; retry/estado visíveis e auditáveis; custo: throughput limitado — irrelevante para single-user; latência de despacho de ~1 s (configurável) | **Escolhida** |

**Justificativa:** nenhuma restrição aprovada exige broker de mensagens; RN-003
exige prazo confiável, e o banco já é a fonte de verdade das aprovações. Os
padrões do kit (outbox, idempotência) são **aplicados dentro do banco**
(tabela de jobs com deduplicação por `idempotency_key` e transação mínima),
atendendo à intenção dos padrões de mensageria sem a infra deles. Tensão com o
kit registrada em 2.11.

### 2.3 Agendador de expirações (RN-003/RN-004)

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| APScheduler in-process no worker (req.md §7.2 "ou equivalente") | simples, sem infra; roda no mesmo processo do worker (falha do worker atrasa expirações — mitigado por verificação preguiçosa e reconciliação no boot) | **Escolhida** |
| Somente verificação preguiçosa na borda | não atende RN-004/AC-022: a falha de expiração precisa ser registrada mesmo sem interação do usuário | **Descartada** sozinha |
| Worker próprio de polling contínuo | viável, porém APScheduler com job único de reconciliação a cada 30 s cumpre o requisito com menos código | **Descartada** (subsumida) |

**Decisão:** APScheduler executa `reconcile_expirations` a cada 30 s:
transiciona `PENDENTE → EXPIRADA` quando `created_at + 15min < now`, grava a
falha no histórico (RN-004) e impede execução posterior. Toda leitura de
aprovação revalida estado e prazo (defesa em profundidade). O prazo de 15 min
é configurável em código, mas o valor fixado pela Specification (RN-003) é o
default e não é alterado pelo plano.

### 2.4 Observabilidade e auditoria

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| Langfuse (req.md §7.2, "a avaliar") | tracing rico para LLM; porém é serviço externo (self-host conta como serviço adicional) — colide com RN-009 por padrão e adiciona infra | **Descartada** no MVP |
| Logs estruturados (structlog JSON) + `audit_logs` no banco + OpenTelemetry opcional apontando para coletor **local** | atende RNF-005/AC-021 (acompanhamento de operações) sem dado fora do ambiente local; custo: sem UI de tracing dedicada | **Escolhida** |

**Justificativa:** RN-009 (nenhum dado externo por padrão) e a simplicidade
operacional excluem Langfuse por default. O tracing LLM fino pode ser adotado
no futuro como self-hosted com opt-in explícito e divulgação (RNF-004), fora
do escopo do MVP. Logs nunca contêm segredos nem dados sensíveis
(`python-coding-standards.md` §7).

### 2.5 Modelo local de inferência e meta de latência (RN-010)

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| Modelo 7–8B instruct (família Qwen, conforme req.md §7.2 como contexto) quantizado Q4_K_M (~4,5–5 GB) servido por llama.cpp (`llama-server`, OpenAI-compatible) na RTX 3060 12 GB | cabe confortavelmente em 12 GB deixando margem para KV cache (contexto 8–16K) e para o modelo de embeddings; runtime maduro, um único binário, API compatível com OpenAI; custo: qualidade menor que modelos grandes — aceitável para MVP local | **Escolhida** |
| Modelos maiores (14B+) ou maior quantização (Q8/fp16) | 12 GB não comporta fp16 de 7B com contexto longo com folga para concorrência; 14B Q4 fica apertado e reduz contexto/concorrência | **Descartada** no MVP |
| Modelo em CPU | inviável para chat interativo (sem medição; inferência qualitativa) | **Descartada** |

**Runtime/estratégia:** llama.cpp com CUDA na GPU; uma única instância de
inferência (concorrência de geração é 1; chamadas de embeddings podem
compartilhar o host sem competir pela geração). Estrutura de prompts com
histórico + memória recuperada dentro do teto de contexto.

**Meta de latência proposta (RN-010):** a Specification fixa que a meta é
definida **neste plano junto com a fixação do modelo**. Proposta condicionada
a benchmark na máquina-alvo antes da aprovação de `planValidation`:

- TTFT (primeiro token) ≤ 5 s para prompt típico (saudação/comando curto,
  contexto ≤ 4K tokens);
- throughput ≥ 10 tokens/s sustentados;
- resposta de chat completa (frase típica ≤ 200 tokens) em ≤ 30 s.

Esses números são **hipótese de engenharia a confirmar por benchmark**, não
métrica mediada; a condição de validação e o responsável estão na seção 8. Se o
benchmark não confirmar, o modelo/quantização é reavaliado com o Product Owner
antes de `planValidation` ser aprovado.

### 2.6 Embeddings e índice pgvector

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| Embeddings locais multilingual MiniLM (384 dims, sentence-transformers) + índice HNSW (cosine) no pgvector | roda local (RN-009), suporta português, dimensão pequena (rápida de gerar e indexar na 3060/CPU), HNSW com boa precisão/latência em escala de MVP | **Escolhida** |
| API de embeddings externa | viola RN-009 por padrão | **Descartada** |
| Índice IVFFlat | melhor para bases muito grandes; exige tune de `lists`/`probes` e perde recall em bases pequenas — sem ganho no MVP | **Descartada** |

**Estratégia REQ-006:** ao editar/excluir uma memória, a linha e o embedding
são atualizados/removidos na mesma transação (sem "reindex global"); a
reindexação completa só existe como utilitário administrativo de manutenção,
nunca como caminho automático.

### 2.7 Autenticação e sessões single-user (RNF-001, RN-006)

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| Sessão server-side: senha única (hash argon2), token opaco de sessão em cookie HttpOnly + Secure + SameSite, tabela `user_sessions` com expiração e revogação | controle total de sessões (AC-017), revogação imediata, simples; custo: estado no banco (trivial em single-user) | **Escolhida** |
| JWT stateless | stateless, porém revogação de sessão exige blocklist — mais complexo que a tabela de sessões e sem ganho real em single-user | **Descartada** |
| OAuth2 | pesado para produto sem provedor externo (RN-009) | **Descartada** |

**Justificativa:** RNF-001 exige "autenticação e controle de sessões"; a tabela
`user_sessions` atende diretamente (logout, expiração, revogação). A entidade
`users` nasce desde o início (RN-006), sem fluxo de registro/convites. Tensão
com `python-api-guidelines.md` §12 (JWT/OAuth2) registrada em 2.11 com
exceção documentada.

### 2.8 Isolamento de execução de comandos (RNF-002, RN-008, AC-018/AC-025)

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| Sandbox Docker dedicado por execução: imagem mínima, usuário non-root, filesystem read-only + tmpfs, **sem rede por padrão**, limites de CPU/memória/PIDs (rlimits), timeout obrigatório, allowlist de ferramentas por permissão individual | isola o host; Docker já está na stack proposta (req.md §7.2); encaixa em RN-008 (aprovação por operação) e req.md §5.8 (permissão individual e registro de utilização); custo: exige Docker no host (já previsto na infraestrutura local) | **Escolhida** |
| Usuário restrito no host (sem container) | isolamento fraco (mesmo kernel, superfície ampla), sem limites de rede/fileira adequados | **Descartada** |
| Sem isolamento (execução direta após aprovação) | viola RNF-002 e o risco operacional da Specification, seção 17 | **Descartada** |

**Regras:** todo comando local passa por (1) permissão individual da
ferramenta, (2) aprovação por operação válida (RN-008), (3) execução em sandbox
com timeout e captura de saída, (4) registro em `tool_executions`/`activities`.
Negar rede por padrão no sandbox é decisão de segurança conservadora; caso uma
ferramenta futura precise de rede, isso vira opt-in explícito com divulgação
(RNF-004) e reavaliação.

### 2.9 Serialização/contratos: msgspec vs Pydantic v2

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| msgspec (req.md §7.2) | mais rápido; porém fora do standard do kit e sem integração nativa com validação/OpenAPI do FastAPI | **Descartada** |
| Pydantic v2 (standard `python-api-guidelines.md`) | obrigatório pelo standard para contratos de API; validação e OpenAPI nativos | **Escolhida** |

A proposta da fonte é contexto, não requisito; o standard do kit prevalece no
gate de aderência (tensão registrada em 2.11). `dataclass(frozen=True)` segue
valores imutáveis internos (value objects de domínio).

### 2.10 Transporte do chat: streaming vs resposta única

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| SSE (`StreamingResponse`) na conversa: tokens + eventos de atividade do agente | UX de chat fluida (REQ-002), exibe atividades em tempo real; simples com FastAPI; custo: reconexão/replay a implementar (mensagens persistem no banco, SSE é transporte descartável) | **Escolhida** |
| Resposta única (request/response) | mais simples; perda de feedback durante gerações longas na GPU | **Descartada** |

Escolha qualitativa — RN-010 não fixa métrica para o MVP; o SSE não cria
requisito novo de desempenho.

### 2.11 Estrutura de projeto e tensões com os standards

**Estrutura (lacuna registrada na Analysis, seção 4):** não há standard de
estrutura para Python/Next.js (`architecture/project-structure.md` é
Java/Spring). O plano aplica **por analogia** os princípios transversais do kit
— feature-first com camadas internas (`python-coding-standards.md` §3),
Controller(router) → Service → Repository → Integração, DTOs em todas as
fronteiras — definindo a estrutura específica abaixo (seção 5). A lacuna deve
ser registrada como complemento futuro de standard.

Tensões identificadas e resoluções:

| # | Tensão | Resolução |
|---|--------|-----------|
| T1 | msgspec (req.md §7.2) vs Pydantic v2 (`python-api-guidelines.md`) | Pydantic v2; msgspec descartado (2.9). Aderência ao standard preservada |
| T2 | `project-structure.md` é Java/Spring; stack é Python/Next.js | Princípios aplicados por analogia; estrutura específica definida na seção 5; lacuna de standard registrada |
| T3 | `python-api-guidelines.md` §12 ("Autenticação via JWT ou OAuth2") vs sessão single-user | Exceção documentada pelo mecanismo do próprio kit (`nextjs-typescript.md` §13): regra afetada, justificativa (single-user, revogação imediata, RNF-001), impacto (nenhum contrato externo), escopo (MVP), responsável pela aprovação (Product Owner/responsável técnico), revisão (fases multiusuário) |
| T4 | Standards de mensageria (RabbitMQ/Redis/outbox) existem no kit, mas nenhuma exigência impõe broker | Sem broker no MVP (2.2); padrões de outbox/idempotência aplicados sobre o banco. Os padrões do kit valem "quando houver mensageria"; a ausência é justificada, não omitida |
| T5 | Langfuse (req.md §7.2) vs RN-009 (nenhum dado externo por padrão) | Langfuse descartada no MVP (2.4); opt-in futuro self-hosted com divulgação |
| T6 | Exemplos de teste do kit usam SQLAlchemy (`python-pytest.md` §6) vs `python-sql-asyncpg.md` (sem ORM pesado) | Fixtures de teste adaptadas para asyncpg + testcontainers (`pgvector/pgvector` image); princípio do standard (testcontainers, isolamento, cobertura ≥80%) mantido |
| T7 | Tailwind CSS + shadcn/ui (req.md §7.2) não constam no standard frontend | Adição permitida: o standard exige justificativa técnica e não proíbe a tecnologia; justificativa: stack proposta na fonte, produtividade de UI local e consistência com Next.js. Registrado como complemento do projeto |
| T8 | `architecture/project-structure.md` §13 exige OpenTelemetry/Micrometer/Prometheus | Aplicado o princípio (observabilidade) na stack Python: structlog + OTel com coletor **local** opcional; Prometheus/server externo fica fora do MVP por RN-009 e simplicidade |

---

## 3. Riscos Técnicos, Modos de Falha e Limites

Herdados da Analysis, seção 5, com mitigações técnicas deste plano:

| Risco | Mitigacao/Controle | Responsável |
|-------|--------------------|-------------|
| Teto de VRAM de 12 GB limita modelo/concorrência (seção 2.5) | Modelo 7–8B Q4_K_M, contexto 8–16K, instância única de geração, benchmark antes de `planValidation` (seção 8); embeddings separados da geração | Responsável técnico (+ benchmark); Product Owner valida a meta (RN-010) |
| Expiração de 15 min (RN-003) depende de mecanismo confiável; falha do worker atrasaria expirações | APScheduler + reconciliação no boot + verificação preguiçosa na borda de uso (2.3); transição `EXPIRADA` registrada como falha no histórico (RN-004); testes com relógio controlado (AC-022) | Responsável técnico |
| Comandos locais são superfície de risco elevado mesmo protegidos (RN-008, RNF-002) | Sandbox Docker por execução (non-root, sem rede, read-only, rlimits, timeout), allowlist por ferramenta, aprovação por operação, registro em `tool_executions` (2.8) | Responsável técnico; revisão de segurança antes de habilitar qualquer ferramenta real |
| Dados pessoais em memória exigem controle total e backups protegidos (REQ-005/006, RNF-003) | CRUD completo de memória com reindexação transacional (2.6); backup protegido via `pg_dump` agendado com permissões restritas e criptografia do destino; HTTPS obrigatório em trânsito (RNF-003); logs sem dados sensíveis | Responsável técnico |
| Vazamento externo quando usuário habilita serviço externo (RN-009/RNF-004) | Nenhum caminho de egress por default; ponto único de divulgação obrigatória; teste dedicado (AC-020/AC-026) | Responsável técnico; Product Owner para política detalhada (fase de integrações) |
| Ciclo de estados de agente/tarefa indefinido na Specification → implementação ad-hoc | Estados nomeados formalmente neste plano (seção 4.4) com máquina de estados testada unitariamente | Responsável técnico |
| Autenticação single-user sem controle liberaria acesso (RNF-001/AC-017) | Sessão server-side com expiração/revogação; middleware de autenticação em todas as rotas; testes 401 (seção 6) | Responsável técnico |
| Notificações in-app podem não alcançar usuário ausente (RN-007) | Aceite da Specification (seção 17); notificações persistentes em `notifications` (visíveis ao retorno) | Product Owner (aceite já registrado) |
| Auditoria sem métricas definidas (RNF-005/AC-021) | `audit_logs` + logs estruturados + consulta de atividades via API (seções 4.2/4.9) | Responsável técnico |
| Job perdido/duplicado no polling (single point: banco) | Outbox transacional (job na mesma transação do efeito de negócio), `idempotency_key`, retry com backoff e transição para `FAILED` registrada; reconciliação de jobs órfãos no boot do worker | Responsável técnico |

**Limites conhecidos:** concorrência de geração = 1 (GPU compartilhada);
throughput de jobs limitado pela granularidade do polling (~1 s de atraso de
despacho); LangGraph/broker
/tracing dedicado fora do MVP; fuso horário e notícias são adiados por decisão
do Product Owner (fora do MVP).

---

## 4. Componentes Envolvidos

### 4.1 Componentes

- `app/front` — frontend Next.js (App Router, TypeScript strict), features:
  auth, chat, dashboard, tasks, memory, agents, approvals, activities,
  notifications.
- `api` — processo FastAPI (routers, services, repositórios, SSE, auth).
- `worker` — processo de jobs: poller, runner de agentes, executor de sandbox,
  APScheduler de reconciliação.
- `inference-client` — cliente HTTP OpenAI-compatible (inferência + embeddings
  locais), camada `integration`.
- `sandbox-runner` — executor de comandos em contêiner Docker com limites.
- `permission-guard` — ponto único de classificação/autorização de ações
  (livre, condicionada, protegida) com revogação por agente/ferramenta (RN-001).
- `audit` — gravação de atividades/auditoria (REQ-014, RNF-005).
- PostgreSQL + pgvector — persistência única (dados, jobs, auditoria).

### 4.2 Endpoints (REST, `/api/v1`, kebab-case, substantivos no plural)

| Método e caminho | Responsabilidade | Requisitos/AC |
|------------------|------------------|---------------|
| `POST /auth/login` • `POST /auth/logout` • `GET /auth/session` | Autenticação e sessão (RNF-001, AC-017) | RNF-001, RN-006 |
| `GET /conversations` • `POST /conversations` • `GET /conversations/{id}` • `DELETE /conversations/{id}` | Histórico de conversas (REQ-004, AC-004) | REQ-004 |
| `GET /conversations/{id}/messages` | Mensagens da conversa (REQ-002/004) | REQ-002, REQ-004 |
| `POST /conversations/{id}/messages` | Envia mensagem do usuário e enfileira turno do assistente (REQ-002, AC-002) | REQ-002, REQ-003 |
| `GET /conversations/{id}/events` (SSE) | Stream de tokens e eventos de atividade da conversa (REQ-002) | REQ-002 |
| `GET /memories` • `POST /memories` • `GET /memories/search` • `PATCH /memories/{id}` • `DELETE /memories/{id}` | Memória: fatos/preferências/episódios, busca semântica, controle total (REQ-005/006, AC-005/006) | REQ-005, REQ-006 |
| `GET /agents` • `POST /agents` • `GET /agents/{id}` • `PATCH /agents/{id}` • `DELETE /agents/{id}` | Cadastro/edição de agentes (REQ-007, AC-007) | REQ-007 |
| `POST /agents/{id}/runs` • `GET /agent-runs/{id}` • `POST /agent-runs/{id}/cancel` • `GET /agent-runs/{id}/logs` | Execução sob demanda com estado/resultados/erros/logs e cancelamento (REQ-008/014, AC-008/015) | REQ-008, REQ-014 |
| `GET /tasks` • `POST /tasks` • `GET /tasks/{id}` • `PATCH /tasks/{id}` • `DELETE /tasks/{id}` • `GET /tasks/{id}/history` | Gerenciamento de tarefas com histórico (REQ-011, AC-012) | REQ-011 |
| `GET /projects` • `POST /projects` | Projetos mínimos para relação de tarefas (REQ-011; módulo completo fora do MVP) | REQ-011 |
| `GET /approval-requests` • `GET /approval-requests/{id}` • `POST /approval-requests/{id}/approve` • `POST /approval-requests/{id}/deny` | Aprovação por operação (REQ-010, RN-002/003/004, AC-010/011/022/025) | REQ-010, RN-002..004 |
| `GET /activities` • `GET /activities/{id}` | Registro de atividades/auditoria (REQ-014, RNF-005, AC-015/021/024) | REQ-014, RNF-005 |
| `GET /notifications` • `POST /notifications/{id}/read` | Notificações in-app (RN-007, AC-023) | RN-007 |
| `GET /dashboard` | Dashboard: saudação contextual, atividades em andamento, tarefas prioritárias, notificações, agentes ativos (REQ-013, AC-014) | REQ-013 |
| `GET /tools` • `PATCH /tools/{id}/permission` | Ferramentas com permissão individual e revogação (RN-001/008, AC-009/024/025) | RN-001, RN-008 |
| `GET /health` | Health check local (observabilidade) | RNF-005 |

Regras do standard aplicadas: versionamento `/api/v1`, status HTTP corretos
(201 criação, 202 aceito para processamento assíncrono, 401/403/404/409/422),
paginação consistente nas listagens, sem regra de negócio em router.

### 4.3 DTOs (Pydantic v2, Request/Response separados)

- `auth`: `LoginRequest`, `SessionResponse`.
- `conversations`: `ConversationCreateRequest/Response`, `MessageCreateRequest`,
  `MessageResponse`, `ConversationEventsResponse`.
- `memory`: `MemoryCreateRequest`, `MemoryUpdateRequest`, `MemoryResponse`,
  `MemorySearchParams`, `MemorySearchResponse`.
- `agents`: `AgentCreateRequest`, `AgentUpdateRequest`, `AgentResponse`,
  `AgentRunResponse`, `AgentRunLogResponse`.
- `tasks`: `TaskCreateRequest`, `TaskUpdateRequest`, `TaskResponse`,
  `TaskHistoryResponse`, `ProjectCreateRequest/Response`.
- `approvals`: `ApprovalRequestResponse`, `ApprovalDecisionRequest`.
- `activities`: `ActivityResponse`, `ActivityFilter`.
- `notifications`: `NotificationResponse`.
- `dashboard`: `DashboardResponse` (saudação, atividades, tarefas prioritárias,
  notificações, agentes ativos).
- `tools`: `ToolResponse`, `ToolPermissionUpdateRequest`.
- Entidades de banco nunca são expostas; mapeamento manual (DTO projection).

### 4.4 Entidades de domínio e estados (decisão deste plano, seção 11 da Specification)

Entidades (dataclasses/frozen para valores; persistência via repositórios
asyncpg): `User`, `UserSession`, `Conversation`, `Message`, `Memory`,
`Agent`, `AgentRun`, `Tool`, `ToolPermission`, `ToolExecution`,
`ApprovalRequest`, `Task`, `Project`, `Activity`, `Notification`, `Job`,
`AuditLog`.

**Estados de `approval_request`** (já definidos pela Specification, seção 11):
`PENDENTE → APROVADA | EXPIRADA`. O endpoint de negação (`deny`, §4.2) é
extensão de decisão deste plano sobre a base da specification (que não proíbe
negação e é compatível com RN-002): define o estado terminal `REJEITADA`
(`PENDENTE → REJEITADA`), registrado como decisão em `activities`/
`audit_logs` (evento `ApprovalDenied`, §4.8).

**Estados de `agent_run`** (nomeação pertence a este plano):
`QUEUED → RUNNING → SUCCEEDED | FAILED | CANCELLED`.
Transições: `RUNNING → CANCELLED` apenas quando aplicável (REQ-014);
falha registra erro e log; toda transição gera evento de atividade.

**Estados de `task`**: `ABERTA → EM_ANDAMENTO → CONCLUIDA | CANCELADA`
(com histórico de eventos em `task_events`; criação por conversação e
atualização por agentes autorizados geram evento — REQ-012).

**Estados de `job`**: `PENDING → RUNNING → DONE | FAILED | DEAD` (retry com
backoff; `DEAD` registrado como falha auditável).

### 4.5 Serviços (regras de negócio; nunca em router)

- `AuthService` — login/logout/sessão (hash argon2, expiração, revogação).
- `ConversationService` — conversas, montagem de contexto (histórico + memória),
  enfileiramento de turno.
- `MemoryService` — CRUD + busca semântica + reindexação transacional (REQ-006).
- `AgentService` — cadastro/edição/revogação e disparo de execuções (REQ-007).
- `AgentRunService` — ciclo de vida de execuções, logs, cancelamento (REQ-008/014).
- `TaskService` — CRUD, histórico, criação por conversação e atualização por
  agentes autorizados (REQ-011/012).
- `ApprovalService` — criação, aprovação/negação, expiração e registro de falha
  (REQ-010, RN-002/003/004).
- `PermissionGuard` — classificação e autorização de ações; allowlist de
  ferramentas; revogação por agente/ferramenta (REQ-009, RN-001/008).
- `ActivityService`/`AuditService` — registro rastreável com histórico (REQ-014,
  RNF-005).
- `NotificationService` — criação exclusiva in-app (RN-007) e sugestões
  proativas sem execução autônoma (REQ-015).
- `DashboardService` — agregação dos cinco elementos (REQ-013).
- `JobService` — enfileiramento transacional (outbox), claim e retry.
- `ProactivityService` — geração de **somente** sugestões/notificações
  (RN-005: nenhum caminho de execução autônoma).

### 4.6 Repositórios (asyncpg, SQL parametrizado, sem ORM)

`UserRepository`, `UserSessionRepository`, `ConversationRepository`,
`MessageRepository`, `MemoryRepository` (inclui busca vetorial com pgvector),
`AgentRepository`, `AgentRunRepository`, `TaskRepository`, `TaskEventRepository`,
`ProjectRepository`, `ApprovalRequestRepository`, `ActivityRepository`,
`NotificationRepository`, `ToolRepository`, `ToolPermissionRepository`,
`ToolExecutionRepository` (registro de utilização de ferramentas, RN-008),
`JobRepository` (claim com `FOR UPDATE SKIP LOCKED`), `AuditLogRepository`.

### 4.7 Integrações (camada isolada, timeout em todas as chamadas)

- `InferenceClient` — HTTP OpenAI-compatible contra o servidor local
  (llama.cpp); timeout, retry limitado, sem fallback externo.
- `EmbeddingClient` — geração local de embeddings (384 dims).
- `SandboxRunner` — execução de comandos em contêiner Docker (non-root, sem
  rede, read-only, rlimits, timeout).
- Nenhuma outra integração externa no MVP (RN-009); o ponto único de
  divulgação externa (RNF-004) é interface sem implementação de serviço externo.

### 4.8 Eventos (in-process, persistidos; sem broker)

Eventos de domínio emitidos no processo e persistidos em `activities`/
`audit_logs`/`notifications`: `MessageReceived`, `ApprovalRequested`,
`ApprovalApproved`, `ApprovalDenied`, `ApprovalExpired` (RN-004),
`AgentRunStarted/Finished/Cancelled`, `TaskCreated/Updated`, `ToolExecuted`,
`NotificationCreated`, `SuggestionCreated`, `ExternalDataUsed` (RNF-004,
disparo futuro). Justificativa: monólito + worker único; outbox transacional
garante consistência; um barramento in-process despacha efeitos (notificação,
auditoria). Substituição por broker real é possível sem mudança de contrato.

### 4.9 Alterações de banco (todas novas — greenfield; migrations versionadas)

Ferramenta: Alembic com migrations SQL explícitas (`V001__...sql`, convenção
do standard `python-sql-asyncpg.md`), extensão `vector` (pgvector).

| Migration | Conteúdo |
|-----------|----------|
| `V001__extensions.sql` | `CREATE EXTENSION vector` |
| `V002__identity.sql` | `users`, `user_sessions` (RN-006, RNF-001) |
| `V003__conversations.sql` | `conversations`, `messages` (REQ-002/004) |
| `V004__memory.sql` | `memories` (tipo: fato/preferência/episódio) + `memory_embeddings vector(384)` com índice HNSW (REQ-005/006) |
| `V005__agents.sql` | `agents`, `agent_runs`, `agent_run_logs` (REQ-007/008) |
| `V006__tasks.sql` | `projects` (mínimo), `tasks`, `task_events` (REQ-011/012) |
| `V007__approvals_tools.sql` | `approval_requests` (RN-002..004), `tools`, `tool_permissions` (RN-001/008, REQ-009), `tool_executions` (registro de utilização de ferramentas, RN-008) |
| `V008__activities_notifications.sql` | `activities`, `activity_events`, `notifications` (REQ-014, RN-007, RNF-005) |
| `V009__jobs_audit.sql` | `jobs` (outbox/polling), `audit_logs`, índices e constraints nomeadas (RNF-005) |

Convenções: snake_case, FKs e índices por consulta frequente
(`user_id`, `conversation_id`, `status`, `expires_at`, partial index em
`jobs(status='PENDING')`), JSONB apenas para configurações flexíveis
(agentes/configurações de ferramentas). Backup: rotina `pg_dump` protegida
(RNF-003, AC-019).

---

## 5. Arquivos e Classes Afetados

> Greenfield: **nenhum arquivo é alterado**; tudo é criação. Diretórios
> confirmados em `docs/workspace/workspace-context.md` (2026-12-06):
> `app/back/` e `app/front/`. Estrutura derivada por analogia dos princípios
> feature-first do kit (tensão T2, seção 2.11).

### 5.1 Novos — `app/back/` (backend Python)

- `pyproject.toml`, `ruff`/`mypy` config — projeto Python 3.12+, ruff, mypy.
- `src/hanna/main.py` — fábrica da aplicação FastAPI (routers, middlewares,
  exception handlers globais, CORS restrito ao front).
- `src/hanna/config/` — settings por ambiente (sem segredos hardcoded;
  configuração explícita de opt-in externo, RN-009).
- `src/hanna/shared/` — `db.py` (pool asyncpg), `exceptions.py`, `logging.py`
  (structlog JSON com `request_id`), `security.py` (hash de senha, cookies),
  `events.py` (barramento in-process).
- `src/hanna/features/auth/` — `router.py`, `service.py`, `repository.py`,
  `dto/` (RNF-001).
- `src/hanna/features/conversations/` — router/service/repository/dto;
  contexto e enfileiramento de turnos (REQ-002/004).
- `src/hanna/features/chat/` — endpoint SSE e montagem de eventos de conversa
  (REQ-002).
- `src/hanna/features/memory/` — CRUD, busca semântica, reindexação
  (REQ-005/006).
- `src/hanna/features/agents/` — agentes e execuções (REQ-007/008).
- `src/hanna/features/tasks/` — tarefas, histórico, projetos mínimos
  (REQ-011/012).
- `src/hanna/features/approvals/` — solicitações, decisão, expiração
  (REQ-010, RN-002..004).
- `src/hanna/features/permissions/` — `PermissionGuard`, ferramentas,
  revogação (REQ-009, RN-001/008).
- `src/hanna/features/activities/` — atividades e auditoria (REQ-014, RNF-005).
- `src/hanna/features/notifications/` — notificações in-app (RN-007) e
  sugestões (REQ-015).
- `src/hanna/features/dashboard/` — agregação dos cinco elementos (REQ-013).
- `src/hanna/inference/` — `client.py` (OpenAI-compatible local),
  `embeddings.py` (local, 384 dims).
- `src/hanna/worker/` — `poller.py` (FOR UPDATE SKIP LOCKED), `runner.py`
  (execução de agentes), `sandbox.py` (executor Docker), `scheduler.py`
  (APScheduler: reconciliação de expirações a cada 30 s), `bootstrap.py`
  (reconciliação no boot).
- `src/hanna/migrations/` (Alembic) — `V001` a `V009` da seção 4.9.
- `tests/` — `unit/`, `integration/`, `e2e/`, `conftest.py`, `fixtures/`
  (testcontainers `pgvector/pgvector`; adaptados ao asyncpg, tensão T6).
- `scripts/backup.sh` — `pg_dump` protegido (RNF-003).
- `Dockerfile`, `docker-compose.yml` — front, api, worker, llama-server,
  postgres+pgvector (req.md §7.2/§8).

### 5.2 Novos — `app/front/` (frontend Next.js)

- `package.json`, `tsconfig.json` (strict), ESLint/Prettier, Tailwind +
  shadcn/ui (adição registrada, tensão T7).
- `src/app/` — rotas e layouts (composição; sem regra de negócio):
  `login`, `chat`, `dashboard`, `tasks`, `memory`, `agents`, `approvals`,
  `activities`.
- `src/features/<feature>/` — componentes, hooks (`use*.api.ts` com TanStack
  Query), schemas Zod, tipos (`*.types.ts`), testes (`*.spec.ts(x)`).
- `src/lib/http/` — cliente HTTP central (validação de resposta em runtime).
- `src/lib/sse/` — cliente SSE do chat com reconexão e replay via banco.
- `tests/e2e/` — Playwright (feature-first) para jornadas críticas.

### 5.3 Alterados

- Nenhum (greenfield). A alteração posterior de qualquer artefato deste plano
  passa por revisão do gate correspondente.

---

## 6. Testes Previstos

### 6.1 Estratégia

- **Backend (Python):** pytest + pytest-asyncio + testcontainers
  (`pgvector/pgvector`), httpx, factory-boy; cobertura mínima de 80% em código
  crítico (`python-pytest.md`). Unitários para domínio/serviços (relógio
  controlado para expirações); integração para repositórios (asyncpg real),
  API (httpx/TestClient) e workflows com inferência **stubada localmente**
  (nunca serviço externo real, padrão do standard).
- **Frontend:** Vitest + Testing Library para hooks/schemas/componentes
  (`nextjs-typescript.md` §9).
- **E2E:** Playwright (TypeScript) para jornadas críticas, com
  `storageState` para sessão autenticada (`playwright-e2e.md`).
- Todos os testes marcam `SDD: AC-###, REQ-###` (marcadores de rastreabilidade
  do lifecycle).
- Benchmarks de inferência (seção 2.5) são execução manual assistida com
  evidência vinculada ao run, não teste automatizado de CI.

### 6.2 Cobertura dos 26 critérios de aceite

| Critério | Teste | Tipo |
|----------|-------|------|
| AC-001 | `login-and-dashboard-load.spec.ts` — abre a interface Web e chega à área autenticada | e2e |
| AC-002 | `test_chat_send_and_receive` (API) + `chat-flow.spec.ts` — envia solicitação, recebe resposta no chat com atividades de agente exibidas | integracao + e2e |
| AC-003 | `test_turn_uses_local_inference` — turno resolvido exclusivamente via `InferenceClient` (endpoint local configurado; teste de configuração bloqueia egress não-loopback) | integracao |
| AC-004 | `test_context_recovery_from_history` — retomar conversa recupera histórico e memória aplicável na montagem de contexto | integracao |
| AC-005 | `test_memory_semantic_search` — inserção com embeddings reais (modelo local) e busca por similaridade no pgvector (HNSW) | integracao |
| AC-006 | `test_memory_full_crud_and_search` (API) + `memory-control.spec.ts` — visualizar, buscar, editar e excluir memória | integracao + e2e |
| AC-007 | `test_agent_crud` (API) + `agents-manage.spec.ts` — cadastrar agente com especialidade/instruções/configurações e executá-lo individualmente | integracao + e2e |
| AC-008 | `test_agent_run_lifecycle` — estado, resultado, erro e log registrados; `test_agent_run_cancel` — cancelamento quando aplicável | unitario (máquina de estados) + integracao |
| AC-009 | `test_permission_guard_blocks_unrestricted` — ação fora da allowlist/sem permissão é impedida (403 + auditoria); `test_unrestricted_command_blocked.spec.ts` | unitario + integracao + e2e |
| AC-010 | `test_protected_operation_creates_approval` — operação protegida gera solicitação antes de executar (execução bloqueada sem aprovação) | unitario + integracao |
| AC-011 | `test_approval_not_reusable` — reutilizar aprovação de outra operação exige nova autorização (409/403) | unitario + integracao |
| AC-012 | `test_task_management` (API) + `tasks-manage.spec.ts` — criar, priorizar, prazo, categoria, relação com projetos, status e histórico | integracao + e2e |
| AC-013 | `test_task_created_via_conversation` + `test_task_updated_by_agent` — criação por conversação e atualização por agente com evento em `task_events` | integracao + e2e |
| AC-014 | `dashboard-five-elements.spec.ts` — saudação contextual, atividades em andamento, tarefas prioritárias, notificações e agentes ativos | e2e |
| AC-015 | `test_activity_record_and_cancel` — registro com estado rastreável, histórico e cancelamento quando aplicável | unitario + integracao |
| AC-016 | `test_proactivity_only_suggests` — caminho proativo emite somente sugestão/notificação; invariante estrutural: nenhum caminho chama execução autônoma (verificação por tipo/rota) | unitario + integracao |
| AC-017 | `test_session_required_on_all_routes` (401 sem sessão; sessão controlada, expiração, revogação) + `login-logout.spec.ts` | integracao + e2e |
| AC-018 | `test_sandbox_execution_isolated` — comando roda em sandbox non-root sem rede; `test_credentials_protected` — credenciais hasheadas, ausentes de logs | integracao |
| AC-019 | `test_transport_encryption_and_backup` — HTTPS exigido (config/redirect); backup `pg_dump` com permissões restritas e destino criptografado (verificação de script/config) | integracao + evidencia operacional |
| AC-020 | `test_external_usage_disclosure` — operação que usa serviço externo exige opt-in explícito e registra divulgação (`ExternalDataUsed`) | integracao |
| AC-021 | `test_audit_trail_for_operations` — operações relevantes auditáveis em `audit_logs`/atividades consultáveis via API | integracao |
| AC-022 | `test_approval_expires_after_15min` (relógio controlado; agendador + borda) — expira, não executa e falha registrada no histórico | unitario + integracao |
| AC-023 | `test_notifications_inapp_only` — notificações persistem apenas em `notifications` (chat/dashboard); ausência de adaptador de canal externo | unitario + integracao |
| AC-024 | `test_conditional_autonomy_logged_and_revocable` — ação condicionada registrada no log de atividades; permissão revogável por agente/ferramenta | integracao |
| AC-025 | `test_local_command_requires_approval` — comando local só executa com aprovação por operação válida; sem aprovação é bloqueado e auditado | integracao |
| AC-026 | `test_no_external_egress_by_default` — sem opt-in, operação que dependeria de envio externo falha sem enviar dados (rede bloqueada por default no sandbox e config sem endpoints externos) | integracao |

**Confirmação: 26/26 AC cobertos** (AC-001..AC-026, cada um com ao menos um
teste; vários com unitário + integração/e2e complementares). Nenhum teste
valida funcionalidade fora do escopo da Specification.

---

## 7. Ordem de Implementação

Cada passo declara seu critério de verificação. Passos 1–6 preparam a base
segura; os passos posteriores entregam os módulos da Specification na ordem de
dependência.

1. **Estrutura e infraestrutura local** — `app/back`, `app/front`,
   docker-compose (postgres+pgvector, api, worker, llama-server), migrations
   `V001–V009`, ruff/mypy/ESLint configurados — verifica com `docker compose
   up` saudável, migrations aplicadas em testcontainers, lint limpo
   (base para todos os AC).
2. **Autenticação e sessões** — `AuthService`, middleware de autenticação,
   login/logout — verifica com `test_session_required_on_all_routes` e
   `login-logout.spec.ts` (AC-017, RNF-001).
3. **Permissões e guarda de autorização** — `PermissionGuard`, ferramentas,
   allowlist, revogação — verifica com `test_permission_guard_blocks_unrestricted`
   (AC-009) e `test_conditional_autonomy_logged_and_revocable` (AC-024).
4. **Aprovações por operação** — `ApprovalService`, estados, expiração de
   15 min via APScheduler + reconciliação, registro de falha — verifica com
   `test_approval_expires_after_15min`, `test_protected_operation_creates_approval`,
   `test_approval_not_reusable` (AC-010, AC-011, AC-022, RN-002..004).
5. **Jobs/outbox e worker** — tabela `jobs`, poller, retry, reconciliação de
   boot — verifica com `test_job_outbox_atomic` e teste de claim concorrente
   (base de AC-008/AC-015).
6. **Inferência local e embeddings** — `InferenceClient`, `EmbeddingClient`,
   benchmark na máquina-alvo — verifica com `test_turn_uses_local_inference`
   (AC-003) e **evidência de benchmark** que confirma ou força reavaliação da
   meta de latência (RN-010, seção 8).
7. **Conversas, memória e chat** — conversas/mensagens, memória com busca
   semântica, SSE, turno do assistente — verifica com `test_context_recovery_from_history`,
   `test_memory_semantic_search`, `test_memory_full_crud_and_search`,
   `chat-flow.spec.ts` (AC-002, AC-004, AC-005, AC-006).
8. **Sandbox e comandos locais** — `SandboxRunner`, integração com aprovação
   e permissão individual — verifica com `test_sandbox_execution_isolated`
   (AC-018) e `test_local_command_requires_approval` (AC-025).
9. **Agentes e execuções** — cadastro, execuções com estados/logs/cancelamento
   — verifica com `test_agent_crud`, `test_agent_run_lifecycle`,
   `test_agent_run_cancel`, `agents-manage.spec.ts` (AC-007, AC-008, AC-015).
10. **Tarefas e projetos mínimos** — CRUD, histórico, criação por conversação
    e atualização por agentes — verifica com `test_task_management`,
    `test_task_created_via_conversation`, `test_task_updated_by_agent`,
    `tasks-manage.spec.ts` (AC-012, AC-013).
11. **Atividades, auditoria e notificações in-app** — `ActivityService`,
    `audit_logs`, `NotificationService`, sugestões — verifica com
    `test_activity_record_and_cancel`, `test_audit_trail_for_operations`,
    `test_notifications_inapp_only`, `test_proactivity_only_suggests`
    (AC-015, AC-016, AC-021, AC-023).
12. **Dashboard e controle de dados externos** — agregação dos cinco elementos
    e ponto único de divulgação externa/opt-in — verifica com
    `dashboard-five-elements.spec.ts` (AC-014), `test_external_usage_disclosure`
    (AC-020) e `test_no_external_egress_by_default` (AC-026).
13. **Transporte, backups e fechamento** — HTTPS, `scripts/backup.sh`,
    health checks, suíte completa — verifica com
    `test_transport_encryption_and_backup` (AC-019), suíte pytest ≥80% de
    cobertura crítica, Playwright verde e `ruff`/`mypy`/ESLint limpos
    (DoD, `definition-of-done.md`).

Ordens entre passos 7–12 podem interleavar conforme dependência, mas nenhum
módulo de execução (agentes, comandos) entra em produção sem os passos 2–5
(auth, permissões, aprovações, jobs) concluídos e verificados.

---

## 8. Decisões Pendentes

> Devem estar resolvidas (ou com responsável e condição claras) antes de
> `planValidation` ser aprovado. Nenhuma questão funcional da Specification
> reaparece aqui (todas foram resolvidas/adiadas pelo Product Owner em
> 2026-12-06).

| Questão | Responsável | Status |
|---------|-------------|--------|
| Confirmação da meta de latência do chat (RN-010): benchmark na máquina-alvo com o modelo proposto (seção 2.5) confirma TTFT ≤ 5 s e ≥ 10 tokens/s? Se não, reavaliar modelo/quantização antes de seguir | Responsável técnico (benchmark); Product Owner Tiago Ventura (validação da meta) | `resolvida (conforme decisão Q1 de 2026-12-06)` — metas aprovadas como hipótese; benchmark obrigatório no passo 6 da implementação (seção 7); se o benchmark não confirmar, reavaliar modelo com o Product Owner antes de qualquer módulo de chat em produção |
| Confirmação do modelo/quantização definitivos (Qwen 7–8B instruct Q4_K_M via llama.cpp) e do modelo de embeddings (multilingual MiniLM 384 dims) | Product Owner (fixação do modelo, RN-010 remete a ele) | `resolvida (decisão Q2 de 2026-12-06)` — modelo confirmado conforme proposta; hospedagem de produção em **minipc** (specs a confirmar no benchmark do passo 6); a máquina de desenvolvimento (RTX 4060 Laptop 8 GB, WSL) é apenas para desenvolvimento. Se o minipc não sustentar o modelo confirmado, reavaliar com o Product Owner no passo 6 |
| Validação de segurança do desenho de sandbox (sem rede por default, non-root, rlimits) antes do primeiro comando real habilitado | Responsável técnico; apoio do agente `sdd-security` se solicitado | `aberta` — não bloqueia construção da base; bloqueia habilitar ferramenta de comando real |
| Tune fino de parâmetros HNSW (`m`, `ef_search`) após volume real de memória | Responsável técnico | `aberta` — baixo impacto no MVP; valores default documentados |
| Política detalhada de dados enviados a serviços externos | Product Owner | `adiada` — fase de integrações, fora do MVP (decisão registrada na Specification, seção 18) |

Nenhuma questão acima cria requisito novo; todas são decisões técnicas ou de
confirmação humana já previstas no processo. O diretório da aplicação
(`app/back`, `app/front`) **já está confirmado** em
`docs/workspace/workspace-context.md` (2026-12-06), encerrando a pendência
levantada na Analysis (seção 7).

---

## 9. Referências e Histórico

### 9.1 Artefatos vinculados

- Specification: `docs/domains/hanna/mvp/specification.md` (aprovada).
- Analysis: `docs/domains/hanna/mvp/analysis.md` (aprovada; mapa de impactos
  greenfield e alternativas da seção 6 usadas como insumo).
- Fonte bruta: `docs/domains/hanna/mvp/sources/req.md` (v0.2).
- Run SDD: `docs/plan/sdd-runs/hanna-escopo-produto.json`.
- Contexto: `docs/workspace/workspace-context.md` (diretórios `app/back` e
  `app/front`).
- Standards aplicados: `backend/python-api-guidelines.md`,
  `backend/python-coding-standards.md`, `database/python-sql-asyncpg.md`,
  `frontend/nextjs-typescript.md`, `testing/python-pytest.md`,
  `testing/playwright-e2e.md`, `architecture/messaging-patterns.md`,
  `quality/definition-of-done.md`, `quality/code-review.md`,
  `architecture/project-structure.md` (por analogia; tensão T2).

### 9.2 Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-06 | Criação do Implementation Plan do MVP: arquitetura, decisões das alternativas da Analysis (seção 6), tensões com standards (T1–T8), riscos, componentes, contratos, migrations, testes (26/26 AC), ordem de implementação e decisões pendentes | SDD Implementation Agent (Etapa 2) |
| 2026-12-06 | Aprovação do gate `implementationPlan` no run hanna-escopo-produto | Tiago Ventura (Product Owner/responsável técnico) |
| 2026-12-06 | Emenda pós-Plan Validation: INC-01 (tabela `tool_executions` incluída em V007, entidades §4.4 e repositórios §4.6); INC-02 (estado `REJEITADA` de `approval_request` documentado como extensão de decisão do plano) | Orquestrador SDD (ressalvas de `plan-validation.md`) |
| 2026-12-06 | Decisões humanas Q1–Q5 do gate `planValidation` (Tiago Ventura): metas de latência como hipótese com benchmark no passo 6; modelo confirmado com hospedagem de produção em minipc (dev local = RTX 4060 8 GB apenas para desenvolvimento); exceções T3/T7/T8 confirmadas; correções INC-01/INC-02 confirmadas | Tiago Ventura (via orquestrador SDD) |

*Este plano não duplica, não altera e não cria requisitos da Specification;
não implementa código, não altera a análise, as fontes nem o run SDD. A
submissão ao gate `implementationPlan` (awaiting_approval) e a subsequente
validação são responsabilidade do orquestrador/humano.*
