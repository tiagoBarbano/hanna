# Validação Independente do Plano de Implementação — Colapso de Menu e Conversas

> **Run SDD:** `docs/plan/sdd-runs/colapso-menu-e-conversas.json`
> **Etapa:** `planValidation`
> **Artefato validado:** `docs/domains/hanna/colapso-menu-e-conversas/implementation-plan.md`
> **Fontes:** `specification.md` (REQ-081..083, AC-099..101), `analysis.md`, código atual
> (`app/front/src/components/shell/app-shell.tsx`,
> `app/front/src/components/shell/sidebar-content.tsx`,
> `app/front/src/features/chat/chat-view.tsx`)
> **Data:** 2026-12-13
> **Natureza:** validação independente de qualidade; a aprovação é humana.

## Veredicto

**Aprovado com ressalvas.** O plano é viável, consistente com a spec e com o
código real, cobre todos os ACs e respeita as convenções do repositório
(baselines tsc/eslint/build, Playwright, rollout via `docker compose up -d
--build front`). As ressalvas abaixo são ajustes de precisão/materialização
para a implementação e **não bloqueiam** o início da implementação.

## Achados

### QA-001 — Caminhos de teste incorretos no plano (severidade: baixa)

O plano (§3) referencia `app/front/e2e/` e ajustes em
`navigation.spec.ts`/`chat.spec.ts`. O repositório real usa
`app/front/tests/e2e/` (`testDir` em `app/front/playwright.config.ts`) e
**não existem** os arquivos citados. Os testes de navegação existem
espalhados (ex.: `tests/e2e/models/models-manage.spec.ts` usa
`getByRole("navigation", { name: "Navegação principal" })`) e o chat é
coberto por `tests/e2e/chat/chat-flow.spec.ts` (usa
`"Lista de conversas"` em 4 pontos — sensível à renderização condicional do
`<aside>`).

**Recomendação:** ao implementar, criar os novos testes em
`app/front/tests/e2e/` (ex.: `tests/e2e/shell/` ou `tests/e2e/chat/`) e
ajustar seletores em `chat-flow.spec.ts`/specs que tocam a sidebar, se
necessário. Nenhum impacto no restante do plano.

### QA-002 — Botão "Sair" não coberto no modo só-ícones (severidade: baixa)

O plano (§1.2) cobre rótulos, marca e títulos de seção no modo colapsado,
mas não menciona explicitamente o botão de logout ("Sair", com texto) em
`sidebar-content.tsx`. No modo ícones ele também precisa ficar ícone +
`aria-label` para manter itens identificáveis/navegáveis (AC-099).

**Recomendação:** incluir o estado colapsado do botão Sair no marco 2
(`LogOut` + `aria-label`, oculto o texto).

### QA-003 — Falta de setup de unit no front (severidade: informativa)

Verificado: `app/front/package.json` não possui vitest/jest; o plano
hedgea ("se houver setup de unit no front; senão coberto via e2e"). Não
existindo, a cobertura do hook `usePersistentState` deve ser exclusivamente
via e2e (marco 1 "build limpo" + ACs via Playwright), como o próprio plano
já prevê no fallback.

**Recomendação:** na implementação, tratar a cobertura do hook como e2e
(persistência ponta a ponta do marco 4 já cobre); não criar infra de unit
neste run (fora do escopo da spec).

### QA-004 — Flash de estado antes da restauração (severidade: baixa)

A leitura em `useEffect` pós-montagem (mitigação correta do mismatch de
hidratação, §5 do plano) implica que, com estado persistido "recolhido", o
sidebar pode aparecer expandido por um frame antes de recolher. É
comportamento aceitável e esperado para SSR; a spec não exige o oposto.

**Recomendação:** registrar como comportamento conhecido na implementação
(comentário no código); sem teste específico necessário.

### QA-005 — Consistência verificada sem desvios (severidade: informativa)

Conferências feitas, todas consistentes:

- Larguras reais batem com o plano: aside desktop `w-60`
  (`app-shell.tsx:47`), painel de conversas `md:w-64`
  (`chat-view.tsx:448`); drawer mobile `w-72` fica inalterado (spec §3.2).
- `SidebarContent` é compartilhado entre aside e drawer — a prop
  `collapsed` default `false` preserva o drawer (mitigação do §5 alinhada à
  análise).
- Chaves `localStorage` do plano idênticas às da análise.
- `addInitScript` que lança em `localStorage` é viável em Playwright e
  atende AC-101 (fallback expandido, sem erro visível).
- Convenções atendidas: suíte Playwright com `--workers=1`, baselinas
  tsc/eslint/build, rollout `docker compose up -d --build front`, sem
  migração/feature flag.
- Nenhum risco material não tratado: o único risco pré-existente apontado
  (`memory-control.spec.ts`) é reconhecido no §5.
- Flakiness de localStorage entre testes: `storageState` do Playwright não
  carrega `localStorage`, então cada teste inicia expandido por padrão —
  sem risco de vazamento de estado colapsado entre specs.

## Critérios de Aceite cobertos pelo plano

| AC | Requisito | Cobertura no plano | Status |
|----|-----------|--------------------|--------|
| AC-099 | REQ-081 (sidebar modo só-ícones) | Marco 2 + e2e (§4: toggle, itens navegáveis/rotulados, expansão) | Coberto (com QA-002) |
| AC-100 | REQ-082 (toggle painel conversas) | Marco 3 + e2e (§4: oculta/restaura sem trocar conversa) | Coberto |
| AC-101 | REQ-083 (persistência + fallback) | Marco 4 + e2e (§4: reload preserva; `addInitScript` que lança → expandido sem erro) | Coberto |

## Conclusão

Plano aprovado com ressalvas (QA-001..QA-004, todas de baixa severidade,
nenhuma bloqueante). Sem impedimento para a etapa de implementação; a
aprovação formal do gate `planValidation` é decisão humana.
