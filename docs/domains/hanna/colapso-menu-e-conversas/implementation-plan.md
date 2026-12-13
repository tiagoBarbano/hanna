# Plano de Implementação — Recolhimento (collapse) do menu e das conversas

> **Run SDD:** `docs/plan/sdd-runs/colapso-menu-e-conversas.json`
> **Specification:** REQ-081..083, AC-099..101 (aprovada)
> **Análise:** `analysis.md` (impacto baixo, somente frontend)
> **Data:** 2026-12-13

## 1. Abordagem

Estado de UI local em client components + hook único de persistência em
`localStorage`, sem estado global novo. Nenhuma mudança de backend.

### 1.1 Hook de persistência (`usePersistentState`)

Novo hook `app/front/src/hooks/use-persistent-state.ts` (ou equivalente em
`components/shell/`): wrapper de `useState` que

- inicializa com o valor padrão (expandido) — evita mismatch de hidratação;
- lê a chave do `localStorage` em `useEffect` pós-montagem (tolerando
  `localStorage` indisponível/valor corrompido → mantém padrão);
- grava na alteração;
- expõe `[valor, setValor]`.

Uso: `usePersistentState<boolean>("hanna.sidebar.collapsed", false)` e
`usePersistentState<boolean>("hanna.chat.conversations.hidden", false)`.

### 1.2 Sidebar em modo ícones (REQ-081 / AC-099)

- `app-shell.tsx`: estado `sidebarCollapsed` (persistido); aside desktop
  alterna `w-60` ↔ `w-14` (com `transition-[width]`); botão de recolher
  (ícone `PanelLeftClose`/`PanelLeftOpen`, `aria-label` + `aria-expanded`)
  no topo da sidebar ou da topbar desktop.
- `sidebar-content.tsx`: prop opcional `collapsed?: boolean` (default
  `false`). Com `collapsed`: oculta rótulos/marca textual/títulos de seção,
  centraliza ícones e aplica `title={item.label}` + `aria-label` em cada
  link; marca vira só o ícone. Drawer mobile passa `collapsed={false}`
  (invariante: drawer nunca recolhe).
- Invariante de acessibilidade: todos os itens permanecem navegáveis e
  identificáveis no modo ícones.

### 1.3 Painel de conversas (REQ-082 / AC-100)

- `chat-view.tsx`: estado `conversationsHidden` (persistido); botão de
  toggle no cabeçalho da área da conversa (`aria-label`/`aria-expanded`);
  renderização condicional do `<aside>`; `selectedId` e conteúdo da
  conversa intactos. No layout mobile (lista topo) o toggle oculta a lista
  do mesmo jeito (mesma regra).

### 1.4 Retificações da validação independente (QA-001..004)

- **QA-001**: os testes e2e ficam em `app/front/tests/e2e/` (não
  `app/front/e2e/`); o sensível a este trabalho é `chat-flow.spec.ts`
  (usa "Lista de conversas" em 4 pontos — atenção à renderização
  condicional do aside).
- **QA-002**: no modo só-ícones, o botão **Sair** também precisa de ícone +
  `aria-label` (coberto no marco 2).
- **QA-003** (informativo): não há setup de unit no front; a cobertura do
  hook é via e2e (já previsto como fallback no marco 1).
- **QA-004** (aceito): com leitura em `useEffect` há flash do estado
  expandido antes de restaurar o colapso persistido; comportamento
  aceitável, registrado aqui.

## 2. Marcos

| # | Marco | Conteúdo | Verificação |
|---|-------|----------|-------------|
| 1 | Hook de persistência | `use-persistent-state.ts` + testes unitários (se houver setup de unit no front; senão coberto via e2e) | build limpo |
| 2 | Sidebar collapse | aside + `SidebarContent` com prop `collapsed` (incluindo "Sair" — QA-002) | e2e AC-099 |
| 3 | Painel de conversas toggle | `chat-view.tsx` | e2e AC-100 |
| 4 | Persistência ponta a ponta | restauração + fallback sem `localStorage` | e2e AC-101 |
| 5 | Baselinas | tsc/eslint/build + suíte Playwright completa | verde |

## 3. Arquivos afetados

- `app/front/src/hooks/use-persistent-state.ts` (novo)
- `app/front/src/components/shell/app-shell.tsx`
- `app/front/src/components/shell/sidebar-content.tsx`
- `app/front/src/features/chat/chat-view.tsx`
- `app/front/tests/e2e/` (novos testes; possível ajuste de
  `chat-flow.spec.ts` — QA-001)

## 4. Estratégia de testes

- **E2E (Playwright, `--workers=1`)**:
  - AC-099: recolher sidebar → itens com `title`/aria rotulo, navegação
    funciona, expandir restaura rótulos;
  - AC-100: toggle oculta/restaura painel sem trocar conversa selecionada;
  - AC-101: recarregar preserva estado; `localStorage` bloqueado (stub via
    `addInitScript` que lança) → painéis expandidos, sem erro visível.
- **Baselinas**: `npx tsc --noEmit`, eslint, `next build`, suíte completa.
- Backend: sem mudanças; suíte pytest segue como baseline do repositório.

## 5. Riscos e mitigação

| Risco | Mitigação |
|-------|-----------|
| Mismatch de hidratação (SSR) | Estado inicial fixo; leitura só em `useEffect` (REQ-083/AC-101). |
| `SidebarContent` divergir entre drawer e aside | Prop `collapsed` default `false`; drawer inalterado. |
| Flakiness pré-existente (`memory-control.spec.ts`) | Conhecida; não regredir demais testes. |

## 6. Rollout

Somente frontend: `docker compose up -d --build front`. Sem migração,
feature flag ou configuração. Reversão = reverter o commit.
