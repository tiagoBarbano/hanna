# Specification — `Integrações MCP: servidor e conectores externos`

> **Domínio:** `hanna`
>
> **Feature:** `integracoes-mcp`
>
> **Status:** aguardando_aprovacao
>
> **Perfil de uso:** to-be
>
> **Run SDD:** `docs/plan/sdd-runs/integracoes-mcp.json`
>
> **Fontes:**
>
> - Backlog do workspace (`docs/domains/hanna/backlog.md`, seção "Novos
>   candidatos" — MCP priorizado pelo PO Tiago Ventura em 2026-12-10);
> - Decisões do PO na conversa de 2026-12-10/11 (escopo expandido: além de
>   expor, conectar a servidores MCP externos — GitHub, Jira, Figma etc.;
>   transporte HTTP com token conforme o MCP);
> - Decisões funcionais confirmadas pelo PO pelo agente de perguntas
>   (2026-12-11): exposição read-only; framework genérico + conectores
>   pré-configurados; token estático agora (OAuth 2.1 como evolução);
>   Streamable HTTP; reuso do PermissionGuard; entrega única;
> - Specification do MVP (`docs/domains/hanna/mvp/specification.md`): modelo
>   de permissões/autonomia (REQ-009, RN-001, RN-003, RN-008), memória e
>   conversas (REQ-004, REQ-005), registro de atividades (REQ-014),
>   local-first; a seção 3.2 do MVP exclui MCP explicitamente — esta
>   specification inclui a feature quando aprovada;
> - Specification de agendamentos e tarefas
>   (`docs/domains/hanna/agendamentos-tarefas/specification.md`): ferramentas
>   de agendamento/tarefas expostas como leitura.
>
> O status definitivo e a aprovação vivem no run SDD, não neste documento.

---

## 1. Objetivo

A HANNA passa a conversar nos dois sentidos com o ecossistema MCP (Model
Context Protocol):

1. **Como servidor:** clientes MCP externos (ex.: Claude Desktop, Cursor)
   podem ler o conhecimento da HANNA (memória, conversas, agendamentos,
   tarefas) por ferramentas **somente leitura**, autenticadas por token.
2. **Como cliente:** o HANNA conecta-se a servidores MCP externos
   (ex.: GitHub, Jira, Figma) e seus agentes passam a usar as ferramentas
   desses servidores no chat, sob o mesmo modelo de permissões, autonomia
   e aprovação já vigente na HANNA.

Tudo preservando o local-first: os dados da HANNA não saem do ambiente
além do exposto deliberadamente pelo dono, e conectores externos só são
usados mediante cadastro consciente.

## 2. Contexto

A HANNA já possui um sistema de ferramentas com allowlist, classificação
de autonomia (livre/condicionada/protegida), aprovação por operação com
expiração e revogação por agente/ferramenta (MVP REQ-009, RN-001, RN-003,
RN-008), além de memória com busca semântica (REQ-005), histórico de
conversas (REQ-004), agendamentos e tarefas
(`agendamentos-tarefas`) e registro de atividades/auditoria (REQ-014).

O backlog registrou MCP como candidato inspirado no Nod (n8n Labs):
plugar servers MCP externos no sistema existente de
ferramentas/permissões/aprovações, reutilizando o modelo de aprovação por
operação — com menor atrito ao local-first. A specification do MVP excluía
MCP explicitamente (seção 3.2); esta feature o inclui quando aprovada.

O PO ampliou o escopo original: além de **expor** a HANNA como servidor
MCP, a HANNA deve também **conectar-se** a servidores MCP externos (GitHub,
Jira, Figma, entre outros), via HTTP com autenticação por token conforme o
protocolo MCP.

## 3. Escopo

### 3.1 Incluído

- **Servidor MCP da HANNA** (transporte Streamable HTTP, spec MCP vigente):
  - ferramentas **somente leitura**: busca na memória/conhecimento (RAG),
    consulta de conversas, consulta de agendamentos e de tarefas;
  - autenticação por **token bearer** gerado e revogável pelo dono no app;
  - registro em atividade/auditoria das chamadas (sucesso e falha);
  - habilitação/desabilitação pelo dono (QO-001 define o padrão);
- **Cliente MCP da HANNA** (conectores externos):
  - framework genérico de cadastro de servidores MCP (nome, URL,
    autenticação) pelo dono no app;
  - conectores pré-configurados com guia de conexão para **GitHub, Jira e
    Figma** (QO-003 define quais servidores MCP cada guia recomenda);
  - descoberta das ferramentas ofertadas por cada servidor cadastrado e
    entrada na allowlist de ferramentas com classificação de autonomia;
  - uso das ferramentas externas pelos agentes no chat, **reusando o
    PermissionGuard** vigente (livre/condicionada/protegida + aprovação por
    operação quando protegida);
  - armazenamento protegido das credenciais dos servidores externos;
  - habilitação/desabilitação de servidores e revogação de ferramentas
    importadas pelo dono.

### 3.2 Não incluído

- **Escrita/destruição via servidor MCP**: o servidor da HANNA não expõe
  operações de escrita, remoção ou execução de comandos a clientes
  externos (RN-028);
- **OAuth 2.1** no fluxo de autorização do MCP (registrado como evolução
  futura em decisão do PO — ver seção 16, decisão 3);
- Transporte SSE clássico (spec MCP 2024-11-05, legacy) e stdio como
  superfícies de produto (decisão 4 — ver seção 16);
- Cadastro automático/descoberto de servidores externos sem ação do dono
  (RN-029);
- Multiusuário/perfis distintos (a HANNA é single-user — MVP RN-006);
- Ferramentas internas de escrita expostas via MCP (expansão futura, fora
  desta entrega — decisão 1);
- Alterações no modelo de permissões existente (apenas reuso/extensão do
  que já existe: allowlist, autonomia, aprovação, revogação).

## 4. Atores

| Ator | Descrição |
|------|-----------|
| `owner` (single-user) | Usuário autenticado; gerencia tokens do servidor MCP, cada servidores externos, credenciais e ferramentas importadas |
| Cliente MCP externo | Aplicação MCP (ex.: Claude Desktop, Cursor) que consome as ferramentas de leitura da HANNA com token válido |
| Agente HANNA | Agentes do chat que usam ferramentas internas e externas conforme permissões |
| Servidor MCP externo | Serviço MCP (ex.: GitHub, Jira, Figma) conectado à HANNA como cliente |

## 5. Pré-condições

- Usuário autenticado no app para gerenciar tokens, servidores e ferramentas;
- Para o servidor MCP: o dono precisa habilitá-lo (QO-001) e gerar um token;
- Para conectores externos: o dono precisa cadastrar o servidor e fornecer
  credencial de autenticação do serviço de destino (ex.: token do GitHub);
- Servidores MCP externos no ar para que suas ferramentas respondam
  (falhas são tratadas — REQ-069).

## 6. Requisitos Funcionais

- **REQ-061** — A HANNA expõe um **servidor MCP somente leitura**
  (transporte Streamable HTTP, spec MCP vigente), com ferramentas de:
  busca na memória/conhecimento (MVP REQ-005), consulta de conversas
  (MVP REQ-004), consulta de agendamentos e consulta de tarefas
  (`agendamentos-tarefas`). Clientes MCP externos podem descobrir e
  chamar essas ferramentas.
  **Origem:** decisão do PO (exposição read-only) + backlog.
  **Classificação:** EXPLICIT quanto à exposição e ao conjunto inicial
  (decisão do PO); a lista exata de ferramentas/parâmetros é refinada no
  Analysis/Plano sem ampliação de escopo.

- **REQ-062** — O acesso ao servidor MCP exige **token bearer** gerado
  pelo dono no app; o dono pode listar e **revogar** tokens. Requisições
  sem token válido são recusadas e a recusa é registrada.
  **Origem:** decisão do PO (token estático agora).
  **Classificação:** EXPLICIT quanto ao token; registro de recusa
  **DERIVED** do padrão de auditoria vigente (MVP REQ-014).

- **REQ-063** — Toda chamada de ferramenta via MCP (sucesso e falha) é
  registrada em atividade/auditoria (cliente, ferramenta, resultado,
  horário). Tokens nunca aparecem em logs, auditoria ou notificações.
  **Origem:** padrão de auditoria/segurança vigente (MVP REQ-014;
  RNF-013 de backup-restauracao como precedente do mesmo princípio).
  **Classificação:** DERIVED.

- **REQ-064** — O dono pode **habilitar e desabilitar** o servidor MCP no
  app; desabilitado, toda requisição MCP é recusada. O padrão inicial
  (ativado/desativado por default) é objeto de QO-001.
  **Origem:** **DERIVED** do padrão opt-in vigente (ex.: backup) e do
  princípio local-first; decisão do PO pendente apenas quanto ao default.
  **Classificação:** DERIVED.

- **REQ-065** — O app permite ao dono **cadastrar servidores MCP externos**
  (framework genérico: nome, URL, forma de autenticação) e oferece
  **conectores pré-configurados com guia** para GitHub, Jira e Figma
  (QO-003). O cadastro exige ação explícita do dono (RN-029).
  **Origem:** decisão do PO (genérico + conectores prontos).
  **Classificação:** EXPLICIT.

- **REQ-066** — Após o cadastro, o app **descobre** as ferramentas ofertadas
  pelo servidor externo e as disponibiliza aos agentes da HANNA no chat;
  cada ferramenta entra na allowlist de ferramentas vigente com
  classificação de autonomia (RN-027).
  **Origem:** decisão do PO (reuso do modelo vigente) + backlog.
  **Classificação:** EXPLICIT quanto à descoberta e disponibilidade;
  **DERIVED** a entrada na allowlist (consequência da decisão de reuso do
  PermissionGuard).

- **REQ-067** — Chamadas a ferramentas externas por agentes da HANNA
  passam pelo **PermissionGuard** vigente: ferramenta livre executa;
  condicionada executa com registro de atividade; protegida exige
  solicitação de aprovação com validade por operação e expiração
  (MVP RN-001, RN-002, RN-003). O resultado é apresentado no chat e
  registrado em atividade/auditoria.
  **Origem:** decisão do PO (reusar PermissionGuard) — EXPLICIT; os
  níveis e a aprovação são o modelo vigente reusado.
  **Classificação:** EXPLICIT.

- **REQ-068** — As credenciais dos servidores externos (tokens do
  GitHub/Jira/Figma etc.) são armazenadas de forma protegida e **nunca
  aparecem** em logs, auditoria, notificações nem na interface após
  salvas; o dono pode atualizá-las e removê-las.
  **Origem:** princípio de segurança vigente (precedente RNF-013 de
  backup-restauracao; decisão do PO "token conforme o MCP" implica
  manuseio de credenciais).
  **Classificação:** DERIVED.

- **REQ-069** — A indisponibilidade ou falha de um servidor MCP externo
  **não afeta o núcleo da HANNA**: as ferramentas do servidor afetado
  reportam erro ao agente/usuário e o chat continua funcionando com as
  demais capacidades.
  **Origem:** **DERIVED** do local-first e da natureza opt-in dos
  conectores (nenhum servidor externo é pré-requisito do produto).
  **Classificação:** DERIVED.

- **REQ-070** — O dono pode **desabilitar servidores externos** e
  **revogar ferramentas importadas** (por ferramenta e por agente, como o
  modelo vigente); ferramenta revogada deixa de ser disponibilizada aos
  agentes imediatamente.
  **Origem:** reuso do modelo vigente de revogação (MVP RN-001).
  **Classificação:** EXPLICIT quanto à existência; o escopo da revogação
  (ferramenta/agente) é o do modelo reusado.

## 7. Requisitos Não Funcionais

- **RNF-015** — Segurança: o servidor MCP só responde a requisições com
  token válido; recusas e chamadas são auditáveis sem vazamento de tokens
  (internos ou de conectores); credenciais externas não trafegam em logs
  nem são exibidas após salvas.
  **Origem:** princípio de segurança vigente (precedente RNF-013 de
  backup-restauracao) + decisão do PO.
  **Classificação:** DERIVED.

- **RNF-016** — Local-first: a exposição externa da HANNA é **somente
  leitura** e sob controle do dono (token + habilitação); o uso de
  conectores externos implica comunicação com terceiros apenas quando o
  dono os cadastra e os agentes os usam dentro das permissões (ver seção
  17, risco R3).
  **Origem:** princípio local-first do produto (MVP) + decisão do PO.
  **Classificação:** EXPLICIT quanto ao local-first; a implicação de
  terceiros é **DERIVED** (natureza da integração).

## 8. Regras de Negócio

- **RN-027** — Ferramentas de servidores MCP externos seguem o **mesmo
  modelo de autonomia** das ferramentas internas: cada ferramenta recebe
  classificação (livre/condicionada/protegida), é revogável pelo usuário
  por agente/ferramenta e operações protegidas exigem aprovação válida
  apenas para aquela operação, com expiração (reuso de MVP RN-001, RN-003,
  RN-008).
  **Origem:** decisão do PO em 2026-12-11 ("reusar PermissionGuard").
  **Classificação:** EXPLICIT.

- **RN-028** — O servidor MCP da HANNA é **somente leitura**: não expõe a
  clientes externos operações de escrita, remoção ou execução de comandos.
  **Origem:** decisão do PO em 2026-12-11 (exposição "leitura do
  conhecimento").
  **Classificação:** EXPLICIT.

- **RN-029** — Nenhum servidor MCP externo é usado pela HANNA sem cadastro
  prévio explícito pelo dono no app (não há descoberta/conexão automática
  de terceiros).
  **Origem:** princípio de iniciativa não autônoma (MVP RN-005) + decisão
  do PO (conectores cadastrados).
  **Classificação:** DERIVED.

## 9. Fluxos

### 9.1 Fluxo principal — cliente externo lendo o conhecimento da HANNA

1. Dono habilita o servidor MCP no app e gera um token (REQ-064, REQ-062);
2. Cliente MCP externo conecta-se ao endpoint Streamable HTTP com o token
   (REQ-061);
3. Cliente descobre as ferramentas somente leitura disponíveis (REQ-061);
4. Cliente chama uma ferramenta (ex.: busca na memória) e recebe o
   resultado (REQ-061);
5. A chamada é registrada em atividade/auditoria (REQ-063).

### 9.2 Fluxo principal — agente usando ferramenta de servidor externo

1. Dono cadastra o servidor externo no app (genérico ou guia GitHub/Jira/
   Figma) e informa a credencial (REQ-065, REQ-068);
2. O app descobre as ferramentas do servidor e entra na allowlist com
   classificação de autonomia (REQ-066, RN-027);
3. No chat, o agente usa a ferramenta externa conforme a classificação
   (REQ-067):
   - livre → executa e registra atividade;
   - condicionada → executa e registra no registro de atividades (MVP
     RN-001);
   - protegida → cria solicitação de aprovação e aguarda autorização
     explícita (MVP RN-002, RN-003);
4. O resultado é apresentado no chat e registrado em atividade/auditoria
   (REQ-067).

### 9.3 Fluxos alternativos e de erro

- **Token inválido/revogado:** requisição ao servidor MCP é recusada e a
  recusa é registrada (REQ-062, REQ-063);
- **Servidor MCP desabilitado:** toda requisição é recusada (REQ-064);
- **Servidor externo fora do ar/falha:** a ferramenta reporta erro ao
  agente/usuário; o chat segue funcionando (REQ-069);
- **Aprovação expirada:** a operação protegida não é executada e a falha é
  registrada no histórico (MVP RN-004);
- **Ferramenta revogada:** deixa de ser disponibilizada aos agentes
  imediatamente (REQ-070).

## 10. Dados

> Modelo conceitual do produto, sem schema físico.

### Token de acesso MCP (servidor)

- Identificador;
- Rótulo/descrição escolhida pelo dono;
- Criação e revogação (quando aplicável);
- Situação: ativo/revogado.

### Servidor MCP externo (conector)

- Nome;
- URL do servidor MCP;
- Forma de autenticação e referência da credencial (a credencial em si não
  é exibida após salva — REQ-068);
- Situação: habilitado/desabilitado pelo dono;
- Estado de conexão com o servidor (conectado/falha — visibilidade para o
  dono).

### Ferramenta externa importada

- Servidor de origem;
- Nome, descrição e esquema de entrada divulgados pelo servidor externo;
- Classificação de autonomia (livre/condicionada/protegida — RN-027);
- Situação na allowlist: disponível/revogada (REQ-070).

## 11. Estados

| Entidade | Estados | Transições |
|----------|---------|------------|
| Token MCP | ativo → revogado | geração pelo dono; revogação pelo dono |
| Servidor externo | cadastrado → disponível (ferramentas descobertas) / indisponível (falha de conexão); habilitado ↔ desabilitado pelo dono | cadastro; descoberta; falha/conexão recuperada; ação do dono |
| Ferramenta importada | disponível → revogada | descoberta; revogação pelo dono (REQ-070) |

## 12. Permissões

| Ação | Quem |
|------|------|
| Habilitar/desabilitar o servidor MCP; gerar/listar/revogar tokens | `owner` autenticado |
| Chamar ferramentas de leitura via MCP | cliente externo com token ativo |
| Cadastrar/desabilitar servidores externos; gerenciar credenciais | `owner` autenticado |
| Revogar ferramentas importadas | `owner` autenticado |
| Usar ferramenta externa no chat | agente HANNA, conforme classificação e aprovação (RN-027, REQ-067) |

## 13. Integrações

| Sistema | Finalidade | Dados enviados | Dados recebidos | Erro |
|---------|-----------|----------------|-----------------|------|
| Cliente MCP externo (ex.: Claude Desktop, Cursor) | Ler conhecimento da HANNA | Chamadas de ferramentas com token | Resultados de leitura | Recusa sem token válido (REQ-062) |
| Servidor MCP externo (ex.: GitHub, Jira, Figma — QO-003) | Agentes usam ferramentas do serviço | Chamadas de ferramentas com credencial do dono | Resultados das ferramentas (entram no contexto do agente) | Falha reportada ao agente; núcleo não afetado (REQ-069) |
| Sistemas internos existentes | Reuso de capacidades | — | Allowlist/aprovações (permissions), atividades/auditoria, memória, conversas, agendamentos, tarefas | — |

## 14. Critérios de Aceite

- **AC-075** — Com token ativo, um cliente MCP externo descobre e chama ferramentas de leitura (memória/conhecimento, conversas, agendamentos, tarefas) e recebe resultados; sem token válido a requisição é recusada (REQ-061, REQ-062, RN-028).
- **AC-076** — O dono gera e revoga tokens no app; token revogado é recusado pelo servidor MCP (REQ-062).
- **AC-077** — Chamadas via MCP (sucesso e falha) aparecem em atividade/auditoria; tokens não aparecem em logs, auditoria nem notificações (REQ-063, RNF-015).
- **AC-078** — Com o servidor MCP desabilitado pelo dono, toda requisição MCP é recusada (REQ-064).
- **AC-079** — O dono cadastra um servidor externo pelo framework genérico e segue o guia de GitHub/Jira/Figma; as ferramentas do servidor são descobertas e listadas no app com classificação de autonomia (REQ-065, REQ-066, RN-027).
- **AC-080** — Ao usar ferramenta externa no chat: livre executa; condicionada executa com registro de atividade; protegida exige aprovação (válida só para aquela operação, com expiração); resultado aparece no chat e é auditado (REQ-067, RN-027).
- **AC-081** — Credencial de servidor externo não aparece em logs, auditoria, notificações nem na interface após salva; o dono pode atualizá-la e removê-la (REQ-068, RNF-015).
- **AC-082** — Com o servidor externo fora do ar, o chat continua funcionando e a ferramenta afetada reporta erro (REQ-069).
- **AC-083** — O dono desabilita um servidor externo ou revoga uma ferramenta importada; ela deixa de ser disponibilizada aos agentes (REQ-070, RN-027).
- **AC-084** — O servidor MCP não expõe operações de escrita/remoção/execução de comandos a clientes externos (RN-028, REQ-061).

## 15. Impactos

### Funcionalidades

- **MVP:** a exclusão de MCP (seção 3.2 da specification do MVP) passa a
  não valer para esta feature; o modelo de permissões/autonomia existente
  é reusado (REQ-009, RN-001, RN-003, RN-008) sem alteração de comportamento
  para as funções atuais;
- **permissions:** ferramentas externas entram na allowlist existente com
  classificação de autonomia (extensão de dados a detalhar no Analysis);
- **chat:** agentes passam a poder usar ferramentas externas no fluxo de
  execução (propostas/aprovações já existentes cobrem o caminho protegido);
- **approvals:** sem alteração de regra — reuso do fluxo de aprovação
  vigente (RN-002/RN-003/RN-004);
- **front:** nova área de configuração para o dono (servidor MCP: tokens e
  habilitação; conectores: cadastro, credenciais, ferramentas);
- **activities/auditoria:** novos tipos de registro (chamadas MCP
  inbound/outbound, recusas, cadastro/revogação de conectores).

### Integrações

- Superfície HTTP nova na API (servidor MCP) e cliente HTTP/SSE novo para
  servidores externos (topologia e detalhes no Analysis).

## 16. Alternativas de Produto e Decisões

Decisões funcionais confirmadas pelo PO (Tiago Ventura) na conversa de
2026-12-10/11 via agente de perguntas:

1. **Exposição do servidor MCP:** leitura do conhecimento (memória/RAG,
   conversas, agendamentos, tarefas) **escolhida**; alternativas
   descartadas: leitura + escrita limitada; espelho completo do app
   (incluindo comandos com aprovação). Justificativa: menor superfície de
   risco; expansão futura pode ser nova feature.
2. **Conectores externos:** framework genérico **+ conectores
   pré-configurados** (GitHub, Jira, Figma com guia) **escolhido**;
   alternativas: só genérico; só os três citados.
3. **Autenticação do servidor MCP:** token estático agora, **OAuth 2.1
   conforme spec MCP como evolução futura** (nova spec quando priorizada)
   **escolhido**; alternativas: OAuth 2.1 completo desde o início; só
   token sem previsão de OAuth. Justificativa: app local single-user.
4. **Transporte:** Streamable HTTP (spec MCP vigente) **escolhido**; SSE
   clássico (legacy) e stdio descartados como superfícies de produto.
5. **Permissões dos conectores:** reuso do **PermissionGuard** vigente
   (allowlist + autonomia + aprovação) **escolhido**; alternativa: modelo
   separado (descartado — criaria dois modelos de permissão).
6. **Escopo da entrega:** servidor + conectores em **entrega única**
   (uma specification) **escolhido**; alternativa: dois runs separados.

## 17. Riscos, Limites e Mitigações Funcionais

- **R1 — Vazamento de token do servidor MCP:** um token exposto permite
  leitura do conhecimento. Mitigações confirmadas: exposição somente
  leitura (RN-028), revogação pelo dono (REQ-062), auditoria (REQ-063).
  Risco residual aceitável para produto local single-user.
- **R2 — Servidor externo malicioso/comprometido:** ferramentas
  importadas entrariam no contexto dos agentes. Mitigações confirmadas:
  cadastro só por ação do dono (RN-029), classificação de autonomia e
  aprovação por operação (RN-027, REQ-067). **Limite registrado:**
  resultados de ferramentas externas entram no contexto do agente
  (vetor de prompt injection) — mitigação técnica (isolamento/inspeção de
  resultados, classificação padrão prudente para escrita) a detalhar no
  Analysis, com decisão do responsável técnico.
- **R3 — Dados saem do ambiente local ao usar conectores:** usar GitHub/
  Jira/Figma implica comunicação com terceiros. É o objetivo da feature;
  o local-first é preservado por cadastro consciente (RN-029) e por não
  haver exposição ativa além da leitura controlada (RNF-016).
- **R4 — Indisponibilidade de servidor externo:** não afeta o núcleo
  (REQ-069); ferramenta afetada reporta erro.
- **R5 — Exposição de rede do servidor MCP:** escopo (apenas localhost vs.
  LAN) não definido — QO-002, com o PO e revisão técnica no Analysis.

## 18. Questões em Aberto

| Questão | Responsável | Status |
|---------|-------------|--------|
| QO-001 — O servidor MCP começa **habilitado ou desabilitado** por default? (Recomendação do PRD Writer: desabilitado, padrão opt-in como o backup) | PO (Tiago Ventura) | aberta |
| QO-002 — Escopo de exposição de rede do servidor MCP: somente localhost ou configurável (LAN)? (Recomendação: configurável com default restrito; decisão técnica no Analysis) | PO + responsável técnico | aberta |
| QO-003 — Quais servidores MCP cada guia pré-configurado recomenda (oficiais vs. terceiros) para GitHub, Jira e Figma? Afeta dependências e licenças (ver sdd/standards/license) | PO (Tiago Ventura) | aberta |

## 19. Rastreabilidade

> Matriz critério → requisito → teste; preenchida pela etapa de
> Traceability do SDD.

| Critério | Requisito | Teste | Status |
|----------|-----------|-------|--------|
| AC-075 | REQ-061, REQ-062, RN-028 | — | pendente |
| AC-076 | REQ-062 | — | pendente |
| AC-077 | REQ-063, RNF-015 | — | pendente |
| AC-078 | REQ-064 | — | pendente |
| AC-079 | REQ-065, REQ-066, RN-027 | — | pendente |
| AC-080 | REQ-067, RN-027 | — | pendente |
| AC-081 | REQ-068, RNF-015 | — | pendente |
| AC-082 | REQ-069 | — | pendente |
| AC-083 | REQ-070, RN-027 | — | pendente |
| AC-084 | RN-028, REQ-061 | — | pendente |

**Requisitos externos reusados (não redefinidos nesta spec):**

| Requisito | Origem | Relação com esta feature |
|-----------|--------|--------------------------|
| REQ-004 (MVP) | `docs/domains/hanna/mvp/specification.md` | Histórico de conversas é fonte da ferramenta de leitura exposta pelo servidor MCP (REQ-061) |
| REQ-005 (MVP) | `docs/domains/hanna/mvp/specification.md` | Memória persistente/busca semântica é fonte da ferramenta de leitura exposta pelo servidor MCP (REQ-061) |
| REQ-009 (MVP) | `docs/domains/hanna/mvp/specification.md` | Sistema básico de permissões reusado pelas ferramentas externas (REQ-067, RN-027) |
| REQ-014 (MVP) | `docs/domains/hanna/mvp/specification.md` | Registro de atividades reusado para auditoria das chamadas MCP e uso de conectores (REQ-063, REQ-067) |

## 20. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Criação do rascunho a partir do backlog (MCP priorizado pelo PO), decisões funcionais confirmadas pelo PO na conversa e pesquisa das specifications existentes (MVP, agendamentos-tarefas, backup-restauracao) | Agente SDD (papel PRD Writer) |
