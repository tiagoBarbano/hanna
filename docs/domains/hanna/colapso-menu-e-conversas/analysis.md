# Análise de Impacto — Recolhimento (collapse) do menu e das conversas

> **Run SDD:** `docs/plan/sdd-runs/colapso-menu-e-conversas.json`
> **Specification:** `docs/domains/hanna/colapso-menu-e-conversas/specification.md`
> **Data:** 2026-12-12

## 1. Escopo analisado

Funcionalidade puramente de frontend (Next.js/React) na área autenticada.
Nenhum efeito em backend, banco, inferência ou integrações.

## 2. Estado atual (código)

| Componente | Arquivo | Situação |
|------------|---------|----------|
| Sidebar desktop | `app/front/src/components/shell/app-shell.tsx` | `<aside>` fixo `w-60` renderizando `SidebarContent`; sem controle de recolher. |
| Drawer mobile | `app/front/src/components/shell/app-shell.tsx` | Drawer `w-72` via estado `menuOpen`; fora do escopo (spec §3.2). |
| Conteúdo da sidebar | `app/front/src/components/shell/sidebar-content.tsx` | Marca + `SHELL_NAV_SECTIONS` + botão Sair; rótulos sempre visíveis. |
| Painel de conversas | `app/front/src/features/chat/chat-view.tsx` | `<aside>` `md:w-64` (topbar no mobile) ao lado da conversa; sem toggle. |

## 3. Impactos técnicos

- **Sidebar (REQ-081):** o aside desktop passa a ter dois modos de largura
  (`w-60` ↔ `w-14` ou similar). `SidebarContent` precisa de um modo
  "ícones": ocultar rótulos/seções mantendo ícones + `title`/`aria-label`
  para identificação e tooltips. O drawer mobile continua com o conteúdo
  expandido (compartilha `SidebarContent`; o modo ícones só se aplica ao
  aside desktop).
- **Painel de conversas (REQ-082):** o `<aside>` da página de chat ganha
  renderização condicional por estado local + toggle; a conversa selecionada
  (`selectedId`) não muda. Layout atual é flex; ocultar o painel dá o espaço
  restante à conversa automaticamente.
- **Persistência (REQ-083):** duas chaves em `localStorage` (ex.:
  `hanna.sidebar.collapsed`, `hanna.chat.conversations.hidden`). Leitura
  deve tolerar SSR/`localStorage` indisponível (hidratação somente no
  cliente, `useEffect` + fallback expandido).
- **Acessibilidade:** botões nomeados (`aria-label`/`aria-expanded`), itens
  identificáveis no modo ícones (AC-099).

## 4. Riscos

| Risco | Mitigação |
|-------|-----------|
| Divergência entre `SidebarContent` em dois usos (drawer vs aside) | Parâmetro `collapsed` opcional só afetando o aside; drawer passa `false`. |
| Flash de estado errado na hidratação (SSR) | Estado inicial = expandido; leitura de `localStorage` em `useEffect` pós-montagem. |
| Regressões em e2e existentes (navegação/chat) | Suíte Playwright existente cobre navegação; adicionar testes para os novos controles (AC-099..101). |

## 5. Alternativas consideradas

1. **Context/global state (Zustand/Context)** para o estado de layout —
   descartado: estado local + hook de persistência é suficiente e mais simples.
2. **Colapsar por seção (acordeão)** e **esconder sidebar totalmente** —
   descartados pelo PO na clarificação (spec §16).

## 6. Estratégia de testes

- Unit/Playwright (e2e, `--workers=1`): toggle da sidebar alterna classes
  e mantém itens navegáveis; toggle do painel de conversas oculta/restaura
  sem alterar conversa selecionada; recarregar preserva estado; `localStorage`
  indisponível → expandido sem erro (mock de `localStorage` que lança).
- Baselines obrigatórias: suíte backend intacta (nenhuma mudança), Playwright
  completa verde.

## 7. Conclusão

Impacto baixo e isolado no frontend. Nenhum gate externo, migração ou
configuração nova. Aprovado para seguir ao plano de implementação.
