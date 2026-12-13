# Specification — Recolhimento (collapse) do menu principal e da lista de conversas

> **Domínio:** `hanna`
>
> **Feature:** `colapso-menu-e-conversas`
>
> **Status:** aguardando_aprovacao
>
> **Perfil de uso:** to-be
>
> **Run SDD:** `docs/plan/sdd-runs/colapso-menu-e-conversas.json`
>
> **Fontes:**
> - Demanda do PO em conversa com o agente (2026-12-12), registrada em
>   `sources/demanda-po-2026-12-12.md`, com decisões de clarificação da
>   mesma data
>
> O status definitivo e a aprovação vivem no run SDD, não neste documento.
> Atualize este cabecalho apenas como espelho legível para humanos.

---

## 1. Objetivo

Dar ao dono da aplicação controle de espaço na interface: recolher o menu
principal (sidebar) para modo só-ícones e recolher o painel de conversas da
página de chat, com estado persistido entre sessões — melhorando a usabilidade
em telas menores e concentrando o foco na conversa.

## 2. Contexto

O menu principal é uma sidebar fixa com 12 itens agrupados em seções
(run `ux-navegacao-selecao-modelo`, REQ-071) e a página de chat exibe um
painel lateral com a lista de conversas ao lado da conversa ativa. Em telas
menores ou quando o usuário quer foco, não há forma de reduzir o espaço
ocupado por esses painéis. O PO pediu (2026-12-12) um recolhimento/collapse
no menu principal e dentro do chat para as conversas.

## 3. Escopo

### 3.1 Incluído

- Botão de recolhimento na sidebar principal: recolhe para modo só-ícones
  (largura reduzida, ícones + tooltips com o rótulo) e expande de volta.
- Botão de toggle no painel de conversas do chat: recolhe o painel, deixando
  a conversa ativa em tela cheia, e expande de volta.
- Persistência do estado de cada painel (recolhido/expandido) em
  `localStorage` do navegador.

### 3.2 Não incluído

- Alterações no comportamento dos itens de navegação, no layout das seções
  do menu ou na página de modelos.
- Alterações no conteúdo ou na organização da lista de conversas.
- Collapse automático por tamanho de tela (responsividade automática) — o
  recolhimento é sempre iniciado pelo usuário.
- Drawer mobile (mantém o comportamento vigente).

## 4. Atores

| Ator | Descrição |
|------|-----------|
| Dono (single-user) | Único usuário do produto (RN-006 do MVP); controla o recolhimento dos painéis. |

## 5. Pré-condições

- Dono autenticado (fluxo vigente de sessão do MVP).

## 6. Requisitos Funcionais

- **REQ-081** — A sidebar principal deve oferecer um controle de recolhimento
  que alterna entre modo expandido (itens com rótulos, como hoje) e modo
  só-ícones (largura reduzida; cada item mantém ícone e rótulo acessível por
  tooltip/atributo acessível); o estado atual do controle deve indicar o
  próximo estado.
- **REQ-082** — A página de chat deve oferecer um controle de toggle no
  painel de conversas que oculta o painel, deixando a conversa ativa ocupando
  o espaço disponível, e restaura o painel ao ser acionado novamente; a
  conversa selecionada não deve ser alterada pelo recolhimento.
- **REQ-083** — O estado de cada painel (menu principal e painel de
  conversas) deve persistir em `localStorage` do navegador e ser restaurado
  ao carregar a aplicação; falha de acesso ao `localStorage` não pode
  quebrar a aplicação (fallback para o estado padrão expandido).

## 7. Requisitos Não Funcionais

Não se aplicam além dos vigentes do MVP (acessibilidade básica de controles:
botões nomeados e operáveis por teclado).

## 8. Regras de Negócio

Não se aplicam (funcionalidade puramente de interface, sem dados de negócio
nem efeitos em permissões, inferência ou integrações).

## 9. Fluxos

### 9.1 Fluxo principal

1. Dono acessa a aplicação; os painéis restauram o estado persistido (ou o
   padrão expandido).
