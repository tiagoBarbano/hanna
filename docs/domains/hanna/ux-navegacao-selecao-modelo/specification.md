# Specification — Navegação agrupada e seleção de agente/modelo no chat

> **Domínio:** `hanna`
>
> **Feature:** `ux-navegacao-selecao-modelo`
>
> **Status:** aguardando_aprovacao
>
> **Perfil de uso:** to-be
>
> **Run SDD:** `docs/plan/sdd-runs/ux-navegacao-selecao-modelo.json`
>
> **Fontes:**
> - `sources/demanda-po-2026-12-12.md` (demanda do PO + decisões de clarificação
>   coletadas em conversa em 2026-12-12)
> - `sources/demanda-provedores-2026-12-12.md` (expansão de escopo do PO:
>   cadastro de provedores Copilot/Claude/ChatGPT/Qwen; decisões de
>   clarificação coletadas em conversa em 2026-12-12)
>
> O status definitivo e a aprovação vivem no run SDD, não neste documento.
> Atualize este cabecalho apenas como espelho legível para humanos.

---

## 1. Objetivo

Organizar a navegação da aplicação em seções lógicas e dar ao dono do sistema
controle sobre **qual modelo de inferência** e **qual agente (persona)** cada
conversa do chat usa — com cadastro (registry) de modelos no produto, em vez
de um único modelo fixo configurado apenas por variável de ambiente.

## 2. Contexto

A área autenticada exibe 13 itens de navegação em lista plana, sem hierarquia.
No chat, o modelo de inferência é fixo: um único endpoint OpenAI-compatible e
um modelo configurados por ambiente (`HANNA_INFERENCE_BASE_URL`/
`HANNA_INFERENCE_MODEL`), sem alternativa na interface. O produto já possui
cadastro de **agentes** (nome, especialidade, instruções) com página própria,
mas o chat não os utiliza — o assistente responde sempre com a persona global.

O PO pediu (2026-12-12): (1) agrupar o menu por seções lógicas e (2) permitir
selecionar agente e modelo por conversa, com possibilidade de cadastrar
modelos. Em sequência, pediu que pudesse **cadastrar Copilot, Claude, ChatGPT
ou usar o Qwen "apenas configurando"** — expansão de escopo que absorve
presets de provedores com adaptadores de protocolo (ver REQ-079/REQ-080). As
decisões de escopo foram coletadas com o PO em clarificação na mesma data
(ver `sources/`).

Relaciona-se às specifications existentes do domínio `hanna`: o chat e a
inferência (MVP), as propostas de ferramentas no chat (`chat-que-age`) e as
integrações MCP (`integracoes-mcp`, que já estabeleceu o padrão de segredos no
banco criptografados e o desvio registrado de RN-009 para endpoints
não-loopback).

## 3. Escopo

### 3.1 Incluído

- Agrupamento do menu autenticado em seções com títulos (mesmos itens e rotas
  de hoje).
- Cadastro (registry) de modelos de inferência no produto: nome interno único,
  nome de exibição, endpoint OpenAI-compatible (`base_url`), chave de API
  opcional e flag de padrão (default).
- Página de gestão de modelos (`/models`) na seção "Sistema", com criação,
  listagem, edição, exclusão e marcação de padrão.
- Presets de provedores com adaptadores de protocolo para cadastro "apenas
  configurando": ChatGPT (OpenAI), Claude (Anthropic), GitHub Copilot e Qwen
  (nuvem via DashScope e local via llama-server), incluindo conexão do
  Copilot por login com GitHub (device flow).
- Seletores de **agente** e **modelo** no cabeçalho da conversa ativa do chat,
  com seleção persistida por conversa.
- Turnos do assistente passando a usar o modelo selecionado na conversa
  (endpoint + chave + nome) e a persona do agente selecionado.
- Comportamento de fallback: conversa sem seleção usa o modelo padrão;
  remoção de modelo em uso devolve as conversas afetadas ao modelo padrão.

