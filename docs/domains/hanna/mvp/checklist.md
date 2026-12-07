# Checklist da Entrega — HANNA MVP

> **Domínio:** `hanna` • **Feature:** `mvp`
> **Specification:** `docs/domains/hanna/mvp/specification.md` (aprovada)
> **Traceability:** `docs/domains/hanna/mvp/traceability.md`
> **Implementation Summary:** `docs/domains/hanna/mvp/implementation-summary.md`
> **Run SDD:** `docs/plan/sdd-runs/hanna-escopo-produto.json`
>
> Checklist de rastreabilidade/entrega (Etapa 6) baseado no template
> `sdd/templates/traceability.md` §2 e nos critérios de
> `sdd/standards/quality/definition-of-done.md`. Itens não aplicáveis ou
> condicionais exigem justificativa registrada (seção 4).

---

## 1. Checklist da entrega (template canônico)

- [x] **Escopo implementado conforme specification aprovada** — passos 1–13 do
  plano §7 fechados; nenhum requisito extra adicionado; 15 REQ, 5 RNF, 10 RN
  mapeados na matriz. Evidência: `implementation-summary.md` §1–§2;
  `traceability.md` §2.
- [x] **Critérios de aceite cobertos por testes** — 26/26 AC com ao menos um
  teste automatizado (unit/integração/e2e), todos executados. Evidência:
  `traceability.md` §2.4; 164/164 backend + 11/11 e2e verdes
  (`implementation-summary.md` §1).
- [x] **Standards aplicáveis verificados (matriz de evidências)** —
  `ruff check` + `ruff format --check` limpos; `mypy` strict limpo (128
  arquivos); ESLint limpo; `tsc --noEmit` limpo; `next build` limpo;
  arquitetura router→service→repository respeitada. Evidência:
  `implementation-summary.md` §1 e §4; standards listados no plano §9.1.
- [x] **Segurança, observabilidade e operação consideradas** — RNF-001..005
  cobertos e testados (autenticação/sessões, sandbox Docker por execução,
  TLS + backups gpg, controle de dados externos, logs JSON com `request_id` +
  health check). Pendências condicionais de segurança/observabilidade na
  seção 3 deste checklist.
- [x] **Documentação atualizada** — `app/back/README.md` (transporte
  seguro), `.env.example`, `app/back/deploy/Caddyfile`,
  `implementation-summary.md`, `traceability.md` e este checklist.
  Evidência: `implementation-summary.md` §3.1 e §4.
- [ ] **Revisão independente pré-PR realizada em contexto novo** — pendente
  (Etapa 7; SDD Review Agent em sessão nova + revisão humana do PR). Não
  bloqueia a submissão do gate `traceability`; bloqueia a abertura do PR.

## 2. Critérios de conclusão (Definition of Done)

