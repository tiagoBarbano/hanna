# Cache Hardness

Este documento define as **regras não-negociáveis** para todo uso de cache em
qualquer camada: aplicação, banco de dados, API, frontend e contexto de agente.

O objetivo é garantir que o cache seja sempre **correto, seguro, observável e
recuperável**. O cache é sempre a última opção de otimização, nunca a fonte da verdade.

Toda regra abaixo é obrigatória. A ausência de qualquer uma delas é um bloqueador
para produção, independente da stack.

---

## 1. Princípio

O cache é sempre dado derivado. A fonte da verdade é a origem (banco de dados,
specification, configuração aprovada, serviço upstream).

- O cache nunca é autoral.
- O cache nunca substitui uma consulta, uma decisão ou uma aprovação.
- Um cache miss deve sempre ser recuperável recalculando a partir da origem.
- Uma falha no cache nunca deve corromper ou alterar o comportamento funcional.

---

## 2. Propriedades Obrigatórias

Todo cache deve definir explicitamente:

- **Key**: estável, única, versionada, com todas as entradas que alteram o resultado.
- **TTL**: finito e justificado; sem cache sem expiração.
- **Estratégia de invalidação**: evento, versão ou gatilho manual.
- **Consistência esperada**: eventual ou forte, documentada.
- **Comportamento em falha**: em caso de miss ou erro, voltar para a origem.
- **Capacidade / eviction**: tamanho limitado e política de eviction definida.

Um cache sem qualquer uma dessas propriedades é rejeitado em review.

---

## 3. Design da Key

As keys do cache devem incluir toda dimensão que afeta o resultado:

- identidade da entidade / consulta;
- parâmetros e filtros;
- tenant, usuário, permissão ou escopo;
- versão do schema ou dos dados;
- locale, timezone, formato de serialização.

Nunca construa uma cache key a partir de input não validado do cliente. Nunca
permita que dois resultados lógicos diferentes colidam na mesma key.

Preferir:

- builders explícitos de key;
- prefixes de key versionados;
- hashing do conjunto completo de entradas.

Evitar:

- keys implícitas ou parciais;
- keys derivadas de objetos mutáveis;
- keys sem dimensão de versão.

---

## 4. Invalidção

Nunca use cache sem estratégia de invalidação.

A invalidação deve ser acionada por:

- escritas nos dados subjacentes;
- alterações de schema ou migração;
- alterações de configuração;
- alterações de permissão ou escopo;
- eventos operacionais explícitos.

Regras:

- A invalidação é parte do write path, não um pensamento posterior.
- A invalidação deve ser atômica em relação aos dados que protege.
- Caches distribuídos devem invalidar todas as réplicas, não apenas a local.
- Uma invalidação falhada deve falhar de forma fechada (tratar como miss), nunca
  deixar dados stale servidos como frescos.

---

## 5. Consistência e Correção

- Documentar se o cache é fortemente ou eventualmente consistente.
- Nunca servir dados stale como se fossem atuais sem marcá-los.
- Nunca fazer cache de resultados que dependem de estado não aprovado ou indeciso.
- Nunca fazer cache através de limites de permissão sem escopar a key.
- O cache não deve esconder race conditions; escritas concorrentes não devem produzir
  entradas corrompidas ou misturadas.

---

## 6. Segurança

- Nunca fazer cache de credenciais, tokens, segredos ou dados pessoais.
- Nunca fazer cache de input controlado pelo cliente não validado como key ou valor.
- Nunca permitir que o cliente controle operadores de cache, TTL ou eviction.
- Escopar o cache por autorização: um usuário nunca deve ler o resultado em cache de outro usuário.
- Nunca logar payloads sensíveis em cache em produção.

Para caches de consulta de banco de dados, seguir as seções de cache em

---

## 7. Falha e Degradação

O cache deve degradar com segurança:

- Em caso de miss: recalcular a partir da origem.
- Em falha do backend do cache: voltar para a origem, não falhar a requisição
  a menos que a própria origem falhe.
- Em pressão de eviction: evict por política, nunca crescer descontroladamente.
- Em cold start: tolerar misses, não assumir estado warm.

O cache nunca é um single point of failure.

---

## 8. Observabilidade

Expor para todo cache:

- hit rate e miss rate;
- cardinalidade / quantidade de entradas;
- contagem de eviction;
- configuração de TTL;
- contribuição de latência.

Preferir:

- OpenTelemetry;
- Prometheus;
- métricas estruturadas.

Nunca logar valores completos em cache em produção.

---

## 9. Anti-patterns

Rejeitar em review:

- cache sem TTL ou invalidação;
- cache como fonte da verdade;
- cache de input não validado ou sensível;
- crescimento descontrolado de cache;
- cache servindo dados stale silenciosamente;
- cache mascarando índices ausentes ou consultas ruins;
- cache compartilhado entre limites de permissão ou tenant;
- dependência de cache warm para correção.

---

## 10. Checklist Rápido

- [ ] Cache é derivado, nunca fonte da verdade
- [ ] Key completa, versionada, escopada por permissões
- [ ] TTL finito e justificado
- [ ] Estratégia de invalidação definida e atômica
- [ ] Modelo de consistência documentado
- [ ] Falha volta para a origem
- [ ] Sem segredos ou dados sensíveis em cache
- [ ] Capacidade limitada e política de eviction
- [ ] Métricas de hit / miss / eviction expostas
- [ ] Nenhum anti-pattern acima presente
