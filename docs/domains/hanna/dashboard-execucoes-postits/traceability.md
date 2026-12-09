# Traceability — Card "Últimas execuções" no estilo post-it

- **Run:** `dashboard-execucoes-postits`
- **Data:** 2026-12-09
- **Spec:** `docs/domains/hanna/dashboard-execucoes-postits/specification.md`

## Matriz requisito → implementação → teste

| Requisito | Implementação | Teste/evidência |
|-----------|---------------|-----------------|
| REQ-030 (aparência de post-it) | `dashboard-view.tsx`: `POST_IT_STYLES` (paleta pastel cíclica `i % 4`, rotações determinísticas ≤ 2°), `rounded-md`, `shadow-sm`, fita adesiva via span absoluto `aria-hidden` | Verificação manual (testing-evidence §2); AC-044 |
| REQ-031 (conteúdo e interação preservados) | Mesmo conteúdo (título, resumo com tooltip, horário) e mesmo `onClick` → `/schedules`; estados de carregamento/vazio inalterados | e2e 21/21 (regressão); verificação manual (AC-045) |
| REQ-032 (acessibilidade e legibilidade) | Texto escuro (`text-foreground`, `text-foreground/70`) sobre pastéis; `<button>` focável com `data-testid`; `motion-reduce:transition-none motion-reduce:hover:rotate-0` | Verificação manual; lint/tsc/build (AC-046 c/ contraste) |
| RNF-008 (sem mudança de contrato nem dados) | Apenas apresentação em `dashboard-view.tsx`; API/zod/backend intocados | `git diff` restrito a 1 arquivo de apresentação; e2e 21/21 |
| AC-044 (post-it pastel com rotação/sombra/resumo) | Implementado em REQ-030 | Verificação manual (testing-evidence §2) |
| AC-045 (clique navega para /schedules) | Comportamento preservado | e2e; verificação manual |
| AC-046 (ciclo pastéis, leitura possível) | `index % POST_IT_STYLES.length` determinístico | Verificação manual |

## Cobertura

- 3/3 requisitos funcionais mapeados;
- 1/1 requisito não funcional mapeado;
- 3/3 critérios de aceitação mapeados.

## Observações (ressalvas da validação do plano tratadas)

- V-02 (contraste): texto do corpo usa `text-foreground/70` em vez de
  `text-muted-foreground` sobre os pastéis;
- V-05 (marcadores): IDs enumerados explicitamente no comentário SDD do
  bloco (`REQ-030, REQ-031, REQ-032, RNF-008, AC-044, AC-045, AC-046`);
- V-03 (tema escuro): pastéis mantidos em qualquer tema (post-it de
  papel); variante escura fica para evolução se o PO pedir.

## Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Matriz inicial | Agente SDD |
