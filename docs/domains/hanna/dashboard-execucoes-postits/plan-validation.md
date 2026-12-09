# Plan Validation — Card "Últimas execuções" no estilo post-it

- **Run:** `dashboard-execucoes-postits`
- **Etapa:** planValidation
- **Data:** 2026-12-09
- **Validador:** Agente SDD (sdd-validation)
- **Artefatos validados:**
  - Specification: `docs/domains/hanna/dashboard-execucoes-postits/specification.md`
  - Analysis: `docs/domains/hanna/dashboard-execucoes-postits/analysis.md`
  - Implementation Plan: `docs/domains/hanna/dashboard-execucoes-postits/implementation-plan.md`

## 1. Veredito

**APROVADO COM RESSALVAS**

O plano (Alternativa A — classes utilitárias inline em `dashboard-view.tsx`)
cobre integralmente REQ-030, REQ-031, REQ-032, RNF-008 e os AC-044..046, sem
escopo extra. As premissas de código foram verificadas contra o repositório e
estão corretas (Tailwind v4 sem `tailwind.config`, utilitários pretendidos
suportados, contrato `recent_schedule_runs` intocado, e2e existente sem
asserção de classes que a mudança quebre). As ressalvas (achados V-01..V-06)
são menores e não bloqueiam o início da implementação, mas devem ser tratadas
durante ela — em especial o contraste do `text-muted-foreground` sobre os
fundos pastéis (V-02) e a sintaxe do marcador de rastreabilidade (V-05), que
afetará o gate de traceability.

## 2. Cobertura de requisitos (spec → plano)

| Requisito | Onde o plano cobre | Status |
|---|---|---|
| REQ-030 — Aparência de post-it (fundo pastel cíclico, rotação determinística, sombra, cantos arredondados, fita adesiva, sem fonte nova) | Passo 1: `POST_IT_PALETTE`/`POST_IT_ROTATION` indexados por `i % 4`; `rounded-md`, `shadow-sm`, fita como `<span>` absoluto; §4 rejeita fonte nova (Alternativa C) | PASS |
| REQ-031 — Conteúdo e interação preservados (título, resumo com tooltip, horário, clique → `/schedules`, estados de carregamento/vazio) | Passo 1: "conteúdo mantido idêntico"; `DashboardSection` (Skeleton/empty) intocado; verificação manual do clique no §2 | PASS |
| REQ-032 — Acessibilidade (contraste, foco/`data-testid`, `prefers-reduced-motion`) | Passo 1: variantes `motion-reduce:*`; botão focável e `data-testid` preservados; análise §3 (rotações ≤ 2°, verificação manual de contraste) — mas ver V-02 | PARTIAL (V-02) |
| RNF-008 — Sem mudança de contrato nem de dados | §3: nenhuma alteração de backend; único arquivo alterado é `dashboard-view.tsx`; verificação no repositório (seção 3, item 3) | PASS |
| AC-044 — Post-it pastel com rotação, sombra e resumo legível | Passo 1 (visual) + §2 (verificação manual) | PASS |
| AC-045 — Clique navega para `/schedules` (idêntico ao atual) | Passo 1 (conteúdo/clique mantidos) + §2 (verificação manual do clique) | PASS |
| AC-046 — Fundo pastéis repetem ciclicamente com leitura possível (>4 execuções) | Passo 1 (`i % 4` determinístico — sem aleatoriedade em render); backend limita a 5 execuções (feature anterior, LIMIT 5), logo o ciclo de 4 é exercitável | PASS (legibilidade condicionada a V-02) |
| Sem escopo extra | §4: componente reutilizável (B), fonte manuscrita (C) e mudança de contrato fora do escopo | PASS |

## 3. Verificação das premissas de código

Verificações feitas diretamente no repositório (2026-12-09):

1. **Tailwind v4.3.3, sem `tailwind.config`**: o projeto usa Tailwind v4
   (`package.json` devDependencies; `globals.css` inicia com
   `@import "tailwindcss"` e tema via `@theme inline`/CSS). Não existe
   `tailwind.config.*`, logo não há `content`/`safelist` a atualizar — as
   classes usadas serão detectadas automaticamente pelo scanner do v4.
   **Confirmado.**