### 3.2 Não incluído

- Alterações no cadastro de agentes existente (continua como está; o chat
  apenas passa a consumi-lo).
- Parâmetros de modelo além de nome/exibição/endpoint/chave/padrão (ex.:
  temperatura, tokens máximos por modelo).
- Seleção de agente/modelo por mensagem individual (a seleção é por conversa).
- Alterações nas regras de inferência local (RN-009) — o desvio de
  endpoints não-loopback já registrado em `integracoes-mcp` permanece como
  está e vale para o registry.
- Alterações em memória/embeddings (permanecem locais, fora do registry).
- Provedores fora dos presets iniciais (ex.: Google Gemini, Azure OpenAI);
  o cadastro genérico OpenAI-compatible permanece como caminho de extensão.

## 4. Atores

| Ator | Descrição |
|------|-----------|
| Dono (single-user) | Único usuário do produto (RN-006 do MVP); gerencia modelos, navega e escolhe agente/modelo por conversa. |

## 5. Pré-condições

- Dono autenticado (fluxo vigente de sessão do MVP).
- Para seleção de modelo não-loopback: opt-in explícito de inferência
  não-loopback ativo (desvio de RN-009 registrado no run
  `integracoes-mcp`).
- Para o preset do GitHub Copilot: conta GitHub com Copilot habilitado
  (para o login por device flow).

## 6. Requisitos Funcionais

- **REQ-071** — O menu da área autenticada deve ser organizado em seções
  lógicas com títulos, mantendo todos os itens e rotas existentes:
  **Principal** (Dashboard, Chat), **Operação** (Tarefas, Agendamentos,
  Aprovações, Atividades), **Dados & Agentes** (Memória, Agentes),
  **Integrações** (MCP, Sites permitidos) e **Sistema** (Backup, Modelos).
- **REQ-072** — O dono deve poder cadastrar um modelo de inferência informando
  nome interno único, nome de exibição, endpoint OpenAI-compatible
  (`base_url`), chave de API opcional e a opção de marcá-lo como padrão.
- **REQ-073** — O dono deve poder listar, editar e remover modelos cadastrados
  na página `/models`, incluindo marcar um modelo como padrão (um por vez) e
  ver quantas conversas usam cada modelo.
- **REQ-074** — O cabeçalho da conversa ativa no chat deve oferecer um seletor
  de modelos; a seleção deve persistir na conversa e aplicar-se aos turnos
  seguintes.
- **REQ-075** — Conversas sem modelo selecionado devem usar o modelo padrão do
  registry; conversas criadas antes desta funcionalidade devem continuar
  funcionando (sem seleção = modelo padrão).
- **REQ-076** — O cabeçalho da conversa ativa no chat deve oferecer um seletor
  de agentes cadastrados; a seleção deve persistir na conversa.
- **REQ-077** — Com um agente selecionado, o assistente deve moldar as
  respostas daquela conversa conforme o agente (nome, especialidade e
  instruções do cadastro); sem agente selecionado, o comportamento deve
  permanecer o atual.
- **REQ-078** — Ao remover um modelo em uso por conversas, o sistema deve
  avisar quantas/quaies conversas serão afetadas e, após confirmação, as
  conversas afetadas devem passar a usar o modelo padrão.
- **REQ-079** — O registry deve suportar presets de provedores com
  adaptadores de protocolo, permitindo cadastrar modelos "apenas
  configurando": o preset escolhe o provedor/protocolo e pré-preenche o
  endpoint; o dono informa credenciais e o nome do modelo. Presets iniciais:
  ChatGPT (OpenAI), Claude (API Anthropic), GitHub Copilot, Qwen nuvem
  (DashScope, OpenAI-compatible) e Qwen local (llama-server, sem chave).
- **REQ-080** — O GitHub Copilot deve oferecer conexão por login com GitHub
  (device flow) iniciada na página `/models` ("Conectar com GitHub"); os
  tokens obtidos devem ser gerenciados pelo produto com armazenamento
  criptografado.

