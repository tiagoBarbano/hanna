# Specification — HANNA Sites Permitidos para Acesso Externo

> **Domínio:** `hanna` • **Feature:** `sites-permitidos`
> **Run SDD:** `docs/plan/sdd-runs/sites-permitidos.json`
> **Fonte:** `docs/domains/hanna/sites-permitidos/sources/requisito-bruto.md`
> **Status:** aprovada (gate `specification` do run, aprovador Tiago Ventura, 2026-12-07)

---

## 1. Objetivo

Permitir que o Product Owner cadastre, gerencie e revogue os sites que a
HANNA pode consultar externamente, e que agendamentos (e demais fluxos de
acesso externo futuros) consumam **somente** sites dessa allowlist —
substituindo a dependência de registro fechado no código (hoje apenas
CoinGecko) como caminho de acesso a sites arbitrários.

## 2. Contexto

- A feature `hanna-agendamentos-tarefas` (entregue, gates aprovados) define
  acesso externo por **registro fechado de provedores** no código
  (hoje: CoinGecko) + opt-in duplo (`HANNA_EXTERNAL_ENABLED` +
  `external_provider` por agendamento), com divulgação auditada, rate
  limit, teto de bytes e exigência de `https://` (V-03).
- O Product Owner solicitou (citações em `sources/requisito-bruto.md`):
  acesso à internet nos agendamentos e "um lugar para cadastrar os sites
  permitidos".
- A solicitação amplia o modelo atual: a allowlist passa a ser **gerenciada
  pelo usuário** (cadastro via UI/API), mantendo os controles de segurança
  já aprovados.

## 3. Escopo

### 3.1 Incluído

- Cadastro, listagem, edição (quando aplicável) e remoção/desativação de
  **sites permitidos** pelo usuário autenticado (UI + API).
- Agendamento com acesso externo passando a poder apontar para um site
  permitido cadastrado (em adição ao provedor registrado CoinGecko, que
  permanece).
- Reuso integral dos controles existentes do gateway: opt-in duplo
  (`HANNA_EXTERNAL_ENABLED`), divulgação auditada antes/depois, rate
  limit por host, teto de bytes, timeout, retry restrito a 429/5xx,
  somente GET.
- Proteções novas mínimas para allowlist administrada pelo usuário:
  somente `https://`, bloqueio de alvos que resolvam para redes privadas/
  loopback/link-local (SSRF), normalização de host.

### 3.2 Não incluído

- Navegação autônoma (a Hanna escolher sites sozinha durante a execução).
- Busca na web (motor de busca) ou scraping estruturado.
- Autenticação em sites (cookies/tokens por site).
- Múltiplos usuários/allowlist por usuário (mantém postura single-user,
  RN-014: entidades com `user_id`).
- Alteração dos gates existentes (`HANNA_SCHEDULES_COMMANDS_ENABLED`,
  F-01/F-02) nem das QO-002/003/005/006/007.

## 4. Atores

- **Product Owner/usuário único** (`owner`): cadastra e gerencia sites
  permitidos; configura agendamentos com acesso externo.
- **HANNA (worker)**: consome sites permitidos em execuções agendadas,
  respeitando opt-in e auditoria.

## 5. Pré-condições

- Stack local vigente (api/worker/front/postgres), autenticada (RN-006).
- Feature `agendamentos-tarefas` entregue (gateway `ExternalDataGateway`,
  opt-in duplo, auditoria).
- `HANNA_EXTERNAL_ENABLED=False` por padrão (continua exigido para qualquer
  egress).

## 6. Requisitos Funcionais

| ID | Requisito |
|----|-----------|
| REQ-022 | O sistema deve permitir que o usuário autenticado cadastre um site permitido com nome de exibição e URL (`https://` obrigatório). |
| REQ-023 | O sistema deve permitir listar, desativar/reativar e remover sites permitidos. |
| REQ-024 | O sistema deve recusar (422) cadastro/edição cujo host resolva para rede privada, loopback, link-local ou metadado de nuvem, e URLs não-`https`. |
| REQ-025 | O sistema deve permitir que um agendamento configure acesso externo a um site permitido (referência ao cadastro), mantendo o opt-in duplo e a divulgação auditada antes/depois do acesso. |
| REQ-026 | O sistema deve bloquear (auditado, sem rede) qualquer acesso externo a site não permitido, desativado ou removido entre o cadastro e a execução. |
| REQ-027 | O sistema deve expor o gerenciamento de sites permitidos na interface web (seção própria), com feedback dos erros de validação. |

