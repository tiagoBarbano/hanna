# Plan Validation — Dashboard: última execução dos agendamentos

- **Run:** `dashboard-ultima-execucao`
- **Etapa:** planValidation
- **Data:** 2026-12-09
- **Validador:** Agente SDD (sdd-validation)
- **Artefatos validados:**
  - Specification: `docs/domains/hanna/dashboard-ultima-execucao/specification.md`
  - Analysis: `docs/domains/hanna/dashboard-ultima-execucao/analysis.md`
  - Implementation Plan: `docs/domains/hanna/dashboard-ultima-execucao/implementation-plan.md`

## 1. Veredito

**APROVADO COM RESSALVAS**

O plano (Alternativa A — campo `recent_schedule_runs` no `DashboardResponse`)
cobre integralmente REQ-028, REQ-029, RNF-006, RNF-007 e os AC-041..043, sem
escopo extra. As premissas de código foram verificadas contra o repositório e
estão corretas (tabelas `schedules`/`schedule_runs`, colunas, contrato
`DashboardResponse`, escrita de `result.summary` pelo runner). As ressalvas
(achados V-01..V-04) são menores e não bloqueiam o início da implementação,
mas devem ser tratadas durante ela.

## 2. Cobertura de requisitos (spec → plano)

| Requisito | Onde o plano cobre | Status |
|---|---|---|
| REQ-028 — card de últimas execuções (CONCLUIDA, mais recentes, título/resumo/horário, limite 5, sem FALHOU) | Passo 1 (SQL com `status = 'CONCLUIDA'`, `ORDER BY finished_at DESC, id DESC`, `LIMIT 5`) + Passo 6 (card com título, resumo truncate+tooltip, horário pt-BR) | PASS |
| REQ-029 — link para `/schedules` | Passo 6 ("Item linka para `/schedules`") | PASS |
| RNF-006 — reuso de API existente, sem nova regra de acesso | Plano estende o endpoint existente `GET /api/v1/dashboard` (contrato aditivo); autenticação de sessão vigente já aplicada na rota (401 existente no `router.py`/front) | PASS |
| RNF-007 — não atrasar dashboard / degradação graciosa | Passo 3 (service captura exceção, loga warning, devolve `[]`) + Passo 6 (card com estado vazio/erro próprio) + análise §3 (LIMIT 5, tabela pequena, índice dedicado só se necessário) | PASS |
| AC-041 — card lista execução com título, resumo e horário | Passo 4 (teste repo/integração) + Passo 6 (campos exibidos) | PASS |
| AC-042 — exatamente as 5 mais recentes | Passo 1 (`LIMIT 5`) + Passo 4 (teste de ordem e limite) | PASS |
| AC-043 — falha na busca não quebra a página | Passo 3 + Passo 4 (falha do repo → `[]`) + Passo 6 (card não derruba a página) | PARTIAL (ver V-04) |
| Sem escopo extra | Passo 7 restringe-se a mocks/lint/tsc/build; §4 confirma sem migration e sem card de falhas | PASS |

## 3. Verificação das premissas de código

Verificações feitas diretamente no repositório (2026-12-09):

1. **Tabela `schedule_runs`** (V011__schedules.sql): existe com colunas
   `id`, `schedule_id`, `scheduled_at`, `status` (CHECK inclui `'CONCLUIDA'`),
   `result JSONB`, `finished_at`. O SQL do Passo 1 usa apenas colunas
   existentes. **Confirmado.**
2. **Escrita de `result.summary`**: `runner.py` grava
   `result = {"summary": summary, "external_used": ...}` ao finalizar com
   `status="CONCLUIDA"`, e `ScheduleService.finish_run` aplica
   `mark_finished=True` (logo `finished_at` é preenchido em execuções
   concluídas). O filtro `finished_at IS NOT NULL` do Passo 1 é coerente.
   **Confirmado.**
3. **`schedules.title`**: coluna `TEXT NOT NULL` em V011; o JOIN do Passo 1 é
   válido. **Confirmado.**
4. **`DashboardResponse`** (`features/dashboard/dto/models.py`): existe com os
   cinco campos atuais, todos com `default_factory=list`. O novo campo
   `recent_schedule_runs` com default vazio é estritamente aditivo e não quebra
   clientes. **Confirmado.**
5. **Front** (`dashboard.api.ts`, `dashboard-view.tsx`): schema Zod do
   dashboard e família de componentes `DashboardSection`/`Card` existem; o
   padrão `truncate` + `title` citado no Passo 6 existe de fato em
   `schedules-view.tsx` (linhas 570–580). **Confirmado.**
