# Implementation Plan — Card "Últimas execuções" no estilo post-it

- **Run:** `dashboard-execucoes-postits`
- **Decisão:** Alternativa A (análise §2) — classes utilitárias inline
- **Data:** 2026-12-09

## 1. Frontend (`app/front`) — único arquivo alterado

### Passo 1 — `dashboard-view.tsx`

No mapeamento de `data?.recent_schedule_runs`:

- arrays determinísticos `POST_IT_PALETTE` (classes de fundo pastel) e
  `POST_IT_ROTATION` (classes de rotação) no módulo, indexados por
  `i % 4`;
- cada `<li>`/`<button>` ganha: fundo pastel, rotação, `rounded-md`,
  `shadow-sm`, `relative` (para a fita), transição de hover
  (`hover:rotate-0 hover:shadow-md`) e variantes `motion-reduce:*`
  (REQ-032/AC-044);
- `<span>` decorativo da "fita adesiva": absoluto, topo central
  (`left-1/2 -translate-x-1/2 -top-1.5`), `h-3 w-10`, `bg-white/40`,
  `shadow-sm`, rotação própria, `aria-hidden="true"`;
- conteúdo mantido idêntico (título, resumo com tooltip, horário) —
  REQ-031;
- comentário `SDD: REQ-030, REQ-031, REQ-032, AC-044..046` no bloco
  (marcadores de rastreabilidade).

## 2. Validação

- `npm run lint && npx tsc --noEmit && npm run build`;
- verificação manual na stack (cores, rotação, fita, hover, clique →
  `/schedules`, `prefers-reduced-motion`).

## 3. Backend

Nenhuma alteração (RNF-008).

## 4. Fora do escopo

Componente reutilizável (Alternativa B), fonte manuscrita (C), mudança de
contrato/dados.

## 5. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Plano inicial (1 passo de implementação + validação) | Agente SDD |