## 7. Requisitos Não Funcionais

- **RNF-017** — A chave de API de modelos nunca deve ser exposta em texto
  claro: não em logs, não em registros de auditoria e não em respostas de
  API/UI após a criação (exibição única ou mascarada), no mesmo padrão dos
  segredos de conectores MCP.
- **RNF-018** — Criação, edição e remoção de modelos devem ser registradas em
  auditoria sem incluir a chave de API.
- **RNF-019** — Tokens de acesso do GitHub Copilot obtidos via device flow
  devem ser armazenados criptografados e nunca aparecer em texto claro em
  logs, auditoria ou respostas de API/UI (mesmo padrão de RNF-017).

## 8. Regras de Negócio

- **RN-030** — Deve existir no máximo um modelo padrão; marcar um novo padrão
  remove a marcação do anterior.
- **RN-031** — O registry deve sempre ter ao menos um modelo padrão: a
  remoção do modelo padrão deve ser bloqueada enquanto existirem outros
  modelos, com orientação para marcar outro como padrão primeiro.
- **RN-032** — Remoção de modelo em uso: as conversas afetadas retornam ao
  modelo padrão (decisão confirmada pelo PO em 2026-12-12).
- **RN-033** — A seleção de modelo aplica-se à geração do assistente e às
  inferências auxiliares da conversa (detecção de propostas), mantendo o
  comportamento consistente (DERIVED da intenção "o modelo da conversa").
- **RN-034** — O endpoint de um modelo cadastrado deve respeitar a restrição
  de inferência não-loopback vigente (RN-009 e o desvio registrado): sem o
  opt-in explícito ativo, apenas endpoints loopback podem ser cadastrados ou
  selecionados; com o opt-in ativo, endpoints de rede são aceitos.
- **RN-035** — A persona de um agente selecionado não altera permissões,
  aprovações ou o acesso a ferramentas: as regras vigentes de permissões e
  propostas do chat continuam valendo integralmente.
- **RN-036** — Cada adaptador de protocolo mapeia autenticação, endpoints e
  serialização do contrato do seu provedor; provedores com camada
  OpenAI-compatible devem reutilizar o adaptador genérico.
- **RN-037** — Token do Copilot tem expiração controlada pelo GitHub: turnos
  com token expirado/inválido devem falhar com erro claro orientando
  reconectar, sem reautenticação automática silenciosa nem fallback não
  pedido.

## 9. Fluxos

### 9.1 Fluxo principal — cadastro e seleção

1. Dono acessa **Sistema → Modelos** e cadastra um modelo — via preset de
   provedor ("apenas configurando": informa credenciais e nome do modelo) ou
   cadastro genérico OpenAI-compatible — e marca como padrão (REQ-072,
   REQ-079).
2. Dono abre uma conversa no chat e, no cabeçalho, escolhe o agente e o
   modelo (REQ-074, REQ-076).
3. Ao enviar mensagens, o assistente responde com o modelo e a persona
   selecionados (REQ-075, REQ-077).

### 9.2 Fluxos alternativos

- Conversa sem seleção: usa o modelo padrão e o comportamento atual de
  persona (REQ-075, REQ-077).
- Remoção de modelo em uso: aviso de conversas afetadas → confirmação →
  fallback para o padrão (REQ-078, RN-032).
- Tentativa de remoção do modelo padrão com outros existentes: bloqueio com
  orientação (RN-031).
- Cadastro do GitHub Copilot: dono clica em "Conectar com GitHub" em
  `/models` → abre o fluxo device flow do GitHub (código + confirmação no
  site) → produto recebe e armazena o token criptografado (REQ-080, RNF-019).

### 9.3 Fluxos de erro

- Endpoint de modelo inacessível ou com chave inválida: o turno falha e o
  erro é exibido como nas falhas de inferência atuais (sem recusa silenciosa
  nem fallback não pedido).