Base: `sdd/standards/quality/definition-of-done.md` ("Critérios para
Considerar uma Tarefa Concluída"). Status conforme evidências registradas em
`implementation-summary.md` §1/§4 (execuções de 2026-12-07).

| Critério | Situação | Evidência |
|----------|----------|-----------|
| Implementação concluída | ✅ | Passos 1–13 do plano §7 (`implementation-summary.md` §2). |
| Regras de negócio validadas | ✅ | 26/26 AC com teste; 164/164 backend verdes; 11/11 e2e verdes. |
| Código compilando | ✅ | `mypy` strict (128 arquivos), `tsc --noEmit`, `next build` limpos. |
| Testes passando | ✅ | Backend pytest 164/164; Playwright e2e 11/11; sem falhas. |
| Cobertura adequada | ✅ | pytest-cov 93% total; nenhum módulo < 80% (menor: `worker/__main__.py` 87%). |
| Sem bugs conhecidos sem aceite formal | ✅ | Pendências §3 abaixo são condicionais e aceitas (decisão Q1/§8 do plano). |
| Sem código comentado / TODO pendente | ✅ | `implementation-summary.md` §4. |
| Sem credenciais hardcoded | ✅ | Segredos só via ambiente/arquivo 600 (`implementation-summary.md` §3.2, §4). |
| Performance analisada | ⚠️ parcial | Benchmark de desenvolvimento registrado (`sources/benchmark-dev-2026-12-07.md`); benchmark na máquina-alvo (minipc) pendente — RN-010/Q1. |
| Segurança revisada | ⚠️ pendência aberta | Desenho de sandbox implementado e testado (`test_sandbox_commands.py`); validação de segurança do desenho (§8 do plano) aberta — condiciona habilitar comando real, não a base do MVP. |
| Observabilidade implementada | ✅ | Logs estruturados JSON + `request_id`; `GET /api/v1/health` verificado em execução. |
| Documentação atualizada | ✅ | README, `.env.example`, Caddyfile, implementation-summary, traceability, checklist. |
| Arquitetura respeitada | ✅ | router→service→repository; asyncio; worker com jobs/outbox. |
| Padrões de `docs/` seguidos | ✅ | Standards por stack do plano §9.1 aplicados e verificados (lint/type-check limpos). |
| Pronto para produção | ✅ (condicional) | No escopo do MVP; condicionado às pendências da seção 3. |

**Critérios de bloqueio do DoD:** nenhum ativo — sem erros de compilação, sem
testes falhando, sem vulnerabilidades conhecidas sem aceite, sem violação de
arquitetura, sem logs com dados sensíveis, sem alterações não documentadas.

## 3. Pendências condicionais explícitas

Reproduzidas de `implementation-summary.md` §5; nenhuma impede o gate de
rastreabilidade, todas devem constar no PR (Etapa 8):

1. **Benchmark na máquina-alvo (minipc)** — RN-010/Q1: TTFT ≤ 5 s e
   ≥ 10 tokens/s a confirmar no hardware de produção com Qwen 7–8B instruct
   Q4_K_M. Máquina de dev (RTX 4060 8 GB) é apenas de desenvolvimento
   (`sources/benchmark-dev-2026-12-07.md`). Se não confirmar, reavaliar
   modelo com o Product Owner antes de chat em produção.
2. **Seed da ferramenta `comando_local` na allowlist** — default seguro:
   sem a ferramenta registrada, execução falha com `tool_not_in_allowlist`
   (PermissionDenied). Seed explícito fica para a fase de comandos reais,
   condicionada ao item 3.
3. **Validação de segurança do desenho de sandbox** (§8 do plano, aberta) —
   bloqueia habilitar ferramenta de comando real; não bloqueia a base.
4. **E2E de turno real com llama-server** — o e2e de chat usa SSE
   determinístico; turno real de inferência exige GGUFs em `./models`
   (profile `llama` do compose). Caminho de inferência coberto por
   unit/integração com cliente fake e contrato.
5. **Tune HNSW (`m`, `ef_search`)** — §8 do plano, aberta; baixo impacto no
   MVP; defaults documentados.

## 4. Justificativas de não aplicabilidade

| Item | Justificativa |
|------|---------------|
| RN-010 sem marcador `SDD:` | A regra decide pela ausência de meta de latência mensurável no MVP; não há comportamento a testar. Meta fica condicionada ao benchmark do item 1 da seção 3. Detalhado em `traceability.md` §4. |
| Testes de acessibilidade automatizados | fora do escopo do MVP (nenhum AC da specification exige WCAG/a11y); não há requisito a rastrear. |
| Testes de carga/estresse automatizados | fora do escopo do MVP (RN-010: sem meta de latência mensurável); benchmark de inferência condicional na seção 3. |

## 5. Observações de validação (Etapa 6)

- Divergência encontrada e corrigida: specs e2e não possuíam a tag `SDD:`
  (REQ-001/AC-001 sem marcador). Corrigido com comentários de cabeçalho nos
  7 specs e2e, sem alteração de comportamento; validador
  `check_traceability.py` agora retorna exit 0. Detalhe em
  `traceability.md` §1.
- Os resultados 164/164 e 11/11 referem-se às execuções registradas em
  `implementation-summary.md` (2026-12-07), anteriores à adição dos
  comentários `SDD:`; como a alteração é somente de comentário, os resultados
  permanecem válidos. Recomenda-se reexecutar as suítes no ciclo de revisão
  (Etapa 7) para evidência pós-edição.
- O run SDD não foi alterado por esta etapa; a transição `traceability` →
  `completed` e o gate `codeReview` são decisões humanas via
  `sdd/scripts/control.py`.

## 6. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-07 | Criação do checklist da entrega com evidências DoD e pendências condicionais. | SDD Validation Agent |