## 7. Requisitos Não Funcionais

- Herdam-se integralmente os RNFs do MVP e da feature `agendamentos-tarefas`
  (RNF-003 TLS, RNF-004 sandbox/limites, tempo de resposta, auditabilidade).
- RNF-005 (novo): o bloqueio SSRF deve considerar o IP **resolvido no
  momento da requisição** (não apenas o hostname cadastrado), com revalidação
  no connect quando viável no cliente HTTP adotado.

## 8. Regras de Negócio

| ID | Regra |
|----|-------|
| RN-015 | Somente o usuário autenticado pode gerenciar a allowlist (RN-006/RN-012 aplicáveis). |
| RN-016 | Acesso externo só ocorre com `HANNA_EXTERNAL_ENABLED=true` **e** site permitido ativo no momento da execução (opt-in duplo estendido). |
| RN-017 | Todo acesso é registrado em `audit_logs` (disclosure antes/depois), com host, resultado e bytes — sem corpo de resposta em log. |
| RN-018 | A allowlist é single-user: entidades com `user_id` (RN-014); sem compartilhamento entre usuários. |
| RN-019 | Remoção/desativação de site não apaga o histórico de execuções; execuções futuras deixam de usá-lo (REQ-026). |

## 9. Fluxos

### 9.1 Fluxo principal

1. Usuário acessa a seção "Sites permitidos" e cadastra `Nome + URL`.
2. Sistema valida `https://`, normaliza host e resolve DNS; recusando
   alvos proibidos (REQ-024) com mensagem clara.
3. Usuário cria/edita agendamento e habilita acesso externo apontando para
   um site permitido.
4. Na execução (com `HANNA_EXTERNAL_ENABLED=true`), o gateway verifica o
   site ativo, divulga o acesso em auditoria, executa GET com os limites
   vigentes e registra o resultado.

### 9.2 Fluxos alternativos

- Site desativado/removido antes da execução → acesso bloqueado auditado,
  execução segue a premissa P6 (falha sem desativar o agendamento).
- `HANNA_EXTERNAL_ENABLED=false` → bloqueio auditado sem rede (comportamento
  vigente mantido).

### 9.3 Fluxos de erro

- URL não-`https` ou host proibido → 422 no cadastro/edição.
- Falha de rede/DNS/timeout na execução → `FALHOU` com erro auditável (P3/P6
  vigentes).

## 10. Dados

### Site permitido

| Campo | Tipo | Observações |
|-------|------|-------------|
| `id` | UUID | PK |
| `user_id` | UUID FK | RN-014/RN-018 |
| `name` | text | exibição (1–100) |
| `url` | text | `https://` obrigatório; normalizada |
| `enabled` | bool | default `true` |
| `created_at` / `updated_at` | timestamptz | |

### Vínculo com agendamento

- Extensão do `external_provider`/`external_config` do agendamento
  (detalhe na análise/plano): referência ao site permitido (id) ou tipo
  `site` com config `site_id`; o registro fechado de provedores (CoinGecko)
  permanece como opção.

## 11. Estados

- Site permitido: `ativo` / `inativo` (remoção física ou soft — decisão na
  análise; a spec exige apenas que removido/desativado não seja usado —
  REQ-026/RN-019).

## 12. Permissões

- Gerenciamento da allowlist: usuário autenticado (single-user `owner`).
- Execução do acesso: worker (mesma postura do gateway atual).

## 13. Integrações

- `ExternalDataGateway.fetch_json` (existente): estendido para resolver o
  site permitido e aplicar as proteções SSRF; provedores registrados
  (CoinGecko) mantêm o caminho atual.
- Nenhuma integração nova externa além dos sites cadastrados pelo usuário.

## 14. Critérios de Aceite

