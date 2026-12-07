# Independent Review — `<run-id>`

> **Domínio:** `<dominio>` • **Feature:** `<feature>`
> **Run SDD:** `docs/plan/sdd-runs/<run-id>.json`
> **Entradas recebidas:** specification, diff, testes e standards relevantes,
> sem o histórico ou as conclusoes do implementador.
>
> Se o harness não ofereceu contexto novo, declare a limitação abaixo e não
> apresente esta revisão como independente. Este relatório não aprova o PR.

---

## 0. Limitações do Contexto

> `<declara aqui se nao houve contexto independente e por quê; caso contrário, "Nenhuma.">`

## 1. Diagnóstico Geral

`<visao geral da mudanca, escopo entregue e conformidade com a specification.>`

## 2. Problemas Críticos

> Bloqueadores. Cada item com evidência (arquivo, teste ou documento).

| # | Problema | Evidência | Severidade |
|---|----------|-----------|------------|
| 1 | `<problema>` | `<evidencia>` | `critica | alta` |

## 3. Melhorias Recomendadas

| # | Melhoria | Evidência |
|---|----------|-----------|
| 1 | `<melhoria>` | `<evidencia>` |

## 4. Verificação contra os Standards

> Matriz `standard/secao | evidencia | resultado | pendencia` com estados
> `atende`, `parcial`, `nao atende`, `nao verificado` ou `nao aplicavel`.

| Standard/Seção | Evidência | Resultado | Pendência |
|----------------|-----------|-----------|-----------|
| `<standard>` | `<evidencia>` | `<resultado>` | `<pendencia>` |

## 5. Testes

> Avalie cobertura dos critérios de aceite e adequacao aos testes previstos
> no plano.

## 6. Segurança e Operação

> Autenticação, autorização, dados sensíveis, observabilidade, rollback e
> limites conhecidos.

## 7. Conclusão

> Resultado da revisão independente. A aprovação do PR continua sendo uma
> decisão humana registrada no run (`codeReview`), não neste relatório.