2. **Utilitários pretendidos são suportados**: `bg-amber-100`, `bg-pink-100`,
   `bg-sky-100`, `bg-emerald-100`, `rotate-[-2deg]`/`rotate-[1.5deg]`
   (valores arbitrários), `rounded-md`, `shadow-sm`/`shadow-md`,
   `hover:rotate-0`, `transition-transform`, `-top-1.5`, `left-1/2`,
   `-translate-x-1/2`, `h-3 w-10`, `bg-white/40` e a variante embutida
   `motion-reduce:*` (incluindo `motion-reduce:transition-none` e
   `motion-reduce:hover:rotate-0`) são todos utilitários padrão do Tailwind
   v4. O padrão de posicionamento da fita (`left-1/2 -translate-x-1/2` +
   offset negativo) já é usado no projeto em `src/app/page.tsx` (linha 13).
   **Confirmado.**
3. **Contrato e dados intocados**: `dashboard.api.ts` mantém
   `recent_schedule_runs: z.array(...).default([])` sem alteração; nenhum
   schema Zod muda; nenhum arquivo de backend é tocado pelo plano. RNF-008
   satisfeito. **Confirmado.**
4. **Determinismo (AC-046)**: as paletas são arrays estáticos de módulo
   indexados por `i % 4`; não há aleatoriedade nem estado em tempo de render,
   atendendo "sem pulos entre renders" (REQ-030). O callback atual de `map`
   ainda não recebe índice — a implementação precisará usá-lo
   `(run, i)`; o plano já pressupõe isso ("indexados por `i % 4`").
   **Confirmado.**
5. **Regressão de testes**: `tests/e2e/dashboard/dashboard-five-elements.spec.ts`
   não assestra classes nem estrutura dos itens de `recent_schedule_runs`
   (apenas `data-testid="dashboard-greeting"` e headings), e o clique já usa
   `router.push("/schedules")` inalterado. A mudança visual não quebra e2e
   existente. **Confirmado.**
6. **Acessibilidade de estrutura**: o item continua `<button>` focável com
   `data-testid="recent-schedule-run"` e a fita será `aria-hidden="true"`;
   rotação ≤ 2° não impede foco/leitura. Coerente com REQ-032. **Confirmado.**
7. **Coerência com a análise**: o plano adota exatamente a Alternativa A
   recomendada na análise §2, e os riscos da análise §3 (contraste, rotação,
   regressão visual) têm mitigação registrada. **Confirmado.**

## 4. Validação proposta (suficiência)

- `npm run lint && npx tsc --noEmit && npm run build`: adequate para mudança
  puramente de classes (sem nova lógica tipada).
- Verificação manual na stack (cores, rotação, fita, hover, clique,
  `prefers-reduced-motion`): cobre os três ACs, que são visuais/interativos.
- Lacunas pontuais: (a) não há teste automatizado para os ACs — aceitável
  para refinamento visual, desde que a verificação manual seja registrada
  como evidência na etapa de testes; (b) sugerido rodar o e2e existente do
  dashboard (`tests/e2e/dashboard/`) como regressão barata; (c) a
  verificação de contraste (REQ-032/AC-046) deve usar ferramenta de medição
  e não apenas inspeção visual — ver V-02.

## 5. Achados