2. Dono clica no controle de recolher da sidebar → sidebar recolhe para
   ícones; itens permanecem navegáveis (tooltip no hover).
3. Dono clica novamente → sidebar expande de volta com rótulos.
4. Dono abre o chat e clica no toggle do painel de conversas → painel oculta,
   conversa em tela cheia; novo clique restaura o painel.

### 9.2 Fluxos alternativos

- `localStorage` indisponível (ex.: modo privado restrito): painéis seguem o
  estado padrão expandido; a aplicação não exibe erro (REQ-083).

### 9.3 Fluxos de erro

Não há fluxos de erro além do fallback da 9.2; nenhum efeito colateral em
serviços.

## 10. Dados

Sem dados de negócio novos. Estado de UI em `localStorage` do navegador
(chaves locais, sem dado pessoal sensível além da preferência de layout).

## 11. Estados

Estados de UI por painel: `expandido` | `recolhido` (independentes entre si).

## 12. Permissões

Acesso exclusivo do dono autenticado (single-user); os controles de
recolhimento ficam na área autenticada, sem novas permissões.

## 13. Integrações

Nenhuma (somente frontend).

## 14. Critérios de Aceite

- **AC-099** — O controle de recolhimento da sidebar alterna entre modo
  expandido e modo só-ícones; no modo só-ícones os itens permanecem
  navegáveis e identificáveis (tooltip/rótulo acessível), e todas as rotas
  continuam acessíveis (REQ-081).
- **AC-100** — No chat, o toggle oculta e restaura o painel de conversas sem
  alterar a conversa selecionada nem o conteúdo da conversa (REQ-082).
- **AC-101** — Após recarregar a aplicação, cada painel reaparece no estado
  persistido; com `localStorage` indisponível, os painéis abrem expandidos e
  a aplicação funciona normalmente (REQ-083).

## 15. Impactos

- **UX**: dois novos controles de UI; nenhum item de menu é removido ou
  renomeado; a lista de conversas mantém o comportamento vigente quando
  expandida.
- **Operação**: nenhum efeito em backend, inferência ou integrações.
- **Compatibilidade**: drawer mobile e navegação existentes inalterados.

## 16. Alternativas de Produto e Decisões

Decisões confirmadas pelo PO em conversa (2026-12-12):

1. **Menu**: sidebar → modo só-ícones com toggle (escolhida; alternativas:
   esconder totalmente ou recolher seções individualmente).
2. **Conversas**: toggle do painel inteiro (escolhida; alternativa:
   acordeão por conversa).
3. **Persistência**: `localStorage` por painel (escolhida; alternativa: sem
   persistência).

## 17. Riscos, Limites e Mitigações Funcionais

- **Acessibilidade no modo só-ícones**: mitigado com tooltip e rótulo
  acessível em cada item (REQ-081/AC-099).
- **Estado corrompido em `localStorage`**: valor inválido tratado como
  padrão expandido (REQ-083).

## 18. Questões em Aberto

| Questão | Responsável | Status |
|---------|-------------|--------|
| — | — | — |

## 19. Rastreabilidade

> Preenchida pela etapa de Traceability do SDD.

| Critério | Requisito | Teste | Status |
|----------|-----------|-------|--------|
| AC-099 | REQ-081 | `tests/e2e/shell/sidebar-collapse.spec.ts` (recolhe para ícones mantendo navegação; expandir restaura rótulos) | `ok` |
| AC-100 | REQ-082 | `tests/e2e/chat/conversation-panel-toggle.spec.ts` (oculta/restaura painel sem alterar conversa selecionada) | `ok` |
| AC-101 | REQ-083 | ambos os specs (persistência após recarga + fallback com `localStorage` indisponível) | `ok` |

## 20. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-12 | Criação do rascunho a partir da demanda do PO em conversa + decisões de clarificação (`sources/demanda-po-2026-12-12.md`) | Agente SDD (PRD Writer) |
| 2026-12-13 | Traceability preenchida na etapa de traceability (AC-099..101 mapeados aos specs e2e) | Agente SDD |