- Cadastro/seleção de endpoint não-loopback sem opt-in: recusa com mensagem
  clara apontando a configuração exigida (RN-034).
- Token do Copilot expirado/revogado: turno falha com erro claro orientando
  reconectar em `/models` (RN-037).

## 10. Dados

- **Modelo**: nome interno único, nome de exibição, protocolo/provedor
  (genérico OpenAI-compatible ou preset: ChatGPT, Claude, Copilot, Qwen),
  endpoint (`base_url`), chave de API opcional (armazenada criptografada,
  fora de logs/auditoria), token OAuth do Copilot quando aplicável
  (criptografado, com expiração — RNF-019), marcação de padrão, datas de
  criação/atualização.
- **Conversa**: referência opcional ao modelo selecionado e ao agente
  selecionado.
- Invariantes: no máximo um modelo padrão (RN-030); sempre existe um modelo
  padrão (RN-031); referências de conversa permanecem válidas ou caem no
  padrão conforme RN-032.

## 11. Estados

Não se aplica além dos estados vigentes de conversa/mensagem; a seleção de
modelo/agente não cria novos estados de conversa.

## 12. Permissões

Acesso exclusivo do dono (single-user, RN-006 do MVP): gestão de modelos e
seleção por conversa seguem o controle de sessão vigente. RN-035: persona de
agente não amplia permissões.

## 13. Integrações

- Endpoints **OpenAI-compatible** (contrato `chat/completions` já suportado
  pela inferência vigente): base do adaptador genérico e dos presets de
  ChatGPT, Qwen nuvem (DashScope) e Qwen local (llama-server).
- **API Anthropic** (Claude): adaptador próprio de protocolo (REQ-079,
  RN-036).
- **GitHub Copilot**: API compatível com OpenAI autenticada por token do
  GitHub obtido via **device flow OAuth** (REQ-080).
- Sem outros sistemas externos além dos provedores cadastrados pelo dono.

## 14. Critérios de Aceite

- **AC-085** — O menu autenticado exibe as seções Principal, Operação, Dados & Agentes, Integrações e Sistema com exatamente os itens definidos em REQ-071, e todas as rotas existentes continuam acessíveis.
- **AC-086** — É possível cadastrar um modelo com nome interno único, nome de exibição e endpoint; a chave é opcional; o modelo aparece na listagem de `/models` (REQ-072, REQ-073).
- **AC-087** — Após criar um modelo com chave, a chave não aparece em texto claro na listagem/detalhe da UI, nem em logs, nem em registros de auditoria (RNF-017, RNF-018).
- **AC-088** — Sem o opt-in não-loopback ativo, cadastrar/selecionar endpoint de rede é recusado com mensagem clara; com o opt-in ativo, é aceito (REQ-073, RN-034).
- **AC-089** — A seleção de modelo no cabeçalho da conversa persiste após recarregar a página e os turnos seguintes usam o modelo selecionado (REQ-074).
- **AC-090** — Conversa sem seleção usa o modelo padrão; marcação de um novo padrão remove o anterior e não afeta conversas com seleção própria (REQ-075, RN-030).
- **AC-091** — A seleção de agente no cabeçalho persiste e o assistente passa a responder conforme a persona do agente; sem agente selecionado, o comportamento é idêntico ao atual (REQ-076, REQ-077).
- **AC-092** — Com agente selecionado, ferramentas/permissões do chat seguem as regras vigentes (nada é liberado ou bloqueado pela persona) (REQ-077, RN-035).
- **AC-093** — Ao remover modelo em uso, o sistema informa as conversas afetadas e, após confirmação, essas conversas passam a usar o modelo padrão; nenhuma mensagem é perdida (REQ-078, RN-032).
- **AC-094** — A remoção do modelo padrão é bloqueada enquanto houver outros modelos, com orientação para marcar outro como padrão (REQ-078, RN-031).
- **AC-095** — Criação, edição e remoção de modelos aparecem na auditoria sem a chave de API (RNF-018).
- **AC-096** — É possível cadastrar modelos a partir dos presets (ChatGPT, Claude, Copilot, Qwen) informando apenas credenciais e nome do modelo; os modelos cadastrados aparecem na seleção do chat (REQ-079).
- **AC-097** — A conexão do GitHub Copilot via device flow completa em `/models` e o token é armazenado criptografado, sem aparecer em texto claro em logs, auditoria ou UI (REQ-080, RNF-019).
- **AC-098** — Um turno com modelo Claude usa o adaptador Anthropic; um turno com Qwen local usa o llama-server; ChatGPT e Qwen nuvem usam o adaptador OpenAI-compatible (REQ-079, RN-036).