| ID | Critério |
|----|----------|
| AC-035 | Cadastro de site permitido `https://` válido persiste e aparece na listagem (UI e API); REQ-022/REQ-027. |
| AC-036 | Cadastro com URL `http://` ou host que resolva para IP privado/loopback é recusado com 422 e mensagem clara; REQ-024. |
| AC-037 | Agendamento configurado com site permitido executa com egress apenas quando `HANNA_EXTERNAL_ENABLED=true`; com opt-in desligado, bloqueio auditado sem rede; REQ-025/RN-016. |
| AC-038 | Acesso gera divulgação auditada antes/depois e histórico de execução reflete o resultado; RN-017. |
| AC-039 | Site desativado/removido impede acesso futuro (bloqueio auditado) sem afetar o histórico; REQ-026/RN-019. |
| AC-040 | Sem autenticação (401) o gerenciamento não é acessível; RN-015. |

## 15. Impactos

### Funcionalidades

- Feature `agendamentos-tarefas`: novo caminho de acesso externo em
  agendamentos (site permitido); painel `/schedules` ganha opção de site.
- Nova seção de UI para gerenciar a allowlist.

### Dados e privacidade

- Nova tabela `external_sites` (com `user_id`); disclosures em `audit_logs`
  (host/resultado, sem corpo).

### Segurança e operação

- Superfície de egress ampliada **dentro** dos controles (allowlist do
  usuário + SSRF guard + limites vigentes); opt-in duplo permanece.

## 16. Alternativas de Produto e Decisões

| Tema | Alternativas | Decisão | Fonte |
|------|--------------|---------|-------|
| Gerenciamento da allowlist | (a) registro fixo no código; (b) allowlist gerenciada pelo usuário (escolha do PO); (c) livre sem allowlist | **(b)** escolhida pelo Product Owner | `sources/requisito-bruto.md`, 2026-12-07 |
| Provedores existentes | Manter CoinGecko vs. migrar tudo para allowlist | Manter CoinGecko (caminho vigente); allowlist cobre sites arbitrários | a confirmar no gate (QO-009) |
| Remoção (soft vs. física) | — | Decisão técnica na análise/plano | — |

## 17. Riscos, Limites e Mitigações Funcionais

| Risco | Mitigação |
|-------|-----------|
| SSRF via DNS rebinding/resolução tardia | RNF-005: validar IP resolvido no momento do connect; bloqueio de ranges privados. |
| Allowlist como vetor de exfiltração (dados do prompt em URLs) | Divulgação auditada (RN-017); dados externos nunca entram em URLs de busca sem decisão específica (fora de escopo). |
| Sites com autenticação/robots | Fora de escopo; limites vigentes (GET, 1 MiB, rate limit). |

## 18. Questões em Aberto

| Questão | Responsável | Status |
|---------|-------------|--------|
| QO-008 — O cadastro é por URL completa ou por host (subdomínios inclusos)? | Product Owner | **respondida** — URL completa (decisão do Product Owner em 2026-12-07). |
| QO-009 — CoinGecko continua como provedor separado ou vira uma entrada da allowlist? | Product Owner | **respondida** — permanece como provedor separado no código; a allowlist cobre sites adicionais do usuário (decisão do Product Owner em 2026-12-07). |
| QO-010 — O formato esperado do acesso é página HTML (texto extraído) ou JSON? Hoje o gateway retorna JSON. | Product Owner | **respondida** — JSON, reutilizando o gateway atual (decisão do Product Owner em 2026-12-07). |

---

## Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-07 | Criação da specification a partir da conversa com o Product Owner (requisito bruto preservado em `sources/requisito-bruto.md`). | SDD Specification Agent |
| 2026-12-07 | Gate `specification` aprovado pelo Product Owner (Tiago Ventura) com aprovação explícita na conversa ("Aprovo a specification"). QO-008 (URL completa), QO-009 (CoinGecko separado) e QO-010 (JSON) respondidas pelo Product Owner na mesma conversa e registradas na seção 18. | Tiago Ventura |
| 2026-12-07 | Correção mecânica do cabeçalho ("em elaboração" → "aprovada"), sincronizado com a aprovação já registrada no run (decisão Q-T08 do Implementation Plan; nenhum requisito alterado). | SDD Implementation Agent |
