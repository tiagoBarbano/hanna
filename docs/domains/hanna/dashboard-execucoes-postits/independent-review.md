# Independent Review — `dashboard-execucoes-postits`

> **Domínio:** hanna / dashboard • **Feature:** dashboard-execucoes-postits
> **Run SDD:** `docs/plan/sdd-runs/dashboard-execucoes-postits.json`
> **Etapa:** codeReview (revisão independente, pré-aprovação humana)
> **Data:** 2026-12-09
> **Revisor:** agente SDD (subagente novo, sem histórico da conversa de implementação)
>
> Entradas verificadas diretamente na fonte: specification aprovada,
> implementation-plan, plan-validation, `git diff HEAD` do código alterado,
> `traceability.md`, `testing-evidence.md`, standards de qualidade
> (`sdd/standards/quality/code-review.md`) e frontend
> (`sdd/standards/frontend/nextjs-typescript.md`).

---

## 0. Limitações do Contexto

Nenhuma limitação de isolamento: a revisão partiu do diff e dos artefatos
fonte, sem aceitar conclusões do implementador como evidência. Limitações
método:

- As verificações `lint`/`tsc`/`build`/`e2e` (21/21) foram informadas como já
  executadas na etapa de testes e **não foram reexecutadas** nesta revisão
  (conforme solicitação do orquestrador); foram aceitas como evidência
  registrada em `testing-evidence.md`, não como verificação própria.
- Não houve execução em navegador nesta revisão; a conclusão sobre o tema
  escuro (achado R-01) baseia-se em análise estática do código de tema
  (`globals.css`, `theme-toggle.tsx`, `layout.tsx`) e é conclusiva
  (confiança alta).
- O contraste do tema claro foi **medido independently** nesta revisão
  (cálculo WCAG a partir dos tokens OKLCH de `globals.css`), não apenas
  aceito da verificação manual.

## 1. Diagnóstico Geral

A implementação altera apenas `app/front/src/features/dashboard/dashboard-view.tsx`
(+49/-26 no `git diff HEAD`): o card "Últimas execuções" passou a renderizar
post-its com paleta pastel cíclica determinística (`POST_IT_STYLES`, `index %
4`), rotações fixas (-2°, 1.5°, -1°, 2°), sombra, cantos arredondados, fita
adesiva decorativa `aria-hidden`, variantes `motion-reduce:*` e comentário de
rastreabilidade SDD com IDs enumerados.

O diff está restrito ao arquivo de apresentação (RNF-008 confirmado
diretamente no repositório). Conteúdo, interação (`onClick` →
`router.push("/schedules")`), `data-testid="recent-schedule-run"`, estados de
carregamento/vazio (`DashboardSection` intocado) e contrato (`dashboard.api.ts`
fora do diff) estão preservados (REQ-031).

No tema claro, REQ-030/031/032, AC-044/045/046 e as ressalvas V-02, V-05 e
V-06 da validação do plano estão atendidos. **Há, porém, um erro obrigatório
de correção (R-01): no tema escuro o texto fica praticamente ilegível**,
contrariando REQ-032/AC-046 e o standard de acessibilidade do projeto. A
ressalva V-03 da validação foi registrada como "decisão" (manter pastéis em
qualquer tema), mas a combinação escolhida (pastéis fixos claros +
`text-foreground` adaptativo ao tema) quebra o contraste exatamente no tema
escuro, e a verificação manual registrada não cobriu esse cenário.

**Veredito: APROVADO COM RESSALVAS** — o achado R-01 (REQUIRED) deve ser
corrigido antes da aprovação do gate `codeReview` pelo humano.

## 2. Cobertura da Specification

| Requisito | Verificação na fonte | Status |
|---|---|---|
| REQ-030 — aparência de post-it | `dashboard-view.tsx` L184-217, L243-248: paleta `amber/pink/sky/emerald-100` (amarelo/rosa/azul/verde da spec), rotações determinísticas ≤ 2° como no exemplo da spec, `shadow-sm`, `rounded-md`, fita `<span>` absoluta `aria-hidden` (L195-198), nenhuma fonte nova | PASS (tema claro); ver R-01 |
| REQ-031 — conteúdo e interação preservados | Diff: mesmo conteúdo (título, `title={run.summary}`, horário pt-BR), mesmo `onClick`, mesmo `data-testid`; `DashboardSection` (Skeleton/vazio) sem alteração no diff | PASS |
| REQ-032 — acessibilidade | Tema claro medido (seção 4); `motion-reduce:transition-none motion-reduce:hover:rotate-0` (L191); botão focável mantido; **tema escuro falha** | FAIL parcial — ver R-01 |
| RNF-008 — sem mudança de contrato/dados | `git diff HEAD --stat`: único arquivo é o componente; `dashboard.api.ts`, zod e backend fora do diff | PASS |
| AC-044 — post-it pastel/rotação/sombra/resumo legível | Implementado; legibilidade no tema claro medida; resumo legível | PASS (tema claro) |
| AC-045 — clique navega para /schedules | `router.push("/schedules")` idêntico ao anterior (diff L190); e2e 21/21 (evidência aceita) | PASS |
| AC-046 — ciclo pastéis >4 execuções, leitura possível | `index % POST_IT_STYLES.length` estático, sem aleatoriedade (backend limita a 5, ciclo exercitável); leitura OK no claro | PASS (tema claro); R-01 |
| Sem escopo extra | Nenhuma fonte/dependência nova; sem componente reutilizável; sem mudança de contrato | PASS |