6. **Afirmação da análise sobre índices**: `idx_schedule_runs_status` é
   parcial (`WHERE status = 'PENDENTE'`), portanto não cobre a consulta do
   plano; a análise declara isso corretamente e aceita varredura da tabela
   pequena com mitigação (índice dedicado futuro, que exigiria migration e
   está fora do escopo atual). **Confirmado e coerente.**
7. **Sem migration**: nenhuma tabela/coluna nova é necessária; o plano usa
   somente estrutura existente de V011. **Confirmado.**

## 4. Testes propostos vs. ACs

- AC-041/AC-042: Passo 4 cobre ordem, limite 5, exclusão de `FALHOU`,
  `COALESCE` para `result` nulo/sem `summary` e contrato do campo novo.
  Cobertura adequada.
- AC-043 (backend): Passo 4 cobre "falha do repo → `[]`". Adequado — é aqui
  que a degradação graciosa de fato acontece (o backend devolve a resposta
  completa com o bloco vazio, não uma resposta de erro).
- AC-043 (front): Passo 6 implementa os estados vazio/erro do card, mas o
  Passo 7 não propõe teste explícito para esses estados (apenas
  mocks/stories existentes, lint, tsc e build). Ver V-04.

Observação de desenho (não é achado bloqueante): com a Alternativa A há uma
única requisição para todo o dashboard; o "estado de erro próprio do card" no
front é defesa adicional de renderização. O isolamento real exigido pelo
RNF-007 é garantido no service (Passo 3). O plano descreve os dois níveis
corretamente.

## 5. Riscos e degradação graciosa

Os três riscos da análise §3 (result nulo/sem summary, desempenho/índice,
dessincronia de contrato front/back) têm mitigação no plano (COALESCE, LIMIT
5, defaults `[]` nos dois lados). A degradação graciosa de RNF-007 está
contemplada nos Passos 3 e 6. Sem risco não mitigado identificado.

## 6. Achados

| ID | Severidade | Achado | Recomendação |
|----|------------|--------|--------------|
| V-01 | Menor | O cabeçalho da specification ainda consta "Status: rascunho para aprovação do Product Owner", embora o run registre o gate `specification` como `approved` (aprovador Tiago Ventura, 2026-12-09). | Atualizar a linha de status do documento para refletir a aprovação registrada, evitando divergência entre artefato e run. |
| V-02 | Menor | QO-011/QO-012 permanecem como "questões em aberto" na specification, mas o plano adota a proposta (execuções mescladas, FALHOU fora do card) como decisão do PO. A análise §4 afirma que a implementação respeita a resposta registrada no gate. | Registrar formalmente na specification a resposta do PO (mesmo que seja a própria proposta) para fechar as questões. |
| V-03 | Menor | O plano não menciona explicitamente a atualização da dataclass `DashboardView` (service.py) nem do mapeamento campo-a-campo em `router.py`, que serão necessários para expor o novo campo. Está implícito nos Passos 2–4 e o teste de contrato do Passo 4 o captura. | Citar `DashboardView` e `router.py` no Passo 3 durante a implementação para evitar esquecimento. |
| V-04 | Menor | O Passo 7 (testes front) não inclui teste explícito dos estados vazio/erro do card (face front de AC-043); cobre apenas mocks/lint/tsc/build. | Adicionar teste de componente (ou registrar a verificação manual do Passo 3 da seção "Validação" como evidência de AC-043 no front). |

Nenhum achado é bloqueante: nenhum deles altera a viabilidade da Alternativa
A nem introduz risco funcional/não funcional não mitigado.

## 7. Tabela de validação

| Item | Esperado | Evidência | Status |
|---|---|---|---|
| Plano cobre todos os REQ/RNF/AC sem escopo extra | Cobertura integral | Seção 2 deste relatório | PASS |
| Premissas de código corretas (tabelas, colunas, contratos) | Correspondência com o repositório | Seção 3 (V011__schedules.sql, runner.py, service.py, dto/models.py, dashboard.api.ts, schedules-view.tsx) | PASS |
| Riscos e degradação graciosa (RNF-007) contemplados | Mitigação explícita | Análise §3 + Passos 3/6 do plano | PASS |
| Testes propostos cobrem os ACs | AC-041/042/043 | Passo 4 (backend) e Passo 7 (front) | PARTIAL (V-04) |
| Sem migration necessária | Estrutura existente suficiente | V011__schedules.sql + Passo 1 do plano | PASS |
| Coerência artefato × run (status de gates) | Artefatos alinhados ao run | V-01, V-02 | PARTIAL |

## 8. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Validação inicial do plano (7 passos, Alternativa A); veredito APROVADO COM RESSALVAS (V-01..V-04) | Agente SDD |
