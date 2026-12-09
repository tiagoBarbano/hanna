# Sites permitidos com conteúdo livre — registro de origem (backlog)

Feature de **evolução** da allowlist externa (`sites-permitidos`). Este
documento registra a origem da demanda; a specification será produzida na
etapa correspondente deste run.

## Origem da demanda

Teste manual da feature `sites-permitidos` (2026-12-09): o PO cadastrou
`https://www.google.com.br` como site permitido para "pesquisar o dólar e
avaliar tendência". A execução falha por desenho: o gateway exige resposta
JSON (`ExternalFetchError: "resposta não é JSON"`), e páginas HTML comuns
não atendem a esse contrato.

O PO questionou: **"o retorno não poderia ser qualquer um e o agente faria
a interpretação?"** — isto é, aceitar corpo de resposta livre (HTML/texto)
e deixar o agente local extrair/interpretar o conteúdo útil.

## Escopo pretendido (hipótese inicial, a validar na specification)

- Aceitar content-types livres (ex.: `text/html`, `text/plain`) no caminho
  `provider="site"` do gateway, respeitando o teto de bytes existente
  (1 MiB) com truncamento explícito e auditado quando exceder.
- Passar o texto (truncado) ao agente local para extração/interpretação
  (ex.: cotação + tendência), registrando na divulgação que o conteúdo foi
  interpretado localmente (sem corpo no audit log — RN-017 mantida).
- Preservar integralmente os controles já existentes: opt-in duplo, SSRF,
  rate limit, `follow_redirects=False`, divulgação auditada, default-deny.
- Considerar impactos: não-determinismo da extração por LLM, custo de
  inferência local, tamanho de contexto, e novos testes do caminho não-JSON.

## Fora de escopo (por ora)

- Navegação multipágina/seguidores de links (mantém GET único por execução).
- Mudanças no opt-in por agendamento ou na política externa.

## Estado

- Run `sites-conteudo-livre` criado em 2026-12-09 (perfil full), etapa
  `specification` em andamento — sem gates registrados.
- A feature `sites-permitidos` permanece JSON-only no escopo aprovado.

### Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Registro de origem da demanda a partir de teste manual; criação do run de evolução | Product Owner (demanda) + agente SDD (registro) |
