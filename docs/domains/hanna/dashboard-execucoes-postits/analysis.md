# Analysis — Card "Últimas execuções" no estilo post-it

- **Run:** `dashboard-execucoes-postits`
- **Spec:** `docs/domains/hanna/dashboard-execucoes-postits/specification.md` (aprovada)
- **Data:** 2026-12-09

## 1. Impacto no estado atual

O card atual (`dashboard-view.tsx`, feature `dashboard-ultima-execucao`)
renderiza as execuções como linhas `bg-muted/50` dentro do `DashboardSection`
genérico. A mudança é **apenas de apresentação**: o contrato
(`recent_schedule_runs`), os dados, o clique (→ `/schedules`) e os estados
de carregamento/vazio permanecem (RNF-008).

## 2. Opções avaliadas

### Alternativa A — estilo inline com classes utilitárias (recomendada)

Aplicar os visuais de post-it diretamente no item da lista via classes
Tailwind existentes:

- fundo pastel: `bg-amber-100`, `bg-pink-100`, `bg-sky-100`, `bg-emerald-100`
  (ciclo por índice: `PALETTE[i % 4]` — determinístico, AC-046);
- rotação: `rotate-[-2deg]`, `rotate-[1.5deg]`, `rotate-[-1deg]`,
  `rotate-[2deg]` (ciclo do mesmo array);
- sombra: `shadow-sm`/`shadow` + `rounded-md`;
- fita adesiva: pseudo-elemento/`span` absoluto no topo central com
  `bg-white/40` e leve rotação;
- hover: `hover:rotate-0 hover:shadow-md transition-transform` com
  `motion-reduce:transition-none motion-reduce:hover:rotate-0`
  (AC-042/requisito de movimento reduzido).

- **Prós:** zero dependência nova; consistente com o padrão de utilitários
  já usado no projeto; sem JS extra (rotação determinística por índice).
- **Contras:** pastéis Tailwind podem precisar de ajuste fino de contraste
  (mitigado por texto `text-foreground` escuro — AC-044/RNF-008).

### Alternativa B — componente dedicado `PostIt`

Componente próprio reutilizável. **Rejeitada por ora**: só um uso no
projeto; YAGNI — extração futura se aparecer segundo consumidor.

### Alternativa C — fonte manuscrita

Rejeitada: exigiria dependência nova (fora de escopo, §6 da spec); a
tipografia padrão do projeto é mantida (REQ-030).

## 3. Riscos

| Risco | Mitigação |
|-------|-----------|
| Contraste texto/pastel | Texto escuro padrão (`text-foreground`/`text-muted-foreground`) sobre tons 100; verificação manual + lint/tsc/build |
| Rotação prejudicar leitura/foco | Rotações ≤ 2°; elemento permanece `<button>` focável; `prefers-reduced-motion` neutraliza transições |
| Regressão visual nas demais seções | Mudança isolada no mapeamento de `recent_schedule_runs`; demais cards inalterados |

## 4. Questões em aberto

QO-013 (paleta) — proposta atende conforme gate de specification; ajustes
finais de tom possíveis na verificação manual sem mudança de escopo.

## 5. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Análise inicial; Alternativa A recomendada | Agente SDD |