### Tratamento das ressalvas V-01..V-06 da validação do plano

| Ressalva | Tratamento verificado | Status |
|---|---|---|
| V-01 (status da spec / QO-013) | Status da specification atualizado para "aprovada (gate specification, Tiago Ventura, 2026-12-09)" (spec L4); **QO-013 permanece listado como questão em aberto sem resposta formal do PO registrada** (spec §7) | PARCIAL — ver R-02 |
| V-02 (contraste do resumo) | `text-muted-foreground` substituído por `text-foreground` (título) e `text-foreground/70` (resumo). Medição independente nesta revisão (tokens OKLCH de `globals.css`, WCAG): 5.64–5.80:1 sobre os quatro pastéis — acima de 4.5:1 (AA para texto normal). Medida registrada apenas qualitativamente em `testing-evidence.md` §2 | PASS (tema claro); R-01 para o escuro |
| V-03 (tema escuro) | Decisão registrada: pastéis mantidos em qualquer tema. **Porém a combinação com `text-foreground` adaptativo torna o texto ilegível no escuro** (medido: 1.03–1.09:1); verificação manual registrada não cobriu o tema escuro | NÃO ATENDIDO — R-01 |
| V-04 (referência AC-042 na análise) | Fora do escopo desta revisão (documento `analysis.md` não alterado nesta entrega; ressalva era para próxima alteração) | Não aplicável nesta entrega |
| V-05 (sintaxe do marcador SDD) | Comentário do diff (L174-176) enumera `REQ-030, REQ-031, REQ-032, RNF-008, AC-044, AC-045, AC-046`. Executado `python3 sdd/scripts/check_traceability.py <spec> app/front/src/features/dashboard`: saída "ok: marcadores consistentes com a specification", com todos os IDs mapeados ao arquivo | PASS (verificado por execução) |
| V-06 (regressão + evidência manual) | `testing-evidence.md` registra e2e 21/21 e verificação manual na stack; aceito como evidência da etapa `testing` | PASS |

## 3. Problemas Críticos / Achados

| # | Achado | Classificação | Evidência |
|---|---|---|---|
| R-01 | **Tema escuro: texto praticamente ilegível sobre os post-its.** Os fundos pastéis são classes fixas (`bg-*-100`, claras), mas o texto usa `text-foreground`/`text-foreground/70`, que no tema escuro resolve para `--foreground: oklch(0.935 0.008 278)` (quase branco, `globals.css` L98-100). O tema escuro é ativo por padrão: `layout.tsx` L31 aplica `.dark` quando não há preferência salva e o SO pede escuro, e há `ThemeToggle` no shell (`app-shell.tsx` L11). Medição WCAG independiente: contraste do texto escuro-tema sobre os pastéis = **1.03–1.09:1** (amber 1.09, pink 1.03, sky 1.06, emerald 1.07) — muito abaixo de 4.5:1. Isso viola REQ-032 ("contraste suficiente do texto sobre os fundos pastéis (texto escuro)"), AC-046 ("leitura permanece possível") e `FRONTEND-STANDARDS` §11 ("contraste mínimo de 4,5:1 para textos normais"; "falhas de acessibilidade identificadas como bloqueantes devem impedir a aprovação"). A evidência manual registrada (`testing-evidence.md` §2) só descreve o tema claro; V-03 não foi de fato resolvido. **Correção sugerida (não aplicada — revisão não altera código):** manter texto escuro fixo no post-it em ambos os temas, por exemplo trocar `text-foreground` → `text-slate-900` e `text-foreground/70` → `text-slate-700` (mesmo padrão para o ícone decorativo em L199), ou equivaler com `dark:` fixando tons escuros; reexecutar a medição e registrar no tema escuro | REQUIRED | diff `dashboard-view.tsx` L191-211; `globals.css` L60-61 (claro) e L98-100 (escuro); `layout.tsx` L31; cálculo WCAG desta revisão; spec REQ-032/AC-046 |
| R-02 | QO-013 (paleta pastéis) continua como questão em aberto na specification (§7) sem resposta formal do PO registrada, embora a spec tenha sido aprovada com o gate e a paleta implementada. Alinhamento artefato × run (V-01, parcialmente tratado) | RISK | `specification.md` §7 vs. run `stages.specification = approved` |
| R-03 | `transition-transform` não anima `hover:shadow-md` (sombra muda instantaneamente enquanto a rotação é animada) — inconsistência cosmética menor no hover | SUGGESTION | diff L191; consideraria `transition-[transform,box-shadow]` |
| R-04 | `POST_IT_STYLES` declarado após o uso no componente (L243 vs. L185). Sem impacto de runtime (o `map` executa após a inicialização do módulo; lint/tsc limpos), mas a ordem top-down leria melhor com a constante antes de `DashboardView` | SUGGESTION | `dashboard-view.tsx` |
| R-05 | Desvio cosmético do plano: o plano previa dois arrays (`POST_IT_PALETTE` e `POST_IT_ROTATION`); a implementação usa um array único `POST_IT_STYLES` de `{bg, rotate}`. Semante equivalente, determinismo preservado e código mais coeso — registrado apenas para rastreabilidade plano × código | SUGGESTION (informativo) | plano §1 Passo 1 vs. diff L243-248 |