## 15. Impactos

- **UX**: menu reorganizado em 5 seções; cabeçalho do chat ganha dois
  seletores; nova página `/models`.
- **Operação**: modelos deixam de depender apenas de variável de ambiente —
  passam a ser administrados pela UI; o modelo configurado por ambiente
  permanece como bootstrap/compatibilidade (ver QO-001).
- **Segurança**: chaves de API de modelos e tokens OAuth do Copilot passam a
  viver no banco (criptografados, RNF-017/RNF-019); endpoints de rede exigem
  o opt-in já registrado (RN-034); o device flow do Copilot adiciona a conta
  GitHub do dono como dependência externa de autenticação.
- **Compatibilidade**: conversas existentes não têm seleção própria e passam
  a usar o modelo padrão — comportamento equivalente ao atual desde que o
  modelo padrão corresponda ao configurado hoje (QO-001).

## 16. Alternativas de Produto e Decisões

Decisões confirmadas pelo PO em conversa (2026-12-12):

1. **Menu**: proposta base de 5 seções com os itens existentes (escolhida;
   alternativas: agrupamento diferente ou itens recolhidos em "Mais").
2. **Modelos**: registry completo no banco com endpoint/chave/default
   (escolhida; alternativas: só nomes no endpoint atual, ou lista dinâmica
   do endpoint sem persistência).
3. **Agente no chat**: persona da conversa (escolhida; alternativas: somente
   exibição, ou disparo de runs de agente a partir do chat).
4. **Onde ficam os seletores**: cabeçalho da conversa ativa (escolhida;
   alternativas: ao criar conversa, ou configurações globais).
5. **Gestão de modelos**: página `/models` na seção Sistema (escolhida;
   alternativas: dentro da página de Agentes, ou inline no chat).
6. **Remoção de modelo em uso**: fallback automático para o padrão com aviso
   (escolhida; alternativa: bloquear remoção até realocar).
7. **Provedores** (demanda complementar de 2026-12-12): presets + adaptadores
   de protocolo (escolhida; alternativas: só presets OpenAI-compatible, ou
   cadastro genérico sem presets).
8. **Autenticação do Copilot**: login por device flow no produto (escolhida;
   alternativas: colar token manualmente, ou deixar Copilot fora do escopo).
9. **Qwen**: local (llama-server) + nuvem (DashScope) (escolhida;
   alternativas: só local ou só nuvem).

## 17. Riscos, Limites e Mitigações Funcionais

- **Endpoints externos**: a qualidade/disponibilidade depende do endpoint
  cadastrado; falhas de turno seguem o fluxo de erro vigente (seção 9.3).
  Responsável: dono (ao cadastrar).
- **Chaves de API no banco**: mesmo padrão de segredos dos conectores MCP
  (criptografia + exibição única/mascarada + auditoria sem segredo —
  RNF-017/RNF-018); mitigação herdada do padrão vigente.
- **Dados saindo da máquina**: endpoints não-loopback só com o opt-in
  explícito já registrado (RN-034); o dono é responsável pelos endpoints
  escolhidos.
- **Limite de escopo**: parâmetros finos de modelo (temperatura etc.) e
  seleção por mensagem ficam fora (seção 3.2).
