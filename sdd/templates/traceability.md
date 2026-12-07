# Traceability — `<Nome da Funcionalidade>`

> **Domínio:** `<dominio>` • **Feature:** `<feature>`
> **Specification:** `docs/domains/<dominio>/<feature>/specification.md`
> **Implementation Plan:** `docs/domains/<dominio>/<feature>/implementation-plan.md`
> **Run SDD:** `docs/plan/sdd-runs/<run-id>.json`
>
> `traceability.completed` no run exige matriz atualizada e checklist
> preenchido, ou justificativas para itens não aplicáveis.

---

## 1. Matriz Requisito -> Implementação -> Testes

> A coluna Código/Testes pode ser preenchida a partir dos marcadores `SDD:`
> no código; `sdd/scripts/check_traceability.py` cruza os marcadores com a
> specification e imprime a semente da matriz.

| Requisito | Critério | Código | Testes | Status |
|-----------|----------|--------|--------|--------|
| REQ-001 | AC-001 | `<classe/arquivo>` | `<teste>` | `pendente | concluido | nao aplicavel` |

## 2. Checklist da Entrega

> Itens não aplicáveis exigem justificativa registrada.

- [ ] Escopo implementado conforme specification aprovada
- [ ] Critérios de aceite cobertos por testes
- [ ] Standards aplicáveis verificados (matriz de evidências)
- [ ] Segurança, observabilidade e operacaoconsideradas
- [ ] Documentação atualizada
- [ ] Revisão independente pré-PR realizada em contexto novo

## 3. Justificativas de Não Aplicabilidade

| Item | Justificativa |
|------|---------------|
| `<item>` | `<motivo>` |

## 4. Evidências

> Caminhos de arquivos, testes executados e resultados. Leitura e
> compilação não comprovam sozinhas comportamento, segurança,
> observabilidade ou acessibilidade.

- `<evidencia>`