Nenhum achado é BLOCKER. R-01 é obrigatório (violation de requisito aprovado
e de standard de acessibilidade, em configuração alcançável por qualquer
usuário com sistema escuro).

## 4. Verificação contra os Standards

| Standard/Seção | Evidência | Resultado | Pendência |
|---|---|---|---|
| `quality/code-review.md` — Checklist Arquitetural / marcadores SDD | `check_traceability.py` sobre `features/dashboard`: "ok: marcadores consistentes", IDs enumerados | atende | — |
| `quality/code-review.md` — Legibilidade | Constante nomeada em SCREAMING_SNAKE_CASE, JSDoc curto na constante, conteúdo sem duplicação nova | atende | R-04 (ordem) |
| `frontend/nextjs-typescript.md` §4.2 — Nomenclatura | `POST_IT_STYLES` SCREAMING_SNAKE_CASE; `camelCase` no restante | atende | — |
| `frontend/nextjs-typescript.md` §5 — TypeScript | `as const` no array (sem enum); `index % length` tipado; sem `any` | atende | — |
| `frontend/nextjs-typescript.md` §11 — Acessibilidade (WCAG 2.1 AA, 4,5:1) | Tema claro medido 5.64–5.80:1 (passa); **tema escuro medido 1.03–1.09:1 (falha)**; `aria-hidden` na fita; `<button>` semântico; `motion-reduce` honrado | não atende (tema escuro) | R-01 |
| `frontend/nextjs-typescript.md` §7 — Server Components | Componente permanece `"use client"` (hooks/estado/onClick) — inalterado, coerente | não aplicável (sem mudança) | — |
| RNF-008 / repositório | `git diff HEAD --stat`: 1 arquivo, apenas apresentação | atende | — |

## 5. Testes

- Regressão e2e 21/21 e verificação manual na stack registradas em
  `testing-evidence.md` — aceitas como evidência da etapa `testing` (não
  reexecutadas aqui).
- Lacuna de cobertura: nenhum teste automatizado cobre os ACs visuais
  (aceitável para refinamento visual, conforme `plan-validation.md` §4) e a
  verificação manual **não cobre o tema escuro** — é exatamente onde R-01
  se materializa. Ao corrigir R-01, registrar medição de contraste no tema
  escuro como evidência.
- Verificação própria desta revisão: `check_traceability.py` (V-05) e cálculo
  WCAG independiente do contraste nos dois temas.

## 6. Segurança e Operação

Sem novas superfícies: nenhuma alteração de contrato, autenticação, dados
pessoais, dependências ou backend (RNF-008 confirmado no diff). Sem impacto
operacional além do visual; rollback trivial (reverter um arquivo). Não foram
encontrados problemas relevantes de segurança.

## 7. Conclusão

**Veredito: APROVADO COM RESSALVAS.**

A implementação é aderente à spec e ao plano (Alternativa A), determinística
(AC-046), sem mudança de contrato (RNF-008) e tratou V-02, V-05 e V-06 com
evidência verificável. O desfecho depende da correção de **R-01 (REQUIRED)**
— contraste no tema escuro — antes da aprovação humana do gate `codeReview`;
R-02 (formalizar QO-013 na spec) é recomendado no mesmo passo. R-03..R-05
são sugestões não bloqueantes.

A aprovação do gate `codeReview` continua sendo decisão humana registrada no
run; este relatório não a registra nem aprova PR.

## 8. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Revisão independente inicial; veredito APROVADO COM RESSALVAS (R-01 REQUIRED; R-02 RISK; R-03..R-05 SUGGESTION) | Agente SDD (sdd-review) |
| 2026-12-09 | R-01 CORRIGIDO: texto dos post-its passa a usar tons escuros fixos (`text-slate-900`/`text-slate-700`), legíveis em tema claro e escuro; contraste WCAG re-medido: 7,49–14,33:1 (AA ≥ 4,5:1) — evidência em testing-evidence.md. QO-013 respondida (PO pediu tons mais saturados; paleta `*-200`). R-03..R-05 (SUGGESTION) sem ação | Agente SDD (pós-revisão) |