| ID | Severidade | Achado | Recomendação |
|----|------------|--------|--------------|
| V-01 | Menor | A specification ainda consta "Status: rascunho para aprovação do Product Owner" e QO-013 (paleta) permanece como questão em aberto, embora o run registre `specification` como `approved` (Tiago Ventura, 2026-12-09) e a análise §4 afirme que a proposta atende. Mesma divergência artefato × run já vista no run anterior (V-01/V-02 de `dashboard-ultima-execucao`). | Atualizar a linha de status da specification e registrar formalmente a resposta do PO sobre QO-013 (mesmo que seja a própria proposta), para alinhar artefato e run. |
| V-02 | Média | Contraste do resumo: o plano mantém o conteúdo "idêntico", inclusive `text-muted-foreground` (`oklch 0.5 … 278`) sobre fundos pastel `*-100`. A razão de contraste tende a ficar abaixo de 4.5:1 (exigido para texto normal `text-xs`), contrariando REQ-032 ("contraste suficiente") e AC-046 ("leitura permanece possível"). A análise reconhece o risco, mas a mitigação citada (`text-foreground`) não está explícita no plano. | Durante a implementação, medir o contraste (ferramenta de medição) e, se abaixo de AA, usar `text-foreground`/tom mais escuro no resumo ou escurecer levemente a paleta; registrar a medição como evidência na verificação manual. |
| V-03 | Menor | Tema escuro: a paleta pastel fixa será aplicada também no tema escuro (fundo claro sobre card escuro). É defensável (post-its são físicos), mas não foi decisão explícita do PO/spec. | Confirmar na verificação manual; se o PO preferir, ajustar tons no tema escuro sem mudança de escopo (decisão registrada na análise §4 já comporta ajuste fino). |
| V-04 | Menor | A análise §2 (Alternativa A) referencia "AC-042" como base do `prefers-reduced-motion`; AC-042 pertence à specification anterior (`dashboard-ultima-execucao`) e não existe nesta feature. O ID correto seria REQ-032/AC-044. | Corrigir a referência na análise quando da próxima alteração; não afeta o comportamento planejado. |
| V-05 | Menor | O marcador planejado `SDD: REQ-030, REQ-031, REQ-032, AC-044..046` usa notação de intervalo, que o validador `sdd/scripts/check_traceability.py` (regex `\bSDD:((?:[\s,]+(?:REQ\|RNF\|RN\|AC)-\d{3})+)`) não reconhece: AC-045/AC-046 ficariam sem marcador e o gate de traceability falharia. | Enumerar os IDs explicitamente: `SDD: REQ-030, REQ-031, REQ-032, AC-044, AC-045, AC-046`. |
| V-06 | Menor | A validação proposta não menciona regressão dos e2e existentes do dashboard nem o registro da verificação manual como evidência dos ACs. | Rodar `tests/e2e/dashboard/dashboard-five-elements.spec.ts` (ou suíte `e2e`) como regressão e vincular a evidência manual na etapa `testing`. |

Nenhum achado é bloqueante: nenhum altera a viabilidade da Alternativa A nem
introduz risco funcional/não funcional não mitigado. V-02 deve ser resolvido
durante a implementação (é exigência da própria spec, não decisão nova).

## 6. Tabela de validação

| Item | Esperado | Evidência | Status |
|---|---|---|---|
| Plano cobre todos os REQ/RNF/AC sem escopo extra | Cobertura integral | Seção 2 deste relatório | PASS |
| Premissas de código corretas (Tailwind v4, utilitários, contrato, e2e) | Correspondência com o repositório | Seção 3 (package.json, globals.css, page.tsx, dashboard.api.ts, dashboard-view.tsx, dashboard-five-elements.spec.ts) | PASS |
| Determinismo da paleta/rotação (AC-046) | Indexação `i % 4` estática, sem aleatoriedade | Seção 3, item 4 | PASS |
| Acessibilidade (REQ-032: contraste, foco, prefers-reduced-motion) | Contraste AA e movimento reduzido | Passo 1 do plano + análise §3; contraste depende de V-02 | PARTIAL (V-02) |
| RNF-008 — nenhuma mudança de contrato/backend | Apenas `dashboard-view.tsx` | Seção 3, item 3 | PASS |
| Validação proposta suficiente | lint/tsc/build + manual | Seção 4; V-06 | PARTIAL (V-06) |
| Coerência artefato × run (status da spec, QO-013) | Artefatos alinhados ao run | V-01 | PARTIAL |
| Marcadores de rastreabilidade viáveis | Sintaxe válida para `check_traceability.py` | V-05 | PARTIAL |

## 7. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Validação inicial do plano (Alternativa A, 1 passo + validação); veredito APROVADO COM RESSALVAS (V-01..V-06) | Agente SDD |