- **Tokens do Copilot**: expiração controlada pelo GitHub; turnos com token
  expirado falham com erro claro orientando reconectar (RN-037); o dono é
  responsável por reconectar quando necessário.

## 18. Questões em Aberto

| Questão | Responsável | Status |
|---------|-------------|--------|
| QO-001 — O modelo configurado por ambiente (`HANNA_INFERENCE_MODEL`) deve semear o registry na primeira execução ou o registry substitui totalmente o ambiente? | Tiago Ventura (PO) | `resolvida` — **sim**, o modelo de ambiente semear o registry como padrão inicial na primeira execução (preserva compatibilidade) |
| QO-002 — A página `/models` deve oferecer um teste de conexão com o endpoint? | Tiago Ventura (PO) | `resolvida` — **sim**, no padrão do "testar conexão" dos conectores MCP |

## 19. Rastreabilidade

> Preenchida pela etapa de Traceability do SDD.

| Critério | Requisito | Teste | Status |
|----------|-----------|-------|--------|
| AC-085 | REQ-071 | `app/front/tests/e2e/models/models-manage.spec.ts` | `concluido` |
| AC-086 | REQ-072, REQ-073 | `app/back/tests/integration/test_models_api.py` | `concluido` |
| AC-087 | RNF-017, RNF-018, REQ-072 | `app/back/tests/unit/test_models_vault.py`; `test_models_api.py` | `concluido` |
| AC-088 | RN-034 | `app/back/tests/integration/test_models_api.py`; `tests/unit/test_models_service.py` | `concluido` |
| AC-089 | REQ-074 | `app/back/tests/integration/test_chat_model_selection_flow.py`; `tests/unit/test_inference_factory.py` | `concluido` |
| AC-090 | REQ-075, RN-030 | `tests/integration/test_models_api.py`; `test_models_seed.py`; `test_chat_model_selection_flow.py` | `concluido` |
| AC-091 | REQ-076, REQ-077 | `app/back/tests/integration/test_chat_model_selection_flow.py` | `concluido` |
| AC-092 | RN-035 | `app/back/tests/integration/test_chat_model_selection_flow.py` | `concluido` |
| AC-093 | REQ-078, RN-032 | `tests/integration/test_models_api.py`; e2e `models-manage.spec.ts` | `concluido` |
| AC-094 | RN-031 | `tests/integration/test_models_api.py`; e2e `models-manage.spec.ts` | `concluido` |
| AC-095 | RNF-018 | `app/back/tests/integration/test_models_api.py` | `concluido` |
| AC-096 | REQ-079 | `app/back/tests/unit/test_models_presets.py`; `test_models_api.py` | `concluido` |
| AC-097 | REQ-080, RNF-019 | `tests/unit/test_models_device_flow.py`; `tests/integration/test_models_device_flow_api.py`; e2e `models-manage.spec.ts` | `concluido` |
| AC-098 | REQ-079, RN-036 | `app/back/tests/unit/test_inference_adapter_anthropic.py`; `test_inference_factory.py` | `concluido` |

## 20. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-12 | Criação do rascunho a partir da demanda do PO em conversa + decisões de clarificação (`sources/demanda-po-2026-12-12.md`) | Agente SDD (PRD Writer) |
| 2026-12-12 | QO-001 e QO-002 resolvidas conforme o sugerido no documento; aprovação funcional da specification confirmada pelo PO em conversa com o agente | Tiago Ventura (PO) |
| 2026-12-12 | Revisão por expansão de escopo (demanda complementar do PO): presets+adaptadores de provedores, Copilot via device flow, Qwen local+nuvem — REQ-079/080, RNF-019, RN-036/037, AC-096..098 | Agente SDD (PRD Writer) |
| 2026-12-12 | Matriz de rastreabilidade preenchida (AC-085..098 mapeados a testes; detalhe em `traceability.md`) | Agente SDD (Traceability) |
